import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

class Workload(BaseHTTPRequestHandler):
    def do_GET(self):
        try:
            data=Path(sys.argv[2]).read_bytes()
            json.loads(data)
            status=200
        except (OSError, ValueError):
            status,data=503,b'{"error":"Data unavailable"}'
        self.send_response(status if self.path=="/health" else 404)
        self.send_header("Content-Type","application/json")
        self.end_headers()
        self.wfile.write(data)

    def log_message(self,*args):
        pass

if __name__=="__main__":
    with HTTPServer(("127.0.0.1",0),Workload) as server:
        Path(sys.argv[1]).write_text(str(server.server_port))
        server.serve_forever()
