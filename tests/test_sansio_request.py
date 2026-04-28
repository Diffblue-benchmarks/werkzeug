"""Unit tests for werkzeug.sansio.request.Request."""
from __future__ import annotations

import warnings

import pytest

from werkzeug.datastructures import Headers
from werkzeug.sansio.request import Request


def make_request(
    method="GET",
    scheme="http",
    server=("example.com", 80),
    root_path="",
    path="/",
    query_string=b"",
    headers=None,
    remote_addr="127.0.0.1",
):
    if headers is None:
        headers = Headers()
    return Request(
        method=method,
        scheme=scheme,
        server=server,
        root_path=root_path,
        path=path,
        query_string=query_string,
        headers=headers,
        remote_addr=remote_addr,
    )


# __repr__

def test_repr_normal():
    req = make_request(method="GET", path="/hello")
    r = repr(req)
    assert r.startswith("<Request")
    assert "GET" in r
    assert "http://example.com/hello" in r


def test_repr_invalid_url():
    # Trigger an invalid URL by using an invalid trusted_hosts configuration
    req = make_request(headers=Headers({"Host": "evil.com"}))
    req.trusted_hosts = ["safe.com"]
    r = repr(req)
    assert "invalid URL" in r


# args

def test_args_empty():
    req = make_request(query_string=b"")
    assert req.args == {}


def test_args_parsed():
    req = make_request(query_string=b"foo=bar&baz=qux")
    assert req.args["foo"] == "bar"
    assert req.args["baz"] == "qux"


# access_route

def test_access_route_with_x_forwarded_for():
    headers = Headers({"X-Forwarded-For": "1.2.3.4, 5.6.7.8"})
    req = make_request(headers=headers)
    assert list(req.access_route) == ["1.2.3.4", "5.6.7.8"]


def test_access_route_with_remote_addr():
    req = make_request(remote_addr="9.9.9.9")
    assert list(req.access_route) == ["9.9.9.9"]


def test_access_route_no_info():
    req = make_request(remote_addr=None)
    assert list(req.access_route) == []


# full_path

def test_full_path_no_query():
    req = make_request(path="/test", query_string=b"")
    assert req.full_path == "/test?"


def test_full_path_with_query():
    req = make_request(path="/test", query_string=b"a=1")
    assert req.full_path == "/test?a=1"


# is_secure

def test_is_secure_http():
    req = make_request(scheme="http")
    assert req.is_secure is False


def test_is_secure_https():
    req = make_request(scheme="https", server=("example.com", 443))
    assert req.is_secure is True


def test_is_secure_wss():
    req = make_request(scheme="wss", server=("example.com", 443))
    assert req.is_secure is True


# url

def test_url():
    req = make_request(scheme="http", server=("example.com", 80), path="/foo", query_string=b"x=1")
    assert req.url == "http://example.com/foo?x=1"


def test_url_no_query():
    req = make_request(scheme="http", server=("example.com", 80), path="/foo", query_string=b"")
    assert req.url.startswith("http://example.com/foo")


# base_url

def test_base_url():
    req = make_request(scheme="http", server=("example.com", 80), path="/foo", query_string=b"x=1")
    assert req.base_url == "http://example.com/foo"


# root_url

def test_root_url():
    req = make_request(scheme="http", server=("example.com", 80), root_path="/app", path="/foo")
    assert req.root_url == "http://example.com/app/"


# host_url

def test_host_url():
    req = make_request(scheme="http", server=("example.com", 80))
    assert req.host_url == "http://example.com/"


# host

def test_host_from_header():
    headers = Headers({"Host": "myhost.com"})
    req = make_request(headers=headers, server=None)
    assert req.host == "myhost.com"


def test_host_from_server():
    req = make_request(server=("example.com", 8080))
    assert "example.com" in req.host


# cookies

def test_cookies_empty():
    req = make_request()
    assert req.cookies == {}


def test_cookies_parsed():
    headers = Headers({"Cookie": "session=abc123"})
    req = make_request(headers=headers)
    assert req.cookies["session"] == "abc123"


# content_length

def test_content_length_none():
    req = make_request()
    assert req.content_length is None


def test_content_length_value():
    headers = Headers({"Content-Length": "42"})
    req = make_request(headers=headers)
    assert req.content_length == 42


# content_md5

def test_content_md5_deprecated():
    req = make_request()
    with pytest.warns(DeprecationWarning, match="content_md5"):
        result = req.content_md5
    assert result is None


def test_content_md5_with_header():
    headers = Headers({"Content-MD5": "rL0Y20zC+Fzt72VPzMSk2A=="})
    req = make_request(headers=headers)
    with pytest.warns(DeprecationWarning, match="content_md5"):
        result = req.content_md5
    assert result == "rL0Y20zC+Fzt72VPzMSk2A=="


# _parse_content_type / mimetype / mimetype_params

def test_mimetype_plain():
    headers = Headers({"Content-Type": "text/html; charset=utf-8"})
    req = make_request(headers=headers)
    assert req.mimetype == "text/html"


def test_mimetype_empty():
    req = make_request()
    assert req.mimetype == ""


def test_mimetype_params():
    headers = Headers({"Content-Type": "text/html; charset=utf-8"})
    req = make_request(headers=headers)
    assert req.mimetype_params == {"charset": "utf-8"}


