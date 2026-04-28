"""Tests for werkzeug.datastructures.accept module."""
from __future__ import annotations

import warnings

import pytest

from werkzeug.datastructures.accept import (
    Accept,
    LanguageAccept,
    MIMEAccept,
    _CharsetAccept,
    _normalize_lang,
    _normalize_mime,
)


class TestAcceptInit:
    def test_none_values_not_provided(self):
        a = Accept(None)
        assert a.provided is False
        assert list(a) == []

    def test_empty_iterable_provided(self):
        a = Accept([])
        assert a.provided is True
        assert list(a) == []

    def test_from_iterable(self):
        a = Accept([("text/html", 1.0), ("text/plain", 0.5)])
        assert a.provided is True
        assert len(a) == 2

    def test_sorted_by_quality(self):
        a = Accept([("text/plain", 0.5), ("text/html", 1.0)])
        assert a[0] == ("text/html", 1.0)
        assert a[1] == ("text/plain", 0.5)

    def test_from_accept_instance(self):
        a1 = Accept([("text/html", 1.0)])
        a2 = Accept(a1)
        assert a2.provided == a1.provided
        assert list(a2) == list(a1)

    def test_from_accept_instance_not_provided(self):
        a1 = Accept(None)
        a2 = Accept(a1)
        assert a2.provided is False


class TestAcceptSpecificity:
    def test_wildcard_less_specific(self):
        a = Accept()
        assert a._specificity("*") == (False,)

    def test_value_more_specific(self):
        a = Accept()
        assert a._specificity("text/html") == (True,)


class TestAcceptValueMatches:
    def test_wildcard_matches_any(self):
        a = Accept()
        assert a._value_matches("text/html", "*") is True

    def test_exact_match(self):
        a = Accept()
        assert a._value_matches("text/html", "text/html") is True

    def test_case_insensitive_match(self):
        a = Accept()
        assert a._value_matches("TEXT/HTML", "text/html") is True

    def test_no_match(self):
        a = Accept()
        assert a._value_matches("text/html", "text/plain") is False


class TestAcceptGetItem:
    def test_string_key_returns_quality(self):
        a = Accept([("text/html", 0.9)])
        assert a["text/html"] == 0.9

    def test_string_key_missing_returns_zero(self):
        a = Accept([("text/html", 0.9)])
        assert a["text/plain"] == 0.0

    def test_int_key_returns_tuple(self):
        a = Accept([("text/html", 1.0)])
        assert a[0] == ("text/html", 1.0)

    def test_slice_returns_list(self):
        a = Accept([("text/html", 1.0), ("text/plain", 0.5)])
        result = a[0:2]
        assert isinstance(result, list)
        assert len(result) == 2


class TestAcceptQuality:
    def test_quality_match(self):
        a = Accept([("text/html", 0.8)])
        assert a.quality("text/html") == 0.8

    def test_quality_wildcard(self):
        a = Accept([("*", 0.5)])
        assert a.quality("anything") == 0.5

    def test_quality_no_match(self):
        a = Accept([("text/html", 1.0)])
        assert a.quality("text/plain") == 0

    def test_quality_empty(self):
        a = Accept([])
        assert a.quality("text/html") == 0


class TestAcceptContains:
    def test_contains_exact_match(self):
        a = Accept([("text/html", 1.0)])
        assert "text/html" in a

    def test_contains_wildcard(self):
        a = Accept([("*", 1.0)])
        assert "anything" in a

    def test_not_contains(self):
        a = Accept([("text/html", 1.0)])
        assert "text/plain" not in a

    def test_contains_empty(self):
        a = Accept([])
        assert "text/html" not in a


class TestAcceptRepr:
    def test_repr_empty(self):
        a = Accept([])
        assert repr(a) == "Accept([])"

    def test_repr_with_values(self):
        a = Accept([("text/html", 1.0)])
        assert "Accept" in repr(a)
        assert "text/html" in repr(a)


class TestAcceptIndex:
    def test_index_found(self):
        a = Accept([("text/html", 1.0), ("text/plain", 0.5)])
        assert a.index("text/html") == 0
        assert a.index("text/plain") == 1

    def test_index_not_found_raises_value_error(self):
        a = Accept([("text/html", 1.0)])
        with pytest.raises(ValueError):
            a.index("text/plain")

    def test_index_with_tuple(self):
        a = Accept([("text/html", 1.0)])
        assert a.index(("text/html", 1.0)) == 0

    def test_index_wildcard(self):
        a = Accept([("*", 1.0)])
        assert a.index("text/html") == 0


class TestAcceptFind:
    def test_find_found(self):
        a = Accept([("text/html", 1.0)])
        assert a.find("text/html") == 0

    def test_find_not_found(self):
        a = Accept([("text/html", 1.0)])
        assert a.find("text/plain") == -1

    def test_find_tuple(self):
        a = Accept([("text/html", 1.0)])
        assert a.find(("text/html", 1.0)) == 0


