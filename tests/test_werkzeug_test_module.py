"""Tests for werkzeug.test module"""
from __future__ import annotations

import io
from io import BytesIO

import pytest

from werkzeug.datastructures import FileMultiDict, Headers, MultiDict
from werkzeug.test import (
    Client,
    Cookie,
    EnvironBuilder,
    create_environ,
    encode_multipart,
    run_wsgi_app,
    stream_encode_multipart,
)
from werkzeug.test import _iter_data
from werkzeug.wrappers import Request, Response


# ---------------------------------------------------------------------------
# Simple WSGI apps for testing
# ---------------------------------------------------------------------------

def simple_app(environ, start_response):
    start_response("200 OK", [("Content-Type", "text/plain")])
    return [b"Hello World"]


def redirect_app(environ, start_response):
    start_response("302 Found", [("Location", "http://localhost/target")])
    return [b""]


def target_app(environ, start_response):
    start_response("200 OK", [("Content-Type", "text/plain")])
    return [b"target"]


def cookie_app(environ, start_response):
    start_response(
        "200 OK",
        [
            ("Content-Type", "text/plain"),
            ("Set-Cookie", "session=abc; Path=/; Domain=localhost"),
        ],
    )
    return [b"OK"]


def post_redirect_app(environ, start_response):
    if environ["REQUEST_METHOD"] == "POST":
        start_response("302 Found", [("Location", "http://localhost/")])
        return [b""]
    start_response("200 OK", [("Content-Type", "text/plain")])
    return [b"GET OK"]


# ---------------------------------------------------------------------------
# stream_encode_multipart / write_binary
# ---------------------------------------------------------------------------

def test_stream_encode_multipart_simple_string():
    stream, length, boundary = stream_encode_multipart({"key": "value"})
    content = stream.read()
    assert b"key" in content
    assert b"value" in content
    assert length == len(content)


def test_stream_encode_multipart_no_tempfile():
    stream, length, boundary = stream_encode_multipart(
        {"key": "value"}, use_tempfile=False
    )
    content = stream.read()
    assert b"key" in content
    assert b"value" in content


def test_stream_encode_multipart_custom_boundary():
    stream, length, boundary = stream_encode_multipart(
        {"field": "data"}, boundary="myboundary"
    )
    assert boundary == "myboundary"
    content = stream.read()
    assert b"myboundary" in content


def test_stream_encode_multipart_with_file():
    file_data = BytesIO(b"file contents")
    # Attach attributes expected by the encoder
    file_data.filename = "test.txt"
    file_data.content_type = "text/plain"
    file_data.headers = Headers()
    stream, length, boundary = stream_encode_multipart({"upload": file_data})
    content = stream.read()
    assert b"file contents" in content


def test_stream_encode_multipart_numeric_value():
    stream, length, boundary = stream_encode_multipart({"count": 42})
    content = stream.read()
    assert b"42" in content


def test_stream_encode_multipart_over_threshold():
    # Exceed threshold to trigger on-disk temp file path
    large_value = "x" * 600
    stream, length, boundary = stream_encode_multipart(
        {"big": large_value}, use_tempfile=True, threshold=100
    )
    try:
        content = stream.read()
        assert large_value.encode() in content
    finally:
        stream.close()


# ---------------------------------------------------------------------------
# encode_multipart
# ---------------------------------------------------------------------------

def test_encode_multipart_returns_boundary_and_bytes():
    boundary, data = encode_multipart({"name": "Alice"})
    assert isinstance(boundary, str)
    assert isinstance(data, bytes)
    assert b"Alice" in data


def test_encode_multipart_custom_boundary():
    boundary, data = encode_multipart({"k": "v"}, boundary="testboundary")
    assert boundary == "testboundary"


# ---------------------------------------------------------------------------
# _iter_data
# ---------------------------------------------------------------------------

def test_iter_data_plain_dict():
    data = {"a": "1", "b": "2"}
    result = list(_iter_data(data))
    assert ("a", "1") in result
    assert ("b", "2") in result


def test_iter_data_list_values():
    data = {"items": ["x", "y", "z"]}
    result = list(_iter_data(data))
    assert result == [("items", "x"), ("items", "y"), ("items", "z")]


def test_iter_data_multidict():
    md = MultiDict([("key", "v1"), ("key", "v2")])
    result = list(_iter_data(md))
    assert ("key", "v1") in result
    assert ("key", "v2") in result


def test_iter_data_non_list_value():
    data = {"num": 99}
    result = list(_iter_data(data))
    assert result == [("num", 99)]


# ---------------------------------------------------------------------------
# EnvironBuilder.__init__
# ---------------------------------------------------------------------------

