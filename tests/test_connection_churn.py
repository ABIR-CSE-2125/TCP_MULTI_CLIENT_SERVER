
import socket
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed

HOST = "127.0.0.1"
PORT = 8080

CONCURRENT_CLIENTS = 5
ITERATIONS_PER_CLIENT = 30
SOCKET_TIMEOUT = 5

start_barrier = threading.Barrier(CONCURRENT_CLIENTS)


def recv_exact(sock, expected_length):
    """Read exactly the requested number of bytes."""
    received = bytearray()

    while len(received) < expected_length:
        chunk = sock.recv(expected_length - len(received))

        if not chunk:
            raise ConnectionError(
                f"Connection closed after receiving "
                f"{len(received)} of {expected_length} bytes"
            )

        received.extend(chunk)

    return bytes(received)


def run_client(client_id):
    successful_connections = 0

    start_barrier.wait()

    for iteration in range(ITERATIONS_PER_CLIENT):
        client = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        client.settimeout(SOCKET_TIMEOUT)

        try:
            client.connect((HOST, PORT))

            # Wait for the server's connection acknowledgement.
            acknowledgement = recv_exact(client, 1)

            if acknowledgement != b"\x00":
                raise RuntimeError(
                    f"Unexpected acknowledgement: {acknowledgement!r}"
                )

            # Send a unique payload for this connection.
            payload = (
                f"client={client_id};iteration={iteration}"
            ).encode()

            client.sendall(payload)

            # Verify that the server echoes the exact payload.
            echoed_data = recv_exact(client, len(payload))

            if echoed_data != payload:
                raise RuntimeError(
                    f"Echo mismatch: sent={payload!r}, "
                    f"received={echoed_data!r}"
                )

            successful_connections += 1

        finally:
            client.close()

    return successful_connections


def main():
    print("Starting sustained connection churn test")
    print(f"Concurrent clients: {CONCURRENT_CLIENTS}")
    print(f"Connections per client: {ITERATIONS_PER_CLIENT}")
    print(
        f"Expected successful connections: "
        f"{CONCURRENT_CLIENTS * ITERATIONS_PER_CLIENT}"
    )

    total_successful = 0

    with ThreadPoolExecutor(
        max_workers=CONCURRENT_CLIENTS
    ) as executor:

        futures = [
            executor.submit(run_client, client_id)
            for client_id in range(CONCURRENT_CLIENTS)
        ]

        try:
            for future in as_completed(futures):
                total_successful += future.result()

        except Exception as error:
            print(f"\nTEST FAILED: {error}")
            raise

    expected_total = CONCURRENT_CLIENTS * ITERATIONS_PER_CLIENT

    if total_successful != expected_total:
        raise RuntimeError(
            f"Expected {expected_total} connections, "
            f"but completed {total_successful}"
        )

    print("\n========== TEST PASSED ==========")
    print(f"Successful connections: {total_successful}")
    print("All acknowledgements were valid.")
    print("All echoed payloads matched.")
    print("No unexpected connection failures.")


if __name__ == "__main__":
    main()
