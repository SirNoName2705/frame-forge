"""Exercise the local viewer through its public HTTP and CLI interfaces."""

import json
import subprocess
import sys
from http.client import HTTPConnection
from pathlib import Path
from urllib.parse import urlsplit

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def request_file(tmp_path_factory):
    renders = tmp_path_factory.mktemp("showcase")
    (renders / "manifest.json").write_text('{"renders":[]}')
    (renders / "clip sample.mp4").write_bytes(b"0123456789")
    (renders / "empty.mp4").touch()
    (renders / "outside.mp4").symlink_to(ROOT / "pyproject.toml")
    with subprocess.Popen(
        [sys.executable, ROOT / "scripts/serve_showcase_local.py", "--port", "0",
         "--renders", renders], stdout=subprocess.PIPE, text=True,
    ) as server:
        try:
            url = urlsplit(server.stdout.readline().strip())

            def request(path, headers=None, method="GET"):
                connection = HTTPConnection(url.hostname, url.port, timeout=5)
                try:
                    connection.request(method, path, headers=headers or {})
                    response = connection.getresponse()
                    return response.status, response.headers, response.read()
                finally:
                    connection.close()

            yield request
        finally:
            server.terminate()


def test_static_viewer_and_manifest(request_file):
    for url, name in [("/", "index.html"), ("/index.html", "index.html"),
                      ("/style.css", "style.css"), ("/app.js?v=1", "app.js")]:
        status, _, body = request_file(url)
        assert status == 200
        assert body == (ROOT / "tools/showcase-viewer" / name).read_bytes()
    status, headers, body = request_file("/manifest.json")
    assert status == 200 and headers["Content-Type"] == "application/json"
    assert json.loads(body) == {"renders": []}


@pytest.mark.parametrize(("spec", "span", "body"), [
    ("2-5", "2-5", b"2345"), ("7-", "7-9", b"789"), ("-4", "6-9", b"6789"),
    ("8-100", "8-9", b"89"), ("0-0", "0-0", b"0"),
])
def test_range(request_file, spec, span, body):
    status, headers, data = request_file("/clip%20sample.mp4", {"Range": f"bytes={spec}"})
    assert status == 206 and data == body
    assert headers["Content-Range"] == f"bytes {span}/10"
    assert headers["Accept-Ranges"] == "bytes"
    assert int(headers["Content-Length"]) == len(body)


def test_full_video_and_head(request_file):
    for method in ("HEAD", "GET"):
        status, headers, data = request_file("/clip%20sample.mp4", method=method)
        assert status == 200 and headers["Content-Type"] == "video/mp4"
        assert headers["Content-Length"] == "10"
        assert data == (b"" if method == "HEAD" else b"0123456789")


@pytest.mark.parametrize("spec", ["10-", "3-1", "-0", "bad", "0-1,4-5"])
def test_invalid_range(request_file, spec):
    status, headers, _ = request_file("/clip%20sample.mp4", {"Range": f"bytes={spec}"})
    assert status == 416 and headers["Content-Range"] == "bytes */10"


def test_empty_file_range(request_file):
    status, headers, _ = request_file("/empty.mp4", {"Range": "bytes=0-"})
    assert status == 416 and headers["Content-Range"] == "bytes */0"


@pytest.mark.parametrize("path", ["/../clip.mp4", "/%2e%2e%2fmanifest.json", "/outside.mp4",
                                  "/.git/config", "/%00.mp4", "/pyproject.toml"])
def test_path_protection(request_file, path):
    assert request_file(path)[0] == 404
