"""Tests for werkzeug.middleware.proxy_fix.ProxyFix."""
import pytest
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.test import Client
from werkzeug.wrappers import Response


def make_app():
    """Simple WSGI app that returns the environ as a response."""
    def app(environ, start_response):
        response = Response("ok")
        return response(environ, start_response)
    return app


def make_environ(**kwargs):
    base = {
        "REMOTE_ADDR": "192.168.1.1",
        "wsgi.url_scheme": "http",
        "HTTP_HOST": "example.com",
        "SERVER_NAME": "example.com",
        "SERVER_PORT": "80",
        "SCRIPT_NAME": "",
        "REQUEST_METHOD": "GET",
        "PATH_INFO": "/",
        "SERVER_PROTOCOL": "HTTP/1.1",
        "wsgi.input": __import__("io").BytesIO(b""),
        "wsgi.errors": __import__("io").BytesIO(),
        "wsgi.multithread": False,
        "wsgi.multiprocess": False,
        "wsgi.run_once": False,
    }
    base.update(kwargs)
    return base


def call_proxy_fix(proxy_fix, environ_overrides=None):
    """Call the proxy fix middleware and capture the modified environ."""
    captured = {}

    def inner_app(environ, start_response):
        captured.update(environ)
        start_response("200 OK", [("Content-Type", "text/plain")])
        return [b"ok"]

    def fake_start_response(status, headers, exc_info=None):
        pass

    env = make_environ(**(environ_overrides or {}))
    wrapped = ProxyFix.__new__(ProxyFix)
    wrapped.app = inner_app
    wrapped.x_for = proxy_fix.x_for
    wrapped.x_proto = proxy_fix.x_proto
    wrapped.x_host = proxy_fix.x_host
    wrapped.x_port = proxy_fix.x_port
    wrapped.x_prefix = proxy_fix.x_prefix
    wrapped(env, fake_start_response)
    return captured


# ---- __init__ tests ----

def test_init_defaults():
    app = make_app()
    proxy = ProxyFix(app)
    assert proxy.app is app
    assert proxy.x_for == 1
    assert proxy.x_proto == 1
    assert proxy.x_host == 0
    assert proxy.x_port == 0
    assert proxy.x_prefix == 0


def test_init_custom_values():
    app = make_app()
    proxy = ProxyFix(app, x_for=2, x_proto=2, x_host=1, x_port=1, x_prefix=1)
    assert proxy.x_for == 2
    assert proxy.x_proto == 2
    assert proxy.x_host == 1
    assert proxy.x_port == 1
    assert proxy.x_prefix == 1


# ---- _get_real_value tests ----

def test_get_real_value_returns_none_when_trusted_zero():
    proxy = ProxyFix(make_app(), x_for=0)
    assert proxy._get_real_value(0, "1.2.3.4") is None


def test_get_real_value_returns_none_when_value_none():
    proxy = ProxyFix(make_app())
    assert proxy._get_real_value(1, None) is None


def test_get_real_value_returns_none_when_value_empty():
    proxy = ProxyFix(make_app())
    assert proxy._get_real_value(1, "") is None


def test_get_real_value_single_value_trusted_one():
    proxy = ProxyFix(make_app())
    assert proxy._get_real_value(1, "1.2.3.4") == "1.2.3.4"


def test_get_real_value_multiple_values_trusted_one():
    proxy = ProxyFix(make_app())
    # With trusted=1, return last value
    assert proxy._get_real_value(1, "1.2.3.4, 5.6.7.8") == "5.6.7.8"


def test_get_real_value_multiple_values_trusted_two():
    proxy = ProxyFix(make_app())
    assert proxy._get_real_value(2, "1.2.3.4, 5.6.7.8") == "1.2.3.4"


def test_get_real_value_fewer_values_than_trusted():
    proxy = ProxyFix(make_app())
    assert proxy._get_real_value(3, "1.2.3.4, 5.6.7.8") is None


# ---- __call__ tests ----

def test_call_stores_orig_environ():
    proxy = ProxyFix(make_app())
    captured = call_proxy_fix(proxy)
    orig = captured["werkzeug.proxy_fix.orig"]
    assert orig["REMOTE_ADDR"] == "192.168.1.1"
    assert orig["wsgi.url_scheme"] == "http"
    assert orig["HTTP_HOST"] == "example.com"
    assert orig["SERVER_NAME"] == "example.com"
    assert orig["SERVER_PORT"] == "80"
    assert orig["SCRIPT_NAME"] == ""


def test_call_sets_remote_addr_from_x_forwarded_for():
    proxy = ProxyFix(make_app(), x_for=1)
    captured = call_proxy_fix(proxy, {"HTTP_X_FORWARDED_FOR": "10.0.0.1"})
    assert captured["REMOTE_ADDR"] == "10.0.0.1"


