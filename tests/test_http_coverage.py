"""Tests for werkzeug.http functions to improve coverage."""
import warnings
from datetime import date, datetime, timedelta, timezone
from time import struct_time

import pytest

from werkzeug import http
from werkzeug.http import (
    dump_age,
    dump_cookie,
    dump_header,
    dump_options_header,
    generate_etag,
    http_date,
    is_byte_range_valid,
    is_entity_header,
    is_hop_by_hop_header,
    parse_age,
    parse_date,
    parse_dict_header,
    parse_list_header,
    parse_options_header,
    quote_etag,
    quote_header_value,
    remove_entity_headers,
    remove_hop_by_hop_headers,
    unquote_etag,
    unquote_header_value,
)


# ---------------------------------------------------------------------------
# quote_header_value
# ---------------------------------------------------------------------------


def test_quote_header_value_empty():
    assert quote_header_value("") == '""'


def test_quote_header_value_token_chars():
    assert quote_header_value("token123") == "token123"


def test_quote_header_value_allow_token_false():
    result = quote_header_value("token", allow_token=False)
    assert result == '"token"'


def test_quote_header_value_with_quotes():
    result = quote_header_value('say "hello"')
    assert result == '"say \\"hello\\""'


def test_quote_header_value_with_backslash():
    result = quote_header_value("back\\slash")
    assert result == '"back\\\\slash"'


def test_quote_header_value_non_token_chars():
    result = quote_header_value("hello world")
    assert result == '"hello world"'


def test_quote_header_value_converts_to_str():
    assert quote_header_value(42) == "42"


# ---------------------------------------------------------------------------
# unquote_header_value
# ---------------------------------------------------------------------------


def test_unquote_header_value_quoted():
    assert unquote_header_value('"hello"') == "hello"


def test_unquote_header_value_unquoted():
    assert unquote_header_value("hello") == "hello"


def test_unquote_header_value_with_escape():
    assert unquote_header_value('"say \\"hi\\""') == 'say "hi"'


def test_unquote_header_value_short():
    assert unquote_header_value("x") == "x"


# ---------------------------------------------------------------------------
# dump_options_header
# ---------------------------------------------------------------------------


def test_dump_options_header_basic():
    result = dump_options_header("text/html", {"charset": "UTF-8"})
    assert result == "text/html; charset=UTF-8"


def test_dump_options_header_none_value_skipped():
    result = dump_options_header("text/html", {"charset": None, "q": "1"})
    assert "charset" not in result
    assert "q=1" in result


def test_dump_options_header_none_header():
    result = dump_options_header(None, {"charset": "UTF-8"})
    assert result == "charset=UTF-8"


def test_dump_options_header_star_key():
    result = dump_options_header("attachment", {"filename*": "UTF-8''test.txt"})
    assert result == "attachment; filename*=UTF-8''test.txt"


def test_dump_options_header_empty_options():
    result = dump_options_header("text/plain", {})
    assert result == "text/plain"


# ---------------------------------------------------------------------------
# dump_header
# ---------------------------------------------------------------------------


def test_dump_header_list():
    result = dump_header(["foo", "bar baz"])
    assert result == 'foo, "bar baz"'


def test_dump_header_dict():
    result = dump_header({"foo": "bar baz"})
    assert result == 'foo="bar baz"'


def test_dump_header_dict_none_value():
    result = dump_header({"foo": None})
    assert result == "foo"


def test_dump_header_dict_star_key():
    result = dump_header({"filename*": "UTF-8''test.txt"})
    assert result == "filename*=UTF-8''test.txt"


def test_dump_header_empty_list():
    assert dump_header([]) == ""


# ---------------------------------------------------------------------------
# parse_list_header
# ---------------------------------------------------------------------------


def test_parse_list_header_simple():
    result = parse_list_header("token, another")
    assert result == ["token", "another"]


def test_parse_list_header_quoted():
    result = parse_list_header('token, "quoted value"')
    assert result == ["token", "quoted value"]


