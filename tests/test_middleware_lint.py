"""Tests for werkzeug.middleware.lint."""
import io
import warnings

import pytest

from werkzeug.datastructures import Headers
from werkzeug.middleware.lint import (
    ErrorStream,
    GuardedIterator,
    GuardedWrite,
    HTTPWarning,
    InputStream,
    LintMiddleware,
    WSGIWarning,
    check_type,
)


# ---------------------------------------------------------------------------
# check_type
# ---------------------------------------------------------------------------


def test_check_type_no_warning_when_correct():
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        check_type("ctx", "hello", str)
    assert len(w) == 0


def test_check_type_warns_when_wrong_type():
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        check_type("ctx", 42, str)
    assert len(w) == 1
    assert issubclass(w[0].category, WSGIWarning)
    assert "ctx" in str(w[0].message)


def test_check_type_default_need_is_str():
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        check_type("ctx", b"bytes")
    assert len(w) == 1
    assert "str" in str(w[0].message)


# ---------------------------------------------------------------------------
# InputStream
# ---------------------------------------------------------------------------


def make_input_stream(data=b"hello world"):
    return InputStream(io.BytesIO(data))


def test_input_stream_init():
    raw = io.BytesIO(b"data")
    stream = InputStream(raw)
    assert stream._stream is raw


def test_input_stream_read_no_args_warns():
    stream = make_input_stream(b"hello")
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        result = stream.read()
    assert len(w) == 1
    assert issubclass(w[0].category, WSGIWarning)
    assert result == b"hello"


def test_input_stream_read_one_arg_no_warning():
    stream = make_input_stream(b"hello")
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        result = stream.read(5)
    assert len(w) == 0
    assert result == b"hello"


def test_input_stream_read_too_many_args_warns():
    # Use a custom stream that accepts extra args
    class FlexStream:
        def read(self, *args):
            return b"data"

    stream = InputStream(FlexStream())
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        result = stream.read(5, 10)
    assert len(w) == 1
    assert issubclass(w[0].category, WSGIWarning)
    assert "Too many parameters" in str(w[0].message)


def test_input_stream_readline_no_args_warns():
    stream = make_input_stream(b"hello\nworld")
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        result = stream.readline()
    assert len(w) == 1
    assert issubclass(w[0].category, WSGIWarning)
    assert "unsafe" in str(w[0].message)
    assert result == b"hello\n"


def test_input_stream_readline_with_hint_warns():
    # Use a custom stream that accepts a size hint
    class FlexStream:
        def readline(self, *args):
            return b"hello\n"

    stream = InputStream(FlexStream())
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        result = stream.readline(5)
    assert len(w) == 1
    assert issubclass(w[0].category, WSGIWarning)
    assert "size hint" in str(w[0].message)
    assert result == b"hello\n"


def test_input_stream_readline_too_many_args_raises():
    stream = make_input_stream(b"hello")
    with pytest.raises(TypeError, match="Too many arguments"):
        stream.readline(1, 2)


def test_input_stream_iter():
    stream = make_input_stream(b"hello\nworld\n")
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        lines = list(iter(stream))
    assert len(w) == 0
    assert b"hello\n" in lines


def test_input_stream_iter_not_iterable_warns():
    class NonIterable:
        def read(self, *args):
            return b""

        def readline(self, *args):
            return b""

        def __iter__(self):
            raise TypeError("not iterable")

    stream = InputStream(NonIterable())
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        result = list(iter(stream))
    assert len(w) == 1
    assert issubclass(w[0].category, WSGIWarning)
    assert "not iterable" in str(w[0].message)
    assert result == []


def test_input_stream_close_warns():
    stream = make_input_stream(b"data")
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        stream.close()
    assert len(w) == 1
    assert issubclass(w[0].category, WSGIWarning)
    assert "closed" in str(w[0].message)


# ---------------------------------------------------------------------------
# ErrorStream
# ---------------------------------------------------------------------------


def make_error_stream():
    return ErrorStream(io.StringIO())


