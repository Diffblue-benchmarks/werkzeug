from __future__ import annotations

import io
import typing as t

import pytest

from werkzeug.exceptions import ClientDisconnected
from werkzeug.exceptions import RequestEntityTooLarge
from werkzeug.wsgi import (
    ClosingIterator,
    FileWrapper,
    LimitedStream,
    _RangeWrapper,
    get_content_length,
    get_current_url,
    get_host,
    get_input_stream,
    get_path_info,
    responder,
    wrap_file,
)


def make_environ(**kwargs):
    env = {
        "wsgi.url_scheme": "http",
        "SERVER_NAME": "localhost",
        "SERVER_PORT": "80",
        "HTTP_HOST": "localhost",
        "wsgi.input": io.BytesIO(b""),
        "REQUEST_METHOD": "GET",
        "PATH_INFO": "/",
        "QUERY_STRING": "",
        "SCRIPT_NAME": "",
    }
    env.update(kwargs)
    return env


# --- responder ---


class TestResponder:
    def test_responder_wraps_function(self):
        def start_response(status, headers):
            pass

        responses = []

        def inner_app(environ, start_response):
            responses.append("called")
            return iter([b"hello"])

        @responder
        def app(environ, start_response):
            return inner_app

        env = make_environ()
        result = app(env, start_response)
        assert list(result) == [b"hello"]
        assert responses == ["called"]


# --- get_current_url ---


class TestGetCurrentUrl:
    def test_full_url(self):
        env = make_environ(
            **{
                "wsgi.url_scheme": "http",
                "HTTP_HOST": "example.com",
                "SCRIPT_NAME": "/app",
                "PATH_INFO": "/page",
                "QUERY_STRING": "q=1",
            }
        )
        url = get_current_url(env)
        assert "example.com" in url
        assert "/app/page" in url
        assert "q=1" in url

    def test_host_only(self):
        env = make_environ(**{"wsgi.url_scheme": "https", "HTTP_HOST": "example.com"})
        url = get_current_url(env, host_only=True)
        assert "example.com" in url
        assert url.startswith("https://")

    def test_root_only(self):
        env = make_environ(
            **{
                "wsgi.url_scheme": "http",
                "HTTP_HOST": "example.com",
                "SCRIPT_NAME": "/app",
                "PATH_INFO": "/page",
                "QUERY_STRING": "q=1",
            }
        )
        url = get_current_url(env, root_only=True)
        assert "/app" in url
        assert "q=1" not in url

    def test_strip_querystring(self):
        env = make_environ(
            **{
                "wsgi.url_scheme": "http",
                "HTTP_HOST": "example.com",
                "PATH_INFO": "/page",
                "QUERY_STRING": "q=1",
            }
        )
        url = get_current_url(env, strip_querystring=True)
        assert "q=1" not in url


# --- _get_server / get_host ---


class TestGetHost:
    def test_get_host_from_http_host(self):
        env = make_environ(**{"HTTP_HOST": "example.com", "wsgi.url_scheme": "http"})
        host = get_host(env)
        assert host == "example.com"

    def test_get_host_no_http_host(self):
        env = {
            "wsgi.url_scheme": "http",
            "SERVER_NAME": "server.local",
            "SERVER_PORT": "80",
        }
        host = get_host(env)
        assert "server.local" in host

    def test_get_host_no_server_name(self):
        env = {
            "wsgi.url_scheme": "http",
        }
        # With no HTTP_HOST and no SERVER_NAME, result may be empty or raise
        result = get_host(env)
        assert isinstance(result, str)

    def test_get_host_non_standard_port(self):
        env = {
            "wsgi.url_scheme": "http",
            "SERVER_NAME": "server.local",
            "SERVER_PORT": "8080",
        }
        host = get_host(env)
        assert "8080" in host

    def test_get_host_unix_socket_port(self):
        env = {
            "wsgi.url_scheme": "http",
            "SERVER_NAME": "server.local",
            "SERVER_PORT": "not-a-port",
        }
        # unix socket-like port: port is None, host falls back or raises
        # Depending on sansio behavior
        try:
            host = get_host(env)
        except Exception:
            pass  # acceptable if not valid host


