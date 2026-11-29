
import socket
import struct
import unittest


SERVER_HOST = "127.0.0.1"
SERVER_PORT = 8080
CONNECTION_TIMEOUT = 3


class TestConnectionReset(unittest.TestCase):

    def test_client_reset(self):
        message = b"Testing abrupt client disconnection."

        with socket.create_connection(
            (SERVER_HOST, SERVER_PORT),
            timeout=CONNECTION_TIMEOUT
        ) as client:

            client.settimeout(CONNECTION_TIMEOUT)

            # First, establish normal communication.
            client.sendall(message)

            echoed_data = client.recv(1024)
            self.assertEqual(echoed_data, message)

            # Request an immediate TCP reset when closing.
            client.setsockopt(
                socket.SOL_SOCKET,
                socket.SO_LINGER,
                struct.pack("ii", 1, 0)
            )


if __name__ == "__main__":
    unittest.main()