def test_error_stream_init():
    raw = io.StringIO()
    stream = ErrorStream(raw)
    assert stream._stream is raw


def test_error_stream_write():
    buf = io.StringIO()
    stream = ErrorStream(buf)
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        stream.write("hello")
    assert len(w) == 0
    assert buf.getvalue() == "hello"


def test_error_stream_write_non_str_warns():
    class FlexStringIO:
        def write(self, s):
            pass

    stream = ErrorStream(FlexStringIO())
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        stream.write(b"bytes")
    assert len(w) == 1
    assert issubclass(w[0].category, WSGIWarning)


def test_error_stream_flush():
    buf = io.StringIO()
    stream = ErrorStream(buf)
    # should not raise
    stream.flush()


def test_error_stream_writelines():
    buf = io.StringIO()
    stream = ErrorStream(buf)
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        stream.writelines(["line1", "line2"])
    assert len(w) == 0
    assert buf.getvalue() == "line1line2"


def test_error_stream_close_warns():
    stream = make_error_stream()
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        stream.close()
    assert len(w) == 1
    assert issubclass(w[0].category, WSGIWarning)
    assert "closed" in str(w[0].message)


# ---------------------------------------------------------------------------
# GuardedWrite
# ---------------------------------------------------------------------------


def test_guarded_write_init():
    chunks = []
    written = []
    writer = written.append
    gw = GuardedWrite(writer, chunks)
    assert gw._chunks is chunks


def test_guarded_write_call_appends_chunk():
    chunks = []
    written = []
    gw = GuardedWrite(written.append, chunks)
    gw(b"hello")
    assert written == [b"hello"]
    assert chunks == [5]


def test_guarded_write_call_non_bytes_warns():
    chunks = []
    gw = GuardedWrite(lambda s: None, chunks)
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        gw("not bytes")
    assert len(w) == 1
    assert issubclass(w[0].category, WSGIWarning)


# ---------------------------------------------------------------------------
# GuardedIterator
# ---------------------------------------------------------------------------


def make_guarded_iterator(items, status_code=200, content_length=None):
    headers_list = []
    if content_length is not None:
        headers_list.append(("Content-Length", str(content_length)))
    headers = Headers(headers_list)
    chunks = []
    iterator = iter(items)
    headers_set = (status_code, headers)
    return GuardedIterator(iterator, headers_set, chunks), chunks


def test_guarded_iterator_iter_returns_self():
    gi, _ = make_guarded_iterator([b"data"])
    assert iter(gi) is gi


def test_guarded_iterator_next_returns_item():
    gi, _ = make_guarded_iterator([b"hello", b"world"])
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        item = next(gi)
    assert item == b"hello"


def test_guarded_iterator_next_warns_when_closed():
    gi, _ = make_guarded_iterator([b"hello"])
    gi.closed = True
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        next(gi)
    msgs = [str(x.message) for x in w]
    assert any("closed" in m for m in msgs)


def test_guarded_iterator_next_warns_no_headers_set():
    # headers_set is an empty list (no response started)
    chunks = []
    gi = GuardedIterator(iter([b"data"]), [], chunks)
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        item = next(gi)
    assert item == b"data"
    msgs = [str(x.message) for x in w]
    assert any("before it started the response" in m for m in msgs)


def test_guarded_iterator_close_sets_closed():
    gi, _ = make_guarded_iterator([b"data"])
    gi.close()
    assert gi.closed is True


def test_guarded_iterator_close_calls_inner_close():
    closed = []

    class ClosableIter:
        def __iter__(self):
            return iter([b"a"])

        def __next__(self):
            return b"a"

        def close(self):
            closed.append(True)

    inner = ClosableIter()
    headers = Headers()
    gi = GuardedIterator(inner, (200, headers), [])
    gi.close()
    assert closed == [True]


def test_guarded_iterator_close_304_with_entity_header_warns():
    headers = Headers([("Content-Type", "text/html")])
    chunks = [10]
    gi = GuardedIterator(iter([]), (304, headers), chunks)
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        gi.close()
    msgs = [str(x.message) for x in w]
    assert any("304" in m or "Entity header" in m for m in msgs)


