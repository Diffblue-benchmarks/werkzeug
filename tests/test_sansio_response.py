from __future__ import annotations

import warnings
from datetime import datetime
from datetime import timezone

import pytest

from werkzeug.datastructures import ContentRange
from werkzeug.datastructures import ContentSecurityPolicy
from werkzeug.datastructures import WWWAuthenticate
from werkzeug.sansio.response import Response


class TestSetProperty:
    def test_fget_returns_header_set(self):
        r = Response()
        r.headers["Vary"] = "Accept-Encoding"
        hs = r.vary
        assert "Accept-Encoding" in hs

    def test_fget_on_update_deletes_header_when_empty(self):
        r = Response()
        r.headers["Vary"] = "Accept-Encoding"
        hs = r.vary
        hs.discard("Accept-Encoding")
        assert "Vary" not in r.headers

    def test_fget_on_update_sets_header_when_nonempty(self):
        r = Response()
        hs = r.vary
        hs.add("Accept")
        assert r.headers.get("Vary") == "Accept"

    def test_fset_with_none_removes_header(self):
        r = Response()
        r.headers["Vary"] = "Accept"
        r.vary = None
        assert "Vary" not in r.headers

    def test_fset_with_empty_string_removes_header(self):
        r = Response()
        r.headers["Vary"] = "Accept"
        r.vary = ""
        assert "Vary" not in r.headers

    def test_fset_with_string_sets_header(self):
        r = Response()
        r.vary = "Accept-Encoding"
        assert r.headers.get("Vary") == "Accept-Encoding"

    def test_fset_with_list_sets_header(self):
        r = Response()
        r.vary = ["Accept", "Cookie"]
        assert "Accept" in r.headers.get("Vary", "")

    def test_allow_property(self):
        r = Response()
        r.allow = "GET, POST"
        assert r.headers.get("Allow") == "GET, POST"


class TestStatusCode:
    def test_status_code_getter(self):
        r = Response(200)
        assert r.status_code == 200

    def test_status_code_setter(self):
        r = Response(200)
        r.status_code = 404
        assert r.status_code == 404
        assert "404" in r.status

    def test_status_getter(self):
        r = Response(200)
        assert r.status == "200 OK"

    def test_status_setter_int(self):
        r = Response()
        r.status = 404
        assert r.status == "404 Not Found"
        assert r.status_code == 404

    def test_status_setter_string_with_message(self):
        r = Response()
        r.status = "200 OK"
        assert r.status == "200 OK"
        assert r.status_code == 200


class TestCleanStatus:
    def test_integer_known_code(self):
        r = Response(200)
        assert r.status == "200 OK"

    def test_integer_unknown_code(self):
        r = Response(999)
        assert r.status == "999 Unknown"

    def test_string_with_code_and_message(self):
        r = Response("404 Not Found")
        assert r.status == "404 Not Found"
        assert r.status_code == 404

    def test_string_only_code(self):
        r = Response("200")
        assert r.status_code == 200

    def test_string_only_message(self):
        r = Response("Some Message")
        assert r.status == "0 Some Message"
        assert r.status_code == 0

    def test_empty_string_raises(self):
        r = Response.__new__(Response)
        r.headers = Response.__init__.__code__  # just to get an object
        with pytest.raises((ValueError, AttributeError)):
            r._clean_status("")

    def test_empty_status_raises_value_error(self):
        r = Response(200)
        with pytest.raises(ValueError):
            r.status = "   "


class TestSetCookie:
    def test_set_cookie_basic(self):
        r = Response()
        r.set_cookie("key", "value")
        cookie = r.headers.get("Set-Cookie")
        assert "key=value" in cookie

    def test_set_cookie_with_options(self):
        r = Response()
        r.set_cookie("name", "val", path="/test", secure=True, httponly=True)
        cookie = r.headers.get("Set-Cookie")
        assert "name=val" in cookie
        assert "Secure" in cookie
        assert "HttpOnly" in cookie


class TestDeleteCookie:
    def test_delete_cookie(self):
        r = Response()
        r.delete_cookie("session")
        cookie = r.headers.get("Set-Cookie")
        assert "session=" in cookie
        assert "Max-Age=0" in cookie


class TestIsJson:
    def test_is_json_true_for_application_json(self):
        r = Response(content_type="application/json")
        assert r.is_json is True

    def test_is_json_true_for_plus_json(self):
        r = Response(content_type="application/vnd.api+json")
        assert r.is_json is True

    def test_is_json_false_for_text_html(self):
        r = Response(content_type="text/html")
        assert r.is_json is False

    def test_is_json_false_when_no_content_type(self):
        r = Response()
        r.headers.pop("Content-Type", None)
        assert r.is_json is False


class TestMimetype:
    def test_mimetype_returns_without_params(self):
        r = Response(content_type="text/html; charset=utf-8")
        assert r.mimetype == "text/html"

    def test_mimetype_returns_none_when_no_content_type(self):
        r = Response()
        del r.headers["Content-Type"]
        assert r.mimetype is None

    def test_mimetype_setter(self):
        r = Response()
        r.mimetype = "application/json"
        assert r.mimetype == "application/json"


