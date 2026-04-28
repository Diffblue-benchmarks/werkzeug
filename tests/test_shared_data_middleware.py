"""Unit tests for werkzeug.middleware.shared_data.SharedDataMiddleware."""
from __future__ import annotations

import os
import tempfile
from datetime import datetime
from datetime import timezone
from io import BytesIO

import pytest

from werkzeug.middleware.shared_data import SharedDataMiddleware


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def make_app():
    """A simple WSGI app that returns 404."""

    def app(environ, start_response):
        start_response("404 Not Found", [("Content-Type", "text/plain")])
        return [b"not found"]

    return app


def make_environ(path: str) -> dict:
    """Build a minimal WSGI environ for the given path."""
    return {
        "REQUEST_METHOD": "GET",
        "PATH_INFO": path,
        "SERVER_NAME": "localhost",
        "SERVER_PORT": "80",
        "HTTP_HOST": "localhost",
        "wsgi.url_scheme": "http",
        "wsgi.input": BytesIO(b""),
        "wsgi.errors": BytesIO(),
        "wsgi.multithread": False,
        "wsgi.multiprocess": False,
        "wsgi.run_once": False,
        "SCRIPT_NAME": "",
        "QUERY_STRING": "",
        "SERVER_PROTOCOL": "HTTP/1.1",
    }


def collect_response(middleware, environ):
    """Run middleware and collect (status, headers, body)."""
    status_holder = []
    headers_holder = []

    def start_response(status, headers, exc_info=None):
        status_holder.append(status)
        headers_holder.append(headers)

    result = middleware(environ, start_response)
    try:
        body = b"".join(result)
    finally:
        if hasattr(result, "close"):
            result.close()
    return status_holder[0], dict(headers_holder[0]), body


# ---------------------------------------------------------------------------
# __init__ tests
# ---------------------------------------------------------------------------


class TestSharedDataMiddlewareInit:
    def test_init_with_dict_exports_directory(self, tmp_path):
        app = make_app()
        m = SharedDataMiddleware(app, {"/static": str(tmp_path)})
        assert m.app is app
        assert len(m.exports) == 1
        assert m.exports[0][0] == "/static"

    def test_init_with_list_of_tuples_exports(self, tmp_path):
        app = make_app()
        exports = [("/files", str(tmp_path))]
        m = SharedDataMiddleware(app, exports)
        assert len(m.exports) == 1
        assert m.exports[0][0] == "/files"

    def test_init_sets_cache_true_by_default(self, tmp_path):
        m = SharedDataMiddleware(make_app(), {"/s": str(tmp_path)})
        assert m.cache is True

    def test_init_sets_cache_false(self, tmp_path):
        m = SharedDataMiddleware(make_app(), {"/s": str(tmp_path)}, cache=False)
        assert m.cache is False

    def test_init_cache_timeout_default(self, tmp_path):
        m = SharedDataMiddleware(make_app(), {"/s": str(tmp_path)})
        assert m.cache_timeout == 60 * 60 * 12

    def test_init_custom_cache_timeout(self, tmp_path):
        m = SharedDataMiddleware(make_app(), {"/s": str(tmp_path)}, cache_timeout=300)
        assert m.cache_timeout == 300

    def test_init_fallback_mimetype_default(self, tmp_path):
        m = SharedDataMiddleware(make_app(), {"/s": str(tmp_path)})
        assert m.fallback_mimetype == "application/octet-stream"

    def test_init_custom_fallback_mimetype(self, tmp_path):
        m = SharedDataMiddleware(
            make_app(), {"/s": str(tmp_path)}, fallback_mimetype="text/plain"
        )
        assert m.fallback_mimetype == "text/plain"

    def test_init_with_file_export(self, tmp_path):
        f = tmp_path / "hello.txt"
        f.write_bytes(b"hello")
        m = SharedDataMiddleware(make_app(), {"/hello": str(f)})
        assert len(m.exports) == 1

    def test_init_with_disallow_sets_is_allowed(self, tmp_path):
        m = SharedDataMiddleware(make_app(), {"/s": str(tmp_path)}, disallow="*.py")
        assert m.is_allowed("foo.py") is False
        assert m.is_allowed("foo.txt") is True

    def test_init_with_invalid_export_value_raises(self, tmp_path):
        with pytest.raises(TypeError):
            SharedDataMiddleware(make_app(), {"/s": 42})  # type: ignore

    def test_init_multiple_exports(self, tmp_path):
        d1 = tmp_path / "d1"
        d1.mkdir()
        d2 = tmp_path / "d2"
        d2.mkdir()
        m = SharedDataMiddleware(make_app(), {"/a": str(d1), "/b": str(d2)})
        assert len(m.exports) == 2


