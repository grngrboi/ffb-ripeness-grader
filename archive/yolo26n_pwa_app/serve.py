"""Serve the PWA locally.

    python serve.py              -> http://localhost:8000  (camera works on this PC)
    python serve.py --port 8080

Phones can't use the camera over plain http://<your-PC-IP>, browsers require
HTTPS for that. See README.md, "Open it on a phone".
"""
import argparse, functools, http.server, mimetypes, os, socket
from pathlib import Path

APP = Path(__file__).resolve().parent

# Windows' registry often lacks these, which breaks module scripts / wasm.
for ext, typ in {".js": "text/javascript", ".mjs": "text/javascript", ".wasm": "application/wasm",
                 ".webmanifest": "application/manifest+json", ".onnx": "application/octet-stream",
                 ".json": "application/json", ".css": "text/css", ".svg": "image/svg+xml"}.items():
    mimetypes.add_type(typ, ext)

class Handler(http.server.SimpleHTTPRequestHandler):
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map,
                      ".js": "text/javascript", ".mjs": "text/javascript", ".wasm": "application/wasm",
                      ".webmanifest": "application/manifest+json"}
    def end_headers(self):
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

def lan_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except OSError:
        return "your-PC-IP"

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8000)
    a = ap.parse_args()
    if not (APP / "model" / "model.onnx").exists():
        print("WARNING: app/model/model.onnx not found. Run training/export_for_pwa.py first.")
    handler = functools.partial(Handler, directory=str(APP))
    with http.server.ThreadingHTTPServer(("0.0.0.0", a.port), handler) as httpd:
        print(f"FFB Grader running:\n  this PC : http://localhost:{a.port}\n"
              f"  LAN     : http://{lan_ip()}:{a.port}  (page loads, but phone camera needs HTTPS)\n"
              "Ctrl+C to stop.")
        httpd.serve_forever()

if __name__ == "__main__":
    main()
