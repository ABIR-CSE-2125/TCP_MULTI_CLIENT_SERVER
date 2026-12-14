"""Consolidated TCP server integration tests.

The runner starts one fresh server process per unittest method and supplies
TCP_TEST_SERVER_LOG and TCP_TEST_SERVER_PID_FILE through the environment.
"""

from operator import index
import os
import socket
import struct
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HOST = os.environ.get("TCP_TEST_HOST", "127.0.0.1")
PORT = int(os.environ.get("TCP_TEST_PORT", "8080"))
WORKER_COUNT = int(os.environ.get("TCP_TEST_WORKER_COUNT", "3"))
QUEUE_CAPACITY = int(os.environ.get("TCP_TEST_QUEUE_CAPACITY", "5"))
SOCKET_TIMEOUT = 5
SERVER_LOG = os.environ.get("TCP_TEST_SERVER_LOG")
SERVER_PID_FILE = os.environ.get("TCP_TEST_SERVER_PID_FILE")


def read_server_log():
    if not SERVER_LOG:
        raise RuntimeError("TCP_TEST_SERVER_LOG was not provided by the runner")
    try:
        return Path(SERVER_LOG).read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return ""


def wait_for_log_count(needle, expected_count=1, timeout=8):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if read_server_log().count(needle) >= expected_count:
            return
        time.sleep(0.05)
    raise AssertionError(
        f"Timed out waiting for {expected_count} occurrence(s) of {needle!r} "
        f"in server log {SERVER_LOG!r}"
    )


def server_pid():
    if not SERVER_PID_FILE:
        raise RuntimeError("TCP_TEST_SERVER_PID_FILE was not provided by the runner")
    deadline = time.monotonic() + 2
    while time.monotonic() < deadline:
        try:
            return int(Path(SERVER_PID_FILE).read_text(encoding="ascii").strip())
        except (FileNotFoundError, ValueError):
            time.sleep(0.02)
    raise AssertionError("Could not read server PID file")


def proc_resource_counts():
    """Return (open FD count, thread count) for the test server on Linux."""
    pid = server_pid()
    proc_root = Path("/proc") / str(pid)
    if not proc_root.exists():
        raise AssertionError(f"Server process {pid} disappeared during the test")
    fd_count = len(list((proc_root / "fd").iterdir()))
    thread_count = len(list((proc_root / "task").iterdir()))
    return fd_count, thread_count


def wait_for_resource_counts(expected, timeout=6):
    deadline = time.monotonic() + timeout
    last_seen = None
    while time.monotonic() < deadline:
        try:
            last_seen = proc_resource_counts()
        except FileNotFoundError:
            raise AssertionError("Server exited while checking resource counts")
        if last_seen == expected:
            return
        time.sleep(0.1)
    raise AssertionError(
        f"Resource counts did not return to baseline {expected}; last observed {last_seen}"
    )


class SocketTestCase(unittest.TestCase):
    def setUp(self):
        self.clients = []

    def tearDown(self):
        for client in self.clients:
            try:
                client.close()
            except OSError:
                pass

    def connect_client(self):
        client = socket.create_connection((HOST, PORT), timeout=SOCKET_TIMEOUT)
        client.settimeout(SOCKET_TIMEOUT)
        self.clients.append(client)
        return client

    def receive_exactly(self, client, expected_size):
        received = bytearray()
        while len(received) < expected_size:
            chunk = client.recv(expected_size - len(received))
            if not chunk:
                break
            received.extend(chunk)
        return bytes(received)

    def verify_echo(self, client, payload):
        client.sendall(payload)

        status = self.receive_exactly(client, 1)
        self.assertEqual(status, b"\x00", "Client was not accepted into the queue")

        response = self.receive_exactly(client, len(payload))
        self.assertEqual(response, payload)

    def assert_connection_closed(self, client):
        try:
            response = client.recv(1)
        except (ConnectionResetError, BrokenPipeError):
            return
        self.assertEqual(response, b"", "Expected the server to close the connection")


class TestBasicConnection(SocketTestCase):
    def test_echo(self):
        payload = b"Hello from the automated TCP integration test"
        with self.connect_client() as client:
            self.verify_echo(client, payload)


