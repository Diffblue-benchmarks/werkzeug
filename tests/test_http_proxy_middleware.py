"""Tests for werkzeug.middleware.http_proxy module."""
from __future__ import annotations

import io
from http import client
from unittest.mock import MagicMock

import pytest

from werkzeug.middleware.http_proxy import ProxyMiddleware


def simple_app(environ, start_response):
    start_response("200 OK", [("Content-Type", "text/plain")])
    return [b"hello"]


def make_environ(**kwargs):
    environ = {
        "REQUEST_METHOD": "GET",
        "PATH_INFO": "/api/resource",
        "QUERY_STRING": "",
        "HTTP_HOST": "localhost",
        "wsgi.input": io.BytesIO(b""),
        "wsgi.errors": io.BytesIO(),
        "SERVER_NAME": "localhost",
        "SERVER_PORT": "80",
        "wsgi.url_scheme": "http",
        "CONTENT_LENGTH": None,
    }
    environ.update(kwargs)
    return environ


def make_mock_response(status=200, reason="OK", headers=None, body=b"response body"):
    headers = headers or []
    resp = MagicMock()
    resp.status = status
    resp.reason = reason
    resp.getheaders.return_value = headers
    resp.read.side_effect = [body, b""]
    return resp


class TestProxyMiddlewareInit:
    def test_basic_initialization(self):
        middleware = ProxyMiddleware(simple_app, {"/api/": {"target": "http://localhost:5000/"}})

        assert middleware.app is simple_app
        assert middleware.chunk_size == 2 << 13
        assert middleware.timeout == 10

    def test_custom_chunk_size(self):
        middleware = ProxyMiddleware(simple_app, {}, chunk_size=1024)

        assert middleware.chunk_size == 1024

    def test_custom_timeout(self):
        middleware = ProxyMiddleware(simple_app, {}, timeout=5)

        assert middleware.timeout == 5

    def test_target_path_normalization_strips_slashes(self):
        middleware = ProxyMiddleware(simple_app, {"api": {"target": "http://localhost:5000/"}})

        assert "/api/" in middleware.targets

    def test_target_path_normalization_trailing_slash(self):
        middleware = ProxyMiddleware(simple_app, {"/api": {"target": "http://localhost:5000/"}})

        assert "/api/" in middleware.targets

    def test_set_defaults_remove_prefix(self):
        middleware = ProxyMiddleware(simple_app, {"/api/": {"target": "http://localhost:5000/"}})

        opts = middleware.targets["/api/"]
        assert opts["remove_prefix"] is False

    def test_set_defaults_host(self):
        middleware = ProxyMiddleware(simple_app, {"/api/": {"target": "http://localhost:5000/"}})

        opts = middleware.targets["/api/"]
        assert opts["host"] == "<auto>"

    def test_set_defaults_headers(self):
        middleware = ProxyMiddleware(simple_app, {"/api/": {"target": "http://localhost:5000/"}})

        opts = middleware.targets["/api/"]
        assert opts["headers"] == {}

    def test_set_defaults_ssl_context(self):
        middleware = ProxyMiddleware(simple_app, {"/api/": {"target": "http://localhost:5000/"}})

        opts = middleware.targets["/api/"]
        assert opts["ssl_context"] is None

    def test_custom_remove_prefix_preserved(self):
        middleware = ProxyMiddleware(simple_app, {
            "/api/": {"target": "http://localhost:5000/", "remove_prefix": True}
        })

        assert middleware.targets["/api/"]["remove_prefix"] is True

    def test_custom_host_preserved(self):
        middleware = ProxyMiddleware(simple_app, {
            "/api/": {"target": "http://localhost:5000/", "host": "example.com"}
        })

        assert middleware.targets["/api/"]["host"] == "example.com"

    def test_custom_headers_preserved(self):
        middleware = ProxyMiddleware(simple_app, {
            "/api/": {"target": "http://localhost:5000/", "headers": {"X-Custom": "val"}}
        })

        assert middleware.targets["/api/"]["headers"] == {"X-Custom": "val"}

    def test_multiple_targets(self):
        middleware = ProxyMiddleware(simple_app, {
            "/api/": {"target": "http://localhost:5000/"},
            "/static/": {"target": "http://localhost:5001/"},
        })

        assert "/api/" in middleware.targets
        assert "/static/" in middleware.targets