def test_environ_builder_defaults():
    builder = EnvironBuilder()
    assert builder.path == "/"
    assert builder.method == "GET"


def test_environ_builder_with_query_string_in_path():
    builder = EnvironBuilder("/search?q=hello")
    assert builder.query_string == "q=hello"


def test_environ_builder_query_string_conflict():
    with pytest.raises(ValueError, match="Query string"):
        EnvironBuilder("/path?foo=bar", query_string="baz=1")


def test_environ_builder_with_dict_query_string():
    builder = EnvironBuilder("/", query_string={"page": "2"})
    assert "page=2" in builder.query_string


def test_environ_builder_with_headers():
    builder = EnvironBuilder("/", headers=[("X-Custom", "val")])
    assert builder.headers.get("X-Custom") == "val"


def test_environ_builder_with_content_type():
    builder = EnvironBuilder("/", content_type="application/json")
    assert builder.content_type == "application/json"


def test_environ_builder_with_bytes_data():
    builder = EnvironBuilder("/", data=b"raw bytes", method="POST")
    assert builder.input_stream is not None


def test_environ_builder_with_string_data():
    builder = EnvironBuilder("/", data="some text", method="POST")
    assert builder.input_stream is not None


def test_environ_builder_with_io_data():
    buf = BytesIO(b"stream data")
    builder = EnvironBuilder("/", data=buf, method="POST")
    assert builder.input_stream is not None


def test_environ_builder_with_json():
    builder = EnvironBuilder("/", json={"key": "value"}, method="POST")
    assert builder.content_type == "application/json"


def test_environ_builder_json_and_data_conflict():
    with pytest.raises(TypeError, match="json and data"):
        EnvironBuilder("/", json={"k": "v"}, data=b"raw", method="POST")


def test_environ_builder_input_stream_and_data_conflict():
    with pytest.raises(TypeError, match="input stream and data"):
        EnvironBuilder("/", input_stream=BytesIO(b"x"), data=b"y", method="POST")


def test_environ_builder_with_auth_tuple():
    builder = EnvironBuilder("/", auth=("user", "pass"))
    assert builder.headers.get("Authorization") is not None


def test_environ_builder_with_multidict_data():
    data = MultiDict([("a", "1"), ("b", "2")])
    builder = EnvironBuilder("/", data=data, method="POST")
    assert builder.form.get("a") == "1"


def test_environ_builder_with_mimetype():
    builder = EnvironBuilder("/", mimetype="application/json")
    assert builder.mimetype == "application/json"


def test_environ_builder_with_base_url():
    builder = EnvironBuilder("/path", base_url="http://example.com/")
    assert builder.host == "example.com"


def test_environ_builder_query_string_str():
    builder = EnvironBuilder("/", query_string="foo=bar")
    assert builder.query_string == "foo=bar"


def test_environ_builder_with_dict_form_data():
    builder = EnvironBuilder("/", data={"field": "value"}, method="POST")
    assert builder.form["field"] == "value"


def test_environ_builder_with_file_in_data():
    buf = BytesIO(b"file content")
    builder = EnvironBuilder("/", data={"file": (buf, "test.txt")}, method="POST")
    assert builder.files.get("file") is not None


# ---------------------------------------------------------------------------
# EnvironBuilder.from_environ
# ---------------------------------------------------------------------------

def test_environ_builder_from_environ():
    environ = create_environ("/test?q=1", base_url="http://localhost/")
    builder = EnvironBuilder.from_environ(environ)
    assert builder.path == "/test"
    assert builder.query_string == "q=1"


# ---------------------------------------------------------------------------
# EnvironBuilder._add_file_from_data
# ---------------------------------------------------------------------------

def test_add_file_from_data_tuple():
    builder = EnvironBuilder()
    buf = BytesIO(b"data")
    builder._add_file_from_data("f", (buf, "name.txt"))
    assert builder.files.get("f") is not None


def test_add_file_from_data_stream():
    builder = EnvironBuilder()
    buf = BytesIO(b"data")
    builder._add_file_from_data("f", buf)
    assert builder.files.get("f") is not None


# ---------------------------------------------------------------------------
# EnvironBuilder._make_base_url
# ---------------------------------------------------------------------------

def test_make_base_url():
    result = EnvironBuilder._make_base_url("http", "localhost", "")
    assert result == "http://localhost/"


def test_make_base_url_with_script_root():
    result = EnvironBuilder._make_base_url("https", "example.com", "/app")
    assert result == "https://example.com/app/"


# ---------------------------------------------------------------------------
# EnvironBuilder.base_url
# ---------------------------------------------------------------------------