class TestAcceptValues:
    def test_values_iterator(self):
        a = Accept([("text/html", 1.0), ("text/plain", 0.5)])
        assert list(a.values()) == ["text/html", "text/plain"]

    def test_values_empty(self):
        a = Accept([])
        assert list(a.values()) == []


class TestAcceptFromHeader:
    def test_none_returns_not_provided(self):
        a = Accept.from_header(None)
        assert a.provided is False

    def test_empty_string_returns_not_provided(self):
        a = Accept.from_header("")
        assert a.provided is False

    def test_single_value(self):
        a = Accept.from_header("text/html")
        assert len(a) == 1
        assert a[0][0] == "text/html"
        assert a[0][1] == 1.0

    def test_multiple_values(self):
        a = Accept.from_header("text/html,text/plain;q=0.5")
        assert len(a) == 2

    def test_with_q_value(self):
        a = Accept.from_header("text/html;q=0.8")
        assert a[0][1] == 0.8

    def test_invalid_q_skipped(self):
        a = Accept.from_header("text/html;q=invalid,text/plain")
        assert len(a) == 1
        assert a[0][0] == "text/plain"

    def test_q_out_of_range_skipped(self):
        a = Accept.from_header("text/html;q=2.0,text/plain")
        assert len(a) == 1
        assert a[0][0] == "text/plain"

    def test_q_negative_skipped(self):
        a = Accept.from_header("text/html;q=-1,text/plain")
        assert len(a) == 1
        assert a[0][0] == "text/plain"

    def test_with_options(self):
        a = Accept.from_header("text/html;charset=utf-8")
        assert len(a) == 1


class TestAcceptToHeader:
    def test_empty(self):
        a = Accept([])
        assert a.to_header() == ""

    def test_quality_one(self):
        a = Accept([("text/html", 1.0)])
        assert a.to_header() == "text/html"

    def test_quality_not_one(self):
        a = Accept([("text/html", 0.8)])
        assert a.to_header() == "text/html;q=0.8"

    def test_multiple(self):
        a = Accept([("text/html", 1.0), ("text/plain", 0.5)])
        assert a.to_header() == "text/html,text/plain;q=0.5"


class TestAcceptStr:
    def test_str(self):
        a = Accept([("text/html", 1.0)])
        assert str(a) == "text/html"


class TestAcceptBestMatch:
    def test_best_match_found(self):
        a = Accept([("text/html", 1.0), ("text/plain", 0.5)])
        assert a.best_match(["text/html", "text/plain"]) == "text/html"

    def test_best_match_default(self):
        a = Accept([("text/html", 1.0)])
        assert a.best_match(["text/plain"], default="fallback") == "fallback"

    def test_best_match_none_default(self):
        a = Accept([("text/html", 1.0)])
        assert a.best_match(["text/plain"]) is None

    def test_best_match_wildcard(self):
        a = Accept([("*", 1.0)])
        assert a.best_match(["text/html"]) == "text/html"

    def test_best_match_quality_zero(self):
        a = Accept([("text/html", 0)])
        assert a.best_match(["text/html"]) is None

    def test_best_match_specificity(self):
        a = Accept([("text/html", 1.0), ("*", 1.0)])
        # more specific match should win
        result = a.best_match(["text/html", "text/plain"])
        assert result == "text/html"


class TestAcceptBest:
    def test_best_empty(self):
        a = Accept([])
        assert a.best is None

    def test_best_returns_first(self):
        a = Accept([("text/html", 1.0), ("text/plain", 0.5)])
        assert a.best == "text/html"


class TestNormalizeMime:
    def test_simple_mime(self):
        assert _normalize_mime("text/html") == ["text", "html"]

    def test_lowercase(self):
        assert _normalize_mime("TEXT/HTML") == ["text", "html"]

    def test_with_params(self):
        result = _normalize_mime("text/html; charset=utf-8")
        assert "text" in result
        assert "html" in result


class TestMIMEAcceptSpecificity:
    def test_wildcard_star_star(self):
        m = MIMEAccept()
        s = m._specificity("*/*")
        assert s == (False, False)

    def test_type_subtype(self):
        m = MIMEAccept()
        s = m._specificity("text/html")
        assert s == (True, True)


