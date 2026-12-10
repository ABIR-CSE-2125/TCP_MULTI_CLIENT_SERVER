
import os
import socket
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

'''
To test fd resource leaks, add throw std::runtime_error("Injected exception"); in the server.cpp file in the accept switch success case, right after/before the UniqueSocket client_socket(result.client_socket_fd); line. 
Then make and run the tcp_server.exe in a separate terminal. Then run this script in another terminal.
'''

HOST = "127.0.0.1"
PORT = 8080

CONCURRENT_CLIENTS = 5
ITERATIONS_PER_CLIENT = 30
SOCKET_TIMEOUT = 5
CLEANUP_WAIT = 2

start_barrier = threading.Barrier(CONCURRENT_CLIENTS)


def find_server_pid():
    matches = []

    for entry in os.listdir("/proc"):
        if not entry.isdigit():
            continue

        try:
            with open(f"/proc/{entry}/cmdline", "rb") as file:
                arguments = file.read().split(b"\0")

            if any(
                os.path.basename(arg.decode(errors="ignore"))
                == "tcp_validation.exe"
                # == "tcp_server.exe"
                for arg in arguments if arg
            ):
                matches.append(int(entry))

        except (FileNotFoundError, PermissionError, ProcessLookupError):
            continue

    if len(matches) != 1:
        raise RuntimeError(
            f"Expected exactly one running tcp_validation.exe, found: {matches}"
        )

    return matches[0]


def get_resource_counts(pid):
    return {
        "file_descriptors": len(os.listdir(f"/proc/{pid}/fd")),
        "threads": len(os.listdir(f"/proc/{pid}/task")),
    }


def recv_exact(sock, expected_length):
    received = bytearray()

    while len(received) < expected_length:
        chunk = sock.recv(expected_length - len(received))

        if not chunk:
            raise ConnectionError("Server closed connection unexpectedly")

        received.extend(chunk)

    return bytes(received)


def run_client(client_id):
    stats = {
        "attempted": 0,
        "connected": 0,
        "closed_without_ack": 0,
        "successful": 0,
        "errors": [],
    }

    start_barrier.wait()

    for iteration in range(ITERATIONS_PER_CLIENT):
        stats["attempted"] += 1

        client = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        client.settimeout(SOCKET_TIMEOUT)

        try:
            client.connect((HOST, PORT))
            stats["connected"] += 1

            try:
                acknowledgement = recv_exact(client, 1)
            except ConnectionError:
                # Expected during the injected-exception experiment.
                stats["closed_without_ack"] += 1
                continue

            if acknowledgement != b"\x00":
                raise RuntimeError(
                    f"Unexpected acknowledgement: {acknowledgement!r}"
                )

            payload = f"client={client_id};iteration={iteration}".encode()
            client.sendall(payload)

            echoed_data = recv_exact(client, len(payload))

            if echoed_data != payload:
                raise RuntimeError("Echo mismatch")

            stats["successful"] += 1

        except Exception as e:
            stats["errors"].append(
                f"Client {client_id}, iteration {iteration}: {e}"
            )

        finally:
            client.close()

    return stats


def main():
    pid = find_server_pid()

    print(f"Monitoring server PID: {pid}")

    before = get_resource_counts(pid)

    print("\nBefore test:")
    print(f"Open file descriptors: {before['file_descriptors']}")
    print(f"Threads: {before['threads']}")

    print("\nRunning 150 connections...")

    results = []

    with ThreadPoolExecutor(
        max_workers=CONCURRENT_CLIENTS
    ) as executor:

        futures = [
            executor.submit(run_client, client_id)
            for client_id in range(CONCURRENT_CLIENTS)
        ]

        for future in as_completed(futures):
            results.append(future.result())

    attempted = sum(r["attempted"] for r in results)
    connected = sum(r["connected"] for r in results)
    closed_without_ack = sum(r["closed_without_ack"] for r in results)
    successful = sum(r["successful"] for r in results)
    errors = [error for r in results for error in r["errors"]]

    print("\nConnection results:")
    print(f"Attempts: {attempted}")
    print(f"Connected: {connected}")
    print(f"Closed without acknowledgement: {closed_without_ack}")
    print(f"Completed normal echo: {successful}")
    print(f"Unexpected errors: {len(errors)}")

    for error in errors:
        print(f"  ERROR: {error}")

    print(f"\nWaiting {CLEANUP_WAIT} seconds for server cleanup...")
    time.sleep(CLEANUP_WAIT)

    after = get_resource_counts(pid)

    print("\nAfter test:")
    print(f"Open file descriptors: {after['file_descriptors']}")
    print(f"Threads: {after['threads']}")

    fd_delta = after["file_descriptors"] - before["file_descriptors"]
    thread_delta = after["threads"] - before["threads"]

    print("\n========== RESOURCE REPORT ==========")
    print(f"File descriptor change: {fd_delta:+}")
    print(f"Thread count change: {thread_delta:+}")

    if fd_delta == 0 and thread_delta == 0:
        print("\nNo resource-count growth detected.")
    else:
        print("\nResource-count change detected.")
        print("This is a finding to investigate, not yet proof of a leak.")


if __name__ == "__main__":
    main()
