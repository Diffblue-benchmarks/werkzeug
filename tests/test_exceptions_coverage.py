"""Tests for werkzeug.exceptions module."""
from __future__ import annotations

from datetime import datetime

import pytest

from werkzeug import exceptions as exc_module
from werkzeug.exceptions import (
    Aborter,
    BadRequest,
    BadRequestKeyError,
    HTTPException,
    InternalServerError,
    MethodNotAllowed,
    NotFound,
    RequestedRangeNotSatisfiable,
    TooManyRequests,
    ServiceUnavailable,
    Unauthorized,
    abort,
    default_exceptions,
)


class TestHTTPExceptionInit:
    def test_init_no_args(self):
        e = NotFound()
        assert e.response is None
        assert e.description == NotFound.description

    def test_init_with_description(self):
        e = NotFound("custom description")
        assert e.description == "custom description"
        assert e.response is None

    def test_init_with_response(self):
        from werkzeug.wrappers.response import Response

        resp = Response("body")
        e = NotFound(response=resp)
        assert e.response is resp

    def test_init_description_none_keeps_class_description(self):
        e = NotFound(description=None)
        assert e.description == NotFound.description


class TestHTTPExceptionName:
    def test_name_known_code(self):
        e = NotFound()
        assert e.name == "Not Found"

    def test_name_bad_request(self):
        e = BadRequest()
        assert e.name == "Bad Request"

    def test_name_unknown_code(self):
        e = HTTPException()
        # code is None, HTTPStatus(0) raises ValueError → "Unknown"
        assert e.name == "Unknown"


class TestHTTPExceptionGetDescription:
    def test_get_description_with_description(self):
        e = NotFound("some description")
        result = e.get_description()
        assert "<p>" in result
        assert "some description" in result

    def test_get_description_none(self):
        e = HTTPException()
        e.description = None
        result = e.get_description()
        assert result == "<p></p>"

    def test_get_description_escapes_html(self):
        e = HTTPException("bad <script>")
        result = e.get_description()
        assert "<script>" not in result
        assert "&lt;script&gt;" in result

    def test_get_description_newlines_become_br(self):
        e = HTTPException("line1\nline2")
        result = e.get_description()
        assert "<br>" in result


class TestHTTPExceptionGetBody:
    def test_get_body_contains_status_code(self):
        e = NotFound()
        body = e.get_body()
        assert "404" in body

    def test_get_body_contains_name(self):
        e = NotFound()
        body = e.get_body()
        assert "Not Found" in body

    def test_get_body_is_html(self):
        e = NotFound()
        body = e.get_body()
        assert "<!doctype html>" in body


class TestHTTPExceptionGetHeaders:
    def test_get_headers_returns_content_type(self):
        e = NotFound()
        headers = e.get_headers()
        assert ("Content-Type", "text/html; charset=utf-8") in headers

    def test_get_headers_returns_list(self):
        e = NotFound()
        headers = e.get_headers()
        assert isinstance(headers, list)


class TestHTTPExceptionGetResponse:
    def test_get_response_returns_response_object_when_set(self):
        from werkzeug.wrappers.response import Response

        resp = Response("body", 200)
        e = NotFound(response=resp)
        assert e.get_response() is resp

    def test_get_response_without_response_attr(self):
        from werkzeug.wrappers.response import Response

        e = NotFound()
        resp = e.get_response()
        assert isinstance(resp, Response)
        assert resp.status_code == 404

    def test_get_response_with_environ(self):
        from werkzeug.test import EnvironBuilder

        builder = EnvironBuilder()
        environ = builder.get_environ()
        e = NotFound()
        resp = e.get_response(environ)
        assert resp.status_code == 404


class TestHTTPExceptionCall:
    def test_call_as_wsgi_app(self):
        from werkzeug.test import Client

        e = NotFound()
        client = Client(e)
        resp = client.get("/")
        assert resp.status_code == 404

    def test_call_returns_bytes(self):
        responses = []
        headers_sent = []

        def start_response(status, headers):
            responses.append(status)
            headers_sent.extend(headers)

        from werkzeug.test import EnvironBuilder

        environ = EnvironBuilder().get_environ()
        e = NotFound()
        result = e(environ, start_response)
        assert result is not None
        assert "404" in responses[0]