def test_mimetype_params_empty():
    headers = Headers({"Content-Type": "application/json"})
    req = make_request(headers=headers)
    assert req.mimetype_params == {}


# pragma

def test_pragma_deprecated():
    req = make_request()
    with pytest.warns(DeprecationWarning, match="pragma"):
        result = req.pragma
    assert result is not None


def test_pragma_with_header():
    headers = Headers({"Pragma": "no-cache"})
    req = make_request(headers=headers)
    with pytest.warns(DeprecationWarning, match="pragma"):
        result = req.pragma
    assert "no-cache" in result


# accept_mimetypes

def test_accept_mimetypes_empty():
    req = make_request()
    assert req.accept_mimetypes is not None


def test_accept_mimetypes_with_header():
    headers = Headers({"Accept": "text/html,application/json"})
    req = make_request(headers=headers)
    assert "text/html" in req.accept_mimetypes


# accept_charsets

def test_accept_charsets_deprecated():
    req = make_request()
    with pytest.warns(DeprecationWarning, match="accept_charsets"):
        result = req.accept_charsets
    assert result is not None


# accept_encodings

def test_accept_encodings_empty():
    req = make_request()
    assert req.accept_encodings is not None


def test_accept_encodings_with_header():
    headers = Headers({"Accept-Encoding": "gzip, deflate"})
    req = make_request(headers=headers)
    assert "gzip" in req.accept_encodings


# accept_languages

def test_accept_languages_empty():
    req = make_request()
    assert req.accept_languages is not None


def test_accept_languages_with_header():
    headers = Headers({"Accept-Language": "en-US,en;q=0.9"})
    req = make_request(headers=headers)
    assert "en-us" in req.accept_languages or "en" in req.accept_languages


# cache_control

def test_cache_control_empty():
    req = make_request()
    assert req.cache_control is not None


def test_cache_control_no_cache():
    headers = Headers({"Cache-Control": "no-cache"})
    req = make_request(headers=headers)
    assert req.cache_control.no_cache


# if_match

def test_if_match_empty():
    req = make_request()
    assert req.if_match is not None


def test_if_match_with_header():
    headers = Headers({"If-Match": '"abc123"'})
    req = make_request(headers=headers)
    assert "abc123" in req.if_match


# if_none_match

def test_if_none_match_empty():
    req = make_request()
    assert req.if_none_match is not None


def test_if_none_match_with_header():
    headers = Headers({"If-None-Match": '"etag1"'})
    req = make_request(headers=headers)
    assert "etag1" in req.if_none_match


# if_modified_since

def test_if_modified_since_none():
    req = make_request()
    assert req.if_modified_since is None


def test_if_modified_since_with_header():
    headers = Headers({"If-Modified-Since": "Tue, 01 Jan 2019 00:00:00 GMT"})
    req = make_request(headers=headers)
    assert req.if_modified_since is not None
    assert req.if_modified_since.year == 2019


# if_unmodified_since

def test_if_unmodified_since_none():
    req = make_request()
    assert req.if_unmodified_since is None


def test_if_unmodified_since_with_header():
    headers = Headers({"If-Unmodified-Since": "Tue, 01 Jan 2019 00:00:00 GMT"})
    req = make_request(headers=headers)
    assert req.if_unmodified_since is not None
    assert req.if_unmodified_since.year == 2019


# if_range

def test_if_range_empty():
    req = make_request()
    result = req.if_range
    assert result is not None
    assert result.etag is None
    assert result.date is None


def test_if_range_with_etag():
    headers = Headers({"If-Range": '"strong-etag"'})
    req = make_request(headers=headers)
    result = req.if_range
    assert result.etag == "strong-etag"


# range

def test_range_none():
    req = make_request()
    assert req.range is None


def test_range_with_header():
    headers = Headers({"Range": "bytes=0-499"})
    req = make_request(headers=headers)
    r = req.range
    assert r is not None
    assert r.units == "bytes"


# user_agent

def test_user_agent_empty():
    req = make_request()
    assert req.user_agent.string == ""


def test_user_agent_with_header():
    ua_string = "Mozilla/5.0 (compatible; Test)"
    headers = Headers({"User-Agent": ua_string})
    req = make_request(headers=headers)
    assert req.user_agent.string == ua_string


# authorization

def test_authorization_none():
    req = make_request()
    assert req.authorization is None


def test_authorization_basic():
    import base64
    creds = base64.b64encode(b"user:pass").decode()
    headers = Headers({"Authorization": f"Basic {creds}"})
    req = make_request(headers=headers)
    auth = req.authorization
    assert auth is not None
    assert auth.username == "user"
    assert auth.password == "pass"


# is_json

def test_is_json_false():
    req = make_request()
    assert req.is_json is False


def test_is_json_application_json():
    headers = Headers({"Content-Type": "application/json"})
    req = make_request(headers=headers)
    assert req.is_json is True


def test_is_json_plus_json():
    headers = Headers({"Content-Type": "application/vnd.api+json"})
    req = make_request(headers=headers)
    assert req.is_json is True


def test_is_json_text_html():
    headers = Headers({"Content-Type": "text/html"})
    req = make_request(headers=headers)
    assert req.is_json is False