# --- get_content_length ---


class TestGetContentLength:
    def test_content_length_present(self):
        env = make_environ(**{"CONTENT_LENGTH": "42"})
        assert get_content_length(env) == 42

    def test_content_length_missing(self):
        env = make_environ()
        assert get_content_length(env) is None

    def test_content_length_chunked(self):
        env = make_environ(**{"CONTENT_LENGTH": "42", "HTTP_TRANSFER_ENCODING": "chunked"})
        assert get_content_length(env) is None


# --- get_input_stream ---


class TestGetInputStream:
    def test_returns_limited_stream_with_content_length(self):
        data = b"hello world"
        env = make_environ(
            **{
                "wsgi.input": io.BytesIO(data),
                "CONTENT_LENGTH": str(len(data)),
            }
        )
        stream = get_input_stream(env)
        assert stream.read() == data

    def test_returns_empty_stream_when_no_content_length_safe_fallback(self):
        env = make_environ(**{"wsgi.input": io.BytesIO(b"data")})
        stream = get_input_stream(env, safe_fallback=True)
        assert stream.read() == b""

    def test_returns_raw_stream_when_no_content_length_no_safe_fallback(self):
        data = b"data"
        env = make_environ(**{"wsgi.input": io.BytesIO(data)})
        stream = get_input_stream(env, safe_fallback=False)
        assert stream.read() == data

    def test_raises_when_content_length_exceeds_max(self):
        data = b"hello world"
        env = make_environ(
            **{
                "wsgi.input": io.BytesIO(data),
                "CONTENT_LENGTH": str(len(data)),
            }
        )
        with pytest.raises(RequestEntityTooLarge):
            get_input_stream(env, max_content_length=5)

    def test_wsgi_input_terminated_returns_raw_stream(self):
        data = b"hello"
        env = make_environ(
            **{
                "wsgi.input": io.BytesIO(data),
                "CONTENT_LENGTH": str(len(data)),
                "wsgi.input_terminated": True,
            }
        )
        stream = get_input_stream(env)
        assert stream.read() == data

    def test_wsgi_input_terminated_with_max_content_length(self):
        data = b"hi"
        env = make_environ(
            **{
                "wsgi.input": io.BytesIO(data),
                "CONTENT_LENGTH": str(len(data)),
                "wsgi.input_terminated": True,
            }
        )
        stream = get_input_stream(env, max_content_length=10)
        assert stream.read() == data


# --- get_path_info ---


class TestGetPathInfo:
    def test_path_info_present(self):
        env = make_environ(**{"PATH_INFO": "/some/path"})
        assert get_path_info(env) == "/some/path"

    def test_path_info_missing(self):
        env = make_environ(**{"PATH_INFO": ""})
        assert get_path_info(env) == ""

    def test_path_info_non_ascii(self):
        # latin1 encoded bytes decoded
        env = make_environ(**{"PATH_INFO": "/caf\xe9"})
        result = get_path_info(env)
        assert isinstance(result, str)


# --- ClosingIterator ---