# ---------------------------------------------------------------------------
# is_allowed tests
# ---------------------------------------------------------------------------


class TestIsAllowed:
    def test_is_allowed_default_returns_true(self, tmp_path):
        m = SharedDataMiddleware(make_app(), {"/s": str(tmp_path)})
        assert m.is_allowed("any_file.txt") is True

    def test_is_allowed_with_disallow_pattern(self, tmp_path):
        m = SharedDataMiddleware(make_app(), {"/s": str(tmp_path)}, disallow="*.secret")
        assert m.is_allowed("key.secret") is False
        assert m.is_allowed("key.pub") is True


# ---------------------------------------------------------------------------
# _opener tests
# ---------------------------------------------------------------------------


class TestOpener:
    def test_opener_returns_callable(self, tmp_path):
        f = tmp_path / "file.txt"
        f.write_bytes(b"content")
        m = SharedDataMiddleware(make_app(), {"/s": str(tmp_path)})
        opener = m._opener(str(f))
        assert callable(opener)

    def test_opener_returns_file_mtime_size(self, tmp_path):
        f = tmp_path / "file.txt"
        f.write_bytes(b"hello world")
        m = SharedDataMiddleware(make_app(), {"/s": str(tmp_path)})
        opener = m._opener(str(f))
        fh, mtime, size = opener()
        try:
            assert size == 11
            assert isinstance(mtime, datetime)
            assert mtime.tzinfo is not None
            data = fh.read()
            assert data == b"hello world"
        finally:
            fh.close()


# ---------------------------------------------------------------------------
# get_file_loader tests
# ---------------------------------------------------------------------------


class TestGetFileLoader:
    def test_get_file_loader_returns_basename(self, tmp_path):
        f = tmp_path / "asset.css"
        f.write_bytes(b"body{}")
        m = SharedDataMiddleware(make_app(), {"/s": str(tmp_path)})
        loader = m.get_file_loader(str(f))
        name, opener = loader(None)
        assert name == "asset.css"
        assert callable(opener)

    def test_get_file_loader_opener_works(self, tmp_path):
        f = tmp_path / "script.js"
        f.write_bytes(b"var x=1;")
        m = SharedDataMiddleware(make_app(), {"/s": str(tmp_path)})
        loader = m.get_file_loader(str(f))
        _, opener = loader("ignored")
        fh, mtime, size = opener()
        try:
            assert size == 8
        finally:
            fh.close()


# ---------------------------------------------------------------------------
# get_directory_loader tests
# ---------------------------------------------------------------------------


class TestGetDirectoryLoader:
    def test_directory_loader_returns_none_for_missing_path(self, tmp_path):
        m = SharedDataMiddleware(make_app(), {"/s": str(tmp_path)})
        loader = m.get_directory_loader(str(tmp_path))
        name, opener = loader("nonexistent.txt")
        assert name is None
        assert opener is None

    def test_directory_loader_returns_file(self, tmp_path):
        f = tmp_path / "data.bin"
        f.write_bytes(b"\x00" * 10)
        m = SharedDataMiddleware(make_app(), {"/s": str(tmp_path)})
        loader = m.get_directory_loader(str(tmp_path))
        name, opener = loader("data.bin")
        assert name == "data.bin"
        assert callable(opener)

    def test_directory_loader_none_path_uses_directory_itself(self, tmp_path):
        # directory itself is not a file, so returns None, None
        m = SharedDataMiddleware(make_app(), {"/s": str(tmp_path)})
        loader = m.get_directory_loader(str(tmp_path))
        name, opener = loader(None)
        assert name is None
        assert opener is None

    def test_directory_loader_path_traversal_returns_none(self, tmp_path):
        m = SharedDataMiddleware(make_app(), {"/s": str(tmp_path)})
        loader = m.get_directory_loader(str(tmp_path))
        # safe_join should return None for traversal
        name, opener = loader("../../etc/passwd")
        assert name is None
        assert opener is None