def test_parse_list_header_unclosed_quote():
    result = parse_list_header('"unclosed')
    assert result == []


def test_parse_list_header_empty_values():
    result = parse_list_header("a,,b")
    assert result == ["a", "b"]


def test_parse_list_header_escaped_in_quote():
    result = parse_list_header('"say \\"hi\\""')
    assert result == ['say "hi"']


# ---------------------------------------------------------------------------
# parse_dict_header
# ---------------------------------------------------------------------------


def test_parse_dict_header_basic():
    result = parse_dict_header("a=b, c=d")
    assert result == {"a": "b", "c": "d"}


def test_parse_dict_header_no_value():
    result = parse_dict_header("foo")
    assert result == {"foo": None}


def test_parse_dict_header_quoted_value():
    result = parse_dict_header('a="b, c"')
    assert result == {"a": "b, c"}


def test_parse_dict_header_unclosed_quote():
    result = parse_dict_header('"unclosed=value')
    assert result == {}


def test_parse_dict_header_star_key_utf8():
    result = parse_dict_header("filename*=UTF-8''test.txt")
    assert result == {"filename": "test.txt"}


def test_parse_dict_header_star_key_unknown_encoding():
    result = parse_dict_header("filename*=UNKNOWN''test.txt")
    assert "filename" in result


# ---------------------------------------------------------------------------
# parse_options_header
# ---------------------------------------------------------------------------


def test_parse_options_header_none():
    assert parse_options_header(None) == ("", {})


def test_parse_options_header_empty():
    assert parse_options_header("") == ("", {})


def test_parse_options_header_basic():
    value, options = parse_options_header("text/html; charset=UTF-8")
    assert value == "text/html"
    assert options == {"charset": "UTF-8"}


def test_parse_options_header_quoted_value():
    value, options = parse_options_header('attachment; filename="test file.txt"')
    assert value == "attachment"
    assert options["filename"] == "test file.txt"


def test_parse_options_header_no_params():
    value, options = parse_options_header("text/plain")
    assert value == "text/plain"
    assert options == {}


def test_parse_options_header_star_charset():
    value, options = parse_options_header("attachment; filename*=UTF-8''test.txt")
    assert value == "attachment"
    assert options.get("filename") == "test.txt"


def test_parse_options_header_continuation():
    value, options = parse_options_header(
        "attachment; filename*0=foo; filename*1=bar"
    )
    assert value == "attachment"
    assert options.get("filename") == "foobar"


def test_parse_options_header_escaped_quote():
    value, options = parse_options_header('form-data; name="field\\"name"')
    assert value == "form-data"
    assert options["name"] == 'field"name'


def test_parse_options_header_percent_22():
    value, options = parse_options_header('form-data; name="field%22name"')
    assert value == "form-data"
    assert options["name"] == 'field"name'


# ---------------------------------------------------------------------------
# quote_etag / unquote_etag
# ---------------------------------------------------------------------------


def test_quote_etag_basic():
    assert quote_etag("abc") == '"abc"'


def test_quote_etag_weak():
    assert quote_etag("abc", weak=True) == 'W/"abc"'


def test_quote_etag_invalid():
    with pytest.raises(ValueError):
        quote_etag('"bad"')


def test_unquote_etag_none():
    assert unquote_etag(None) == (None, None)


def test_unquote_etag_empty():
    assert unquote_etag("") == (None, None)


def test_unquote_etag_strong():
    assert unquote_etag('"foo"') == ("foo", False)


def test_unquote_etag_weak():
    assert unquote_etag('W/"bar"') == ("bar", True)


def test_unquote_etag_lowercase_w():
    assert unquote_etag('w/"bar"') == ("bar", True)


# ---------------------------------------------------------------------------
# generate_etag
# ---------------------------------------------------------------------------


def test_generate_etag():
    tag = generate_etag(b"hello")
    assert isinstance(tag, str)
    assert len(tag) == 64  # SHA3-256 hex


# ---------------------------------------------------------------------------
# parse_date
# ---------------------------------------------------------------------------