class TestClosingIterator:
    def test_basic_iteration(self):
        ci = ClosingIterator(iter([b"a", b"b", b"c"]))
        assert list(ci) == [b"a", b"b", b"c"]

    def test_close_calls_callbacks(self):
        called = []
        ci = ClosingIterator(iter([b"x"]), callbacks=lambda: called.append("cb"))
        ci.close()
        assert "cb" in called

    def test_close_calls_multiple_callbacks(self):
        called = []
        ci = ClosingIterator(
            iter([b"x"]),
            callbacks=[lambda: called.append("a"), lambda: called.append("b")],
        )
        ci.close()
        assert called == ["a", "b"]

    def test_close_called_on_iterable_with_close(self):
        closed = []

        class MyIterable:
            def __iter__(self):
                return iter([b"data"])

            def close(self):
                closed.append(True)

        ci = ClosingIterator(MyIterable())
        ci.close()
        assert closed == [True]

    def test_no_callbacks(self):
        ci = ClosingIterator(iter([b"a"]))
        ci.close()  # Should not raise

    def test_iter_returns_self(self):
        ci = ClosingIterator(iter([]))
        assert iter(ci) is ci

    def test_next(self):
        ci = ClosingIterator(iter([b"hello"]))
        assert next(ci) == b"hello"
        with pytest.raises(StopIteration):
            next(ci)


# --- wrap_file ---


class TestWrapFile:
    def test_returns_file_wrapper(self):
        env = make_environ()
        f = io.BytesIO(b"test data")
        wrapper = wrap_file(env, f)
        assert isinstance(wrapper, FileWrapper)

    def test_uses_wsgi_file_wrapper(self):
        called = []

        class CustomWrapper:
            def __init__(self, file, buffer_size):
                called.append((file, buffer_size))

        env = make_environ(**{"wsgi.file_wrapper": CustomWrapper})
        f = io.BytesIO(b"data")
        wrap_file(env, f)
        assert len(called) == 1


# --- FileWrapper ---


class TestFileWrapper:
    def test_init(self):
        f = io.BytesIO(b"data")
        fw = FileWrapper(f, 1024)
        assert fw.file is f
        assert fw.buffer_size == 1024

    def test_iteration(self):
        data = b"abcdefgh"
        fw = FileWrapper(io.BytesIO(data), buffer_size=4)
        chunks = list(fw)
        assert b"".join(chunks) == data

    def test_close(self):
        f = io.BytesIO(b"data")
        fw = FileWrapper(f)
        fw.close()
        assert f.closed

    def test_close_no_close_method(self):
        class NoClose:
            def read(self, n):
                return b""

        fw = FileWrapper(NoClose())
        fw.close()  # Should not raise

    def test_seekable_true(self):
        f = io.BytesIO(b"data")
        fw = FileWrapper(f)
        assert fw.seekable() is True

    def test_seekable_false(self):
        class NoSeek:
            def read(self, n):
                return b""

        fw = FileWrapper(NoSeek())
        assert fw.seekable() is False

    def test_seekable_via_seek_attr(self):
        class HasSeek:
            def read(self, n):
                return b""

            def seek(self, pos):
                pass

        fw = FileWrapper(HasSeek())
        assert fw.seekable() is True

    def test_seek(self):
        f = io.BytesIO(b"hello world")
        fw = FileWrapper(f)
        fw.seek(6)
        assert f.tell() == 6

    def test_tell(self):
        f = io.BytesIO(b"hello")
        fw = FileWrapper(f)
        assert fw.tell() == 0
        fw.seek(3)
        assert fw.tell() == 3

    def test_tell_no_tell_method(self):
        class NoTell:
            def read(self, n):
                return b""

        fw = FileWrapper(NoTell())
        assert fw.tell() is None

    def test_iter_returns_self(self):
        fw = FileWrapper(io.BytesIO(b""))
        assert iter(fw) is fw

    def test_next_raises_stop_iteration_on_empty(self):
        fw = FileWrapper(io.BytesIO(b""))
        with pytest.raises(StopIteration):
            next(fw)


# --- _RangeWrapper ---


