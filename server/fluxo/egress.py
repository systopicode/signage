"""Bounded CONNECT service for registered devices on the isolated Player LAN."""
import re
import select
import socketserver
import threading
import time

from .network_policy import connect_public, hostname

REQUEST = re.compile(rb"CONNECT ([a-zA-Z0-9.-]+):443 HTTP/1\.[01]\r\n")


class EgressServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, address, policy):
        self.policy = policy
        self.capacity = threading.BoundedSemaphore(32)
        super().__init__(address, EgressRequest)

    def process_request(self, request, client_address):
        if not self.capacity.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self.capacity.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.capacity.release()


class EgressRequest(socketserver.BaseRequestHandler):
    def handle(self):
        self.request.settimeout(4)
        try:
            with self.request.makefile("rb", buffering=0) as stream:
                match = REQUEST.fullmatch(stream.readline(512))
                remaining = 4096
                while remaining > 0 and match:
                    line = stream.readline(remaining)
                    remaining -= len(line)
                    if line == b"\r\n":
                        break
                    if not line.endswith(b"\r\n"):
                        remaining = 0
            policy = self.server.policy
            source = self.client_address[0]
            if not match or remaining <= 0:
                return self.reply(403, "CONNECT to an approved HTTPS host is required")
            name = hostname(match[1].decode("ascii"))
            if not policy.allows(source, name):
                return self.reply(403, "Host is not approved for this Player")
            with connect_public(name, 443) as upstream:
                self.reply(200, "Connection Established")
                upstream.settimeout(4)
                peers = {self.request: upstream, upstream: self.request}
                last_data = last_check = time.monotonic()
                while time.monotonic() - last_data < 45:
                    ready, _, _ = select.select(list(peers), [], [], 2)
                    if time.monotonic() - last_check >= 2:
                        if not policy.allows(source, name):
                            return
                        last_check = time.monotonic()
                    for incoming in ready:
                        data = incoming.recv(64 * 1024)
                        if not data:
                            return
                        peers[incoming].sendall(data)
                        last_data = time.monotonic()
        except (OSError, ValueError):
            return

    def reply(self, status, message):
        self.request.sendall(f"HTTP/1.1 {status} {message}\r\n\r\n".encode("ascii"))