class TestMimetypeParams:
    def test_mimetype_params_returns_dict(self):
        r = Response(content_type="text/html; charset=utf-8")
        params = r.mimetype_params
        assert params["charset"] == "utf-8"

    def test_mimetype_params_on_update(self):
        r = Response(content_type="text/html; charset=utf-8")
        params = r.mimetype_params
        params["charset"] = "latin-1"
        assert "latin-1" in r.headers.get("Content-Type", "")


class TestContentMd5:
    def test_content_md5_getter_deprecated(self):
        r = Response()
        r.headers["Content-MD5"] = "abc123"
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            val = r.content_md5
            assert val == "abc123"
            assert len(w) == 1
            assert issubclass(w[0].category, DeprecationWarning)

    def test_content_md5_getter_returns_none_when_not_set(self):
        r = Response()
        with warnings.catch_warnings(record=True):
            warnings.simplefilter("always")
            assert r.content_md5 is None

    def test_content_md5_deleter_deprecated(self):
        r = Response()
        r.headers["Content-MD5"] = "abc"
        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            del r.content_md5
            assert len(w) == 1
            assert issubclass(w[0].category, DeprecationWarning)
        assert "Content-MD5" not in r.headers


class TestRetryAfter:
    def test_retry_after_none_when_not_set(self):
        r = Response()
        assert r.retry_after is None

    def test_retry_after_with_seconds(self):
        r = Response()
        r.headers["Retry-After"] = "120"
        dt = r.retry_after
        assert dt is not None
        assert isinstance(dt, datetime)

    def test_retry_after_with_date(self):
        r = Response()
        r.headers["Retry-After"] = "Wed, 21 Oct 2099 07:28:00 GMT"
        dt = r.retry_after
        assert dt is not None

    def test_retry_after_setter_none_removes(self):
        r = Response()
        r.headers["Retry-After"] = "120"
        r.retry_after = None
        assert "Retry-After" not in r.headers

    def test_retry_after_setter_none_no_header_does_nothing(self):
        r = Response()
        r.retry_after = None
        assert "Retry-After" not in r.headers

    def test_retry_after_setter_datetime(self):
        r = Response()
        dt = datetime(2099, 1, 1, tzinfo=timezone.utc)
        r.retry_after = dt
        assert "Retry-After" in r.headers

    def test_retry_after_setter_int(self):
        r = Response()
        r.retry_after = 60
        assert r.headers.get("Retry-After") == "60"

    def test_retry_after_setter_string(self):
        r = Response()
        r.retry_after = "Wed, 21 Oct 2099 07:28:00 GMT"
        assert "Retry-After" in r.headers


class TestCacheControl:
    def test_cache_control_returns_object(self):
        r = Response()
        cc = r.cache_control
        assert cc is not None

    def test_cache_control_on_update_sets_header(self):
        r = Response()
        cc = r.cache_control
        cc.no_cache = True
        assert "Cache-Control" in r.headers

    def test_cache_control_on_update_deletes_when_empty(self):
        r = Response()
        r.headers["Cache-Control"] = "no-cache"
        cc = r.cache_control
        cc.no_cache = None
        assert "Cache-Control" not in r.headers

    def test_cache_control_from_existing_header(self):
        r = Response()
        r.headers["Cache-Control"] = "max-age=3600"
        cc = r.cache_control
        assert cc.max_age == 3600


class TestSetEtag:
    def test_set_etag_strong(self):
        r = Response()
        r.set_etag("abc123")
        assert r.headers.get("ETag") == '"abc123"'

    def test_set_etag_weak(self):
        r = Response()
        r.set_etag("abc123", weak=True)
        assert r.headers.get("ETag") == 'W/"abc123"'


class TestGetEtag:
    def test_get_etag_when_set(self):
        r = Response()
        r.set_etag("abc123")
        etag, is_weak = r.get_etag()
        assert etag == "abc123"
        assert is_weak is False

    def test_get_etag_when_not_set(self):
        r = Response()
        etag, is_weak = r.get_etag()
        assert etag is None
        assert is_weak is None


class TestContentRange:
    def test_content_range_getter_returns_object(self):
        r = Response()
        cr = r.content_range
        assert cr is not None

    def test_content_range_getter_with_header(self):
        r = Response()
        r.headers["Content-Range"] = "bytes 0-99/200"
        cr = r.content_range
        assert cr.start == 0
        assert cr.stop == 100

    def test_content_range_setter_none_removes(self):
        r = Response()
        r.headers["Content-Range"] = "bytes 0-99/200"
        r.content_range = None
        assert "Content-Range" not in r.headers

    def test_content_range_setter_string(self):
        r = Response()
        r.content_range = "bytes 0-49/200"
        assert r.headers.get("Content-Range") == "bytes 0-49/200"

    def test_content_range_setter_object(self):
        r = Response()
        cr = ContentRange("bytes", 0, 50, 200)
        r.content_range = cr
        assert "Content-Range" in r.headers

    def test_content_range_on_update_deletes_when_empty(self):
        r = Response()
        r.headers["Content-Range"] = "bytes 0-99/200"
        cr = r.content_range
        cr.unset()
        assert "Content-Range" not in r.headers

    def test_content_range_on_update_sets_header(self):
        r = Response()
        cr = r.content_range
        cr.set(0, 50, 200, "bytes")
        assert "Content-Range" in r.headers


