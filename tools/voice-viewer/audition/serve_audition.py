"""Lightweight local HTTP server for Destiny Child MC Audition Studio (port 18766)."""
import http.server
import mimetypes
import os
import socketserver

AUDITION_DIR = os.path.dirname(os.path.abspath(__file__))
PORT = int(os.environ.get("DC_AUDITION_PORT", "18766"))

mimetypes.add_type("audio/ogg", ".ogg")
mimetypes.add_type("audio/wav", ".wav")


class AuditionHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=AUDITION_DIR, **kwargs)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store, max-age=0")
        self.send_header("Access-Control-Allow-Origin", "*")
        super().end_headers()

    def log_message(self, fmt, *args):
        pass


class ThreadedServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


if __name__ == "__main__":
    srv = ThreadedServer(("127.0.0.1", PORT), AuditionHandler)
    print(f"[MC Audition Server] Ready -> http://127.0.0.1:{PORT}/audition.html", flush=True)
    srv.serve_forever()
