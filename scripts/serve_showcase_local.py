"""Serve the static showcase viewer and local render outputs on loopback."""

import argparse
import os
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
VIEWER = ROOT / "tools/showcase-viewer"
ASSETS = {"index.html": "text/html; charset=utf-8", "app.js": "text/javascript",
          "style.css": "text/css"}
MEDIA = {".mp4": "video/mp4", ".webp": "image/webp"}


def byte_range(header, size):
    match = re.fullmatch(r"bytes=([0-9]*)-([0-9]*)", header)
    if not match or not any(match.groups()):
        raise ValueError
    start, end = match.groups()
    if start:
        first = int(start)
        last = min(int(end), size - 1) if end else size - 1
    else:
        first, last = max(0, size - int(end)), size - 1
    if first > last:
        raise ValueError
    return first, last


class ShowcaseHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.serve(body=True)

    def do_HEAD(self):
        self.serve(body=False)

    def serve(self, body):
        path = unquote(self.path.partition("?")[0])
        name = "index.html" if path == "/" else path.removeprefix("/")
        if not name or any(char in name for char in ("/", "\\", "\0")):
            return self.send_error(404)
        if name in ASSETS:
            directory, mime = VIEWER, ASSETS[name]
        elif name == "manifest.json" or Path(name).suffix in MEDIA:
            directory = self.server.renders
            mime = MEDIA.get(Path(name).suffix, "application/json")
        else:
            return self.send_error(404)
        file = directory / name
        if file.is_symlink() or not file.is_file():
            return self.send_error(404)
        try:
            fd = os.open(file, os.O_RDONLY | os.O_NOFOLLOW)
        except OSError:
            return self.send_error(404)
        with os.fdopen(fd, "rb") as stream:
            size = os.fstat(stream.fileno()).st_size
            first, last = 0, size - 1
            header = self.headers.get("Range") if body else None
            if header is not None:
                try:
                    first, last = byte_range(header, size)
                except ValueError:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
            self.send_response(206 if header is not None else 200)
            self.send_header("Content-Type", mime)
            self.send_header("Accept-Ranges", "bytes")
            if header is not None:
                self.send_header("Content-Range", f"bytes {first}-{last}/{size}")
            remaining = last - first + 1
            self.send_header("Content-Length", str(remaining))
            self.end_headers()
            if body:
                stream.seek(first)
                try:
                    while remaining and (chunk := stream.read(min(remaining, 64 * 1024))):
                        self.wfile.write(chunk)
                        remaining -= len(chunk)
                except (BrokenPipeError, ConnectionResetError):
                    pass  # Browsers cancel pending requests when seeking or changing clips.


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--renders", type=Path, default=ROOT / "local/showcase_renders")
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), ShowcaseHandler) as server:
        server.renders = args.renders.resolve()
        print(f"http://127.0.0.1:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