def test_base_url_getter():
    builder = EnvironBuilder("/")
    url = builder.base_url
    assert url.startswith("http://")


def test_base_url_setter_none():
    builder = EnvironBuilder("/", base_url="https://example.com/")
    builder.base_url = None
    assert builder.host == "localhost"
    assert builder.url_scheme == "http"


def test_base_url_setter_with_value():
    builder = EnvironBuilder("/")
    builder.base_url = "https://example.com/app/"
    assert builder.url_scheme == "https"
    assert builder.host == "example.com"


def test_base_url_setter_with_query_raises():
    builder = EnvironBuilder("/")
    with pytest.raises(ValueError, match="query string"):
        builder.base_url = "http://localhost/?q=1"


# ---------------------------------------------------------------------------
# EnvironBuilder.content_type
# ---------------------------------------------------------------------------

def test_content_type_getter_none():
    builder = EnvironBuilder("/")
    assert builder.content_type is None


def test_content_type_with_form():
    builder = EnvironBuilder("/", data={"field": "val"}, method="POST")
    assert builder.content_type == "application/x-www-form-urlencoded"


def test_content_type_setter():
    builder = EnvironBuilder("/")
    builder.content_type = "text/html"
    assert builder.content_type == "text/html"


def test_content_type_setter_none():
    builder = EnvironBuilder("/", content_type="text/plain")
    builder.content_type = None
    assert builder.headers.get("Content-Type") is None


# ---------------------------------------------------------------------------
# EnvironBuilder.mimetype
# ---------------------------------------------------------------------------

def test_mimetype_getter():
    builder = EnvironBuilder("/", content_type="text/html; charset=utf-8")
    assert builder.mimetype == "text/html"


def test_mimetype_setter():
    builder = EnvironBuilder("/")
    builder.mimetype = "application/json"
    assert "application/json" in builder.content_type


# ---------------------------------------------------------------------------
# EnvironBuilder.mimetype_params
# ---------------------------------------------------------------------------

def test_mimetype_params():
    builder = EnvironBuilder("/", content_type="text/html; charset=utf-8")
    params = builder.mimetype_params
    assert params.get("charset") == "utf-8"


def test_mimetype_params_update():
    builder = EnvironBuilder("/", content_type="text/html; charset=utf-8")
    params = builder.mimetype_params
    params["charset"] = "latin-1"
    assert "latin-1" in builder.content_type


# ---------------------------------------------------------------------------
# EnvironBuilder.content_length
# ---------------------------------------------------------------------------

def test_content_length_getter_none():
    builder = EnvironBuilder("/")
    assert builder.content_length is None


def test_content_length_setter():
    builder = EnvironBuilder("/")
    builder.content_length = 100
    assert builder.content_length == 100


def test_content_length_setter_none():
    builder = EnvironBuilder("/", content_length=50)
    builder.content_length = None
    assert builder.content_length is None


# ---------------------------------------------------------------------------
# EnvironBuilder.form
# ---------------------------------------------------------------------------

def test_form_getter():
    builder = EnvironBuilder("/", data={"a": "1"}, method="POST")
    assert builder.form["a"] == "1"


def test_form_setter():
    builder = EnvironBuilder("/")
    builder.form = MultiDict([("x", "y")])
    assert builder.form["x"] == "y"


def test_form_raises_with_input_stream():
    builder = EnvironBuilder("/", input_stream=BytesIO(b"raw"))
    with pytest.raises(AttributeError):
        _ = builder.form


# ---------------------------------------------------------------------------
# EnvironBuilder.files
# ---------------------------------------------------------------------------

def test_files_getter():
    builder = EnvironBuilder("/")
    files = builder.files
    assert isinstance(files, FileMultiDict)


def test_files_setter():
    builder = EnvironBuilder("/")
    fmd = FileMultiDict()
    builder.files = fmd
    assert builder.files is fmd


def test_files_raises_with_input_stream():
    builder = EnvironBuilder("/", input_stream=BytesIO(b"raw"))
    with pytest.raises(AttributeError):
        _ = builder.files


# ---------------------------------------------------------------------------
# EnvironBuilder.input_stream
# ---------------------------------------------------------------------------

def test_input_stream_setter():
    builder = EnvironBuilder("/", data={"a": "1"}, method="POST")
    stream = BytesIO(b"new stream")
    builder.input_stream = stream
    assert builder.input_stream is stream


def test_input_stream_setter_none():
    builder = EnvironBuilder("/", input_stream=BytesIO(b"x"))
    builder.input_stream = None
    assert builder.input_stream is None


# ---------------------------------------------------------------------------
# EnvironBuilder.query_string
# ---------------------------------------------------------------------------