class TestDisconnectHandling(SocketTestCase):
    def test_active_client_disconnects_during_receive(self):
        clients = [self.connect_client() for _ in range(WORKER_COUNT)]
        wait_for_log_count("State=ACTIVE", WORKER_COUNT)

        clients[0].close()

        for index, client in enumerate(clients[1:], start=1):
            self.verify_echo(client, f"REMAINING_CLIENT_{index}".encode())
            client.close()

        replacement = self.connect_client()
        self.verify_echo(replacement, b"REPLACEMENT_CLIENT_TEST")
        replacement.close()
        wait_for_log_count("State=TERMINATED", WORKER_COUNT + 1)

    def test_queued_client_disconnects_before_worker_assignment(self):
        client_count = WORKER_COUNT * 2
        clients = [self.connect_client() for _ in range(client_count)]

        wait_for_log_count("State=ACTIVE", WORKER_COUNT)
        wait_for_log_count("State=QUEUED", client_count - WORKER_COUNT)

        clients[-1].close()

        for index in range(WORKER_COUNT):
            self.verify_echo(clients[index], f"ACTIVE_CLIENT_{index}".encode())
            clients[index].close()

        for index in range(WORKER_COUNT, client_count - 1):
            self.verify_echo(clients[index], f"QUEUED_CLIENT_{index}".encode())
            clients[index].close()

        wait_for_log_count("State=TERMINATED", client_count)


class TestTcpErrors(SocketTestCase):
    def test_client_reset_after_successful_echo(self):
        client = self.connect_client()
        self.verify_echo(client, b"Testing abrupt client disconnection")
        client.setsockopt(
            socket.SOL_SOCKET,
            socket.SO_LINGER,
            struct.pack("ii", 1, 0),
        )
        client.close()
        wait_for_log_count("State=TERMINATED", 1)

    def test_server_send_after_client_reset(self):
        client = self.connect_client()
        client.setsockopt(
            socket.SOL_SOCKET,
            socket.SO_LINGER,
            struct.pack("ii", 1, 0),
        )
        client.sendall(b"Testing server send after client reset")
        client.close()
        wait_for_log_count("State=TERMINATED", 1)


class TestThreadPool(SocketTestCase):
    def test_more_clients_than_workers(self):
        client_count = max(10, WORKER_COUNT + 1)
        clients = [self.connect_client() for _ in range(client_count)]
        payloads = [
            f"Stress client {index}: unique payload".encode()
            for index in range(client_count)
        ]

        for client, payload in zip(clients, payloads):
            client.sendall(payload)

        def receive_response(index):
            status = self.receive_exactly(clients[index], 1)

            if status == b"\x00":
                response = self.receive_exactly(
                    clients[index], len(payloads[index])
                )

                if response != payloads[index]:
                    raise AssertionError(
                        f"Client {index}: expected {payloads[index]!r}, got {response!r}"
                    )

            elif status == b"\x01":
                # Queue-full rejection. No echo is expected.
                pass

            else:
                raise AssertionError(
                    f"Client {index}: unexpected status {status!r}"
                )

            clients[index].close()
            return status

        with ThreadPoolExecutor(max_workers=client_count) as executor:
            results = list(executor.map(receive_response, range(client_count)))

        self.assertEqual(len(results), client_count)
        self.assertTrue(all(results))

    def test_bounded_queue_rejects_excess_clients(self):
        total_clients = WORKER_COUNT + QUEUE_CAPACITY + 2
        clients = [self.connect_client() for _ in range(total_clients)]

        wait_for_log_count("State=ACTIVE", WORKER_COUNT)
        wait_for_log_count("State=QUEUED", QUEUE_CAPACITY)
        wait_for_log_count("State=REJECTED", 2)

        active = clients[:WORKER_COUNT]
        queued = clients[WORKER_COUNT:WORKER_COUNT + QUEUE_CAPACITY]
        rejected = clients[WORKER_COUNT + QUEUE_CAPACITY:]

        for index, client in enumerate(active):
            client.sendall(f"ACTIVE_OVERLOAD_{index}".encode())

        for index, client in enumerate(queued):
            client.sendall(f"QUEUED_OVERLOAD_{index}".encode())

        # Verify active clients.
        for index, client in enumerate(active):
            payload = f"ACTIVE_OVERLOAD_{index}".encode()

            status = self.receive_exactly(client, 1)
            self.assertEqual(status, b"\x00")

            response = self.receive_exactly(client, len(payload))
            self.assertEqual(response, payload)

            client.close()

        # Verify queued clients.
        for index, client in enumerate(queued):
            payload = f"QUEUED_OVERLOAD_{index}".encode()

            status = self.receive_exactly(client, 1)
            self.assertEqual(status, b"\x00")

            response = self.receive_exactly(client, len(payload))
            self.assertEqual(response, payload)

            client.close()

        # Verify rejected clients.
        for client in rejected:
            status = self.receive_exactly(client, 1)
            self.assertEqual(status, b"\x01")
            client.close()