def test_guarded_iterator_close_304_with_body_warns():
    headers = Headers()
    chunks = [5]
    gi = GuardedIterator(iter([]), (304, headers), chunks)
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        gi.close()
    msgs = [str(x.message) for x in w]
    assert any("304 responses must not have a body" in m for m in msgs)


def test_guarded_iterator_close_1xx_no_content_length_warns():
    headers = Headers([("Content-Length", "5")])
    chunks = [5]
    gi = GuardedIterator(iter([]), (100, headers), chunks)
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        gi.close()
    msgs = [str(x.message) for x in w]
    assert any("empty content length" in m for m in msgs)


def test_guarded_iterator_close_204_with_body_warns():
    headers = Headers([("Content-Length", "0")])
    chunks = [5]
    gi = GuardedIterator(iter([]), (204, headers), chunks)
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        gi.close()
    msgs = [str(x.message) for x in w]
    assert any("must not have a body" in m for m in msgs)


def test_guarded_iterator_close_content_length_mismatch_warns():
    headers = Headers([("Content-Length", "100")])
    chunks = [10]
    gi = GuardedIterator(iter([]), (200, headers), chunks)
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        gi.close()
    msgs = [str(x.message) for x in w]
    assert any("Content-Length" in m for m in msgs)


def test_guarded_iterator_del_warns_when_not_closed():
    gi, _ = make_guarded_iterator([b"data"])
    # simulate garbage collection without closing
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        gi.__del__()
    msgs = [str(x.message) for x in w]
    assert any("garbage collected" in m for m in msgs)


def test_guarded_iterator_del_no_warn_when_closed():
    gi, _ = make_guarded_iterator([b"data"])
    gi.closed = True
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        gi.__del__()
    assert len(w) == 0


# ---------------------------------------------------------------------------
# LintMiddleware
# ---------------------------------------------------------------------------


def make_wsgi_environ(**kwargs):
    defaults = {
        "REQUEST_METHOD": "GET",
        "SERVER_NAME": "localhost",
        "SERVER_PORT": "8080",
        "wsgi.version": (1, 0),
        "wsgi.input": io.BytesIO(b""),
        "wsgi.errors": io.StringIO(),
        "wsgi.multithread": False,
        "wsgi.multiprocess": False,
        "wsgi.run_once": False,
        "PATH_INFO": "/",
        "SCRIPT_NAME": "",
    }
    defaults.update(kwargs)
    return defaults


def simple_app(environ, start_response):
    start_response("200 OK", [("Content-Type", "text/plain"), ("Content-Length", "5")])
    return [b"hello"]


def test_lint_middleware_init():
    lm = LintMiddleware(simple_app)
    assert lm.app is simple_app


def test_lint_middleware_check_environ_valid():
    lm = LintMiddleware(simple_app)
    environ = make_wsgi_environ()
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        lm.check_environ(environ)
    assert len(w) == 0


def test_lint_middleware_check_environ_non_dict_warns():
    lm = LintMiddleware(simple_app)
    # Pass a subclass of dict, which won't pass `type(x) is dict`
    class MyDict(dict):
        pass

    environ = MyDict(make_wsgi_environ())
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        lm.check_environ(environ)
    msgs = [str(x.message) for x in w]
    assert any("not a standard Python dict" in m for m in msgs)


def test_lint_middleware_check_environ_missing_key_warns():
    lm = LintMiddleware(simple_app)
    environ = make_wsgi_environ()
    del environ["REQUEST_METHOD"]
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        lm.check_environ(environ)
    msgs = [str(x.message) for x in w]
    assert any("REQUEST_METHOD" in m for m in msgs)


def test_lint_middleware_check_environ_wrong_wsgi_version_warns():
    lm = LintMiddleware(simple_app)
    environ = make_wsgi_environ(**{"wsgi.version": (2, 0)})
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        lm.check_environ(environ)
    msgs = [str(x.message) for x in w]
    assert any("WSGI 1.0" in m for m in msgs)


