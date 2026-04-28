"""Tests for werkzeug.wrappers.request module."""
from __future__ import annotations

import json
from io import BytesIO

import pytest

from werkzeug.wrappers.request import Request
from werkzeug.exceptions import BadRequest, UnsupportedMediaType


def make_environ(
    method="GET",
    path="/",
    query_string="",
    content_type=None,
    content_length=None,
    data=b"",
    **extra,
):
    environ = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "QUERY_STRING": query_string,
        "wsgi.url_scheme": "http",
        "wsgi.input": BytesIO(data),
        "wsgi.input_terminated": True,
        "SERVER_NAME": "localhost",
        "SERVER_PORT": "80",
        "HTTP_HOST": "localhost",
    }
    if content_type:
        environ["CONTENT_TYPE"] = content_type
    if content_length is not None:
        environ["CONTENT_LENGTH"] = str(content_length)
    elif data:
        environ["CONTENT_LENGTH"] = str(len(data))
    environ.update(extra)
    return environ


class TestRequestInit:
    def test_basic_init(self):
        environ = make_environ()
        req = Request(environ)
        assert req.method == "GET"
        assert req.path == "/"
        assert req.environ is environ

    def test_populate_request_true(self):
        environ = make_environ()
        req = Request(environ, populate_request=True)
        assert environ["werkzeug.request"] is req

    def test_populate_request_false(self):
        environ = make_environ()
        req = Request(environ, populate_request=False)
        assert "werkzeug.request" not in environ

    def test_shallow_mode(self):
        environ = make_environ()
        req = Request(environ, shallow=True)
        assert req.shallow is True
        assert "werkzeug.request" not in environ

    def test_shallow_false(self):
        environ = make_environ()
        req = Request(environ, shallow=False)
        assert req.shallow is False


class TestFromValues:
    def test_from_values_basic(self):
        req = Request.from_values("/test?foo=bar")
        assert req.path == "/test"
        assert req.args["foo"] == "bar"

    def test_from_values_method(self):
        req = Request.from_values("/", method="POST")
        assert req.method == "POST"


class TestApplication:
    def test_application_decorator_basic(self):
        from werkzeug.wrappers import Response

        @Request.application
        def app(request):
            return Response("hello")

        environ = make_environ()
        start_response_called = []

        def start_response(status, headers):
            start_response_called.append(status)

        result = app(environ, start_response)
        assert b"hello" in b"".join(result)

    def test_application_decorator_http_exception(self):
        from werkzeug.wrappers import Response
        from werkzeug.exceptions import NotFound

        @Request.application
        def app(request):
            raise NotFound()

        environ = make_environ()

        def start_response(status, headers):
            pass

        result = b"".join(app(environ, start_response))
        assert b"404" in result or b"Not Found" in result


class TestGetFileStream:
    def test_get_file_stream_default(self):
        environ = make_environ()
        req = Request(environ)
        stream = req._get_file_stream(
            total_content_length=100,
            content_type="application/octet-stream",
            filename="test.bin",
            content_length=100,
        )
        assert hasattr(stream, "read")
        stream.close()


class TestWantFormDataParsed:
    def test_want_form_data_parsed_with_content_type(self):
        environ = make_environ(content_type="application/x-www-form-urlencoded")
        req = Request(environ)
        assert req.want_form_data_parsed is True

    def test_want_form_data_parsed_without_content_type(self):
        environ = make_environ()
        req = Request(environ)
        assert req.want_form_data_parsed is False


class TestMakeFormDataParser:
    def test_make_form_data_parser(self):
        from werkzeug.formparser import FormDataParser

        environ = make_environ()
        req = Request(environ)
        parser = req.make_form_data_parser()
        assert isinstance(parser, FormDataParser)


class TestLoadFormData:
    def test_load_form_data_urlencoded(self):
        data = b"foo=bar&baz=qux"
        environ = make_environ(
            method="POST",
            content_type="application/x-www-form-urlencoded",
            data=data,
        )
        req = Request(environ)
        req._load_form_data()
        assert req.form["foo"] == "bar"
        assert req.form["baz"] == "qux"

    def test_load_form_data_no_content_type(self):
        environ = make_environ(method="POST")
        req = Request(environ)
        req._load_form_data()
        assert req.form.to_dict() == {}

    def test_load_form_data_idempotent(self):
        data = b"foo=bar"
        environ = make_environ(
            method="POST",
            content_type="application/x-www-form-urlencoded",
            data=data,
        )
        req = Request(environ)
        req._load_form_data()
        req._load_form_data()  # should not raise
        assert req.form["foo"] == "bar"