def test_query_string_getter_from_args():
    builder = EnvironBuilder("/", query_string={"key": "val"})
    qs = builder.query_string
    assert "key=val" in qs


def test_query_string_setter():
    builder = EnvironBuilder("/")
    builder.query_string = "foo=bar"
    assert builder.query_string == "foo=bar"


def test_query_string_empty():
    builder = EnvironBuilder("/")
    assert builder.query_string == ""


# ---------------------------------------------------------------------------
# EnvironBuilder.args
# ---------------------------------------------------------------------------

def test_args_getter():
    builder = EnvironBuilder("/", query_string={"page": "1"})
    assert builder.args["page"] == "1"


def test_args_setter():
    builder = EnvironBuilder("/")
    builder.args = MultiDict([("a", "b")])
    assert builder.args["a"] == "b"


def test_args_raises_when_query_string_set():
    builder = EnvironBuilder("/", query_string="raw=string")
    with pytest.raises(AttributeError):
        _ = builder.args


# ---------------------------------------------------------------------------
# EnvironBuilder.server_name
# ---------------------------------------------------------------------------

def test_server_name():
    builder = EnvironBuilder("/", base_url="http://example.com/")
    assert builder.server_name == "example.com"


def test_server_name_with_port():
    builder = EnvironBuilder("/", base_url="http://example.com:8080/")
    assert builder.server_name == "example.com"


# ---------------------------------------------------------------------------
# EnvironBuilder.server_port
# ---------------------------------------------------------------------------

def test_server_port_default_http():
    builder = EnvironBuilder("/")
    assert builder.server_port == 80


def test_server_port_https():
    builder = EnvironBuilder("/", base_url="https://example.com/")
    assert builder.server_port == 443


def test_server_port_explicit():
    builder = EnvironBuilder("/", base_url="http://example.com:9090/")
    assert builder.server_port == 9090


def test_server_port_invalid_port_string():
    builder = EnvironBuilder("/")
    builder.host = "localhost:notanumber"
    # Falls back to scheme-based default
    assert builder.server_port == 80


# ---------------------------------------------------------------------------
# EnvironBuilder.__del__, __enter__, __exit__, close
# ---------------------------------------------------------------------------

def test_environ_builder_context_manager():
    with EnvironBuilder("/") as builder:
        environ = builder.get_environ()
    assert "REQUEST_METHOD" in environ


def test_environ_builder_close():
    builder = EnvironBuilder("/")
    builder.close()  # Should not raise


def test_environ_builder_del():
    builder = EnvironBuilder("/")
    builder.__del__()  # Should not raise


# ---------------------------------------------------------------------------
# EnvironBuilder.get_environ
# ---------------------------------------------------------------------------

def test_get_environ_basic():
    builder = EnvironBuilder("/test", method="GET")
    environ = builder.get_environ()
    assert environ["REQUEST_METHOD"] == "GET"
    assert environ["PATH_INFO"] == "/test"


def test_get_environ_with_form():
    builder = EnvironBuilder("/", data={"a": "1"}, method="POST")
    environ = builder.get_environ()
    assert environ["CONTENT_TYPE"] == "application/x-www-form-urlencoded"


def test_get_environ_with_files():
    buf = BytesIO(b"file content")
    builder = EnvironBuilder("/", data={"file": (buf, "f.txt")}, method="POST")
    environ = builder.get_environ()
    assert "multipart/form-data" in environ["CONTENT_TYPE"]


def test_get_environ_with_input_stream():
    buf = BytesIO(b"stream data")
    builder = EnvironBuilder("/", input_stream=buf, method="POST")
    environ = builder.get_environ()
    assert environ["wsgi.input"] is buf


def test_get_environ_with_environ_base():
    builder = EnvironBuilder("/", environ_base={"CUSTOM_KEY": "custom_val"})
    environ = builder.get_environ()
    assert environ["CUSTOM_KEY"] == "custom_val"


def test_get_environ_with_environ_overrides():
    builder = EnvironBuilder("/", environ_overrides={"SERVER_NAME": "override"})
    environ = builder.get_environ()
    assert environ["SERVER_NAME"] == "override"


def test_get_environ_with_query_string():
    builder = EnvironBuilder("/search", query_string={"q": "python"})
    environ = builder.get_environ()
    assert "q=python" in environ["QUERY_STRING"]


# ---------------------------------------------------------------------------
# EnvironBuilder.get_request
# ---------------------------------------------------------------------------

def test_get_request():
    builder = EnvironBuilder("/test")
    request = builder.get_request()
    assert isinstance(request, Request)
    assert request.path == "/test"


def test_get_request_custom_class():
    builder = EnvironBuilder("/")
    request = builder.get_request(cls=Request)
    assert isinstance(request, Request)


