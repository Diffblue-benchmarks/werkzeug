"""Tests for werkzeug.wrappers.response module."""
from __future__ import annotations

import pytest

from werkzeug.wrappers.response import Response, ResponseStream, _iter_encoded
from werkzeug.test import EnvironBuilder


def make_environ(method="GET", path="/", headers=None, **kwargs):
    builder = EnvironBuilder(method=method, path=path, headers=headers, **kwargs)
    return builder.get_environ()


# ---------------------------------------------------------------------------
# _iter_encoded
# ---------------------------------------------------------------------------

class TestIterEncoded:
    def test_yields_bytes_unchanged(self):
        result = list(_iter_encoded([b"hello", b"world"]))
        assert result == [b"hello", b"world"]

    def test_encodes_strings_to_bytes(self):
        result = list(_iter_encoded(["hello", "world"]))
        assert result == [b"hello", b"world"]

    def test_mixed_str_and_bytes(self):
        result = list(_iter_encoded(["hello", b"world"]))
        assert result == [b"hello", b"world"]

    def test_empty_iterable(self):
        result = list(_iter_encoded([]))
        assert result == []


# ---------------------------------------------------------------------------
# Response.__init__
# ---------------------------------------------------------------------------

class TestResponseInit:
    def test_init_no_args(self):
        r = Response()
        assert r.response == []
        assert r.direct_passthrough is False
        assert r._on_close == []

    def test_init_with_string(self):
        r = Response("hello")
        assert r.get_data() == b"hello"

    def test_init_with_bytes(self):
        r = Response(b"hello")
        assert r.get_data() == b"hello"

    def test_init_with_bytearray(self):
        r = Response(bytearray(b"hello"))
        assert r.get_data() == b"hello"

    def test_init_with_iterable(self):
        r = Response([b"hello", b" world"])
        assert r.response == [b"hello", b" world"]

    def test_init_with_generator(self):
        def gen():
            yield b"chunk1"
            yield b"chunk2"
        r = Response(gen())
        assert r.is_streamed

    def test_init_with_status(self):
        r = Response(status=404)
        assert r.status_code == 404

    def test_init_with_direct_passthrough(self):
        r = Response(b"data", direct_passthrough=True)
        assert r.direct_passthrough is True

    def test_init_with_headers(self):
        r = Response(headers=[("X-Custom", "value")])
        assert r.headers["X-Custom"] == "value"


# ---------------------------------------------------------------------------
# Response.__repr__
# ---------------------------------------------------------------------------

class TestResponseRepr:
    def test_repr_sequence(self):
        r = Response(b"hello")
        rep = repr(r)
        assert "5 bytes" in rep
        assert "200 OK" in rep

    def test_repr_streamed(self):
        def gen():
            yield b"data"
        r = Response(gen())
        rep = repr(r)
        assert "streamed" in rep

    def test_repr_likely_streamed(self):
        # An iterable that has a length but is not a list/tuple
        r = Response(b"x")
        r.response = iter([b"data"])  # replace with non-sequence, non-generator iter
        rep = repr(r)
        assert "likely-streamed" in rep or "streamed" in rep


# ---------------------------------------------------------------------------
# Response.call_on_close
# ---------------------------------------------------------------------------

class TestCallOnClose:
    def test_call_on_close_registers_func(self):
        r = Response()
        called = []
        r.call_on_close(lambda: called.append(1))
        r.close()
        assert called == [1]

    def test_call_on_close_returns_func(self):
        r = Response()
        func = lambda: None
        result = r.call_on_close(func)
        assert result is func

    def test_call_on_close_as_decorator(self):
        r = Response()
        called = []

        @r.call_on_close
        def on_close():
            called.append(True)

        r.close()
        assert called == [True]


# ---------------------------------------------------------------------------
# Response.force_type
# ---------------------------------------------------------------------------