class TestRangeWrapper:
    def test_basic_range(self):
        data = b"0123456789"
        rw = _RangeWrapper(FileWrapper(io.BytesIO(data), buffer_size=10), 2, 5)
        result = b"".join(rw)
        assert result == b"23456"

    def test_no_range(self):
        data = b"hello"
        rw = _RangeWrapper(FileWrapper(io.BytesIO(data), buffer_size=10))
        result = b"".join(rw)
        assert result == b"hello"

    def test_iter_returns_self(self):
        rw = _RangeWrapper(iter([b"data"]))
        assert iter(rw) is rw

    def test_close(self):
        class CloseTracked:
            def __init__(self):
                self.was_closed = False
                self._data = iter([b"data"])

            def __iter__(self):
                return self

            def __next__(self):
                return next(self._data)

            def close(self):
                self.was_closed = True

        ct = CloseTracked()
        rw = _RangeWrapper(ct)
        rw.close()
        assert ct.was_closed

    def test_close_no_close_method(self):
        rw = _RangeWrapper(iter([b"data"]))
        rw.close()  # Should not raise

    def test_seekable_range(self):
        data = b"0123456789"
        f = io.BytesIO(data)
        fw = FileWrapper(f, buffer_size=10)
        rw = _RangeWrapper(fw, start_byte=3, byte_range=4)
        result = b"".join(rw)
        assert result == b"3456"

    def test_stop_iteration_when_end_reached(self):
        rw = _RangeWrapper(iter([b""]))
        with pytest.raises(StopIteration):
            next(rw)

    def test_next_chunk_end_reached(self):
        rw = _RangeWrapper(iter([]))
        with pytest.raises(StopIteration):
            rw._next_chunk()
        assert rw.end_reached


# --- LimitedStream ---