# ---------------------------------------------------------------------------
# create_environ
# ---------------------------------------------------------------------------

def test_create_environ():
    environ = create_environ("/foo", base_url="http://localhost/")
    assert environ["PATH_INFO"] == "/foo"
    assert environ["SERVER_NAME"] == "localhost"


def test_create_environ_with_method():
    environ = create_environ("/bar", method="POST")
    assert environ["REQUEST_METHOD"] == "POST"


# ---------------------------------------------------------------------------
# run_wsgi_app
# ---------------------------------------------------------------------------

def test_run_wsgi_app():
    environ = create_environ("/")
    app_iter, status, headers = run_wsgi_app(simple_app, environ)
    assert status == "200 OK"
    assert b"Hello World" in b"".join(app_iter)


def test_run_wsgi_app_buffered():
    environ = create_environ("/")
    app_iter, status, headers = run_wsgi_app(simple_app, environ, buffered=True)
    assert status == "200 OK"
    assert isinstance(app_iter, list)


def test_run_wsgi_app_with_write_callable():
    """Test app using the write callable."""

    def write_app(environ, start_response):
        write = start_response("200 OK", [("Content-Type", "text/plain")])
        write(b"written")
        return []

    environ = create_environ("/")
    app_iter, status, headers = run_wsgi_app(write_app, environ, buffered=True)
    assert status == "200 OK"


def test_run_wsgi_app_with_exc_info_raises():
    """Test that start_response re-raises exc_info when provided."""
    import sys

    try:
        raise ValueError("wsgi exc_info error")
    except ValueError:
        captured_exc_info = sys.exc_info()

    def exc_info_app(environ, start_response):
        start_response("500 Internal Server Error", [("Content-Type", "text/plain")], captured_exc_info)
        return [b"error"]

    environ = create_environ("/")
    with pytest.raises(ValueError, match="wsgi exc_info error"):
        run_wsgi_app(exc_info_app, environ)


def test_run_wsgi_app_buffered_calls_close():
    """Test that close() is called on the app iterator when buffered=True."""
    close_called = []

    class CloseableApp:
        def __iter__(self):
            yield b"hello"

        def close(self):
            close_called.append(True)

    def closeable_app(environ, start_response):
        start_response("200 OK", [("Content-Type", "text/plain")])
        return CloseableApp()

    environ = create_environ("/")
    app_iter, status, headers = run_wsgi_app(closeable_app, environ, buffered=True)
    assert status == "200 OK"
    assert close_called, "close() should have been called during buffered iteration"


def test_run_wsgi_app_unbuffered_wraps_close():
    """Test that app_iter is wrapped with ClosingIterator when close_func exists and buffer is non-empty."""
    from werkzeug.wsgi import ClosingIterator

    close_called = []

    class CloseableApp:
        def __iter__(self):
            yield b"chunk1"
            yield b"chunk2"

        def close(self):
            close_called.append(True)

    def closeable_app(environ, start_response):
        start_response("200 OK", [("Content-Type", "text/plain")])
        return CloseableApp()

    environ = create_environ("/")
    app_iter, status, headers = run_wsgi_app(closeable_app, environ, buffered=False)
    assert status == "200 OK"
    assert isinstance(app_iter, ClosingIterator)
    # Consuming the iterator and closing should trigger close_func
    list(app_iter)
    if hasattr(app_iter, "close"):
        app_iter.close()
    assert close_called, "close() should be called via ClosingIterator"


# ---------------------------------------------------------------------------
# Client.__init__
# ---------------------------------------------------------------------------

def test_client_init_default():
    client = Client(simple_app)
    assert client.application is simple_app


def test_client_init_no_cookies():
    client = Client(simple_app, use_cookies=False)
    assert client._cookies is None


def test_client_init_custom_response_wrapper():
    class MyResponse(Response):
        pass

    client = Client(simple_app, response_wrapper=MyResponse)
    # MyResponse is not a subclass of TestResponse, so a combined class is created
    assert issubclass(client.response_wrapper, Response)


def test_client_repr():
    client = Client(simple_app)
    repr_str = repr(client)
    assert "Client" in repr_str


# ---------------------------------------------------------------------------
# Client.get_cookie
# ---------------------------------------------------------------------------

def test_client_get_cookie_none():
    client = Client(simple_app)
    result = client.get_cookie("missing")
    assert result is None


def test_client_get_cookie_disabled():
    client = Client(simple_app, use_cookies=False)
    with pytest.raises(TypeError, match="Cookies are disabled"):
        client.get_cookie("key")


