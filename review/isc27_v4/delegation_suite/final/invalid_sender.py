"""Qualification-only negative sender control; the real receiver must record a rejection."""
import socket

with socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM) as sender:
    sender.sendto(b'1 step 1 0','/run/ambit-launcher/receipts.sock')
