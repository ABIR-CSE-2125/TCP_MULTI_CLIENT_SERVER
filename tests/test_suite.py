"""Consolidated integration tests.

These tests are intended to be launched by run_tests.py, which starts a fresh
server process for each test case and supplies the server log path through the
TCP_TEST_SERVER_LOG environment variable.
"""

import os
import socket
import struct
import time
import unittest
from concurrent.futures import ThreadPoolExecutor

HOST = os.environ.get("TCP_TEST_HOST", "127.0.0.1")
PORT = int(os.environ.get("TCP_TEST_PORT", "8080"))
WORKER_COUNT = int(os.environ.get("TCP_TEST_WORKER_COUNT", "3"))
SOCKET_TIMEOUT = 5
SERVER_LOG = os.environ.get("TCP_TEST_SERVER_LOG")


def wait_for_log_count(needle, expected_count, timeout=8):
    """Wait until the server log contains `needle` at least N times.\n"""
    if not SERVER_LOG:
        raise RuntimeError("TCP_TEST_SERVER_LOG was not provided by run_tests.py")

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with open(SERVER_LOG, "r", encoding="utf-8", errors="replace") as log:
                count = log.read().count(needle)
            if count >= expected_count:
                return
        except FileNotFoundError:
            pass
        time.sleep(0.05)

    raise AssertionError(
        f"Timed out waiting for {expected_count} occurrence(s) of {needle!r} "
        f"in server log {SERVER_LOG!r}"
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
        response = self.receive_exactly(client, len(payload))
        self.assertEqual(response, payload)


class TestBasicConnection(SocketTestCase):
    def test_echo(self):
        """A connected client receives exactly the bytes it sent.

        """
        payload = b"Hello from the automated TCP integration test"
        with self.connect_client() as client:
            self.verify_echo(client, payload)


class TestDisconnectHandling(SocketTestCase):
    def test_active_client_disconnects_during_receive(self):
        """An active peer can disconnect without affecting other workers.
        
        """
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
        """A queued peer disconnect is cleaned up when a worker dequeues it.
        
        """
        client_count = WORKER_COUNT * 2
        clients = [self.connect_client() for _ in range(client_count)]

        # Do not send data to the first group: their workers remain blocked in
        # recv(), allowing the remaining connections to accumulate in the queue.
        wait_for_log_count("State=ACTIVE", WORKER_COUNT)
        wait_for_log_count("State=QUEUED", client_count - WORKER_COUNT)

        # The final client is known to be queued because all workers are occupied.
        clients[-1].close()

        # Release the active workers after verifying that they can still echo.
        for index in range(WORKER_COUNT):
            self.verify_echo(clients[index], f"ACTIVE_CLIENT_{index}".encode())
            clients[index].close()

        # Process remaining live queued clients one at a time. Closing each
        # connection releases its worker for the next queued connection.
        for index in range(WORKER_COUNT, client_count - 1):
            self.verify_echo(clients[index], f"QUEUED_CLIENT_{index}".encode())
            clients[index].close()

        wait_for_log_count("State=TERMINATED", client_count)


class TestTcpErrors(SocketTestCase):
    def test_client_reset_after_successful_echo(self):
        """A client can reset its connection after normal communication.
        
        """
        client = self.connect_client()
        payload = b"Testing abrupt client disconnection"
        self.verify_echo(client, payload)
        client.setsockopt(
            socket.SOL_SOCKET,
            socket.SO_LINGER,
            struct.pack("ii", 1, 0),
        )
        client.close()
        wait_for_log_count("State=TERMINATED", 1)

    def test_server_send_after_client_reset(self):
        """The server survives a client reset immediately after sending data.
        
        """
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
        """All clients receive intact echoes when demand exceeds worker count.
        
        """
        client_count = max(10, WORKER_COUNT + 1)
        clients = [self.connect_client() for _ in range(client_count)]
        payloads = [
            f"Stress client {index}: unique payload".encode()
            for index in range(client_count)
        ]

        # Send from every client before reading any response, creating queued work.
        for client, payload in zip(clients, payloads):
            client.sendall(payload)

        def receive_response(index):
            response = self.receive_exactly(clients[index], len(payloads[index]))
            if response != payloads[index]:
                raise AssertionError(
                    f"Client {index}: expected {payloads[index]!r}, got {response!r}"
                )
            clients[index].close()
            return True

        with ThreadPoolExecutor(max_workers=client_count) as executor:
            results = list(executor.map(receive_response, range(client_count)))

        self.assertEqual(len(results), client_count)
        self.assertTrue(all(results))

    def test_worker_failure_and_remaining_workers_continue(self):
        """An injected worker failure closes its client; the pool keeps serving.
        
        """
        failing_client = self.connect_client()
        failing_client.sendall(b"Trigger injected worker failure")

        try:
            response = failing_client.recv(1024)
        except ConnectionResetError:
            response = b""
        self.assertEqual(
            response,
            b"",
            "Expected the injected worker failure to disconnect its client",
        )
        failing_client.close()

        # Verify that the surviving pool can continue to serve subsequent clients.
        for index in range(1, 6):
            with self.connect_client() as client:
                payload = f"Worker recovery test {index}".encode()
                self.verify_echo(client, payload)


class TestAcceptErrors(SocketTestCase):
    def test_server_continues_after_econnaborted(self):
        """The server accepts and serves a client after injected ECONNABORTED.
        
        """
        # The runner starts this test with --test-accept-econnaborted.
        payload = b"Testing accept after ECONNABORTED"
        with self.connect_client() as client:
            self.verify_echo(client, payload)