def test_call_does_not_set_remote_addr_without_header():
    proxy = ProxyFix(make_app(), x_for=1)
    captured = call_proxy_fix(proxy)
    assert captured["REMOTE_ADDR"] == "192.168.1.1"


def test_call_sets_wsgi_url_scheme_from_x_forwarded_proto():
    proxy = ProxyFix(make_app(), x_proto=1)
    captured = call_proxy_fix(proxy, {"HTTP_X_FORWARDED_PROTO": "https"})
    assert captured["wsgi.url_scheme"] == "https"


def test_call_does_not_set_wsgi_url_scheme_without_header():
    proxy = ProxyFix(make_app(), x_proto=1)
    captured = call_proxy_fix(proxy)
    assert captured["wsgi.url_scheme"] == "http"


def test_call_sets_http_host_from_x_forwarded_host():
    proxy = ProxyFix(make_app(), x_host=1)
    captured = call_proxy_fix(proxy, {"HTTP_X_FORWARDED_HOST": "real.example.com"})
    assert captured["HTTP_HOST"] == "real.example.com"
    assert captured["SERVER_NAME"] == "real.example.com"


def test_call_sets_server_port_from_x_forwarded_host_with_port():
    proxy = ProxyFix(make_app(), x_host=1)
    captured = call_proxy_fix(proxy, {"HTTP_X_FORWARDED_HOST": "real.example.com:8080"})
    assert captured["HTTP_HOST"] == "real.example.com:8080"
    assert captured["SERVER_NAME"] == "real.example.com"
    assert captured["SERVER_PORT"] == "8080"


def test_call_ipv6_host_no_port_split():
    proxy = ProxyFix(make_app(), x_host=1)
    captured = call_proxy_fix(proxy, {"HTTP_X_FORWARDED_HOST": "[::1]"})
    assert captured["HTTP_HOST"] == "[::1]"
    assert captured["SERVER_NAME"] == "[::1]"


def test_call_sets_server_port_from_x_forwarded_port():
    proxy = ProxyFix(make_app(), x_port=1)
    captured = call_proxy_fix(proxy, {"HTTP_X_FORWARDED_PORT": "8443"})
    assert captured["SERVER_PORT"] == "8443"
    assert captured["HTTP_HOST"] == "example.com:8443"


def test_call_x_forwarded_port_replaces_port_in_http_host():
    proxy = ProxyFix(make_app(), x_port=1)
    captured = call_proxy_fix(
        proxy,
        {
            "HTTP_HOST": "example.com:9000",
            "HTTP_X_FORWARDED_PORT": "443",
        },
    )
    assert captured["HTTP_HOST"] == "example.com:443"
    assert captured["SERVER_PORT"] == "443"


def test_call_x_forwarded_port_ipv6_host_no_port_split():
    proxy = ProxyFix(make_app(), x_port=1)
    captured = call_proxy_fix(
        proxy,
        {
            "HTTP_HOST": "[::1]",
            "SERVER_NAME": "[::1]",
            "HTTP_X_FORWARDED_PORT": "8080",
        },
    )
    assert captured["HTTP_HOST"] == "[::1]:8080"
    assert captured["SERVER_PORT"] == "8080"


def test_call_sets_script_name_from_x_forwarded_prefix():
    proxy = ProxyFix(make_app(), x_prefix=1)
    captured = call_proxy_fix(proxy, {"HTTP_X_FORWARDED_PREFIX": "/app"})
    assert captured["SCRIPT_NAME"] == "/app"


def test_call_does_not_set_script_name_without_header():
    proxy = ProxyFix(make_app(), x_prefix=1)
    captured = call_proxy_fix(proxy)
    assert captured["SCRIPT_NAME"] == ""


def test_call_invokes_wrapped_app():
    results = []

    def inner(environ, start_response):
        results.append(True)
        start_response("200 OK", [])
        return [b""]

    proxy = ProxyFix(inner)
    env = make_environ()

    def sr(status, headers, exc_info=None):
        pass

    proxy(env, sr)
    assert results == [True]


def test_call_chained_proxies_x_for():
    proxy = ProxyFix(make_app(), x_for=2)
    captured = call_proxy_fix(
        proxy, {"HTTP_X_FORWARDED_FOR": "10.0.0.1, 10.0.0.2"}
    )
    assert captured["REMOTE_ADDR"] == "10.0.0.1"


def test_call_x_for_too_few_values():
    proxy = ProxyFix(make_app(), x_for=3)
    captured = call_proxy_fix(
        proxy, {"HTTP_X_FORWARDED_FOR": "10.0.0.1, 10.0.0.2"}
    )
    assert captured["REMOTE_ADDR"] == "192.168.1.1"