def test_lint_middleware_check_environ_script_name_no_slash_warns():
    lm = LintMiddleware(simple_app)
    environ = make_wsgi_environ(**{"SCRIPT_NAME": "noslash"})
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        lm.check_environ(environ)
    msgs = [str(x.message) for x in w]
    assert any("SCRIPT_NAME" in m for m in msgs)


def test_lint_middleware_check_environ_path_info_no_slash_warns():
    lm = LintMiddleware(simple_app)
    environ = make_wsgi_environ(**{"PATH_INFO": "noslash"})
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        lm.check_environ(environ)
    msgs = [str(x.message) for x in w]
    assert any("PATH_INFO" in m for m in msgs)


def test_lint_middleware_check_start_response_valid():
    lm = LintMiddleware(simple_app)
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        code, headers = lm.check_start_response(
            "200 OK", [("Content-Type", "text/plain")], None
        )
    assert code == 200
    assert isinstance(headers, Headers)
    wsgi_warnings = [x for x in w if issubclass(x.category, (WSGIWarning, HTTPWarning))]
    assert len(wsgi_warnings) == 0


def test_lint_middleware_check_start_response_status_not_str_warns():
    lm = LintMiddleware(simple_app)
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        try:
            lm.check_start_response(200, [], None)
        except (AttributeError, TypeError, ValueError):
            pass
    msgs = [str(x.message) for x in w]
    assert any("status" in m.lower() for m in msgs)


def test_lint_middleware_check_start_response_bad_status_code_warns():
    lm = LintMiddleware(simple_app)
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        lm.check_start_response("20 OK", [], None)
    msgs = [str(x.message) for x in w]
    assert any("three digits" in m for m in msgs)


def test_lint_middleware_check_start_response_missing_space_warns():
    lm = LintMiddleware(simple_app)
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        # "200 X" is 5 chars, status[3] == ' ' - use a status without space after code
        # "200X OK" - status[3] == 'X', split gives "200X"
        try:
            lm.check_start_response("200X reason", [], None)
        except (ValueError, TypeError):
            pass
    msgs = [str(x.message) for x in w]
    assert any("Invalid value for status" in m or "three digits" in m for m in msgs)


def test_lint_middleware_check_start_response_status_code_too_low_warns():
    lm = LintMiddleware(simple_app)
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        lm.check_start_response("099 Custom", [], None)
    msgs = [str(x.message) for x in w]
    assert any("< 100" in m for m in msgs)


def test_lint_middleware_check_start_response_headers_not_list_warns():
    lm = LintMiddleware(simple_app)
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        lm.check_start_response("200 OK", (("Content-Type", "text/html"),), None)
    msgs = [str(x.message) for x in w]
    assert any("not a list" in m for m in msgs)


def test_lint_middleware_check_start_response_bad_header_item_warns():
    lm = LintMiddleware(simple_app)
    # Use a list with a non-tuple item that won't cause unpack errors:
    # a tuple with wrong length (1 item)
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        try:
            lm.check_start_response("200 OK", [("only-one",)], None)
        except (ValueError, TypeError):
            pass
    msgs = [str(x.message) for x in w]
    assert any("2-item tuples" in m for m in msgs)


def test_lint_middleware_check_start_response_header_non_str_warns():
    lm = LintMiddleware(simple_app)
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        lm.check_start_response("200 OK", [(b"Content-Type", "text/html")], None)
    msgs = [str(x.message) for x in w]
    assert any("strings" in m for m in msgs)


def test_lint_middleware_check_start_response_status_header_warns():
    lm = LintMiddleware(simple_app)
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        lm.check_start_response("200 OK", [("Status", "200 OK")], None)
    msgs = [str(x.message) for x in w]
    assert any("status header" in m.lower() for m in msgs)