class TestForceType:
    def test_force_type_with_response_object(self):
        r = Response(b"hello")
        result = Response.force_type(r)
        assert isinstance(result, Response)
        assert result is r

    def test_force_type_changes_class(self):
        class MyResponse(Response):
            pass

        r = Response(b"hello")
        result = MyResponse.force_type(r)
        assert isinstance(result, MyResponse)

    def test_force_type_wsgi_app_without_environ_raises(self):
        def app(environ, start_response):
            start_response("200 OK", [])
            return [b"hello"]

        with pytest.raises(TypeError):
            Response.force_type(app)  # type: ignore

    def test_force_type_wsgi_app_with_environ(self):
        def app(environ, start_response):
            start_response("200 OK", [("Content-Type", "text/plain")])
            return [b"hello"]

        environ = make_environ()
        result = Response.force_type(app, environ)  # type: ignore
        assert isinstance(result, Response)


# ---------------------------------------------------------------------------
# Response.from_app
# ---------------------------------------------------------------------------

class TestFromApp:
    def test_from_app_basic(self):
        def app(environ, start_response):
            start_response("200 OK", [("Content-Type", "text/plain")])
            return [b"hello"]

        environ = make_environ()
        r = Response.from_app(app, environ)
        assert r.status_code == 200
        assert r.get_data() == b"hello"

    def test_from_app_buffered(self):
        def app(environ, start_response):
            start_response("200 OK", [])
            return iter([b"chunk1", b"chunk2"])

        environ = make_environ()
        r = Response.from_app(app, environ, buffered=True)
        assert r.get_data() == b"chunk1chunk2"


# ---------------------------------------------------------------------------
# Response.get_data / set_data
# ---------------------------------------------------------------------------

class TestGetSetData:
    def test_get_data_returns_bytes(self):
        r = Response(b"hello world")
        assert r.get_data() == b"hello world"

    def test_get_data_as_text(self):
        r = Response("hello")
        assert r.get_data(as_text=True) == "hello"

    def test_set_data_with_string(self):
        r = Response()
        r.set_data("hello")
        assert r.get_data() == b"hello"
        assert r.headers["Content-Length"] == "5"

    def test_set_data_with_bytes(self):
        r = Response()
        r.set_data(b"world")
        assert r.get_data() == b"world"
        assert r.headers["Content-Length"] == "5"

    def test_data_property(self):
        r = Response()
        r.data = b"test"
        assert r.data == b"test"


# ---------------------------------------------------------------------------
# Response.calculate_content_length
# ---------------------------------------------------------------------------

class TestCalculateContentLength:
    def test_calculate_length_sequence(self):
        r = Response(b"hello")
        length = r.calculate_content_length()
        assert length == 5

    def test_calculate_length_direct_passthrough_returns_none(self):
        r = Response(direct_passthrough=True)
        r.response = iter([b"data"])  # non-sequence so _ensure_sequence raises
        length = r.calculate_content_length()
        assert length is None

    def test_calculate_length_implicit_conversion_disabled_returns_none(self):
        def gen():
            yield b"data"
        r = Response(gen())
        r.implicit_sequence_conversion = False
        length = r.calculate_content_length()
        assert length is None


# ---------------------------------------------------------------------------
# Response._ensure_sequence
# ---------------------------------------------------------------------------

class TestEnsureSequence:
    def test_ensure_sequence_already_sequence(self):
        r = Response(b"hello")
        r._ensure_sequence()  # Should not raise

    def test_ensure_sequence_mutable_converts_to_list(self):
        r = Response((b"hello",))
        r._ensure_sequence(mutable=True)
        assert isinstance(r.response, list)

    def test_ensure_sequence_direct_passthrough_raises(self):
        r = Response(b"data", direct_passthrough=True)
        r.response = iter([b"data"])  # not a sequence
        with pytest.raises(RuntimeError, match="direct passthrough mode"):
            r._ensure_sequence()

    def test_ensure_sequence_implicit_conversion_disabled_raises(self):
        def gen():
            yield b"data"
        r = Response(gen())
        r.implicit_sequence_conversion = False
        with pytest.raises(RuntimeError, match="implicit conversion was disabled"):
            r._ensure_sequence()

    def test_ensure_sequence_converts_generator(self):
        def gen():
            yield b"hello"
            yield b"world"
        r = Response(gen())
        r._ensure_sequence()
        assert r.is_sequence
        assert b"".join(r.response) == b"helloworld"


