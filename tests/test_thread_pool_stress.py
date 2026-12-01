
import socket
import time
import unittest
from concurrent.futures import ThreadPoolExecutor

SERVER_HOST = "127.0.0.1"
SERVER_PORT = 8080

CLIENT_COUNT = 10
CONNECTION_TIMEOUT = 10


class TestThreadPoolStress(unittest.TestCase):

    def test_more_clients_than_workers(self):

        clients = []

        try:
            # Establish all client connections first
            for i in range(CLIENT_COUNT):
                client = socket.create_connection(
                    (SERVER_HOST, SERVER_PORT),
                    timeout=CONNECTION_TIMEOUT
                )
                client.settimeout(CONNECTION_TIMEOUT)
                clients.append(client)
            time.sleep(3)  # Give the server a moment to accept all connections
            # Send unique messages from every client
            messages = []

            for i, client in enumerate(clients):
                message = f"Stress client {i}: unique payload".encode()
                messages.append(message)
                client.sendall(message)

            # Read responses concurrently
            def receive_response(index):
                client = clients[index]
                expected = messages[index]
                received = bytearray()

                try:
                    while len(received) < len(expected):
                        chunk = client.recv(len(expected) - len(received))

                        if not chunk:
                            raise AssertionError(
                                f"Client {index}: connection closed prematurely"
                            )

                        received.extend(chunk)

                    return bytes(received) == expected

                finally:
                    client.close()

            with ThreadPoolExecutor(max_workers=CLIENT_COUNT) as executor:
                results = list(
                    executor.map(receive_response, range(CLIENT_COUNT))
                )

            self.assertTrue(
                all(results),
                "One or more clients received corrupted responses"
            )

            self.assertEqual(
                len(results),
                CLIENT_COUNT
            )

        finally:
            for client in clients:
                client.close()


if __name__ == "__main__":
    unittest.main()