class TestHTTPExceptionStr:
    def test_str_with_code(self):
        e = NotFound()
        s = str(e)
        assert "404" in s
        assert "Not Found" in s

    def test_str_without_code(self):
        e = HTTPException()
        s = str(e)
        assert "???" in s


class TestHTTPExceptionRepr:
    def test_repr_with_code(self):
        e = NotFound()
        r = repr(e)
        assert "NotFound" in r
        assert "404" in r

    def test_repr_without_code(self):
        e = HTTPException()
        r = repr(e)
        assert "???" in r


class TestBadRequestKeyErrorInit:
    def test_init_no_arg(self):
        e = BadRequestKeyError()
        assert isinstance(e, KeyError)
        assert isinstance(e, BadRequest)

    def test_init_with_arg(self):
        e = BadRequestKeyError("mykey")
        assert isinstance(e, KeyError)

    def test_init_with_none_arg(self):
        e = BadRequestKeyError(None)
        assert isinstance(e, BadRequestKeyError)


class TestBadRequestKeyErrorDescription:
    def test_description_default(self):
        e = BadRequestKeyError("mykey")
        assert e.description == BadRequest.description

    def test_description_show_exception(self):
        e = BadRequestKeyError("mykey")
        e.show_exception = True
        assert "KeyError" in e.description
        assert "mykey" in e.description

    def test_description_setter(self):
        e = BadRequestKeyError()
        e.description = "custom desc"
        assert e._description == "custom desc"


class TestUnauthorizedInit:
    def test_init_no_args(self):
        e = Unauthorized()
        assert e.code == 401
        assert e.www_authenticate is None

    def test_init_with_www_authenticate_single(self):
        from werkzeug.datastructures import WWWAuthenticate

        wa = WWWAuthenticate("basic", {"realm": "test"})
        e = Unauthorized(www_authenticate=wa)
        # single WWWAuthenticate is converted to tuple
        assert e.www_authenticate == (wa,)

    def test_init_with_www_authenticate_iterable(self):
        from werkzeug.datastructures import WWWAuthenticate

        wa1 = WWWAuthenticate("basic", {"realm": "test"})
        wa2 = WWWAuthenticate("bearer")
        e = Unauthorized(www_authenticate=[wa1, wa2])
        assert e.www_authenticate == [wa1, wa2]

    def test_init_with_description(self):
        e = Unauthorized("custom desc")
        assert e.description == "custom desc"


class TestUnauthorizedGetHeaders:
    def test_get_headers_no_www_authenticate(self):
        e = Unauthorized()
        headers = e.get_headers()
        header_names = [h[0] for h in headers]
        assert "WWW-Authenticate" not in header_names

    def test_get_headers_with_www_authenticate(self):
        from werkzeug.datastructures import WWWAuthenticate

        wa = WWWAuthenticate("basic", {"realm": "test"})
        e = Unauthorized(www_authenticate=wa)
        headers = e.get_headers()
        header_names = [h[0] for h in headers]
        assert "WWW-Authenticate" in header_names


class TestMethodNotAllowedInit:
    def test_init_no_args(self):
        e = MethodNotAllowed()
        assert e.valid_methods is None

    def test_init_with_valid_methods(self):
        e = MethodNotAllowed(["GET", "POST"])
        assert e.valid_methods == ["GET", "POST"]

    def test_init_with_description(self):
        e = MethodNotAllowed(description="custom desc")
        assert e.description == "custom desc"


class TestMethodNotAllowedGetHeaders:
    def test_get_headers_no_valid_methods(self):
        e = MethodNotAllowed()
        headers = e.get_headers()
        header_names = [h[0] for h in headers]
        assert "Allow" not in header_names

    def test_get_headers_with_valid_methods(self):
        e = MethodNotAllowed(["GET", "POST"])
        headers = e.get_headers()
        header_dict = dict(headers)
        assert "Allow" in header_dict
        assert "GET" in header_dict["Allow"]
        assert "POST" in header_dict["Allow"]


class TestRequestedRangeNotSatisfiableInit:
    def test_init_no_args(self):
        e = RequestedRangeNotSatisfiable()
        assert e.length is None
        assert e.units == "bytes"

    def test_init_with_length(self):
        e = RequestedRangeNotSatisfiable(length=1000)
        assert e.length == 1000

    def test_init_with_custom_units(self):
        e = RequestedRangeNotSatisfiable(length=500, units="items")
        assert e.units == "items"