def test_client_get_cookie_after_set():
    client = Client(simple_app)
    client.set_cookie("session", "abc")
    cookie = client.get_cookie("session")
    assert cookie is not None
    assert cookie.decoded_value == "abc"


# ---------------------------------------------------------------------------
# Client.set_cookie
# ---------------------------------------------------------------------------

def test_client_set_cookie():
    client = Client(simple_app)
    client.set_cookie("key", "value")
    assert client.get_cookie("key") is not None


def test_client_set_cookie_disabled():
    client = Client(simple_app, use_cookies=False)
    with pytest.raises(TypeError, match="Cookies are disabled"):
        client.set_cookie("k", "v")


def test_client_set_cookie_then_delete_via_max_age_0():
    client = Client(simple_app)
    client.set_cookie("temp", "val")
    assert client.get_cookie("temp") is not None
    # Setting with max_age=0 should delete the cookie
    client.set_cookie("temp", "val", max_age=0)
    assert client.get_cookie("temp") is None


# ---------------------------------------------------------------------------
# Client.delete_cookie
# ---------------------------------------------------------------------------

def test_client_delete_cookie():
    client = Client(simple_app)
    client.set_cookie("session", "abc")
    client.delete_cookie("session")
    assert client.get_cookie("session") is None


def test_client_delete_cookie_nonexistent():
    client = Client(simple_app)
    client.delete_cookie("nonexistent")  # Should not raise


def test_client_delete_cookie_disabled():
    client = Client(simple_app, use_cookies=False)
    with pytest.raises(TypeError, match="Cookies are disabled"):
        client.delete_cookie("k")


# ---------------------------------------------------------------------------
# Client HTTP methods
# ---------------------------------------------------------------------------

def test_client_get():
    client = Client(simple_app)
    response = client.get("/")
    assert response.status_code == 200


def test_client_post():
    client = Client(simple_app)
    response = client.post("/")
    assert response.status_code == 200


def test_client_put():
    client = Client(simple_app)
    response = client.put("/")
    assert response.status_code == 200


def test_client_delete():
    client = Client(simple_app)
    response = client.delete("/")
    assert response.status_code == 200


def test_client_patch():
    client = Client(simple_app)
    response = client.patch("/")
    assert response.status_code == 200


def test_client_options():
    client = Client(simple_app)
    response = client.options("/")
    assert response.status_code == 200


def test_client_head():
    client = Client(simple_app)
    response = client.head("/")
    assert response.status_code == 200


def test_client_trace():
    client = Client(simple_app)
    response = client.trace("/")
    assert response.status_code == 200


# ---------------------------------------------------------------------------
# Client.open
# ---------------------------------------------------------------------------

def test_client_open_with_environ_builder():
    client = Client(simple_app)
    builder = EnvironBuilder("/")
    response = client.open(builder)
    assert response.status_code == 200


def test_client_open_with_environ_dict():
    client = Client(simple_app)
    environ = create_environ("/")
    response = client.open(environ)
    assert response.status_code == 200


def test_client_open_with_request_object():
    client = Client(simple_app)
    request = Request(create_environ("/"))
    response = client.open(request)
    assert response.status_code == 200


def test_client_open_follow_redirects():
    def redirect_then_ok(environ, start_response):
        if environ["PATH_INFO"] == "/":
            start_response("302 Found", [("Location", "http://localhost/done")])
            return [b""]
        start_response("200 OK", [("Content-Type", "text/plain")])
        return [b"Done"]

    client = Client(redirect_then_ok)
    response = client.open("/", follow_redirects=True)
    assert response.status_code == 200
    assert len(response.history) == 1


def test_client_open_redirect_loop_detection():
    def loop_app(environ, start_response):
        start_response("302 Found", [("Location", "http://localhost/")])
        return [b""]

    client = Client(loop_app)
    from werkzeug.test import ClientRedirectError

    with pytest.raises(ClientRedirectError):
        client.open("/", follow_redirects=True)


# ---------------------------------------------------------------------------
# Client cookie integration
# ---------------------------------------------------------------------------

def test_client_cookies_sent_in_requests():
    def echo_cookie_app(environ, start_response):
        cookie_header = environ.get("HTTP_COOKIE", "")
        start_response("200 OK", [("Content-Type", "text/plain")])
        return [cookie_header.encode()]

    client = Client(echo_cookie_app)
    client.set_cookie("mykey", "myvalue")
    response = client.get("/")
    assert b"mykey=myvalue" in response.data


def test_client_cookies_from_response():
    client = Client(cookie_app)
    response = client.get("/")
    assert response.status_code == 200
    assert client.get_cookie("session") is not None


# ---------------------------------------------------------------------------
# TestResponse
# ---------------------------------------------------------------------------

