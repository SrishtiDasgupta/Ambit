"""Run inside qualification capture, then verify both connects in the native stream."""
import socket

for port in (0, 53535):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.connect(('127.0.0.1', port))
        print(f'UDP connect to 127.0.0.1:{port} succeeded')