class TestProxyMiddlewareCall:
    def test_routes_to_app_when_no_match(self):
        called = []

        def my_app(environ, start_response):
            called.append(True)
            start_response("200 OK", [])
            return [b""]

        middleware = ProxyMiddleware(my_app, {"/api/": {"target": "http://localhost:5000/"}})
        environ = make_environ(PATH_INFO="/other/path")
        start_response = MagicMock()

        middleware(environ, start_response)

        assert called

    def test_routes_to_proxy_when_matching(self, mocker):
        middleware = ProxyMiddleware(simple_app, {"/api/": {"target": "http://localhost:5000/"}})
        mock_app = MagicMock(return_value=iter([b""]))
        proxy_to_mock = mocker.patch.object(middleware, "proxy_to", return_value=mock_app)

        environ = make_environ(PATH_INFO="/api/resource")
        start_response = MagicMock()

        middleware(environ, start_response)

        proxy_to_mock.assert_called_once()

    def test_routes_to_first_matching_prefix(self, mocker):
        middleware = ProxyMiddleware(simple_app, {
            "/api/": {"target": "http://localhost:5000/"},
            "/api/special/": {"target": "http://localhost:5001/"},
        })
        mock_app = MagicMock(return_value=iter([b""]))
        proxy_to_mock = mocker.patch.object(middleware, "proxy_to", return_value=mock_app)

        environ = make_environ(PATH_INFO="/api/resource")
        start_response = MagicMock()

        middleware(environ, start_response)

        proxy_to_mock.assert_called_once()

    def test_returns_result_from_app(self):
        middleware = ProxyMiddleware(simple_app, {})
        environ = make_environ(PATH_INFO="/other")
        start_response = MagicMock()

        result = middleware(environ, start_response)

        assert list(result) == [b"hello"]