def test_test_response_text():
    client = Client(simple_app)
    response = client.get("/")
    assert response.text == "Hello World"


def test_test_response_request():
    client = Client(simple_app)
    response = client.get("/")
    assert response.request is not None
    assert response.request.path == "/"


def test_test_response_history():
    def redirect_chain(environ, start_response):
        if environ["PATH_INFO"] == "/":
            start_response("302 Found", [("Location", "http://localhost/end")])
            return [b""]
        start_response("200 OK", [("Content-Type", "text/plain")])
        return [b"End"]

    client = Client(redirect_chain)
    response = client.open("/", follow_redirects=True)
    assert isinstance(response.history, tuple)
    assert len(response.history) == 1


# ---------------------------------------------------------------------------
# Cookie
# ---------------------------------------------------------------------------

def test_cookie_from_response_header():
    cookie = Cookie._from_response_header(
        "localhost", "/", "session=abc; Path=/; HttpOnly"
    )
    assert cookie.decoded_key == "session"
    assert cookie.decoded_value == "abc"
    assert cookie.http_only is True
    assert cookie.domain == "localhost"


def test_cookie_from_response_header_with_domain():
    cookie = Cookie._from_response_header(
        "localhost", "/", "key=val; Path=/; Domain=example.com"
    )
    assert cookie.domain == "example.com"
    assert cookie.origin_only is False


def test_cookie_from_response_header_max_age():
    cookie = Cookie._from_response_header(
        "localhost", "/", "k=v; Max-Age=3600"
    )
    assert cookie.max_age == 3600


def test_cookie_to_request_header():
    cookie = Cookie._from_response_header("localhost", "/", "session=abc; Path=/")
    assert cookie._to_request_header() == "session=abc"


def test_cookie_storage_key():
    cookie = Cookie._from_response_header("localhost", "/", "key=value; Path=/api")
    key = cookie._storage_key
    assert key[2] == "key"
    assert key[1] == "/api"


def test_cookie_should_delete_max_age_zero():
    cookie = Cookie._from_response_header("localhost", "/", "k=v; Max-Age=0")
    assert cookie._should_delete is True


def test_cookie_should_delete_false():
    cookie = Cookie._from_response_header("localhost", "/", "k=v; Max-Age=3600")
    assert cookie._should_delete is False


def test_cookie_matches_request_exact_domain():
    cookie = Cookie._from_response_header("localhost", "/", "k=v; Path=/")
    assert cookie._matches_request("localhost", "/") is True


def test_cookie_matches_request_wrong_domain():
    cookie = Cookie._from_response_header("localhost", "/", "k=v; Path=/")
    assert cookie._matches_request("other.com", "/") is False


def test_cookie_matches_request_subdomain():
    cookie = Cookie._from_response_header(
        "example.com", "/", "k=v; Path=/; Domain=example.com"
    )
    assert cookie._matches_request("sub.example.com", "/") is True


def test_cookie_matches_request_path_prefix():
    cookie = Cookie._from_response_header("localhost", "/api", "k=v; Path=/api")
    assert cookie._matches_request("localhost", "/api/users") is True


def test_cookie_matches_request_wrong_path():
    cookie = Cookie._from_response_header("localhost", "/", "k=v; Path=/admin")
    assert cookie._matches_request("localhost", "/users") is False


# ---------------------------------------------------------------------------
# Client.resolve_redirect (uncovered branches)
# ---------------------------------------------------------------------------

def local_redirect_app(environ, start_response):
    """Returns a 302 with a relative (host-less) Location header."""
    if environ["PATH_INFO"] == "/":
        start_response("302 Found", [("Location", "/target")])
        return [b""]
    start_response("200 OK", [("Content-Type", "text/plain")])
    return [b"local target"]


def subdomain_redirect_app(environ, start_response):
    """Redirects to a subdomain."""
    start_response("302 Found", [("Location", "http://sub.localhost/target")])
    return [b""]


def external_redirect_app(environ, start_response):
    """Redirects to a completely different host."""
    start_response("302 Found", [("Location", "http://example.com/target")])
    return [b""]


def script_root_redirect_app(environ, start_response):
    """Redirects to a path outside the script root."""
    if environ["PATH_INFO"] == "/page":
        start_response("302 Found", [("Location", "http://localhost/other")])
        return [b""]
    start_response("200 OK", [("Content-Type", "text/plain")])
    return [b"other"]


def post_301_redirect_app(environ, start_response):
    """Redirects a POST with 301 so the client should switch to GET."""
    if environ["REQUEST_METHOD"] == "POST":
        start_response("301 Moved Permanently", [("Location", "http://localhost/target")])
        return [b""]
    start_response("200 OK", [("Content-Type", "text/plain")])
    return [b"GET target"]


