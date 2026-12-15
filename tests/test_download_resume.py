"""Retry, HTTP Range resume and api.github.com fallback for the addon downloader.

Every numeric claim here comes from a real socket transfer against a local
HTTP server that truncates the stream on purpose, so the resume offsets are
observed rather than assumed.
"""

from __future__ import annotations

import contextlib
import hashlib
import http.client
import http.server
import json
import socket
import threading
import urllib.error
import zipfile
from pathlib import Path

import pytest

import machine_setup


PAYLOAD = bytes((index * 37 + 11) % 251 for index in range(300_000))
PAYLOAD_HASH = hashlib.sha256(PAYLOAD).hexdigest()
NO_SLEEP = lambda seconds: None  # noqa: E731 - the backoff must not slow the suite


class AddonHandler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args) -> None:  # pragma: no cover - test noise only
        pass

    def do_GET(self) -> None:
        server = self.server
        server.hits += 1
        server.requests.append(
            {"range": self.headers.get("Range"), "accept": self.headers.get("Accept")}
        )
        if server.error_status:
            self.send_response(server.error_status)
            self.send_header("Content-Length", "0")
            self.end_headers()
            self.close_connection = True
            return
        total = len(server.payload)
        start = 0
        header = self.headers.get("Range")
        if server.supports_range and header and header.startswith("bytes="):
            first = header[len("bytes=") :].split("-")[0].strip()
            if first.isdigit():
                start = min(int(first), total)
        if start and server.supports_range:
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{total - 1}/{total}")
            body = server.payload[start:]
        else:
            self.send_response(200)
            body = server.payload
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Accept-Ranges", "bytes" if server.supports_range else "none")
        self.end_headers()
        if server.hits <= server.truncate_hits:
            self.wfile.write(body[: max(1, len(body) // 4)])
            self.close_connection = True
            return
        self.wfile.write(body)


class AddonServer(http.server.ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, payload=PAYLOAD, *, supports_range=True, truncate_hits=0, error_status=None):
        super().__init__(("127.0.0.1", 0), AddonHandler)
        self.payload = payload
        self.supports_range = supports_range
        self.truncate_hits = truncate_hits
        self.error_status = error_status
        self.hits = 0
        self.requests: list[dict] = []

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server_address[1]}/GPU_Addon_CUDA.zip.part01"


@contextlib.contextmanager
def serving(**kwargs):
    server = AddonServer(**kwargs)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


@pytest.fixture(autouse=True)
def clear_asset_endpoint_cache():
    machine_setup._ASSET_ENDPOINT_CACHE.clear()
    yield
    machine_setup._ASSET_ENDPOINT_CACHE.clear()


def download(destination, url, *, progress=None, **kwargs):
    kwargs.setdefault("sleep", NO_SLEEP)
    return machine_setup._download_to(
        destination,
        url,
        label="分段 1/2",
        progress=progress,
        cache_dir=destination.parent,
        **kwargs,
    )


def test_a_truncated_stream_resumes_from_the_bytes_already_on_disk(tmp_path):
    messages: list[str] = []
    destination = tmp_path / "part01"

    with serving(truncate_hits=2) as server:
        written = download(destination, server.url, progress=messages.append, expected_hash=PAYLOAD_HASH)

    assert written == len(PAYLOAD)
    assert destination.read_bytes() == PAYLOAD
    assert server.hits == 3
    assert server.requests[0]["range"] is None
    # The first interruption left exactly a quarter of the file on disk.
    assert server.requests[1]["range"] == f"bytes={len(PAYLOAD) // 4}-"
    assert any("断点续传" in message for message in messages)


def test_a_server_ignoring_range_headers_restarts_from_zero(tmp_path):
    messages: list[str] = []
    destination = tmp_path / "part01"

    with serving(supports_range=False, truncate_hits=1) as server:
        written = download(destination, server.url, progress=messages.append, expected_hash=PAYLOAD_HASH)

    assert written == len(PAYLOAD)
    assert destination.read_bytes() == PAYLOAD
    assert server.requests[1]["range"] is not None  # we asked
    assert any("服务端不支持断点续传" in message for message in messages)
    assert any("从 0 字节重下" in message for message in messages)


def test_a_stale_prefix_that_breaks_the_digest_is_refetched_clean(tmp_path):
    messages: list[str] = []
    destination = tmp_path / "part01"
    destination.write_bytes(b"leftover bytes from an unrelated build")

    with serving() as server:
        written = download(destination, server.url, progress=messages.append, expected_hash=PAYLOAD_HASH)

    assert written == len(PAYLOAD)
    assert destination.read_bytes() == PAYLOAD
    assert server.hits == 2
    assert any("续传前缀与清单不符" in message for message in messages)


def test_persistent_interruption_keeps_the_partial_cache_and_says_so(tmp_path):
    messages: list[str] = []
    destination = tmp_path / "part01"

    with serving(truncate_hits=10**6) as server:
        with pytest.raises(machine_setup.DownloadExhaustedError) as error:
            download(destination, server.url, progress=messages.append, attempts=3)

    size = destination.stat().st_size
    assert 0 < size < len(PAYLOAD)
    assert server.hits == 3
    assert "连续 3 次" in str(error.value)
    assert str(size) in str(error.value)
    assert str(destination) in str(error.value)
    assert any("后断点续传" in message for message in messages)


def test_a_rejected_request_is_not_retried(tmp_path):
    destination = tmp_path / "part01"

    with serving(error_status=403) as server:
        with pytest.raises(urllib.error.HTTPError):
            download(destination, server.url, attempts=4)

    assert server.hits == 1


@pytest.mark.parametrize(
    "exc, retriable",
    [
        (ConnectionResetError(10054, "reset by peer"), True),
        (socket.timeout("timed out"), True),
        (TimeoutError("timed out"), True),
        (http.client.IncompleteRead(b"abc"), True),
        (http.client.RemoteDisconnected("closed"), True),
        (RuntimeError("下载前磁盘空间不足"), False),
        (ValueError("bad zip"), False),
    ],
)
def test_transient_and_permanent_errors_are_told_apart(exc, retriable):
    assert machine_setup._is_retriable_download_error(exc) is retriable


@pytest.mark.parametrize(
    "exc, retriable",
    [
        (OSError(28, "No space left on device"), False),
        (OSError(13, "Permission denied"), False),
        (OSError(36, "Filename too long"), False),
        (FileNotFoundError(2, "No such file or directory"), False),
        (urllib.error.URLError(OSError(28, "No space left on device")), False),
        (urllib.error.URLError(ConnectionResetError(10054, "reset by peer")), True),
    ],
)
def test_local_filesystem_failures_never_become_retries(exc, retriable):
    assert machine_setup._is_retriable_download_error(exc) is retriable


def test_ssl_eof_counts_as_a_flaky_link_and_is_explained():
    error = urllib.error.URLError(socket.error(1, "EOF occurred in violation of protocol (_ssl.c:1129)"))
    assert machine_setup._is_retriable_download_error(error) is True
    text = machine_setup._describe_setup_error(error)
    assert "TLS 连接被中途切断" in text
    assert "续传" in text


@pytest.mark.parametrize(
    "exc",
    [
        socket.timeout("The read operation timed out"),
        TimeoutError("The read operation timed out"),
        OSError("timed out"),
    ],
)
def test_a_stalled_link_is_reported_as_a_network_timeout_not_a_disk_problem(exc):
    # socket.timeout subclasses OSError, so it used to land in the file-error branch and
    # tell the user "文件操作失败 errno=None" while the actual fault was the link.
    text = machine_setup._describe_setup_error(exc)
    assert "网络超时" in text
    assert "文件操作失败" not in text
    assert machine_setup._is_retriable_download_error(exc) is True


def test_a_real_filesystem_error_still_reads_as_a_file_failure():
    text = machine_setup._describe_setup_error(OSError(28, "No space left on device"))
    assert "文件操作失败" in text
    assert "磁盘空间不足" in text


def test_download_headers_carry_range_and_the_api_accept_type():
    browser = machine_setup._download_headers(
        "https://github.com/AzuRui/NewLight_Analysis/releases/download/gpu-addon-v1/x.part01", 0
    )
    assert browser["Accept"] == "*/*"
    assert "Range" not in browser
    resumed = machine_setup._download_headers("https://github.com/AzuRui/NewLight_Analysis/x", 4096)
    assert resumed["Range"] == "bytes=4096-"
    api = machine_setup._download_headers("https://api.github.com/repos/AzuRui/NewLight_Analysis/releases/assets/1", 0)
    assert api["Accept"] == "application/octet-stream"
    assert api["User-Agent"] == machine_setup.DOWNLOAD_USER_AGENT


def test_expected_total_comes_from_content_range_on_a_partial_response():
    class Response:
        headers = {"Content-Range": "bytes 75000-299999/300000", "Content-Length": "225000"}
        status = 206

    assert machine_setup._expected_total_bytes(Response(), 75000) == 300000


class JsonFakeResponse:
    def __init__(self, payload):
        self._body = json.dumps(payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        return False

    def read(self):
        return self._body


def test_release_asset_api_url_resolves_the_named_asset_and_caches_it():
    calls: list[str] = []

    def opener(request, timeout=None):
        calls.append(request.full_url)
        return JsonFakeResponse(
            {
                "assets": [
                    {"name": "GPU_Addon_CUDA.zip.part01", "url": "https://api.github.com/repos/o/r/releases/assets/501132214"},
                    {"name": "GPU_Addon_CUDA.zip.part02", "url": "https://api.github.com/repos/o/r/releases/assets/716569287"},
                ]
            }
        )

    url = "https://github.com/AzuRui/NewLight_Analysis/releases/download/gpu-addon-v1/GPU_Addon_CUDA.zip.part02"
    resolved, note = machine_setup.release_asset_api_url(url, opener=opener)

    assert resolved == "https://api.github.com/repos/o/r/releases/assets/716569287"
    assert note == ""
    assert calls == ["https://api.github.com/repos/AzuRui/NewLight_Analysis/releases/tags/gpu-addon-v1"]

    def boom(request, timeout=None):
        raise AssertionError("the resolved endpoint must come from the cache")

    assert machine_setup.release_asset_api_url(url, opener=boom) == (resolved, "")
    assert len(calls) == 1


def test_release_asset_api_url_reports_why_it_cannot_help():
    plain, note = machine_setup.release_asset_api_url("file:///tmp/GPU_Addon_CUDA.zip")
    assert plain == ""
    assert "不是 GitHub Release 下载链接" in note

    missing, note = machine_setup.release_asset_api_url(
        "https://github.com/o/r/releases/download/v1/absent.bin",
        opener=lambda request, timeout=None: JsonFakeResponse({"assets": [{"name": "other", "url": "x"}]}),
    )
    assert missing == ""
    assert "找不到资产" in note

    def failing(request, timeout=None):
        raise urllib.error.URLError(ConnectionResetError(10054, "reset by peer"))

    dead, note = machine_setup.release_asset_api_url(
        "https://github.com/o/r/releases/download/v1/name.bin", opener=failing
    )
    assert dead == ""
    assert "API 端点查询失败" in note


def test_a_malformed_release_url_never_reaches_the_api():
    assert machine_setup.RELEASE_DOWNLOAD_PATTERN.match(
        "https://github.com/o/r/releases/download/v1/"
    ) is None


def test_the_api_endpoint_becomes_the_route_when_the_primary_host_is_dead(tmp_path, monkeypatch):
    destination = tmp_path / "part01"
    messages: list[str] = []
    with serving() as api_server:
        unused = socket.socket()
        unused.bind(("127.0.0.1", 0))
        dead_port = unused.getsockname()[1]
        unused.close()
        monkeypatch.setattr(
            machine_setup, "release_asset_api_url", lambda url, **kwargs: (api_server.url, "")
        )

        written = download(
            destination,
            f"http://127.0.0.1:{dead_port}/GPU_Addon_CUDA.zip.part01",
            progress=messages.append,
            expected_hash=PAYLOAD_HASH,
            attempts=3,
        )

    assert written == len(PAYLOAD)
    assert destination.read_bytes() == PAYLOAD
    assert api_server.hits == 1
    assert any("改用 API 资产端点重试" in message for message in messages)


def _valid_addon_archive(path: Path) -> str:
    with zipfile.ZipFile(path, "w") as bundle:
        bundle.writestr("GPU_Addon/DeepCAD-RT/DeepCAD_RT_pytorch/deepcad/network.py", "# addon\n")
        bundle.writestr("GPU_Addon/DeepCADRT_Model/test.pth", b"weights")
        bundle.writestr("GPU_Addon/NewLight_GPU_Worker.exe", b"worker")
        bundle.writestr("GPU_Addon/NeuSuite2p/segment_model.pt", b"weights")
        bundle.writestr("GPU_Addon/NeuSuite_RuntimeDeps/runtime.txt", b"runtime")
        bundle.writestr("GPU_Addon/workers/run_neusuite_roi.py", "# roi worker\n")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def split_archive_parts(archive: Path) -> list[bytes]:
    data = archive.read_bytes()
    middle = len(data) // 2
    return [data[:middle], data[middle:]]


def make_addon_manifest(tmp_path, chunks: list[bytes], part_urls: list[str], archive_digest: str) -> dict:
    parts = [
        {"url": url, "sha256": hashlib.sha256(chunk).hexdigest()}
        for url, chunk in zip(part_urls, chunks)
    ]
    resource_dir = tmp_path / "application" / "_internal"
    resource_dir.mkdir(parents=True, exist_ok=True)
    (resource_dir / machine_setup.GPU_ADDON_MANIFEST).write_text(
        json.dumps({"parts": parts, "archive_sha256": archive_digest}),
        encoding="utf-8",
    )
    return {"chunks": chunks, "parts": parts}


def test_a_failed_addon_run_leaves_a_resumable_part_cache(tmp_path, monkeypatch):
    application_dir = tmp_path / "application"
    archive = tmp_path / "addon.zip"
    archive_digest = _valid_addon_archive(archive)
    chunks = split_archive_parts(archive)
    cache_dir = tmp_path / "program-data" / "NewLight_Analysis"
    monkeypatch.setenv("PROGRAMDATA", str(tmp_path / "program-data"))
    monkeypatch.setattr(machine_setup.time, "sleep", NO_SLEEP)
    messages: list[str] = []

    with serving(payload=chunks[0], truncate_hits=10**6) as broken, serving(payload=chunks[1]) as healthy:
        manifest = make_addon_manifest(
            tmp_path, chunks, [broken.url, healthy.url], archive_digest
        )
        ok, message = machine_setup.ensure_gpu_addon(application_dir, progress=messages.append)

        part_one = cache_dir / "GPU_Addon_CUDA.zip.part01"
        assert not ok
        assert "SHA-256 校验失败" not in message
        assert "连续" in message
        assert part_one.is_file()
        stalled = part_one.stat().st_size
        assert 0 < stalled < len(manifest["chunks"][0])
        assert any("保留分段缓存" in line for line in messages)
        hits_after_failure = broken.hits

        # Same process, same cache: the next run must continue where it stopped.
        broken.truncate_hits = 0
        ok2, message2 = machine_setup.ensure_gpu_addon(application_dir, progress=messages.append)

        assert ok2, message2
        assert broken.requests[hits_after_failure]["range"] == f"bytes={stalled}-"
        assert (application_dir / "_internal" / machine_setup.GPU_ADDON_DIR_NAME).is_dir()
        assert not part_one.exists()
        assert (cache_dir / "GPU_Addon_CUDA.zip").is_file()
        assert hashlib.sha256((cache_dir / "GPU_Addon_CUDA.zip").read_bytes()).hexdigest() == archive_digest