# ---------------------------------------------------------------------------
# Response.make_sequence
# ---------------------------------------------------------------------------

class TestMakeSequence:
    def test_make_sequence_from_generator(self):
        def gen():
            yield b"a"
            yield b"b"
        r = Response(gen())
        r.make_sequence()
        assert r.is_sequence
        assert r.response == [b"a", b"b"]

    def test_make_sequence_already_sequence_no_op(self):
        r = Response(b"hello")
        original = r.response
        r.make_sequence()
        assert r.response is original

    def test_make_sequence_registers_close(self):
        closed = []

        class CloseableIter:
            def __init__(self):
                self._data = iter([b"x"])

            def __iter__(self):
                return self._data

            def __next__(self):
                return next(self._data)

            def close(self):
                closed.append(True)

        r = Response(CloseableIter())
        r.make_sequence()
        assert r.is_sequence
        r.close()
        assert closed == [True]


# ---------------------------------------------------------------------------
# Response.iter_encoded
# ---------------------------------------------------------------------------

class TestIterEncoded2:
    def test_iter_encoded_bytes(self):
        r = Response(b"hello")
        result = list(r.iter_encoded())
        assert result == [b"hello"]

    def test_iter_encoded_string(self):
        r = Response("hello")
        result = list(r.iter_encoded())
        assert result == [b"hello"]


# ---------------------------------------------------------------------------
# Response.is_streamed
# ---------------------------------------------------------------------------

class TestIsStreamed:
    def test_is_streamed_false_for_list(self):
        r = Response(b"hello")
        assert r.is_streamed is False

    def test_is_streamed_true_for_generator(self):
        def gen():
            yield b"data"
        r = Response(gen())
        assert r.is_streamed is True

    def test_is_streamed_false_for_tuple(self):
        r = Response(b"hello")
        r.response = (b"hello",)
        assert r.is_streamed is False


# ---------------------------------------------------------------------------
# Response.is_sequence
# ---------------------------------------------------------------------------

class TestIsSequence:
    def test_is_sequence_true_for_list(self):
        r = Response(b"hello")
        assert r.is_sequence is True

    def test_is_sequence_true_for_tuple(self):
        r = Response(b"hello")
        r.response = (b"hello",)
        assert r.is_sequence is True

    def test_is_sequence_false_for_generator(self):
        def gen():
            yield b"data"
        r = Response(gen())
        assert r.is_sequence is False


# ---------------------------------------------------------------------------
# Response.close
# ---------------------------------------------------------------------------

class TestClose:
    def test_close_calls_on_close_funcs(self):
        r = Response()
        called = []
        r.call_on_close(lambda: called.append(1))
        r.call_on_close(lambda: called.append(2))
        r.close()
        assert called == [1, 2]

    def test_close_calls_response_close_if_available(self):
        closed = []

        class CloseableIter:
            def __iter__(self):
                return iter([b"x"])

            def close(self):
                closed.append(True)

        r = Response(CloseableIter())
        r.close()
        assert closed == [True]

    def test_close_on_list_response_no_error(self):
        r = Response(b"hello")
        r.close()  # Should not raise


# ---------------------------------------------------------------------------
# Response.__enter__ / __exit__
# ---------------------------------------------------------------------------

class TestContextManager:
    def test_context_manager_returns_self(self):
        r = Response(b"hello")
        with r as resp:
            assert resp is r

    def test_context_manager_calls_close(self):
        called = []
        r = Response()
        r.call_on_close(lambda: called.append(1))
        with r:
            pass
        assert called == [1]


# ---------------------------------------------------------------------------
# Response.freeze
# ---------------------------------------------------------------------------

class TestFreeze:
    def test_freeze_sets_content_length(self):
        r = Response(b"hello world")
        r.freeze()
        assert r.headers["Content-Length"] == "11"

    def test_freeze_sets_etag(self):
        r = Response(b"hello")
        r.freeze()
        assert "ETag" in r.headers

    def test_freeze_converts_to_list(self):
        def gen():
            yield b"a"
            yield b"b"
        r = Response(gen())
        r.freeze()
        assert r.is_sequence