class TestProxyMiddlewareProxyTo:
    def _make_con_mock(self, response=None):
        if response is None:
            response = make_mock_response()
        con = MagicMock()
        con.getresponse.return_value = response
        return con

    def test_http_connection_created(self, mocker):
        middleware = ProxyMiddleware(simple_app, {
            "/api/": {"target": "http://backend:8080/"}
        })
        con = self._make_con_mock()
        mock_http = mocker.patch("werkzeug.middleware.http_proxy.client.HTTPConnection", return_value=con)

        environ = make_environ(PATH_INFO="/api/resource")
        start_response = MagicMock()
        app = middleware.proxy_to(middleware.targets["/api/"], "/api/resource", "/api/")

        list(app(environ, start_response))

        mock_http.assert_called_once_with("backend", 8080, timeout=10)

    def test_http_connection_default_port(self, mocker):
        middleware = ProxyMiddleware(simple_app, {
            "/api/": {"target": "http://backend/"}
        })
        con = self._make_con_mock()
        mock_http = mocker.patch("werkzeug.middleware.http_proxy.client.HTTPConnection", return_value=con)

        environ = make_environ(PATH_INFO="/api/resource")
        start_response = MagicMock()
        app = middleware.proxy_to(middleware.targets["/api/"], "/api/resource", "/api/")

        list(app(environ, start_response))

        mock_http.assert_called_once_with("backend", 80, timeout=10)

    def test_https_connection_created(self, mocker):
        import ssl
        ssl_ctx = ssl.create_default_context()
        middleware = ProxyMiddleware(simple_app, {
            "/api/": {"target": "https://backend:8443/", "ssl_context": ssl_ctx}
        })
        con = self._make_con_mock()
        mock_https = mocker.patch("werkzeug.middleware.http_proxy.client.HTTPSConnection", return_value=con)

        environ = make_environ(PATH_INFO="/api/resource")
        start_response = MagicMock()
        app = middleware.proxy_to(middleware.targets["/api/"], "/api/resource", "/api/")

        list(app(environ, start_response))

        mock_https.assert_called_once_with("backend", 8443, timeout=10, context=ssl_ctx)

    def test_https_connection_default_port(self, mocker):
        middleware = ProxyMiddleware(simple_app, {
            "/api/": {"target": "https://backend/"}
        })
        con = self._make_con_mock()
        mock_https = mocker.patch("werkzeug.middleware.http_proxy.client.HTTPSConnection", return_value=con)

        environ = make_environ(PATH_INFO="/api/resource")
        start_response = MagicMock()
        app = middleware.proxy_to(middleware.targets["/api/"], "/api/resource", "/api/")

        list(app(environ, start_response))

        mock_https.assert_called_once_with("backend", 443, timeout=10, context=None)

    def test_invalid_scheme_raises_runtime_error(self, mocker):
        middleware = ProxyMiddleware(simple_app, {
            "/api/": {"target": "ftp://backend/"}
        })

        environ = make_environ(PATH_INFO="/api/resource")
        start_response = MagicMock()
        app = middleware.proxy_to(middleware.targets["/api/"], "/api/resource", "/api/")

        with pytest.raises(RuntimeError, match="ftp"):
            list(app(environ, start_response))

    def test_auto_host_header(self, mocker):
        middleware = ProxyMiddleware(simple_app, {
            "/api/": {"target": "http://backend:8080/", "host": "<auto>"}
        })
        con = self._make_con_mock()
        mocker.patch("werkzeug.middleware.http_proxy.client.HTTPConnection", return_value=con)

        environ = make_environ(PATH_INFO="/api/resource", HTTP_HOST="original-host")
        start_response = MagicMock()
        app = middleware.proxy_to(middleware.targets["/api/"], "/api/resource", "/api/")

        list(app(environ, start_response))

        putheader_calls = [str(c) for c in con.putheader.call_args_list]
        host_calls = [c for c in con.putheader.call_args_list if c.args[0] == "Host"]
        assert any("backend" in str(c) for c in host_calls)

    def test_none_host_uses_environ_host(self, mocker):
        middleware = ProxyMiddleware(simple_app, {
            "/api/": {"target": "http://backend:8080/", "host": None}
        })
        con = self._make_con_mock()
        mocker.patch("werkzeug.middleware.http_proxy.client.HTTPConnection", return_value=con)

        environ = make_environ(PATH_INFO="/api/resource", HTTP_HOST="original-host")
        start_response = MagicMock()
        app = middleware.proxy_to(middleware.targets["/api/"], "/api/resource", "/api/")

        list(app(environ, start_response))

        host_calls = [c for c in con.putheader.call_args_list if c.args[0] == "Host"]
        assert any("original-host" in str(c) for c in host_calls)

    def test_custom_host_used(self, mocker):
        middleware = ProxyMiddleware(simple_app, {
            "/api/": {"target": "http://backend:8080/", "host": "custom-host.example.com"}
        })
        con = self._make_con_mock()
        mocker.patch("werkzeug.middleware.http_proxy.client.HTTPConnection", return_value=con)

        environ = make_environ(PATH_INFO="/api/resource", HTTP_HOST="original-host")
        start_response = MagicMock()
        app = middleware.proxy_to(middleware.targets["/api/"], "/api/resource", "/api/")

        list(app(environ, start_response))

        host_calls = [c for c in con.putheader.call_args_list if c.args[0] == "Host"]
        assert any("custom-host.example.com" in str(c) for c in host_calls)

    def test_remove_prefix_strips_path(self, mocker):
        middleware = ProxyMiddleware(simple_app, {
            "/api/": {"target": "http://backend/base/", "remove_prefix": True}
        })
        con = self._make_con_mock()
        mocker.patch("werkzeug.middleware.http_proxy.client.HTTPConnection", return_value=con)

        environ = make_environ(PATH_INFO="/api/resource/data")
        start_response = MagicMock()
        app = middleware.proxy_to(middleware.targets["/api/"], "/api/resource/data", "/api/")

        list(app(environ, start_response))

        putrequest_call = con.putrequest.call_args
        assert "resource/data" in putrequest_call.args[1]
        assert putrequest_call.args[1].startswith("/base/")

    def test_query_string_appended(self, mocker):
        middleware = ProxyMiddleware(simple_app, {
            "/api/": {"target": "http://backend/"}
        })
        con = self._make_con_mock()
        mocker.patch("werkzeug.middleware.http_proxy.client.HTTPConnection", return_value=con)

        environ = make_environ(PATH_INFO="/api/resource", QUERY_STRING="foo=bar&baz=1")
        start_response = MagicMock()
        app = middleware.proxy_to(middleware.targets["/api/"], "/api/resource", "/api/")

        list(app(environ, start_response))

        putrequest_call = con.putrequest.call_args
        assert "foo=bar&baz=1" in putrequest_call.args[1]

    def test_no_query_string_not_appended(self, mocker):
        middleware = ProxyMiddleware(simple_app, {
            "/api/": {"target": "http://backend/"}
        })
        con = self._make_con_mock()
        mocker.patch("werkzeug.middleware.http_proxy.client.HTTPConnection", return_value=con)

        environ = make_environ(PATH_INFO="/api/resource", QUERY_STRING="")
        start_response = MagicMock()
        app = middleware.proxy_to(middleware.targets["/api/"], "/api/resource", "/api/")

        list(app(environ, start_response))

        putrequest_call = con.putrequest.call_args
        assert "?" not in putrequest_call.args[1]

    def test_content_length_header_forwarded(self, mocker):
        middleware = ProxyMiddleware(simple_app, {
            "/api/": {"target": "http://backend/"}
        })
        con = self._make_con_mock()
        mocker.patch("werkzeug.middleware.http_proxy.client.HTTPConnection", return_value=con)

        environ = make_environ(
            PATH_INFO="/api/resource",
            REQUEST_METHOD="POST",
            CONTENT_LENGTH="5",
            **{"wsgi.input": io.BytesIO(b"hello")}
        )
        start_response = MagicMock()
        app = middleware.proxy_to(middleware.targets["/api/"], "/api/resource", "/api/")

        list(app(environ, start_response))

        cl_calls = [c for c in con.putheader.call_args_list if c.args[0] == "Content-Length"]
        assert len(cl_calls) > 0

    def test_empty_content_length_uses_chunked(self, mocker):
        middleware = ProxyMiddleware(simple_app, {
            "/api/": {"target": "http://backend/"}
        })
        con = self._make_con_mock()
        mocker.patch("werkzeug.middleware.http_proxy.client.HTTPConnection", return_value=con)

        environ = make_environ(
            PATH_INFO="/api/resource",
            REQUEST_METHOD="POST",
            CONTENT_LENGTH="",
            **{"wsgi.input": io.BytesIO(b"hello")}
        )
        start_response = MagicMock()
        app = middleware.proxy_to(middleware.targets["/api/"], "/api/resource", "/api/")

        list(app(environ, start_response))

        te_calls = [c for c in con.putheader.call_args_list if c.args[0] == "Transfer-Encoding"]
        assert any("chunked" in str(c) for c in te_calls)

    def test_oserror_returns_bad_gateway(self, mocker):
        middleware = ProxyMiddleware(simple_app, {
            "/api/": {"target": "http://backend/"}
        })
        con = MagicMock()
        con.connect.side_effect = OSError("connection refused")
        mocker.patch("werkzeug.middleware.http_proxy.client.HTTPConnection", return_value=con)

        environ = make_environ(PATH_INFO="/api/resource")
        start_response = MagicMock()
        app = middleware.proxy_to(middleware.targets["/api/"], "/api/resource", "/api/")

        result = list(app(environ, start_response))

        start_response.assert_called()
        status = start_response.call_args.args[0]
        assert "502" in status

    def test_response_headers_forwarded(self, mocker):
        middleware = ProxyMiddleware(simple_app, {
            "/api/": {"target": "http://backend/"}
        })
        resp = make_mock_response(headers=[("Content-Type", "application/json"), ("X-Custom", "value")])
        con = self._make_con_mock(response=resp)
        mocker.patch("werkzeug.middleware.http_proxy.client.HTTPConnection", return_value=con)

        environ = make_environ(PATH_INFO="/api/resource")
        start_response = MagicMock()
        app = middleware.proxy_to(middleware.targets["/api/"], "/api/resource", "/api/")

        list(app(environ, start_response))

        start_response.assert_called_once()
        status, headers = start_response.call_args.args
        assert status == "200 OK"
        header_names = [k for k, v in headers]
        assert "Content-Type" in header_names

    def test_response_body_returned(self, mocker):
        middleware = ProxyMiddleware(simple_app, {
            "/api/": {"target": "http://backend/"}
        })
        resp = make_mock_response(body=b"proxy response")
        con = self._make_con_mock(response=resp)
        mocker.patch("werkzeug.middleware.http_proxy.client.HTTPConnection", return_value=con)

        environ = make_environ(PATH_INFO="/api/resource")
        start_response = MagicMock()
        app = middleware.proxy_to(middleware.targets["/api/"], "/api/resource", "/api/")

        chunks = list(app(environ, start_response))

        assert b"proxy response" in b"".join(chunks)

    def test_extra_headers_sent_to_target(self, mocker):
        middleware = ProxyMiddleware(simple_app, {
            "/api/": {"target": "http://backend/", "headers": {"X-Api-Key": "secret"}}
        })
        con = self._make_con_mock()
        mocker.patch("werkzeug.middleware.http_proxy.client.HTTPConnection", return_value=con)

        environ = make_environ(PATH_INFO="/api/resource")
        start_response = MagicMock()
        app = middleware.proxy_to(middleware.targets["/api/"], "/api/resource", "/api/")

        list(app(environ, start_response))

        putheader_args = [c.args for c in con.putheader.call_args_list]
        assert ("X-Api-Key", "secret") in putheader_args

    def test_read_oserror_stops_iteration(self, mocker):
        middleware = ProxyMiddleware(simple_app, {
            "/api/": {"target": "http://backend/"}
        })
        resp = MagicMock()
        resp.status = 200
        resp.reason = "OK"
        resp.getheaders.return_value = []
        resp.read.side_effect = OSError("connection reset")
        con = self._make_con_mock(response=resp)
        mocker.patch("werkzeug.middleware.http_proxy.client.HTTPConnection", return_value=con)

        environ = make_environ(PATH_INFO="/api/resource")
        start_response = MagicMock()
        app = middleware.proxy_to(middleware.targets["/api/"], "/api/resource", "/api/")

        chunks = list(app(environ, start_response))

        assert chunks == []

    def test_chunked_data_sent_with_length(self, mocker):
        middleware = ProxyMiddleware(simple_app, {
            "/api/": {"target": "http://backend/"}
        })
        con = self._make_con_mock()
        mocker.patch("werkzeug.middleware.http_proxy.client.HTTPConnection", return_value=con)

        body = b"hello"
        environ = make_environ(
            PATH_INFO="/api/resource",
            REQUEST_METHOD="POST",
            CONTENT_LENGTH="",
            **{
                "wsgi.input": io.BytesIO(body),
                "wsgi.input_terminated": True,
            }
        )
        start_response = MagicMock()
        app = middleware.proxy_to(middleware.targets["/api/"], "/api/resource", "/api/")

        list(app(environ, start_response))

        send_calls = con.send.call_args_list
        assert len(send_calls) > 0
        assert b"%x\r\n%s\r\n" % (len(body), body) in [c.args[0] for c in send_calls]

    def test_request_method_forwarded(self, mocker):
        middleware = ProxyMiddleware(simple_app, {
            "/api/": {"target": "http://backend/"}
        })
        con = self._make_con_mock()
        mocker.patch("werkzeug.middleware.http_proxy.client.HTTPConnection", return_value=con)

        environ = make_environ(PATH_INFO="/api/resource", REQUEST_METHOD="DELETE")
        start_response = MagicMock()
        app = middleware.proxy_to(middleware.targets["/api/"], "/api/resource", "/api/")

        list(app(environ, start_response))

        putrequest_call = con.putrequest.call_args
        assert putrequest_call.args[0] == "DELETE"
