
import socket
import unittest

HOST = "127.0.0.1"
PORT = 8080
CONNECTION_TIMEOUT = 3


class TestWorkerFailure(unittest.TestCase):

    def test_failed_worker_client_is_disconnected(self):
        message = b"Worker failure test"

        with socket.create_connection(
            (HOST, PORT),
            timeout=CONNECTION_TIMEOUT
        ) as client:

            client.settimeout(CONNECTION_TIMEOUT)
            client.sendall(message)

            try:
                response = client.recv(1024)
            except ConnectionResetError:
                # Expected: server closed the connection with TCP RST.
                return

            self.assertEqual(
                response,
                b"",
                "Expected the failed worker's client connection to close"
            )

    def test_remaining_workers_continue_serving(self):
        for i in range(1, 6):
            message = f"Worker test {i}".encode()

            with socket.create_connection(
                (HOST, PORT),
                timeout=CONNECTION_TIMEOUT
            ) as client:

                client.settimeout(CONNECTION_TIMEOUT)
                client.sendall(message)

                response = client.recv(1024)

                self.assertEqual(response, message)


if __name__ == "__main__":
    unittest.main()