def test_parse_date_valid():
    dt = parse_date("Thu, 01 Jan 2015 00:00:00 GMT")
    assert dt is not None
    assert dt.year == 2015


def test_parse_date_none():
    assert parse_date(None) is None


def test_parse_date_invalid():
    assert parse_date("not a date") is None


def test_parse_date_no_timezone():
    # Should assume UTC
    dt = parse_date("Thu, 01 Jan 2015 00:00:00")
    # May return None if format is unrecognized, just check it doesn't raise
    # In practice email.utils.parsedate_to_datetime may fail without TZ
    assert dt is None or dt.tzinfo is not None


# ---------------------------------------------------------------------------
# http_date
# ---------------------------------------------------------------------------


def test_http_date_default():
    result = http_date()
    assert isinstance(result, str)
    assert len(result) > 0


def test_http_date_datetime():
    dt = datetime(2015, 1, 1, tzinfo=timezone.utc)
    result = http_date(dt)
    assert "2015" in result


def test_http_date_date_object():
    d = date(2015, 1, 1)
    result = http_date(d)
    assert "2015" in result


def test_http_date_timestamp():
    result = http_date(0.0)
    assert isinstance(result, str)


def test_http_date_struct_time():
    st = struct_time((2015, 1, 1, 0, 0, 0, 0, 0, 0))
    result = http_date(st)
    assert isinstance(result, str)


# ---------------------------------------------------------------------------
# parse_age / dump_age
# ---------------------------------------------------------------------------


def test_parse_age_none():
    assert parse_age(None) is None


def test_parse_age_empty():
    assert parse_age("") is None


def test_parse_age_valid():
    assert parse_age("100") == timedelta(seconds=100)


def test_parse_age_invalid():
    assert parse_age("abc") is None


def test_parse_age_negative():
    assert parse_age("-1") is None


def test_parse_age_zero():
    assert parse_age("0") == timedelta(seconds=0)


def test_dump_age_none():
    assert dump_age(None) is None


def test_dump_age_int():
    assert dump_age(60) == "60"


def test_dump_age_timedelta():
    assert dump_age(timedelta(seconds=120)) == "120"


def test_dump_age_negative():
    with pytest.raises(ValueError):
        dump_age(-1)


def test_dump_age_zero():
    assert dump_age(0) == "0"


# ---------------------------------------------------------------------------
# remove_entity_headers / remove_hop_by_hop_headers
# ---------------------------------------------------------------------------


def test_remove_entity_headers():
    headers = [
        ("Content-Type", "text/html"),
        ("Content-Length", "100"),
        ("X-Custom", "value"),
        ("Expires", "Thu, 01 Jan 2099 00:00:00 GMT"),
    ]
    remove_entity_headers(headers)
    keys = [k for k, _ in headers]
    assert "Content-Type" not in keys
    assert "Content-Length" not in keys
    assert "X-Custom" in keys
    assert "Expires" in keys  # Expires is allowed by default


def test_remove_entity_headers_custom_allowed():
    headers = [("Content-Type", "text/html"), ("Expires", "some date")]
    remove_entity_headers(headers, allowed=())
    keys = [k for k, _ in headers]
    assert "Content-Type" not in keys
    assert "Expires" not in keys


def test_remove_hop_by_hop_headers():
    headers = [
        ("Connection", "keep-alive"),
        ("X-Custom", "value"),
        ("Transfer-Encoding", "chunked"),
    ]
    remove_hop_by_hop_headers(headers)
    keys = [k for k, _ in headers]
    assert "Connection" not in keys
    assert "Transfer-Encoding" not in keys
    assert "X-Custom" in keys


# ---------------------------------------------------------------------------
# is_entity_header / is_hop_by_hop_header
# ---------------------------------------------------------------------------


def test_is_entity_header_true():
    assert is_entity_header("content-type") is True


def test_is_entity_header_false():
    assert is_entity_header("x-custom") is False


def test_is_entity_header_case_insensitive():
    assert is_entity_header("Content-Type") is True


def test_is_hop_by_hop_header_true():
    assert is_hop_by_hop_header("connection") is True


