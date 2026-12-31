"""Small HTTP server for local admission simulation and controller probes."""

from http.server import HTTPServer
from socketserver import TCPServer


class ProbeServer(HTTPServer):
    def server_bind(self) -> None:
        # HTTPServer normally resolves an FQDN here, even for a numeric bind
        # address. The handlers need only the bound address and port.
        TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]