class TestGetStreamForParsing:
    def test_get_stream_for_parsing_no_cache(self):
        environ = make_environ(data=b"hello")
        req = Request(environ)
        stream = req._get_stream_for_parsing()
        assert stream.read() == b"hello"

    def test_get_stream_for_parsing_with_cache(self):
        environ = make_environ(data=b"cached")
        req = Request(environ)
        req._cached_data = b"cached"
        stream = req._get_stream_for_parsing()
        assert stream.read() == b"cached"


class TestClose:
    def test_close_no_files(self):
        environ = make_environ()
        req = Request(environ)
        req.close()  # should not raise

    def test_close_with_files(self):
        from werkzeug.datastructures import FileStorage
        from io import BytesIO

        environ = make_environ()
        req = Request(environ)
        fs = FileStorage(stream=BytesIO(b"data"), filename="test.txt")
        req.__dict__["files"] = req.parameter_storage_class([("file", fs)])
        req.close()


class TestContextManager:
    def test_enter_returns_self(self):
        environ = make_environ()
        req = Request(environ)
        assert req.__enter__() is req

    def test_exit_calls_close(self):
        environ = make_environ()
        req = Request(environ)
        with req as r:
            assert r is req

    def test_with_statement(self):
        environ = make_environ()
        with Request(environ) as req:
            assert req.method == "GET"


class TestStream:
    def test_stream_reads_data(self):
        data = b"hello world"
        environ = make_environ(data=data)
        req = Request(environ)
        assert req.stream.read() == data

    def test_stream_shallow_raises(self):
        environ = make_environ()
        req = Request(environ, shallow=True)
        with pytest.raises(RuntimeError, match="shallow"):
            _ = req.stream


class TestData:
    def test_data_non_form(self):
        data = b"raw body"
        environ = make_environ(data=data, content_type="application/octet-stream")
        req = Request(environ)
        assert req.data == data

    def test_data_form_returns_empty(self):
        data = b"foo=bar"
        environ = make_environ(
            method="POST",
            content_type="application/x-www-form-urlencoded",
            data=data,
        )
        req = Request(environ)
        # data returns empty when form parsed
        assert req.data == b""


class TestGetData:
    def test_get_data_basic(self):
        data = b"hello"
        environ = make_environ(data=data)
        req = Request(environ)
        assert req.get_data() == data

    def test_get_data_as_text(self):
        data = b"hello"
        environ = make_environ(data=data)
        req = Request(environ)
        assert req.get_data(as_text=True) == "hello"

    def test_get_data_cached(self):
        data = b"hello"
        environ = make_environ(data=data)
        req = Request(environ)
        result1 = req.get_data()
        result2 = req.get_data()
        assert result1 == result2 == data

    def test_get_data_no_cache(self):
        data = b"hello"
        environ = make_environ(data=data)
        req = Request(environ)
        result = req.get_data(cache=False)
        assert result == data
        assert not hasattr(req, "_cached_data")

    def test_get_data_parse_form_data(self):
        data = b"foo=bar"
        environ = make_environ(
            method="POST",
            content_type="application/x-www-form-urlencoded",
            data=data,
        )
        req = Request(environ)
        result = req.get_data(parse_form_data=True)
        assert result == b""

    def test_get_data_uses_cache(self):
        environ = make_environ()
        req = Request(environ)
        req._cached_data = b"cached"
        assert req.get_data() == b"cached"


class TestForm:
    def test_form_post(self):
        data = b"name=John&age=30"
        environ = make_environ(
            method="POST",
            content_type="application/x-www-form-urlencoded",
            data=data,
        )
        req = Request(environ)
        assert req.form["name"] == "John"
        assert req.form["age"] == "30"

    def test_form_empty_get(self):
        environ = make_environ()
        req = Request(environ)
        assert req.form.to_dict() == {}


class TestValues:
    def test_values_get_only_args(self):
        environ = make_environ(query_string="foo=bar")
        req = Request(environ)
        assert req.values["foo"] == "bar"

    def test_values_post_includes_form(self):
        data = b"name=John"
        environ = make_environ(
            method="POST",
            content_type="application/x-www-form-urlencoded",
            data=data,
            query_string="foo=bar",
        )
        req = Request(environ)
        assert req.values["name"] == "John"
        assert req.values["foo"] == "bar"

    def test_values_get_excludes_form(self):
        data = b"name=John"
        environ = make_environ(
            method="GET",
            content_type="application/x-www-form-urlencoded",
            data=data,
            query_string="foo=bar",
        )
        req = Request(environ)
        assert "name" not in req.values
        assert req.values["foo"] == "bar"