def test_is_hop_by_hop_header_false():
    assert is_hop_by_hop_header("content-type") is False


def test_is_hop_by_hop_header_case_insensitive():
    assert is_hop_by_hop_header("Connection") is True


# ---------------------------------------------------------------------------
# dump_cookie
# ---------------------------------------------------------------------------


def test_dump_cookie_basic():
    result = dump_cookie("session", "abc123")
    assert result.startswith("session=abc123")


def test_dump_cookie_with_path():
    result = dump_cookie("s", "v", path="/app")
    assert "Path=/app" in result


def test_dump_cookie_no_path():
    result = dump_cookie("s", "v", path=None)
    assert "Path" not in result


def test_dump_cookie_secure():
    result = dump_cookie("s", "v", secure=True)
    assert "Secure" in result


def test_dump_cookie_httponly():
    result = dump_cookie("s", "v", httponly=True)
    assert "HttpOnly" in result


def test_dump_cookie_max_age_int():
    result = dump_cookie("s", "v", max_age=3600, sync_expires=False)
    assert "Max-Age=3600" in result


def test_dump_cookie_max_age_timedelta():
    result = dump_cookie("s", "v", max_age=timedelta(hours=1), sync_expires=False)
    assert "Max-Age=3600" in result


def test_dump_cookie_samesite_strict():
    result = dump_cookie("s", "v", samesite="Strict")
    assert "SameSite=Strict" in result


def test_dump_cookie_samesite_invalid():
    with pytest.raises(ValueError):
        dump_cookie("s", "v", samesite="Invalid")


def test_dump_cookie_partitioned():
    result = dump_cookie("s", "v", partitioned=True)
    assert "Partitioned" in result
    assert "Secure" in result


def test_dump_cookie_value_with_special_chars():
    result = dump_cookie("s", "hello world")
    assert "s=" in result


def test_dump_cookie_domain():
    result = dump_cookie("s", "v", domain="example.com")
    assert "Domain=example.com" in result


def test_dump_cookie_expires_datetime():
    dt = datetime(2030, 1, 1, tzinfo=timezone.utc)
    result = dump_cookie("s", "v", expires=dt)
    assert "Expires=" in result


def test_dump_cookie_expires_str():
    result = dump_cookie("s", "v", expires="Thu, 01 Jan 2030 00:00:00 GMT")
    assert "Expires=Thu, 01 Jan 2030 00:00:00 GMT" in result


def test_dump_cookie_max_size_warning():
    with pytest.warns(UserWarning):
        dump_cookie("s", "v" * 5000, max_size=100)


# ---------------------------------------------------------------------------
# is_byte_range_valid
# ---------------------------------------------------------------------------


def test_is_byte_range_valid_both_none():
    assert is_byte_range_valid(None, None, 100) is True


def test_is_byte_range_valid_only_start_none():
    assert is_byte_range_valid(None, 10, 100) is False


def test_is_byte_range_valid_only_stop_none():
    assert is_byte_range_valid(0, None, 100) is False


def test_is_byte_range_valid_no_length():
    assert is_byte_range_valid(0, 10, None) is True


def test_is_byte_range_valid_start_equal_stop():
    assert is_byte_range_valid(5, 5, 100) is False


def test_is_byte_range_valid_start_gt_stop():
    assert is_byte_range_valid(10, 5, 100) is False


def test_is_byte_range_valid_out_of_length():
    # start must be < length; stop can exceed length
    assert is_byte_range_valid(100, 200, 50) is False


def test_is_byte_range_valid_valid():
    assert is_byte_range_valid(0, 50, 100) is True


def test_is_byte_range_valid_none_none_none():
    assert is_byte_range_valid(None, None, None) is True


# ---------------------------------------------------------------------------
# __getattr__ deprecated aliases (module-level)
# ---------------------------------------------------------------------------


def test_getattr_http_status_codes():
    with pytest.warns(DeprecationWarning, match="HTTP_STATUS_CODES"):
        codes = http.HTTP_STATUS_CODES
    assert isinstance(codes, dict)