class TestWwwAuthenticate:
    def test_www_authenticate_getter_returns_default(self):
        r = Response()
        wa = r.www_authenticate
        assert wa is not None

    def test_www_authenticate_getter_with_header(self):
        r = Response()
        r.headers["WWW-Authenticate"] = 'Basic realm="Test"'
        wa = r.www_authenticate
        assert wa.type == "basic"

    def test_www_authenticate_setter(self):
        r = Response()
        wa = WWWAuthenticate("basic", {"realm": "Testing"})
        r.www_authenticate = wa
        assert "WWW-Authenticate" in r.headers

    def test_www_authenticate_setter_none_removes(self):
        r = Response()
        r.headers["WWW-Authenticate"] = 'Basic realm="Test"'
        r.www_authenticate = None
        assert "WWW-Authenticate" not in r.headers

    def test_www_authenticate_on_update(self):
        r = Response()
        wa = r.www_authenticate
        wa.type = "bearer"
        assert "WWW-Authenticate" in r.headers


class TestContentSecurityPolicy:
    def test_csp_getter_returns_object(self):
        r = Response()
        csp = r.content_security_policy
        assert csp is not None

    def test_csp_setter_string(self):
        r = Response()
        r.content_security_policy = "default-src 'self'"
        assert r.headers.get("Content-Security-Policy") == "default-src 'self'"

    def test_csp_setter_none_removes(self):
        r = Response()
        r.headers["Content-Security-Policy"] = "default-src 'self'"
        r.content_security_policy = None
        assert "Content-Security-Policy" not in r.headers

    def test_csp_setter_object(self):
        r = Response()
        csp = ContentSecurityPolicy({"default-src": "'self'"})
        r.content_security_policy = csp
        assert "Content-Security-Policy" in r.headers

    def test_csp_on_update_sets_header(self):
        r = Response()
        csp = r.content_security_policy
        csp["default-src"] = "'self'"
        assert "Content-Security-Policy" in r.headers

    def test_csp_on_update_deletes_when_empty(self):
        r = Response()
        r.headers["Content-Security-Policy"] = "default-src 'self'"
        csp = r.content_security_policy
        del csp["default-src"]
        assert "Content-Security-Policy" not in r.headers


class TestContentSecurityPolicyReportOnly:
    def test_csp_ro_getter_returns_object(self):
        r = Response()
        csp = r.content_security_policy_report_only
        assert csp is not None

    def test_csp_ro_setter_string(self):
        r = Response()
        r.content_security_policy_report_only = "default-src 'self'"
        assert (
            r.headers.get("Content-Security-Policy-Report-Only") == "default-src 'self'"
        )

    def test_csp_ro_setter_none_removes(self):
        r = Response()
        r.headers["Content-Security-Policy-Report-Only"] = "default-src 'self'"
        r.content_security_policy_report_only = None
        assert "Content-Security-Policy-Report-Only" not in r.headers

    def test_csp_ro_setter_object(self):
        r = Response()
        csp = ContentSecurityPolicy({"default-src": "'self'"})
        r.content_security_policy_report_only = csp
        assert "Content-Security-Policy-Report-Only" in r.headers

    def test_csp_ro_on_update_sets_header(self):
        r = Response()
        csp = r.content_security_policy_report_only
        csp["default-src"] = "'self'"
        assert "Content-Security-Policy-Report-Only" in r.headers

    def test_csp_ro_on_update_deletes_when_empty(self):
        r = Response()
        r.headers["Content-Security-Policy-Report-Only"] = "default-src 'self'"
        csp = r.content_security_policy_report_only
        del csp["default-src"]
        assert "Content-Security-Policy-Report-Only" not in r.headers


class TestAccessControlAllowCredentials:
    def test_access_control_allow_credentials_true(self):
        r = Response()
        r.access_control_allow_credentials = True
        assert r.access_control_allow_credentials is True
        assert r.headers.get("Access-Control-Allow-Credentials") == "true"

    def test_access_control_allow_credentials_false_removes(self):
        r = Response()
        r.headers["Access-Control-Allow-Credentials"] = "true"
        r.access_control_allow_credentials = False
        assert "Access-Control-Allow-Credentials" not in r.headers

    def test_access_control_allow_credentials_none_removes(self):
        r = Response()
        r.headers["Access-Control-Allow-Credentials"] = "true"
        r.access_control_allow_credentials = None
        assert "Access-Control-Allow-Credentials" not in r.headers

    def test_access_control_allow_credentials_default_false(self):
        r = Response()
        assert r.access_control_allow_credentials is False
