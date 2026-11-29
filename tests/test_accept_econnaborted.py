import socket
import subprocess
import time
import unittest

SERVER_HOST = "127.0.0.1"
SERVER_PORT = 8080
SERVER_EXECUTABLE = "./build/tcp_server.exe"
CONNECTION_TIMEOUT = 3


class TestAcceptEconnaborted(unittest.TestCase):

    def test_server_continues_after_econnaborted(self):
        server = subprocess.Popen(
            [SERVER_EXECUTABLE, "--test-accept-econnaborted"],
            # stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL
        )

        try:
            time.sleep(5)
            print("\nTrying connection again.")
            message = b"Testing accept after ECONNABORTED"

            with socket.create_connection(
                (SERVER_HOST, SERVER_PORT),
                timeout=CONNECTION_TIMEOUT
            ) as client:
                client.sendall(message)
                received = client.recv(1024)

            self.assertEqual(received, message)

        finally:
            server.terminate()
            server.wait(timeout=5)


if __name__ == "__main__":
    unittest.main()
