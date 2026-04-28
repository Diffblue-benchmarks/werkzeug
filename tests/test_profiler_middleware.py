"""Tests for werkzeug.middleware.profiler.ProfilerMiddleware."""

from __future__ import annotations

import io
import os
import sys
import tempfile

import pytest

from werkzeug.middleware.profiler import ProfilerMiddleware


def simple_app(environ, start_response):
    start_response("200 OK", [("Content-Type", "text/plain")])
    return [b"Hello, World!"]


def make_environ(method="GET", path="/"):
    return {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "SERVER_NAME": "localhost",
        "SERVER_PORT": "5000",
        "wsgi.input": io.BytesIO(b""),
    }


def dummy_start_response(status, headers, exc_info=None):
    pass


class TestProfilerMiddlewareInit:
    def test_default_attributes(self):
        app = ProfilerMiddleware(simple_app)

        assert app._app is simple_app
        assert app._stream is sys.stdout
        assert tuple(app._sort_by) == ("time", "calls")
        assert tuple(app._restrictions) == ()
        assert app._profile_dir is None
        assert app._filename_format == "{method}.{path}.{elapsed:.0f}ms.{time:.0f}.prof"

    def test_custom_stream(self):
        stream = io.StringIO()
        app = ProfilerMiddleware(simple_app, stream=stream)

        assert app._stream is stream

    def test_stream_none(self):
        app = ProfilerMiddleware(simple_app, stream=None)

        assert app._stream is None

    def test_custom_sort_by(self):
        app = ProfilerMiddleware(simple_app, sort_by=("cumulative",))

        assert tuple(app._sort_by) == ("cumulative",)

    def test_custom_restrictions(self):
        app = ProfilerMiddleware(simple_app, restrictions=(10,))

        assert tuple(app._restrictions) == (10,)

    def test_custom_profile_dir(self):
        app = ProfilerMiddleware(simple_app, profile_dir="/tmp")

        assert app._profile_dir == "/tmp"

    def test_custom_filename_format(self):
        app = ProfilerMiddleware(simple_app, filename_format="{method}.prof")

        assert app._filename_format == "{method}.prof"


class TestProfilerMiddlewareCall:
    def test_returns_response_body(self):
        stream = io.StringIO()
        app = ProfilerMiddleware(simple_app, stream=stream)
        environ = make_environ()

        result = app(environ, dummy_start_response)

        assert result == [b"Hello, World!"]

    def test_stream_receives_stats(self):
        stream = io.StringIO()
        app = ProfilerMiddleware(simple_app, stream=stream)
        environ = make_environ(path="/test")

        app(environ, dummy_start_response)

        output = stream.getvalue()
        assert "PATH:" in output
        assert "/test" in output

    def test_stream_none_no_output(self):
        app = ProfilerMiddleware(simple_app, stream=None)
        environ = make_environ()

        result = app(environ, dummy_start_response)

        assert result == [b"Hello, World!"]

    def test_profile_dir_saves_file(self):
        with tempfile.TemporaryDirectory() as profile_dir:
            stream = io.StringIO()
            app = ProfilerMiddleware(simple_app, stream=stream, profile_dir=profile_dir)
            environ = make_environ(method="GET", path="/hello")

            app(environ, dummy_start_response)

            files = os.listdir(profile_dir)
            assert len(files) == 1
            assert files[0].endswith(".prof")
            assert "GET" in files[0]

    def test_profile_dir_with_callable_filename_format(self):
        with tempfile.TemporaryDirectory() as profile_dir:
            stream = io.StringIO()

            def custom_format(environ):
                return "custom_profile.prof"

            app = ProfilerMiddleware(
                simple_app,
                stream=stream,
                profile_dir=profile_dir,
                filename_format=custom_format,
            )
            environ = make_environ()

            app(environ, dummy_start_response)

            files = os.listdir(profile_dir)
            assert "custom_profile.prof" in files

    def test_callable_filename_format_receives_profiler_key(self):
        with tempfile.TemporaryDirectory() as profile_dir:
            received_environ = {}

            def custom_format(environ):
                received_environ.update(environ)
                return "test.prof"

            app = ProfilerMiddleware(
                simple_app,
                stream=None,
                profile_dir=profile_dir,
                filename_format=custom_format,
            )
            environ = make_environ()

            app(environ, dummy_start_response)

            assert "werkzeug.profiler" in received_environ
            profiler_data = received_environ["werkzeug.profiler"]
            assert "elapsed" in profiler_data
            assert "time" in profiler_data

    def test_path_with_slashes_normalized(self):
        with tempfile.TemporaryDirectory() as profile_dir:
            app = ProfilerMiddleware(simple_app, stream=None, profile_dir=profile_dir)
            environ = make_environ(method="GET", path="/foo/bar")

            app(environ, dummy_start_response)

            files = os.listdir(profile_dir)
            assert len(files) == 1
            assert "foo.bar" in files[0]

    def test_root_path(self):
        with tempfile.TemporaryDirectory() as profile_dir:
            app = ProfilerMiddleware(simple_app, stream=None, profile_dir=profile_dir)
            environ = make_environ(method="GET", path="/")

            app(environ, dummy_start_response)

            files = os.listdir(profile_dir)
            assert len(files) == 1
            assert "root" in files[0]

    def test_restrictions_applied(self):
        stream = io.StringIO()
        app = ProfilerMiddleware(simple_app, stream=stream, restrictions=(5,))
        environ = make_environ()

        result = app(environ, dummy_start_response)

        assert result == [b"Hello, World!"]

    def test_sort_by_cumulative(self):
        stream = io.StringIO()
        app = ProfilerMiddleware(simple_app, stream=stream, sort_by=("cumulative",))
        environ = make_environ()

        result = app(environ, dummy_start_response)

        assert result == [b"Hello, World!"]

    def test_app_with_close_method(self):
        class CloseableIterator:
            def __init__(self):
                self.closed = False

            def __iter__(self):
                yield b"data"

            def close(self):
                self.closed = True

        closeable = CloseableIterator()

        def app_with_closeable(environ, start_response):
            start_response("200 OK", [])
            return closeable

        stream = io.StringIO()
        middleware = ProfilerMiddleware(app_with_closeable, stream=stream)
        environ = make_environ()

        result = middleware(environ, dummy_start_response)

        assert result == [b"data"]
        assert closeable.closed