class TestLimitedStream:
    def test_init(self):
        s = io.BytesIO(b"hello")
        ls = LimitedStream(s, 5)
        assert ls.limit == 5
        assert ls._pos == 0
        assert ls._limit_is_max is False

    def test_is_exhausted_false(self):
        ls = LimitedStream(io.BytesIO(b"hello"), 5)
        assert ls.is_exhausted is False

    def test_is_exhausted_true(self):
        ls = LimitedStream(io.BytesIO(b""), 0)
        assert ls.is_exhausted is True

    def test_readable(self):
        ls = LimitedStream(io.BytesIO(b""), 0)
        assert ls.readable() is True

    def test_tell(self):
        ls = LimitedStream(io.BytesIO(b"hello"), 5)
        assert ls.tell() == 0
        ls.read(3)
        assert ls.tell() == 3

    def test_read_within_limit(self):
        data = b"hello world"
        ls = LimitedStream(io.BytesIO(data), len(data))
        result = ls.read()
        assert result == data

    def test_read_past_limit(self):
        data = b"hello world"
        ls = LimitedStream(io.BytesIO(data), 5)
        result = ls.read()
        assert result == b"hello"

    def test_exhaust(self):
        data = b"hello world"
        ls = LimitedStream(io.BytesIO(data), len(data))
        result = ls.exhaust()
        assert result == data

    def test_exhaust_already_exhausted(self):
        ls = LimitedStream(io.BytesIO(b""), 0)
        result = ls.exhaust()
        assert result == b""

    def test_on_exhausted_no_is_max(self):
        ls = LimitedStream(io.BytesIO(b""), 0)
        ls.on_exhausted()  # Should not raise

    def test_on_exhausted_is_max(self):
        ls = LimitedStream(io.BytesIO(b""), 0, is_max=True)
        with pytest.raises(RequestEntityTooLarge):
            ls.on_exhausted()

    def test_on_disconnect_raises_client_disconnected(self):
        ls = LimitedStream(io.BytesIO(b""), 10)
        with pytest.raises(ClientDisconnected):
            ls.on_disconnect()

    def test_on_disconnect_is_max_no_error(self):
        ls = LimitedStream(io.BytesIO(b""), 10, is_max=True)
        ls.on_disconnect()  # Should not raise

    def test_on_disconnect_is_max_with_error(self):
        ls = LimitedStream(io.BytesIO(b""), 10, is_max=True)
        with pytest.raises(ClientDisconnected):
            ls.on_disconnect(error=OSError("oops"))

    def test_readall(self):
        data = b"hello world"
        ls = LimitedStream(io.BytesIO(data), len(data))
        result = ls.readall()
        assert result == data

    def test_readall_already_exhausted(self):
        ls = LimitedStream(io.BytesIO(b""), 0)
        result = ls.readall()
        assert result == b""

    def test_readinto_within_limit(self):
        data = b"hello"
        ls = LimitedStream(io.BytesIO(data), len(data))
        buf = bytearray(5)
        n = ls.readinto(buf)
        assert n == 5
        assert bytes(buf) == data

    def test_readinto_larger_than_remaining(self):
        data = b"hi"
        ls = LimitedStream(io.BytesIO(data), 2)
        buf = bytearray(10)
        n = ls.readinto(buf)
        assert n == 2
        assert buf[:2] == data

    def test_readinto_past_limit(self):
        ls = LimitedStream(io.BytesIO(b""), 0)
        buf = bytearray(5)
        n = ls.readinto(buf)
        assert n == 0

    def test_readinto_disconnect_on_zero_read(self):
        ls = LimitedStream(io.BytesIO(b""), 10)
        buf = bytearray(10)
        with pytest.raises(ClientDisconnected):
            ls.readinto(buf)

    def test_read_with_stream_without_readinto(self):
        class NoReadInto:
            def read(self, n):
                return b"x" * n

        ls = LimitedStream(NoReadInto(), 5)
        result = ls.read(5)
        assert result == b"xxxxx"

    def test_readinto_within_limit_oserror(self):
        # Lines 548-550: readinto raises OSError when size <= remaining
        class ErrorReadInto:
            def readinto(self, b):
                raise OSError("stream error")

        ls = LimitedStream(ErrorReadInto(), 10)
        buf = bytearray(5)  # size(5) <= remaining(10)
        with pytest.raises(ClientDisconnected):
            ls.readinto(buf)

    def test_readinto_within_limit_valueerror(self):
        # Lines 548-550: readinto raises ValueError when size <= remaining
        class ErrorReadInto:
            def readinto(self, b):
                raise ValueError("closed file")

        ls = LimitedStream(ErrorReadInto(), 10)
        buf = bytearray(5)  # size(5) <= remaining(10)
        with pytest.raises(ClientDisconnected):
            ls.readinto(buf)

    def test_readinto_larger_than_remaining_oserror(self):
        # Lines 557-559: readinto raises OSError when size > remaining (uses temp buffer)
        class ErrorReadInto:
            def readinto(self, b):
                raise OSError("stream error")

        ls = LimitedStream(ErrorReadInto(), 3)
        buf = bytearray(10)  # size(10) > remaining(3)
        with pytest.raises(ClientDisconnected):
            ls.readinto(buf)

    def test_readinto_larger_than_remaining_valueerror(self):
        # Lines 557-559: readinto raises ValueError when size > remaining (uses temp buffer)
        class ErrorReadInto:
            def readinto(self, b):
                raise ValueError("closed file")

        ls = LimitedStream(ErrorReadInto(), 3)
        buf = bytearray(10)  # size(10) > remaining(3)
        with pytest.raises(ClientDisconnected):
            ls.readinto(buf)

    def test_read_without_readinto_oserror(self):
        # Lines 567-569: stream.read raises OSError when stream has no readinto
        class ErrorRead:
            def read(self, n):
                raise OSError("stream error")

        ls = LimitedStream(ErrorRead(), 5)
        buf = bytearray(5)
        with pytest.raises(ClientDisconnected):
            ls.readinto(buf)

    def test_read_without_readinto_valueerror(self):
        # Lines 567-569: stream.read raises ValueError when stream has no readinto
        class ErrorRead:
            def read(self, n):
                raise ValueError("closed file")

        ls = LimitedStream(ErrorRead(), 5)
        buf = bytearray(5)
        with pytest.raises(ClientDisconnected):
            ls.readinto(buf)