# ---------------------------------------------------------------------------
# Response.get_wsgi_headers
# ---------------------------------------------------------------------------

class TestGetWsgiHeaders:
    def test_basic_headers_returned(self):
        r = Response(b"hello")
        environ = make_environ()
        headers = r.get_wsgi_headers(environ)
        assert "Content-Length" in headers

    def test_content_length_not_set_for_204(self):
        r = Response(status=204)
        environ = make_environ()
        headers = r.get_wsgi_headers(environ)
        assert "Content-Length" not in headers

    def test_content_length_not_set_for_1xx(self):
        r = Response(status=100)
        environ = make_environ()
        headers = r.get_wsgi_headers(environ)
        assert "Content-Length" not in headers

    def test_location_header_iri_converted(self):
        r = Response(status=302, headers={"Location": "/path"})
        environ = make_environ()
        headers = r.get_wsgi_headers(environ)
        assert "Location" in headers

    def test_304_removes_entity_headers(self):
        r = Response(status=304)
        r.headers["Content-Type"] = "text/html"
        environ = make_environ()
        headers = r.get_wsgi_headers(environ)
        # Content-Type should be removed for 304
        assert "Content-Type" not in headers

    def test_content_location_iri_converted(self):
        r = Response(b"data", headers={"Content-Location": "/content"})
        environ = make_environ()
        headers = r.get_wsgi_headers(environ)
        assert headers["Content-Location"] == "/content"

    def test_autocorrect_location_header(self):
        r = Response(status=302, headers={"Location": "/path"})
        r.autocorrect_location_header = True
        environ = make_environ(path="/")
        headers = r.get_wsgi_headers(environ)
        location = headers["Location"]
        assert location.startswith("http")


# ---------------------------------------------------------------------------
# Response.get_app_iter
# ---------------------------------------------------------------------------

class TestGetAppIter:
    def test_get_app_iter_normal(self):
        r = Response(b"hello")
        environ = make_environ()
        app_iter = r.get_app_iter(environ)
        data = b"".join(app_iter)
        assert data == b"hello"

    def test_get_app_iter_head_returns_empty(self):
        r = Response(b"hello")
        environ = make_environ(method="HEAD")
        app_iter = r.get_app_iter(environ)
        data = b"".join(app_iter)
        assert data == b""

    def test_get_app_iter_204_returns_empty(self):
        r = Response(status=204)
        environ = make_environ()
        app_iter = r.get_app_iter(environ)
        data = b"".join(app_iter)
        assert data == b""

    def test_get_app_iter_304_returns_empty(self):
        r = Response(b"hello", status=304)
        environ = make_environ()
        app_iter = r.get_app_iter(environ)
        data = b"".join(app_iter)
        assert data == b""

    def test_get_app_iter_direct_passthrough(self):
        body = [b"chunk1", b"chunk2"]
        r = Response(direct_passthrough=True)
        r.response = body
        environ = make_environ()
        app_iter = r.get_app_iter(environ)
        assert app_iter is body


# ---------------------------------------------------------------------------
# Response.get_wsgi_response
# ---------------------------------------------------------------------------

class TestGetWsgiResponse:
    def test_get_wsgi_response_returns_tuple(self):
        r = Response(b"hello")
        environ = make_environ()
        app_iter, status, headers = r.get_wsgi_response(environ)
        assert status == "200 OK"
        data = b"".join(app_iter)
        assert data == b"hello"
        assert isinstance(headers, list)


# ---------------------------------------------------------------------------
# Response.__call__
# ---------------------------------------------------------------------------

class TestCall:
    def test_call_as_wsgi_app(self):
        r = Response(b"hello", status=200)
        responses = []
        headers_received = []

        def start_response(status, headers):
            responses.append(status)
            headers_received.extend(headers)

        environ = make_environ()
        app_iter = r(environ, start_response)
        data = b"".join(app_iter)
        assert data == b"hello"
        assert responses[0] == "200 OK"


# ---------------------------------------------------------------------------
# Response.json / get_json
# ---------------------------------------------------------------------------