class TestFiles:
    def test_files_empty_get(self):
        environ = make_environ()
        req = Request(environ)
        assert req.files.to_dict() == {}


class TestScriptRoot:
    def test_script_root_empty(self):
        environ = make_environ()
        req = Request(environ)
        assert req.script_root == ""

    def test_script_root_with_script_name(self):
        environ = make_environ(SCRIPT_NAME="/app")
        req = Request(environ)
        assert req.script_root == "/app"


class TestUrlRoot:
    def test_url_root(self):
        environ = make_environ()
        req = Request(environ)
        assert req.url_root.startswith("http://")
        assert req.url_root.endswith("/")


class TestJson:
    def test_json_property(self):
        data = json.dumps({"key": "value"}).encode()
        environ = make_environ(
            content_type="application/json",
            data=data,
        )
        req = Request(environ)
        assert req.json == {"key": "value"}

    def test_json_wrong_content_type_raises(self):
        environ = make_environ(content_type="text/plain", data=b"hello")
        req = Request(environ)
        with pytest.raises(UnsupportedMediaType):
            _ = req.json


class TestGetJson:
    def test_get_json_success(self):
        data = json.dumps({"foo": "bar"}).encode()
        environ = make_environ(content_type="application/json", data=data)
        req = Request(environ)
        result = req.get_json()
        assert result == {"foo": "bar"}

    def test_get_json_cached(self):
        data = json.dumps({"foo": "bar"}).encode()
        environ = make_environ(content_type="application/json", data=data)
        req = Request(environ)
        result1 = req.get_json()
        result2 = req.get_json()
        assert result1 == result2

    def test_get_json_no_cache(self):
        data = json.dumps({"foo": "bar"}).encode()
        environ = make_environ(content_type="application/json", data=data)
        req = Request(environ)
        result = req.get_json(cache=False)
        assert result == {"foo": "bar"}

    def test_get_json_force(self):
        data = json.dumps({"foo": "bar"}).encode()
        environ = make_environ(content_type="text/plain", data=data)
        req = Request(environ)
        result = req.get_json(force=True)
        assert result == {"foo": "bar"}

    def test_get_json_wrong_content_type_not_silent(self):
        environ = make_environ(content_type="text/plain", data=b"data")
        req = Request(environ)
        with pytest.raises(UnsupportedMediaType):
            req.get_json(silent=False)

    def test_get_json_wrong_content_type_silent(self):
        environ = make_environ(content_type="text/plain", data=b"data")
        req = Request(environ)
        result = req.get_json(silent=True)
        assert result is None

    def test_get_json_invalid_json_not_silent(self):
        environ = make_environ(content_type="application/json", data=b"not-json")
        req = Request(environ)
        with pytest.raises(BadRequest):
            req.get_json(silent=False)

    def test_get_json_invalid_json_silent(self):
        environ = make_environ(content_type="application/json", data=b"not-json")
        req = Request(environ)
        result = req.get_json(silent=True)
        assert result is None

    def test_get_json_cache_false_invalid_silent(self):
        environ = make_environ(content_type="application/json", data=b"not-json")
        req = Request(environ)
        result = req.get_json(silent=True, cache=False)
        assert result is None

    def test_get_json_cache_false_invalid_not_silent(self):
        environ = make_environ(content_type="application/json", data=b"not-json")
        req = Request(environ)
        with pytest.raises(BadRequest):
            req.get_json(silent=False, cache=False)

    def test_get_json_uses_cache(self):
        data = json.dumps({"x": 1}).encode()
        environ = make_environ(content_type="application/json", data=data)
        req = Request(environ)
        req._cached_json = ({"x": 1}, {"x": 1})
        result = req.get_json(silent=False)
        assert result == {"x": 1}


class TestOnJsonLoadingFailed:
    def test_on_json_loading_failed_no_exception(self):
        environ = make_environ()
        req = Request(environ)
        with pytest.raises(UnsupportedMediaType):
            req.on_json_loading_failed(None)

    def test_on_json_loading_failed_with_exception(self):
        environ = make_environ()
        req = Request(environ)
        with pytest.raises(BadRequest, match="Failed to decode JSON object"):
            req.on_json_loading_failed(ValueError("bad json"))