class TestMIMEAcceptValueMatches:
    def test_no_slash_in_item_returns_false(self):
        m = MIMEAccept()
        assert m._value_matches("text/html", "noSlash") is False

    def test_no_slash_in_value_raises(self):
        m = MIMEAccept()
        with pytest.raises(ValueError):
            m._value_matches("noSlash", "text/html")

    def test_invalid_value_type_star(self):
        m = MIMEAccept()
        with pytest.raises(ValueError):
            m._value_matches("*/html", "text/html")

    def test_star_star_matches_any(self):
        m = MIMEAccept()
        assert m._value_matches("text/html", "*/*") is True

    def test_value_star_star_matches_any(self):
        m = MIMEAccept()
        assert m._value_matches("*/*", "text/html") is True

    def test_exact_match(self):
        m = MIMEAccept()
        assert m._value_matches("text/html", "text/html") is True

    def test_subtype_wildcard(self):
        m = MIMEAccept()
        assert m._value_matches("text/html", "text/*") is True

    def test_type_mismatch(self):
        m = MIMEAccept()
        assert m._value_matches("text/html", "application/json") is False

    def test_invalid_client_star_subtype(self):
        m = MIMEAccept()
        assert m._value_matches("text/html", "*/html") is False


class TestMIMEAcceptProperties:
    def test_accept_html_true(self):
        m = MIMEAccept.from_header("text/html")
        assert m.accept_html is True

    def test_accept_html_via_xhtml(self):
        m = MIMEAccept.from_header("application/xhtml+xml")
        assert m.accept_html is True

    def test_accept_html_false(self):
        m = MIMEAccept.from_header("text/plain")
        assert m.accept_html is False

    def test_accept_xhtml_true(self):
        m = MIMEAccept.from_header("application/xhtml+xml")
        assert m.accept_xhtml is True

    def test_accept_xhtml_via_xml(self):
        m = MIMEAccept.from_header("application/xml")
        assert m.accept_xhtml is True

    def test_accept_xhtml_false(self):
        m = MIMEAccept.from_header("text/plain")
        assert m.accept_xhtml is False

    def test_accept_json_true(self):
        m = MIMEAccept.from_header("application/json")
        assert m.accept_json is True

    def test_accept_json_false(self):
        m = MIMEAccept.from_header("text/html")
        assert m.accept_json is False


class TestNormalizeLang:
    def test_simple(self):
        assert _normalize_lang("en") == ["en"]

    def test_hyphen_delimited(self):
        assert _normalize_lang("en-US") == ["en", "us"]

    def test_underscore_delimited(self):
        assert _normalize_lang("en_US") == ["en", "us"]

    def test_uppercase(self):
        assert _normalize_lang("EN") == ["en"]


class TestLanguageAcceptValueMatches:
    def test_wildcard_matches(self):
        la = LanguageAccept()
        assert la._value_matches("en", "*") is True

    def test_exact_match(self):
        la = LanguageAccept()
        assert la._value_matches("en", "en") is True

    def test_normalized_match(self):
        la = LanguageAccept()
        assert la._value_matches("en-US", "en_US") is True

    def test_no_match(self):
        la = LanguageAccept()
        assert la._value_matches("en", "fr") is False


class TestLanguageAcceptBestMatch:
    def test_exact_match(self):
        la = LanguageAccept.from_header("en-US")
        assert la.best_match(["en-US", "fr"]) == "en-US"

    def test_fallback_to_primary(self):
        la = LanguageAccept.from_header("en-US")
        assert la.best_match(["en", "fr"]) == "en"

    def test_fallback_match_primary_to_full(self):
        la = LanguageAccept.from_header("en")
        assert la.best_match(["en-US", "fr"]) == "en-US"

    def test_default_returned(self):
        la = LanguageAccept.from_header("en")
        assert la.best_match(["fr", "de"], default="fallback") == "fallback"

    def test_none_default(self):
        la = LanguageAccept.from_header("en")
        assert la.best_match(["fr"]) is None


class TestCharsetAcceptValueMatches:
    def test_wildcard_matches(self):
        ca = _CharsetAccept([("*", 1.0)])
        assert "utf-8" in ca

    def test_normalized_match(self):
        ca = _CharsetAccept([("utf-8", 1.0)])
        assert "UTF-8" in ca

    def test_no_match(self):
        ca = _CharsetAccept([("utf-8", 1.0)])
        assert "latin-1" not in ca

    def test_unknown_charset_fallback(self):
        ca = _CharsetAccept([("unknown-charset", 1.0)])
        assert "unknown-charset" in ca


class TestModuleGetattr:
    def test_charset_accept_deprecated(self):
        import werkzeug.datastructures.accept as accept_module

        with warnings.catch_warnings(record=True) as w:
            warnings.simplefilter("always")
            cls = accept_module.CharsetAccept
            assert len(w) == 1
            assert issubclass(w[0].category, DeprecationWarning)
            assert cls is _CharsetAccept

    def test_unknown_attr_raises(self):
        import werkzeug.datastructures.accept as accept_module

        with pytest.raises(AttributeError):
            _ = accept_module.NonExistentAttr