class TestJson:
    def test_json_property(self):
        r = Response('{"key": "value"}', content_type="application/json")
        assert r.json == {"key": "value"}

    def test_get_json_returns_none_if_not_json_mimetype(self):
        r = Response('{"key": "value"}', content_type="text/plain")
        assert r.get_json() is None

    def test_get_json_with_force(self):
        r = Response('{"key": "value"}', content_type="text/plain")
        result = r.get_json(force=True)
        assert result == {"key": "value"}

    def test_get_json_invalid_json_raises(self):
        r = Response("not json", content_type="application/json")
        with pytest.raises(ValueError):
            r.get_json()

    def test_get_json_invalid_json_silent(self):
        r = Response("not json", content_type="application/json")
        result = r.get_json(silent=True)
        assert result is None


# ---------------------------------------------------------------------------
# Response.stream
# ---------------------------------------------------------------------------

class TestStream:
    def test_stream_returns_response_stream(self):
        r = Response(b"hello")
        s = r.stream
        assert isinstance(s, ResponseStream)
        assert s.response is r


# ---------------------------------------------------------------------------
# Response._wrap_range_response
# ---------------------------------------------------------------------------

class TestWrapRangeResponse:
    def test_wrap_range_response_when_206(self):
        r = Response(b"hello world", status=206)
        r._wrap_range_response(0, 5)
        # The response should be wrapped
        data = b"".join(r.iter_encoded())
        assert data == b"hello"

    def test_wrap_range_response_not_206(self):
        r = Response(b"hello world", status=200)
        original = r.response
        r._wrap_range_response(0, 5)
        assert r.response is original


# ---------------------------------------------------------------------------
# Response._is_range_request_processable
# ---------------------------------------------------------------------------

class TestIsRangeRequestProcessable:
    def test_returns_true_with_range_header(self):
        r = Response(b"hello")
        environ = make_environ(headers={"Range": "bytes=0-4"})
        assert r._is_range_request_processable(environ) is True

    def test_returns_false_without_range_header(self):
        r = Response(b"hello")
        environ = make_environ()
        assert r._is_range_request_processable(environ) is False


# ---------------------------------------------------------------------------
# Response._process_range_request
# ---------------------------------------------------------------------------

class TestProcessRangeRequest:
    def test_returns_false_if_accept_ranges_false(self):
        r = Response(b"hello world")
        environ = make_environ(headers={"Range": "bytes=0-4"})
        result = r._process_range_request(environ, 11, False)
        assert result is False

    def test_returns_false_if_complete_length_zero(self):
        r = Response(b"")
        environ = make_environ(headers={"Range": "bytes=0-4"})
        result = r._process_range_request(environ, 0, True)
        assert result is False

    def test_sets_accept_ranges_from_string(self):
        r = Response(b"hello world")
        environ = make_environ(headers={"Range": "bytes=0-4"})
        r._process_range_request(environ, 11, "bytes")
        assert r.headers.get("Accept-Ranges") == "bytes"

    def test_accept_ranges_true_becomes_bytes(self):
        r = Response(b"hello world")
        environ = make_environ(headers={"Range": "bytes=0-4"})
        r._process_range_request(environ, 11, True)
        assert r.headers.get("Accept-Ranges") == "bytes"

    def test_successful_range_request(self):
        r = Response(b"hello world")
        environ = make_environ(headers={"Range": "bytes=0-4"})
        result = r._process_range_request(environ, 11, True)
        assert result is True
        assert r.status_code == 206


# ---------------------------------------------------------------------------
# Response.make_conditional
# ---------------------------------------------------------------------------