def test_getattr_parse_accept_header():
    with pytest.warns(DeprecationWarning, match="parse_accept_header"):
        func = http.parse_accept_header
    assert callable(func)


def test_getattr_parse_set_header():
    with pytest.warns(DeprecationWarning, match="parse_set_header"):
        func = http.parse_set_header
    assert callable(func)


def test_getattr_unknown_raises():
    with pytest.raises(AttributeError):
        _ = http.nonexistent_function


def test_getattr_parse_etags():
    with pytest.warns(DeprecationWarning, match="parse_etags"):
        func = http.parse_etags
    assert callable(func)


def test_getattr_parse_range_header():
    with pytest.warns(DeprecationWarning, match="parse_range_header"):
        func = http.parse_range_header
    assert callable(func)


def test_getattr_parse_if_range_header():
    with pytest.warns(DeprecationWarning, match="parse_if_range_header"):
        func = http.parse_if_range_header
    assert callable(func)


def test_getattr_parse_cache_control_header():
    with pytest.warns(DeprecationWarning, match="parse_cache_control_header"):
        func = http.parse_cache_control_header
    assert callable(func)


def test_getattr_parse_csp_header():
    with pytest.warns(DeprecationWarning, match="parse_csp_header"):
        func = http.parse_csp_header
    assert callable(func)


def test_getattr_parse_content_range_header():
    with pytest.warns(DeprecationWarning, match="parse_content_range_header"):
        func = http.parse_content_range_header
    assert callable(func)


def test_getattr_dump_csp_header():
    with pytest.warns(DeprecationWarning, match="dump_csp_header"):
        func = http.dump_csp_header
    assert callable(func)


# ---------------------------------------------------------------------------
# Deprecated internal function wrappers
# ---------------------------------------------------------------------------


def test_parse_accept_header_call():
    with pytest.warns(DeprecationWarning):
        from werkzeug.http import _parse_accept_header

        result = _parse_accept_header("text/html, application/json;q=0.9")
    assert result is not None


def test_parse_cache_control_header_call():
    with pytest.warns(DeprecationWarning):
        from werkzeug.http import _parse_cache_control_header

        result = _parse_cache_control_header("no-cache, max-age=0")
    assert result is not None


def test_parse_csp_header_call():
    with pytest.warns(DeprecationWarning):
        from werkzeug.http import _parse_csp_header

        result = _parse_csp_header("default-src 'self'")
    assert result is not None


def test_parse_set_header_call():
    with pytest.warns(DeprecationWarning):
        from werkzeug.http import _parse_set_header

        result = _parse_set_header("token, another")
    assert "token" in result


def test_parse_if_range_header_call():
    with pytest.warns(DeprecationWarning):
        from werkzeug.http import _parse_if_range_header

        result = _parse_if_range_header('"some-etag"')
    assert result is not None


def test_parse_range_header_call():
    with pytest.warns(DeprecationWarning):
        from werkzeug.http import _parse_range_header

        result = _parse_range_header("bytes=0-499")
    assert result is not None


def test_parse_content_range_header_call():
    with pytest.warns(DeprecationWarning):
        from werkzeug.http import _parse_content_range_header

        result = _parse_content_range_header("bytes 0-499/1234")
    assert result is not None


def test_parse_content_range_header_none():
    with pytest.warns(DeprecationWarning):
        from werkzeug.http import _parse_content_range_header

        result = _parse_content_range_header(None)
    assert result is None


def test_parse_etags_call():
    with pytest.warns(DeprecationWarning):
        from werkzeug.http import _parse_etags

        result = _parse_etags('"foo", "bar"')
    assert result is not None


def test_dump_csp_header_call():
    with pytest.warns(DeprecationWarning):
        from werkzeug.http import _dump_csp_header
        from werkzeug.datastructures import ContentSecurityPolicy

        csp = ContentSecurityPolicy.from_header("default-src 'self'")
        result = _dump_csp_header(csp)
    assert "default-src" in result
