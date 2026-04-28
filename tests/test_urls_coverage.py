from __future__ import annotations

import codecs

import pytest

from werkzeug.urls import _codec_error_url_quote
from werkzeug.urls import _decode_idna
from werkzeug.urls import _make_unquote_part
from werkzeug.urls import _urlencode
from werkzeug.urls import iri_to_uri
from werkzeug.urls import uri_to_iri


class TestCodecErrorUrlQuote:
    def test_codec_error_url_quote_basic(self):
        # Simulate a UnicodeDecodeError with invalid bytes
        error = UnicodeDecodeError("utf-8", b"\xff\xfe", 0, 2, "invalid bytes")
        result, end = _codec_error_url_quote(error)
        assert result == "%FF%FE"
        assert end == 2

    def test_codec_error_url_quote_single_byte(self):
        error = UnicodeDecodeError("utf-8", b"\x80", 0, 1, "invalid byte")
        result, end = _codec_error_url_quote(error)
        assert result == "%80"
        assert end == 1

    def test_codec_error_registered(self):
        # Verify the error handler is registered
        handler = codecs.lookup_error("werkzeug.url_quote")
        assert handler is _codec_error_url_quote


class TestMakeUnquotePart:
    def test_make_unquote_part_returns_callable(self):
        func = _make_unquote_part("test", "/?")
        assert callable(func)

    def test_make_unquote_part_function_name(self):
        func = _make_unquote_part("path", "/?")
        assert func.__name__ == "_unquote_path"

    def test_unquote_partial_basic(self):
        func = _make_unquote_part("test", "/?#")
        # %C3%A5 = å in UTF-8 - should be unquoted since å is not in safe chars
        result = func("%C3%A5")
        assert result == "å"

    def test_unquote_partial_preserves_safe_chars(self):
        # chars in safe list should remain quoted
        func = _make_unquote_part("query", "/?#&=+")
        result = func("%2F")  # / is in safe chars, should stay quoted
        assert result == "%2F"

    def test_unquote_partial_mixed_content(self):
        # %20 is space - the _always_unsafe includes chars < 0x21, but the safe chars
        # passed to _make_unquote_part here only protect /?# from unquoting.
        # %20 (space) will be unquoted since space is not in the safe chars list for this func.
        func = _make_unquote_part("fragment", "/?#")
        result = func("hello%20world")
        assert result == "hello world"

    def test_unquote_partial_empty_string(self):
        func = _make_unquote_part("test", "/?")
        result = func("")
        assert result == ""

    def test_unquote_partial_no_percent_encoding(self):
        func = _make_unquote_part("test", "/?")
        result = func("hello")
        assert result == "hello"

    def test_unquote_partial_invalid_utf8_stays_quoted(self):
        func = _make_unquote_part("path", "/?#")
        # %DF alone is invalid UTF-8 sequence (incomplete), should stay quoted
        result = func("%DF")
        assert result == "%DF"


class TestUriToIri:
    def test_uri_to_iri_basic(self):
        result = uri_to_iri("http://xn--n3h.net/p%C3%A5th?q=%C3%A8ry%DF")
        assert result == "http://\u2603.net/p\xe5th?q=\xe8ry%DF"

    def test_uri_to_iri_simple_url(self):
        result = uri_to_iri("http://example.com/path")
        assert result == "http://example.com/path"

    def test_uri_to_iri_with_query(self):
        result = uri_to_iri("http://example.com/?q=hello")
        assert result == "http://example.com/?q=hello"

    def test_uri_to_iri_with_fragment(self):
        result = uri_to_iri("http://example.com/#section")
        assert result == "http://example.com/#section"

    def test_uri_to_iri_with_port(self):
        result = uri_to_iri("http://example.com:8080/path")
        assert result == "http://example.com:8080/path"

    def test_uri_to_iri_with_auth(self):
        result = uri_to_iri("http://user@example.com/")
        assert result == "http://user@example.com/"

    def test_uri_to_iri_with_auth_and_password(self):
        result = uri_to_iri("http://user:pass@example.com/")
        assert result == "http://user:pass@example.com/"

    def test_uri_to_iri_no_host(self):
        result = uri_to_iri("/relative/path?q=1")
        assert result == "/relative/path?q=1"

    def test_uri_to_iri_ipv6(self):
        result = uri_to_iri("http://[::1]/path")
        assert result == "http://[::1]/path"

    def test_uri_to_iri_decoded_path(self):
        result = uri_to_iri("http://example.com/p%C3%A5th")
        assert result == "http://example.com/påth"