def post_302_redirect_app(environ, start_response):
    """Redirects a POST with 302 so the client should switch to GET."""
    if environ["REQUEST_METHOD"] == "POST":
        start_response("302 Found", [("Location", "http://localhost/target")])
        return [b""]
    start_response("200 OK", [("Content-Type", "text/plain")])
    return [b"GET target"]


def put_303_redirect_app(environ, start_response):
    """Redirects a PUT with 303 so the client should switch to GET."""
    if environ["REQUEST_METHOD"] == "PUT":
        start_response("303 See Other", [("Location", "http://localhost/target")])
        return [b""]
    start_response("200 OK", [("Content-Type", "text/plain")])
    return [b"GET response"]


def test_resolve_redirect_local_no_host():
    """Line 1020: local redirect with no host in Location uses request host."""
    client = Client(local_redirect_app)
    response = client.open("/", follow_redirects=True)
    assert response.status_code == 200
    assert response.data == b"local target"


def test_resolve_redirect_subdomain_not_allowed():
    """Lines 1024-1026: subdomain redirect raises when allow_subdomain_redirects=False."""
    client = Client(subdomain_redirect_app, allow_subdomain_redirects=False)
    with pytest.raises(RuntimeError, match="subdomain redirects is not enabled"):
        client.open("/", follow_redirects=True)


def test_resolve_redirect_subdomain_allowed():
    """Line 1024-1025: subdomain redirect succeeds when allow_subdomain_redirects=True."""
    def subdomain_ok_app(environ, start_response):
        if environ["HTTP_HOST"] == "localhost" and environ["PATH_INFO"] == "/":
            start_response("302 Found", [("Location", "http://sub.localhost/done")])
            return [b""]
        start_response("200 OK", [("Content-Type", "text/plain")])
        return [b"subdomain ok"]

    client = Client(subdomain_ok_app, allow_subdomain_redirects=True)
    response = client.open("/", follow_redirects=True)
    assert response.status_code == 200
    assert response.data == b"subdomain ok"


def test_resolve_redirect_external_raises():
    """Line 1028: redirect to a completely different host raises RuntimeError."""
    client = Client(external_redirect_app)
    with pytest.raises(RuntimeError, match="external redirects is not supported"):
        client.open("/", follow_redirects=True)


def test_resolve_redirect_path_not_under_script_root():
    """Lines 1039-1040: redirect to a path outside the script root clears the root."""
    client = Client(script_root_redirect_app)
    # Make a request with script_root=/app so that /other is not under it
    builder = EnvironBuilder("/page", base_url="http://localhost/app/")
    response = client.open(builder, follow_redirects=True)
    assert response.status_code == 200
    assert response.data == b"other"


def test_resolve_redirect_301_post_switches_to_get():
    """Lines 1047-1058: 301 response to a POST switches the method to GET."""
    client = Client(post_301_redirect_app)
    response = client.post("/", data={"key": "value"}, follow_redirects=True)
    assert response.status_code == 200
    assert response.data == b"GET target"


def test_resolve_redirect_302_post_switches_to_get():
    """Lines 1047-1058: 302 response to a POST switches the method to GET."""
    client = Client(post_302_redirect_app)
    response = client.post("/", data={"key": "value"}, follow_redirects=True)
    assert response.status_code == 200
    assert response.data == b"GET target"


def test_resolve_redirect_303_put_switches_to_get():
    """Lines 1047-1058: 303 response to a PUT switches the method to GET."""
    client = Client(put_303_redirect_app)
    response = client.put("/", follow_redirects=True)
    assert response.status_code == 200
    assert response.data == b"GET response"


def test_resolve_redirect_301_post_clears_content_headers():
    """Lines 1052-1058: 301 POST redirect clears content-related headers."""
    received_headers = {}

    def inspect_app(environ, start_response):
        if environ["REQUEST_METHOD"] == "POST":
            start_response("301 Moved Permanently", [("Location", "http://localhost/target")])
            return [b""]
        received_headers["content_type"] = environ.get("CONTENT_TYPE", "")
        received_headers["content_length"] = environ.get("CONTENT_LENGTH", "")
        start_response("200 OK", [("Content-Type", "text/plain")])
        return [b"ok"]

    client = Client(inspect_app)
    client.post(
        "/",
        data={"field": "val"},
        headers={"Content-Encoding": "identity", "Transfer-Encoding": "chunked"},
        follow_redirects=True,
    )
    assert received_headers.get("content_type", "") == ""
    assert received_headers.get("content_length", "") in ("", "0", None)