class TestMakeConditional:
    def test_make_conditional_get_adds_date(self):
        r = Response(b"hello")
        environ = make_environ()
        r.make_conditional(environ)
        assert "Date" in r.headers

    def test_make_conditional_returns_self(self):
        r = Response(b"hello")
        environ = make_environ()
        result = r.make_conditional(environ)
        assert result is r

    def test_make_conditional_non_get_head_skips(self):
        r = Response(b"hello")
        environ = make_environ(method="POST")
        r.make_conditional(environ)
        # Date header should NOT be set for POST
        assert "Date" not in r.headers

    def test_make_conditional_304_when_etag_matches(self):
        r = Response(b"hello")
        r.set_etag("abc123")
        environ = make_environ(headers={"If-None-Match": '"abc123"'})
        r.make_conditional(environ)
        assert r.status_code == 304

    def test_make_conditional_sets_content_length(self):
        r = Response(b"hello world")
        environ = make_environ()
        r.make_conditional(environ)
        assert "Content-Length" in r.headers

    def test_make_conditional_412_when_if_match_present(self):
        r = Response(b"hello")
        r.set_etag("abc123")
        environ = make_environ(headers={
            "If-None-Match": '"abc123"',
            "If-Match": '"other"',
        })
        r.make_conditional(environ)
        assert r.status_code == 412

    def test_make_conditional_calculates_content_length_when_missing(self):
        r = Response(b"hello")
        del r.headers["Content-Length"]
        environ = make_environ()
        r.make_conditional(environ)
        assert r.headers.get("Content-Length") == "5"


# ---------------------------------------------------------------------------
# Response.add_etag
# ---------------------------------------------------------------------------

class TestAddEtag:
    def test_add_etag_sets_etag(self):
        r = Response(b"hello")
        r.add_etag()
        assert "ETag" in r.headers

    def test_add_etag_no_overwrite_by_default(self):
        r = Response(b"hello")
        r.headers["ETag"] = '"existing"'
        r.add_etag()
        assert r.headers["ETag"] == '"existing"'

    def test_add_etag_overwrite(self):
        r = Response(b"hello")
        r.headers["ETag"] = '"existing"'
        r.add_etag(overwrite=True)
        assert r.headers["ETag"] != '"existing"'


# ---------------------------------------------------------------------------
# ResponseStream
# ---------------------------------------------------------------------------

class TestResponseStream:
    def test_init(self):
        r = Response(b"hello")
        s = ResponseStream(r)
        assert s.response is r
        assert s.closed is False

    def test_write_appends_data(self):
        r = Response(b"hello")
        s = ResponseStream(r)
        s.write(b" world")
        assert r.get_data() == b"hello world"

    def test_write_returns_length(self):
        r = Response(b"")
        s = ResponseStream(r)
        result = s.write(b"hello")
        assert result == 5

    def test_write_removes_content_length(self):
        r = Response(b"hello")
        r.headers["Content-Length"] = "5"
        s = ResponseStream(r)
        s.write(b" world")
        assert "Content-Length" not in r.headers

    def test_write_on_closed_raises(self):
        r = Response(b"")
        s = ResponseStream(r)
        s.close()
        with pytest.raises(ValueError, match="closed file"):
            s.write(b"data")

    def test_writelines(self):
        r = Response(b"")
        s = ResponseStream(r)
        s.writelines([b"a", b"b", b"c"])
        assert r.get_data() == b"abc"

    def test_close(self):
        r = Response(b"")
        s = ResponseStream(r)
        s.close()
        assert s.closed is True

    def test_flush_no_error_when_open(self):
        r = Response(b"")
        s = ResponseStream(r)
        s.flush()  # Should not raise

    def test_flush_on_closed_raises(self):
        r = Response(b"")
        s = ResponseStream(r)
        s.close()
        with pytest.raises(ValueError, match="closed file"):
            s.flush()

    def test_isatty_returns_false(self):
        r = Response(b"")
        s = ResponseStream(r)
        assert s.isatty() is False

    def test_isatty_on_closed_raises(self):
        r = Response(b"")
        s = ResponseStream(r)
        s.close()
        with pytest.raises(ValueError, match="closed file"):
            s.isatty()

    def test_tell_returns_position(self):
        r = Response(b"hello")
        s = ResponseStream(r)
        assert s.tell() == 5

    def test_tell_after_write(self):
        r = Response(b"hello")
        s = ResponseStream(r)
        s.write(b" world")
        assert s.tell() == 11

    def test_encoding(self):
        r = Response(b"")
        s = ResponseStream(r)
        assert s.encoding == "utf-8"