class TestRequestedRangeNotSatisfiableGetHeaders:
    def test_get_headers_no_length(self):
        e = RequestedRangeNotSatisfiable()
        headers = e.get_headers()
        header_names = [h[0] for h in headers]
        assert "Content-Range" not in header_names

    def test_get_headers_with_length(self):
        e = RequestedRangeNotSatisfiable(length=1000)
        headers = e.get_headers()
        header_dict = dict(headers)
        assert "Content-Range" in header_dict
        assert "1000" in header_dict["Content-Range"]


class TestRetryAfterInit:
    def test_init_too_many_requests_no_retry(self):
        e = TooManyRequests()
        assert e.retry_after is None

    def test_init_service_unavailable_with_retry_int(self):
        e = ServiceUnavailable(retry_after=60)
        assert e.retry_after == 60

    def test_init_with_retry_datetime(self):
        dt = datetime(2025, 1, 1, 12, 0, 0)
        e = TooManyRequests(retry_after=dt)
        assert e.retry_after == dt


class TestRetryAfterGetHeaders:
    def test_get_headers_no_retry_after(self):
        e = TooManyRequests()
        headers = e.get_headers()
        header_names = [h[0] for h in headers]
        assert "Retry-After" not in header_names

    def test_get_headers_with_retry_after_int(self):
        e = TooManyRequests(retry_after=30)
        headers = e.get_headers()
        header_dict = dict(headers)
        assert "Retry-After" in header_dict
        assert header_dict["Retry-After"] == "30"

    def test_get_headers_with_retry_after_datetime(self):
        dt = datetime(2025, 1, 1, 12, 0, 0)
        e = ServiceUnavailable(retry_after=dt)
        headers = e.get_headers()
        header_dict = dict(headers)
        assert "Retry-After" in header_dict
        # Value should be HTTP date string
        assert "2025" in header_dict["Retry-After"] or "Jan" in header_dict["Retry-After"]


class TestInternalServerErrorInit:
    def test_init_no_args(self):
        e = InternalServerError()
        assert e.original_exception is None
        assert e.code == 500

    def test_init_with_original_exception(self):
        original = ValueError("original error")
        e = InternalServerError(original_exception=original)
        assert e.original_exception is original

    def test_init_with_description(self):
        e = InternalServerError("custom description")
        assert e.description == "custom description"


class TestDefaultExceptions:
    def test_default_exceptions_populated(self):
        assert len(default_exceptions) > 0

    def test_default_exceptions_contains_404(self):
        assert 404 in default_exceptions
        assert default_exceptions[404] is NotFound

    def test_default_exceptions_contains_400(self):
        assert 400 in default_exceptions

    def test_default_exceptions_contains_500(self):
        assert 500 in default_exceptions
        assert default_exceptions[500] is InternalServerError


class TestAborterInit:
    def test_init_default_mapping(self):
        aborter = Aborter()
        assert 404 in aborter.mapping

    def test_init_custom_mapping(self):
        custom = {999: HTTPException}
        aborter = Aborter(mapping=custom)
        assert aborter.mapping == custom

    def test_init_with_extra(self):
        aborter = Aborter(extra={999: HTTPException})
        assert 999 in aborter.mapping
        assert 404 in aborter.mapping


class TestAborterCall:
    def test_call_raises_http_exception(self):
        aborter = Aborter()
        with pytest.raises(NotFound):
            aborter(404)

    def test_call_unknown_code_raises_lookup_error(self):
        aborter = Aborter()
        with pytest.raises(LookupError):
            aborter(999)

    def test_call_with_response_object(self):
        from werkzeug.sansio.response import Response

        aborter = Aborter()
        resp = Response(status=200)
        with pytest.raises(HTTPException) as exc_info:
            aborter(resp)
        assert exc_info.value.response is resp

    def test_call_passes_args_to_exception(self):
        aborter = Aborter()
        with pytest.raises(NotFound) as exc_info:
            aborter(404, "custom message")
        assert exc_info.value.description == "custom message"


class TestAbort:
    def test_abort_404_raises_not_found(self):
        with pytest.raises(NotFound):
            abort(404)

    def test_abort_400_raises_bad_request(self):
        with pytest.raises(BadRequest):
            abort(400)

    def test_abort_with_response(self):
        from werkzeug.sansio.response import Response

        resp = Response(status=200)
        with pytest.raises(HTTPException) as exc_info:
            abort(resp)
        assert exc_info.value.response is resp