class TestIriToUri:
    def test_iri_to_uri_basic(self):
        result = iri_to_uri("http://\u2603.net/p\xe5th?q=\xe8ry%DF")
        assert result == "http://xn--n3h.net/p%C3%A5th?q=%C3%A8ry%DF"

    def test_iri_to_uri_simple_url(self):
        result = iri_to_uri("http://example.com/path")
        assert result == "http://example.com/path"

    def test_iri_to_uri_with_query(self):
        result = iri_to_uri("http://example.com/?q=hello")
        assert result == "http://example.com/?q=hello"

    def test_iri_to_uri_with_fragment(self):
        result = iri_to_uri("http://example.com/#section")
        assert result == "http://example.com/#section"

    def test_iri_to_uri_with_port(self):
        result = iri_to_uri("http://example.com:8080/path")
        assert result == "http://example.com:8080/path"

    def test_iri_to_uri_with_auth(self):
        result = iri_to_uri("http://user@example.com/")
        assert result == "http://user@example.com/"

    def test_iri_to_uri_with_auth_and_password(self):
        result = iri_to_uri("http://user:pass@example.com/")
        assert result == "http://user:pass@example.com/"

    def test_iri_to_uri_no_host(self):
        result = iri_to_uri("/relative/path?q=1")
        assert result == "/relative/path?q=1"

    def test_iri_to_uri_ipv6(self):
        result = iri_to_uri("http://[::1]/path")
        assert result == "http://[::1]/path"

    def test_iri_to_uri_non_ascii_path(self):
        result = iri_to_uri("http://example.com/päth")
        assert result == "http://example.com/p%C3%A4th"


class TestDecodeIdna:
    def test_decode_idna_ascii_domain(self):
        result = _decode_idna("example.com")
        assert result == "example.com"

    def test_decode_idna_punycode(self):
        result = _decode_idna("xn--n3h.net")
        assert result == "\u2603.net"

    def test_decode_idna_already_unicode(self):
        # Non-ASCII domain is returned as-is
        result = _decode_idna("\u2603.net")
        assert result == "\u2603.net"

    def test_decode_idna_invalid_punycode_part(self):
        # A label that is not valid punycode - it falls back to ascii decode
        result = _decode_idna("valid.invalid")
        assert result == "valid.invalid"

    def test_decode_idna_simple(self):
        result = _decode_idna("localhost")
        assert result == "localhost"


class TestUrlencode:
    def test_urlencode_dict(self):
        result = _urlencode({"key": "value"})
        assert result == "key=value"

    def test_urlencode_list_of_tuples(self):
        result = _urlencode([("a", "1"), ("b", "2")])
        assert result == "a=1&b=2"

    def test_urlencode_filters_none_values(self):
        result = _urlencode([("a", "1"), ("b", None)])
        assert result == "a=1"

    def test_urlencode_special_chars(self):
        result = _urlencode({"q": "hello world"})
        assert "q=hello+world" in result or "q=hello%20world" in result

    def test_urlencode_empty(self):
        result = _urlencode({})
        assert result == ""

    def test_urlencode_multiple_values(self):
        result = _urlencode([("key", "v1"), ("key", "v2")])
        assert "key=v1" in result
        assert "key=v2" in result