class TestWorkerFailure(SocketTestCase):

    def test_failure_after_dequeue_disconnects_client(self):
        client = self.connect_client()
        client.sendall(b"Trigger worker failure after dequeue")

        status = self.receive_exactly(client, 1)
        self.assertEqual(status, b"\x00")

        self.assert_connection_closed(client)

    def test_failure_after_active_registration_disconnects_client(self):
        client = self.connect_client()
        client.sendall(b"Trigger worker failure after active registration")

        status = self.receive_exactly(client, 1)
        self.assertEqual(status, b"\x00")

        self.assert_connection_closed(client)

    def test_failure_before_queue_insertion_rejects_client(self):
        client = self.connect_client()
        client.sendall(b"Trigger failure before queue insertion")

        self.assert_connection_closed(client)

        wait_for_log_count("Queue insertion failed", 1)
        client.close()

    def test_failure_after_queue_insertion_still_serves_client(self):
        client = self.connect_client()
        payload = b"Queue insertion has committed"

        self.verify_echo(client, payload)

        wait_for_log_count("Post-insertion exception", 1)
        client.close()
class TestQueueAllocationFailure(SocketTestCase):
        
    def test_bad_alloc_rejects_one_client_and_preserves_resources(self):
        baseline = proc_resource_counts()

        CONCURRENT_CLIENTS = 10
        ITERATIONS_PER_CLIENT = 10

        start_barrier = threading.Barrier(CONCURRENT_CLIENTS)

        def run_client(client_id):
            stats = {
                "attempted": 0,
                "connected": 0,
                "closed_without_ack": 0,
                "rejected": 0,
                "successful": 0,
                "errors": [],
            }

            start_barrier.wait()

            for iteration in range(ITERATIONS_PER_CLIENT):
                stats["attempted"] += 1
                client = None

                try:
                    client = self.connect_client()
                    stats["connected"] += 1

                    # Wait for the server's queue-insertion acknowledgement.
                    acknowledgement = self.receive_exactly(client, 1)

                    if acknowledgement == b"":
                        # Expected for a client affected by the injected
                        # allocation failure.
                        stats["closed_without_ack"] += 1
                        continue

                    if acknowledgement == b"\x01":
                        stats["rejected"] += 1
                        continue

                    if acknowledgement != b"\x00":
                        raise AssertionError(
                            f"Unexpected acknowledgement: {acknowledgement!r}"
                        )

                    payload = (
                        f"ALLOC_FAILURE_CLIENT_{client_id:02d}_"
                        f"ITERATION_{iteration:02d}"
                    ).encode()

                    client.sendall(payload)

                    response = self.receive_exactly(client, len(payload))

                    if response != payload:
                        raise AssertionError(
                            f"Echo mismatch: expected={payload!r}, "
                            f"received={response!r}"
                        )

                    stats["successful"] += 1

                except Exception as error:
                    stats["errors"].append(
                        f"Client {client_id}, iteration {iteration}: {error}"
                    )

                finally:
                    if client is not None:
                        client.close()

            return stats

        # Run five clients concurrently, each making ten sequential connections.
        with ThreadPoolExecutor(
            max_workers=CONCURRENT_CLIENTS
        ) as executor:
            results = list(
                executor.map(run_client, range(CONCURRENT_CLIENTS))
            )

        attempted = sum(r["attempted"] for r in results)
        connected = sum(r["connected"] for r in results)
        closed_without_ack = sum(r["closed_without_ack"] for r in results)
        rejected = sum(r["rejected"] for r in results)
        successful = sum(r["successful"] for r in results)
        errors = [error for r in results for error in r["errors"]]

        # Confirm that the actual allocator failure occurred.
        wait_for_log_count("Reason=std::bad_alloc", 1, timeout=10)

        self.assertEqual(attempted, CONCURRENT_CLIENTS * ITERATIONS_PER_CLIENT)
        self.assertGreater(successful, 0)
        self.assertGreater(
            rejected + closed_without_ack,
            0,
            "Expected at least one client to be rejected by the allocation failure"
        )

        self.assertEqual(
            errors,
            [],
            "Unexpected client errors:\n" + "\n".join(errors)
        )

        print("\nAllocation failure test results:")
        print(f"Attempts: {attempted}")
        print(f"Connected: {connected}")
        print(f"Successful echoes: {successful}")
        print(f"Explicit rejections: {rejected}")
        print(f"Closed without acknowledgement: {closed_without_ack}")
        print(f"Unexpected errors: {len(errors)}")

        # Verify that file descriptors and threads return to baseline.
        wait_for_resource_counts(baseline, timeout=8)



class TestAcceptErrors(SocketTestCase):
    def test_server_continues_after_econnaborted(self):
        payload = b"Testing accept after ECONNABORTED"
        with self.connect_client() as client:
            self.verify_echo(client, payload)