def test_lint_middleware_check_headers_unquoted_etag_warns():
    lm = LintMiddleware(simple_app)
    headers = Headers([("ETag", "unquoted")])
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        lm.check_headers(headers)
    msgs = [str(x.message) for x in w]
    assert any("Unquoted etag" in m for m in msgs)


def test_lint_middleware_check_headers_lowercase_weak_etag_warns():
    lm = LintMiddleware(simple_app)
    headers = Headers([("ETag", 'w/"valid"')])
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        lm.check_headers(headers)
    msgs = [str(x.message) for x in w]
    assert any("upper case" in m for m in msgs)


def test_lint_middleware_check_headers_relative_location_warns():
    lm = LintMiddleware(simple_app)
    headers = Headers([("Location", "/relative/path")])
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        lm.check_headers(headers)
    msgs = [str(x.message) for x in w]
    assert any("Absolute URLs" in m for m in msgs)


def test_lint_middleware_check_headers_absolute_location_ok():
    lm = LintMiddleware(simple_app)
    headers = Headers([("Location", "http://example.com/path")])
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        lm.check_headers(headers)
    assert len(w) == 0


def test_lint_middleware_check_iterator_str_warns():
    lm = LintMiddleware(simple_app)
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        lm.check_iterator("a string response")
    msgs = [str(x.message) for x in w]
    assert any("string" in m for m in msgs)


def test_lint_middleware_check_iterator_list_ok():
    lm = LintMiddleware(simple_app)
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        lm.check_iterator([b"bytes"])
    assert len(w) == 0


def test_lint_middleware_call_valid():
    lm = LintMiddleware(simple_app)
    environ = make_wsgi_environ()
    responses = []
    status_holder = []

    def start_response(status, headers, exc_info=None):
        status_holder.append(status)
        return responses.append

    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        app_iter = lm(environ, start_response)
        body = b"".join(app_iter)
        app_iter.close()

    assert body == b"hello"
    wsgi_warns = [x for x in w if issubclass(x.category, WSGIWarning)]
    assert len(wsgi_warns) == 0


def test_lint_middleware_call_wrong_arg_count_warns():
    lm = LintMiddleware(simple_app)
    environ = make_wsgi_environ()

    def start_response(status, headers, exc_info=None):
        return lambda s: None

    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        # Call with wrong number of args
        app_iter = lm(environ, start_response, "extra_arg")
        b"".join(app_iter)
        app_iter.close()
    msgs = [str(x.message) for x in w]
    assert any("two arguments" in m for m in msgs)


def test_lint_middleware_call_with_kwargs_warns():
    lm = LintMiddleware(simple_app)
    environ = make_wsgi_environ()

    def start_response(status, headers, exc_info=None):
        return lambda s: None

    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        app_iter = lm(environ, start_response, extra=True)
        b"".join(app_iter)
        app_iter.close()
    msgs = [str(x.message) for x in w]
    assert any("keyword arguments" in m for m in msgs)


def test_lint_middleware_checking_start_response_wrong_args_warns():
    lm = LintMiddleware(simple_app)
    environ = make_wsgi_environ()

    def bad_app(environ, start_response):
        # Call start_response with only 1 argument
        start_response("200 OK")
        return [b""]

    lm2 = LintMiddleware(bad_app)
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        try:
            app_iter = lm2(environ, lambda s, h, *a: (lambda x: None))
            b"".join(app_iter)
            app_iter.close()
        except Exception:
            pass
    msgs = [str(x.message) for x in w]
    assert any("Invalid number of arguments" in m for m in msgs)


def test_lint_middleware_checking_start_response_kwargs_warns():
    lm = LintMiddleware(simple_app)
    environ = make_wsgi_environ()

    def bad_app(environ, start_response):
        start_response("200 OK", [], extra="bad")
        return [b""]

    lm2 = LintMiddleware(bad_app)
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        try:
            app_iter = lm2(environ, lambda s, h, *a: (lambda x: None))
            b"".join(app_iter)
            app_iter.close()
        except Exception:
            pass
    msgs = [str(x.message) for x in w]
    assert any("keyword arguments" in m for m in msgs)
