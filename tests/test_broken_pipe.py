
import socket
import struct
import unittest


SERVER_HOST = "127.0.0.1"
SERVER_PORT = 8080
CONNECTION_TIMEOUT = 3


class TestBrokenPipe(unittest.TestCase):

    def test_send_after_client_reset(self):
        message = b"Testing server send after client reset"

        client = socket.create_connection(
            (SERVER_HOST, SERVER_PORT),
            timeout=CONNECTION_TIMEOUT
        )

        try:
            # Configure the socket to send RST when closed.
            client.setsockopt(
                socket.SOL_SOCKET,
                socket.SO_LINGER,
                struct.pack("ii", 1, 0)
            )

            # Send data but deliberately do not receive the echo.
            client.sendall(message)

        finally:
            # Closing the socket sends an immediate TCP reset.
            client.close()


if __name__ == "__main__":
    unittest.main()
