
import socket
import unittest


SERVER_HOST = "127.0.0.1"
SERVER_PORT = 8080
CONNECTION_TIMEOUT = 3


class TestServerConnection(unittest.TestCase):

    def test_echo(self):
        message = b"Hello from Python test client"

        with socket.create_connection(
            (SERVER_HOST, SERVER_PORT),
            timeout=CONNECTION_TIMEOUT
        ) as client:

            client.sendall(message)

            received_data = client.recv(1024)

            self.assertEqual(received_data, message)


if __name__ == "__main__":
    unittest.main()