# ---------------------------------------------------------------------------
# generate_etag tests
# ---------------------------------------------------------------------------


class TestGenerateEtag:
    def test_generate_etag_returns_string(self, tmp_path):
        m = SharedDataMiddleware(make_app(), {"/s": str(tmp_path)})
        mtime = datetime(2024, 1, 1, tzinfo=timezone.utc)
        etag = m.generate_etag(mtime, 1024, "file.txt")
        assert isinstance(etag, str)

    def test_generate_etag_format(self, tmp_path):
        m = SharedDataMiddleware(make_app(), {"/s": str(tmp_path)})
        mtime = datetime(2024, 1, 1, tzinfo=timezone.utc)
        etag = m.generate_etag(mtime, 512, "myfile.txt")
        assert etag.startswith("wzsdm-")
        parts = etag.split("-")
        assert len(parts) == 4

    def test_generate_etag_different_files_differ(self, tmp_path):
        m = SharedDataMiddleware(make_app(), {"/s": str(tmp_path)})
        mtime = datetime(2024, 1, 1, tzinfo=timezone.utc)
        etag1 = m.generate_etag(mtime, 100, "file1.txt")
        etag2 = m.generate_etag(mtime, 100, "file2.txt")
        assert etag1 != etag2

    def test_generate_etag_different_sizes_differ(self, tmp_path):
        m = SharedDataMiddleware(make_app(), {"/s": str(tmp_path)})
        mtime = datetime(2024, 1, 1, tzinfo=timezone.utc)
        etag1 = m.generate_etag(mtime, 100, "file.txt")
        etag2 = m.generate_etag(mtime, 200, "file.txt")
        assert etag1 != etag2


# ---------------------------------------------------------------------------
# __call__ tests
# ---------------------------------------------------------------------------


class TestSharedDataMiddlewareCall:
    def test_call_serves_existing_file(self, tmp_path):
        f = tmp_path / "hello.txt"
        f.write_bytes(b"hello world")
        m = SharedDataMiddleware(make_app(), {"/static": str(tmp_path)})
        environ = make_environ("/static/hello.txt")
        status, headers, body = collect_response(m, environ)
        assert status.startswith("200")
        assert body == b"hello world"

    def test_call_fallback_to_app_for_unknown_path(self, tmp_path):
        m = SharedDataMiddleware(make_app(), {"/static": str(tmp_path)})
        environ = make_environ("/other/path")
        status, headers, body = collect_response(m, environ)
        assert status.startswith("404")

    def test_call_returns_cache_headers_when_cache_enabled(self, tmp_path):
        f = tmp_path / "style.css"
        f.write_bytes(b"body{}")
        m = SharedDataMiddleware(make_app(), {"/s": str(tmp_path)}, cache=True)
        environ = make_environ("/s/style.css")
        status, headers, body = collect_response(m, environ)
        assert status.startswith("200")
        assert "ETag" in headers
        assert "Cache-Control" in headers
        assert "max-age" in headers["Cache-Control"]

    def test_call_returns_no_etag_when_cache_disabled(self, tmp_path):
        f = tmp_path / "style.css"
        f.write_bytes(b"body{}")
        m = SharedDataMiddleware(make_app(), {"/s": str(tmp_path)}, cache=False)
        environ = make_environ("/s/style.css")
        status, headers, body = collect_response(m, environ)
        assert status.startswith("200")
        assert "ETag" not in headers
        assert headers.get("Cache-Control") == "public"

    def test_call_content_type_header_set(self, tmp_path):
        f = tmp_path / "page.html"
        f.write_bytes(b"<html/>")
        m = SharedDataMiddleware(make_app(), {"/s": str(tmp_path)})
        environ = make_environ("/s/page.html")
        status, headers, body = collect_response(m, environ)
        assert "Content-Type" in headers
        assert "html" in headers["Content-Type"]

    def test_call_content_length_header_set(self, tmp_path):
        f = tmp_path / "data.bin"
        f.write_bytes(b"x" * 42)
        m = SharedDataMiddleware(make_app(), {"/s": str(tmp_path)})
        environ = make_environ("/s/data.bin")
        status, headers, body = collect_response(m, environ)
        assert headers.get("Content-Length") == "42"

    def test_call_disallowed_file_falls_back_to_app(self, tmp_path):
        f = tmp_path / "secret.key"
        f.write_bytes(b"sensitive")
        m = SharedDataMiddleware(
            make_app(), {"/s": str(tmp_path)}, disallow="*.key"
        )
        environ = make_environ("/s/secret.key")
        status, headers, body = collect_response(m, environ)
        assert status.startswith("404")

    def test_call_exact_path_match(self, tmp_path):
        f = tmp_path / "logo.png"
        f.write_bytes(b"\x89PNG")
        m = SharedDataMiddleware(make_app(), {"/logo": str(f)})
        environ = make_environ("/logo")
        status, headers, body = collect_response(m, environ)
        assert status.startswith("200")
        assert body == b"\x89PNG"

    def test_call_304_when_not_modified(self, tmp_path):
        f = tmp_path / "data.txt"
        f.write_bytes(b"unchanged")
        m = SharedDataMiddleware(make_app(), {"/s": str(tmp_path)}, cache=True)
        # First request to get ETag
        environ = make_environ("/s/data.txt")
        status, headers, body = collect_response(m, environ)
        assert status.startswith("200")
        etag = headers["ETag"]
        # Second request with matching ETag
        environ2 = make_environ("/s/data.txt")
        environ2["HTTP_IF_NONE_MATCH"] = etag
        status2, headers2, body2 = collect_response(m, environ2)
        assert status2.startswith("304")
        assert body2 == b""

    def test_call_serves_file_with_fallback_mimetype(self, tmp_path):
        f = tmp_path / "unknown.unknownextension123"
        f.write_bytes(b"data")
        m = SharedDataMiddleware(
            make_app(),
            {"/s": str(tmp_path)},
            fallback_mimetype="application/octet-stream",
        )
        environ = make_environ("/s/unknown.unknownextension123")
        status, headers, body = collect_response(m, environ)
        assert status.startswith("200")
        assert "application/octet-stream" in headers["Content-Type"]


# ---------------------------------------------------------------------------
# get_package_loader tests
# ---------------------------------------------------------------------------


class TestGetPackageLoader:
    def test_get_package_loader_returns_none_for_none_path(self):
        m = SharedDataMiddleware(make_app(), {})
        loader = m.get_package_loader("werkzeug", "")
        name, opener = loader(None)
        assert name is None
        assert opener is None

    def test_get_package_loader_returns_none_for_missing_resource(self):
        m = SharedDataMiddleware(make_app(), {})
        loader = m.get_package_loader("werkzeug", "")
        name, opener = loader("nonexistent_file_that_does_not_exist.xyz")
        assert name is None
        assert opener is None

    def test_get_package_loader_returns_none_for_path_traversal(self):
        # safe_join returns None for path traversal, triggering line 174
        m = SharedDataMiddleware(make_app(), {})
        loader = m.get_package_loader("werkzeug", "")
        name, opener = loader("../../etc/passwd")
        assert name is None
        assert opener is None

    def test_get_package_loader_returns_file_resource(self):
        # werkzeug is a filesystem package so open_resource returns a real file
        # covering lines 189-198
        m = SharedDataMiddleware(make_app(), {})
        loader = m.get_package_loader("werkzeug", "")
        name, opener = loader("__init__.py")
        assert name == "__init__.py"
        assert callable(opener)
        fh, mtime, size = opener()
        try:
            assert size > 0
            assert isinstance(mtime, datetime)
            assert mtime.tzinfo is not None
        finally:
            fh.close()

    def test_get_package_loader_returns_bytesio_resource(self, mocker):
        # Mock reader.open_resource to return BytesIO, covering lines 183-187
        import importlib.util

        m = SharedDataMiddleware(make_app(), {})
        fake_data = b"fake resource data"
        bio = BytesIO(fake_data)

        spec = importlib.util.find_spec("werkzeug")
        real_reader = spec.loader.get_resource_reader("werkzeug")
        mocker.patch.object(real_reader, "open_resource", return_value=bio)
        mocker.patch(
            "importlib.util.find_spec",
            return_value=mocker.MagicMock(
                loader=mocker.MagicMock(
                    get_resource_reader=mocker.MagicMock(return_value=real_reader)
                )
            ),
        )
        loader = m.get_package_loader("werkzeug", "")
        name, opener = loader("__init__.py")
        assert name == "__init__.py"
        assert callable(opener)
        fh, mtime, size = opener()
        assert fh is bio
        assert size == len(fake_data)
