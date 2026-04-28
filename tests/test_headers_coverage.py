"""Tests for werkzeug.datastructures.headers module."""
from __future__ import annotations

import copy

import pytest

from werkzeug.datastructures.headers import Headers, EnvironHeaders, _options_header_vkw, _str_header_value


class TestHeadersInit:
    def test_init_no_defaults(self):
        h = Headers()
        assert len(h) == 0

    def test_init_with_list(self):
        h = Headers([("Content-Type", "text/html"), ("X-Foo", "bar")])
        assert h["Content-Type"] == "text/html"
        assert h["X-Foo"] == "bar"

    def test_init_with_dict(self):
        h = Headers({"Content-Type": "text/html"})
        assert h["Content-Type"] == "text/html"

    def test_init_with_none(self):
        h = Headers(None)
        assert len(h) == 0


class TestHeadersGetItem:
    def test_getitem_by_string(self):
        h = Headers([("Content-Type", "text/html")])
        assert h["Content-Type"] == "text/html"

    def test_getitem_by_int(self):
        h = Headers([("Content-Type", "text/html"), ("X-Foo", "bar")])
        assert h[0] == ("Content-Type", "text/html")
        assert h[1] == ("X-Foo", "bar")

    def test_getitem_by_slice(self):
        h = Headers([("Content-Type", "text/html"), ("X-Foo", "bar")])
        sliced = h[0:1]
        assert isinstance(sliced, Headers)
        assert len(sliced) == 1

    def test_getitem_missing_key(self):
        h = Headers()
        with pytest.raises(KeyError):
            h["Missing"]


class TestHeadersGetKey:
    def test_get_key_case_insensitive(self):
        h = Headers([("Content-Type", "text/html")])
        assert h._get_key("content-type") == "text/html"
        assert h._get_key("CONTENT-TYPE") == "text/html"

    def test_get_key_missing_raises(self):
        h = Headers()
        with pytest.raises(KeyError):
            h._get_key("Missing")


class TestHeadersEq:
    def test_eq_same_headers(self):
        h1 = Headers([("Content-Type", "text/html")])
        h2 = Headers([("content-type", "text/html")])
        assert h1 == h2

    def test_eq_different_headers(self):
        h1 = Headers([("Content-Type", "text/html")])
        h2 = Headers([("Content-Type", "application/json")])
        assert h1 != h2

    def test_eq_different_type(self):
        h = Headers([("Content-Type", "text/html")])
        assert h.__eq__({"Content-Type": "text/html"}) is NotImplemented

    def test_lowered_inner_function(self):
        h1 = Headers([("X-Foo", "bar")])
        h2 = Headers([("x-foo", "bar")])
        assert h1 == h2


class TestHeadersGet:
    def test_get_existing_key(self):
        h = Headers([("Content-Type", "text/html")])
        assert h.get("Content-Type") == "text/html"

    def test_get_missing_key_returns_none(self):
        h = Headers()
        assert h.get("Missing") is None

    def test_get_missing_key_returns_default(self):
        h = Headers()
        assert h.get("Missing", "default") == "default"

    def test_get_with_type(self):
        h = Headers([("Content-Length", "42")])
        assert h.get("Content-Length", type=int) == 42

    def test_get_with_type_conversion_error(self):
        h = Headers([("Content-Length", "not-a-number")])
        assert h.get("Content-Length", default=0, type=int) == 0

    def test_get_with_type_no_key(self):
        h = Headers()
        assert h.get("Missing", type=int) is None


class TestHeadersGetList:
    def test_getlist_existing_key(self):
        h = Headers([("X-Foo", "bar"), ("X-Foo", "baz")])
        result = h.getlist("X-Foo")
        assert result == ["bar", "baz"]

    def test_getlist_missing_key(self):
        h = Headers()
        assert h.getlist("Missing") == []

    def test_getlist_with_type(self):
        h = Headers([("X-Num", "1"), ("X-Num", "2"), ("X-Num", "invalid")])
        result = h.getlist("X-Num", type=int)
        assert result == [1, 2]

    def test_getlist_with_type_no_key(self):
        h = Headers()
        assert h.getlist("Missing", type=int) == []

    def test_getlist_case_insensitive(self):
        h = Headers([("Content-Type", "text/html")])
        assert h.getlist("content-type") == ["text/html"]


class TestHeadersGetAll:
    def test_get_all(self):
        h = Headers([("X-Foo", "bar"), ("X-Foo", "baz")])
        assert h.get_all("X-Foo") == ["bar", "baz"]

    def test_get_all_missing(self):
        h = Headers()
        assert h.get_all("Missing") == []


class TestHeadersItems:
    def test_items(self):
        h = Headers([("Content-Type", "text/html"), ("X-Foo", "bar")])
        items = list(h.items())
        assert ("Content-Type", "text/html") in items
        assert ("X-Foo", "bar") in items

    def test_items_lower(self):
        h = Headers([("Content-Type", "text/html")])
        items = list(h.items(lower=True))
        assert ("content-type", "text/html") in items

    def test_items_no_lower(self):
        h = Headers([("Content-Type", "text/html")])
        items = list(h.items(lower=False))
        assert ("Content-Type", "text/html") in items


class TestHeadersKeys:
    def test_keys(self):
        h = Headers([("Content-Type", "text/html"), ("X-Foo", "bar")])
        keys = list(h.keys())
        assert "Content-Type" in keys
        assert "X-Foo" in keys

    def test_keys_lower(self):
        h = Headers([("Content-Type", "text/html")])
        keys = list(h.keys(lower=True))
        assert "content-type" in keys


class TestHeadersValues:
    def test_values(self):
        h = Headers([("Content-Type", "text/html"), ("X-Foo", "bar")])
        values = list(h.values())
        assert "text/html" in values
        assert "bar" in values


class TestHeadersExtend:
    def test_extend_with_list(self):
        h = Headers()
        h.extend([("X-Foo", "bar")])
        assert h["X-Foo"] == "bar"

    def test_extend_with_dict(self):
        h = Headers()
        h.extend({"X-Foo": "bar"})
        assert h["X-Foo"] == "bar"

    def test_extend_with_kwargs(self):
        h = Headers()
        h.extend(None, **{"X-Foo": "bar"})
        assert h["X-Foo"] == "bar"

    def test_extend_with_headers(self):
        h1 = Headers([("X-Foo", "bar")])
        h2 = Headers()
        h2.extend(h1)
        assert h2["X-Foo"] == "bar"


class TestHeadersDelItem:
    def test_delitem_by_string(self):
        h = Headers([("Content-Type", "text/html")])
        del h["Content-Type"]
        assert "Content-Type" not in h

    def test_delitem_by_int(self):
        h = Headers([("Content-Type", "text/html"), ("X-Foo", "bar")])
        del h[0]
        assert len(h) == 1

    def test_delitem_by_slice(self):
        h = Headers([("Content-Type", "text/html"), ("X-Foo", "bar")])
        del h[0:1]
        assert len(h) == 1


class TestHeadersDelKey:
    def test_del_key_removes_all_occurrences(self):
        h = Headers([("X-Foo", "bar"), ("X-Foo", "baz"), ("Y-Bar", "qux")])
        h._del_key("X-Foo")
        assert "X-Foo" not in h
        assert "Y-Bar" in h

    def test_del_key_case_insensitive(self):
        h = Headers([("Content-Type", "text/html")])
        h._del_key("content-type")
        assert "Content-Type" not in h


class TestHeadersRemove:
    def test_remove_existing_key(self):
        h = Headers([("X-Foo", "bar")])
        h.remove("X-Foo")
        assert "X-Foo" not in h

    def test_remove_missing_key(self):
        h = Headers()
        h.remove("Missing")  # should not raise


class TestHeadersPop:
    def test_pop_no_key_returns_last(self):
        h = Headers([("X-Foo", "bar"), ("X-Bar", "baz")])
        result = h.pop()
        assert result == ("X-Bar", "baz")

    def test_pop_by_int(self):
        h = Headers([("X-Foo", "bar"), ("X-Bar", "baz")])
        result = h.pop(0)
        assert result == ("X-Foo", "bar")

    def test_pop_by_string(self):
        h = Headers([("X-Foo", "bar")])
        result = h.pop("X-Foo")
        assert result == "bar"
        assert "X-Foo" not in h

    def test_pop_missing_key_with_default(self):
        h = Headers()
        result = h.pop("Missing", "default")
        assert result == "default"

    def test_pop_missing_key_raises(self):
        h = Headers()
        with pytest.raises(KeyError):
            h.pop("Missing")


class TestHeadersPopItem:
    def test_popitem(self):
        h = Headers([("X-Foo", "bar")])
        result = h.popitem()
        assert result == ("X-Foo", "bar")
        assert len(h) == 0


class TestHeadersContains:
    def test_contains_existing(self):
        h = Headers([("Content-Type", "text/html")])
        assert "Content-Type" in h

    def test_contains_case_insensitive(self):
        h = Headers([("Content-Type", "text/html")])
        assert "content-type" in h

    def test_contains_missing(self):
        h = Headers()
        assert "Missing" not in h


class TestHeadersIter:
    def test_iter(self):
        h = Headers([("X-Foo", "bar"), ("X-Bar", "baz")])
        items = list(h)
        assert ("X-Foo", "bar") in items
        assert ("X-Bar", "baz") in items


class TestHeadersLen:
    def test_len_empty(self):
        h = Headers()
        assert len(h) == 0

    def test_len_non_empty(self):
        h = Headers([("X-Foo", "bar"), ("X-Bar", "baz")])
        assert len(h) == 2


class TestHeadersAdd:
    def test_add_simple(self):
        h = Headers()
        h.add("Content-Type", "text/html")
        assert h["Content-Type"] == "text/html"

    def test_add_with_kwargs(self):
        h = Headers()
        h.add("Content-Disposition", "attachment", filename="foo.png")
        val = h["Content-Disposition"]
        assert "attachment" in val
        assert "filename" in val

    def test_add_multiple(self):
        h = Headers()
        h.add("X-Foo", "bar")
        h.add("X-Foo", "baz")
        assert h.getlist("X-Foo") == ["bar", "baz"]


class TestHeadersAddHeader:
    def test_add_header(self):
        h = Headers()
        h.add_header("Content-Type", "text/html")
        assert h["Content-Type"] == "text/html"


class TestHeadersClear:
    def test_clear(self):
        h = Headers([("X-Foo", "bar")])
        h.clear()
        assert len(h) == 0


class TestHeadersSet:
    def test_set_new_key(self):
        h = Headers()
        h.set("Content-Type", "text/html")
        assert h["Content-Type"] == "text/html"

    def test_set_existing_key_replaces(self):
        h = Headers([("X-Foo", "bar"), ("X-Foo", "baz")])
        h.set("X-Foo", "new")
        assert h.getlist("X-Foo") == ["new"]

    def test_set_with_kwargs(self):
        h = Headers()
        h.set("Content-Type", "text/html", charset="utf-8")
        val = h["Content-Type"]
        assert "text/html" in val

    def test_set_on_empty_list(self):
        h = Headers()
        h.set("X-Foo", "bar")
        assert h["X-Foo"] == "bar"

    def test_set_replaces_first_occurrence(self):
        h = Headers([("A", "1"), ("X-Foo", "old"), ("X-Foo", "old2"), ("B", "2")])
        h.set("X-Foo", "new")
        items = list(h)
        assert ("X-Foo", "new") in items
        assert ("X-Foo", "old") not in items
        assert ("X-Foo", "old2") not in items


class TestHeadersSetList:
    def test_setlist_new_key(self):
        h = Headers()
        h.setlist("X-Foo", ["bar", "baz"])
        assert h.getlist("X-Foo") == ["bar", "baz"]

    def test_setlist_empty_removes(self):
        h = Headers([("X-Foo", "bar")])
        h.setlist("X-Foo", [])
        assert "X-Foo" not in h

    def test_setlist_replaces_existing(self):
        h = Headers([("X-Foo", "old")])
        h.setlist("X-Foo", ["new1", "new2"])
        assert h.getlist("X-Foo") == ["new1", "new2"]


class TestHeadersSetDefault:
    def test_setdefault_existing(self):
        h = Headers([("X-Foo", "bar")])
        result = h.setdefault("X-Foo", "default")
        assert result == "bar"

    def test_setdefault_missing(self):
        h = Headers()
        result = h.setdefault("X-Foo", "default")
        assert result == "default"
        assert h["X-Foo"] == "default"


class TestHeadersSetListDefault:
    def test_setlistdefault_existing(self):
        h = Headers([("X-Foo", "bar")])
        result = h.setlistdefault("X-Foo", ["default"])
        assert result == ["bar"]

    def test_setlistdefault_missing(self):
        h = Headers()
        result = h.setlistdefault("X-Foo", ["a", "b"])
        assert result == ["a", "b"]


class TestHeadersSetItem:
    def test_setitem_by_string(self):
        h = Headers([("X-Foo", "bar")])
        h["X-Foo"] = "new"
        assert h["X-Foo"] == "new"

    def test_setitem_by_int(self):
        h = Headers([("X-Foo", "bar")])
        h[0] = ("X-Foo", "new")
        assert h[0] == ("X-Foo", "new")

    def test_setitem_by_slice(self):
        h = Headers([("X-Foo", "bar"), ("X-Bar", "baz")])
        h[0:1] = [("X-Replaced", "val")]
        assert h[0] == ("X-Replaced", "val")


class TestHeadersUpdate:
    def test_update_with_headers(self):
        h1 = Headers([("X-Foo", "bar")])
        h2 = Headers()
        h2.update(h1)
        assert h2["X-Foo"] == "bar"

    def test_update_with_dict(self):
        h = Headers()
        h.update({"X-Foo": "bar"})
        assert h["X-Foo"] == "bar"

    def test_update_with_dict_list_value(self):
        h = Headers()
        h.update({"X-Foo": ["a", "b"]})
        assert h.getlist("X-Foo") == ["a", "b"]

    def test_update_with_iterable(self):
        h = Headers()
        h.update([("X-Foo", "bar")])
        assert h["X-Foo"] == "bar"

    def test_update_with_kwargs(self):
        h = Headers()
        h.update(None, **{"X-Foo": "bar"})
        assert h["X-Foo"] == "bar"

    def test_update_replaces(self):
        h = Headers([("X-Foo", "old")])
        h.update({"X-Foo": "new"})
        assert h["X-Foo"] == "new"

    def test_update_kwargs_list_value(self):
        h = Headers()
        h.update(None, **{"X-Foo": ["a", "b"]})
        assert h.getlist("X-Foo") == ["a", "b"]


class TestHeadersOr:
    def test_or_creates_new(self):
        h = Headers([("X-Foo", "bar")])
        result = h | {"X-Bar": "baz"}
        assert result["X-Foo"] == "bar"
        assert result["X-Bar"] == "baz"
        assert "X-Bar" not in h

    def test_or_non_mapping(self):
        h = Headers()
        result = h.__or__("not-a-mapping")
        assert result is NotImplemented


class TestHeadersIor:
    def test_ior_updates_in_place(self):
        h = Headers([("X-Foo", "bar")])
        h |= {"X-Bar": "baz"}
        assert h["X-Foo"] == "bar"
        assert h["X-Bar"] == "baz"

    def test_ior_non_mapping_non_iterable(self):
        h = Headers()
        result = h.__ior__(42)
        assert result is NotImplemented


class TestHeadersToWsgiList:
    def test_to_wsgi_list(self):
        h = Headers([("Content-Type", "text/html"), ("X-Foo", "bar")])
        wsgi = h.to_wsgi_list()
        assert isinstance(wsgi, list)
        assert ("Content-Type", "text/html") in wsgi


class TestHeadersCopy:
    def test_copy(self):
        h = Headers([("X-Foo", "bar")])
        h2 = h.copy()
        assert h2["X-Foo"] == "bar"
        h2["X-Foo"] = "new"
        assert h["X-Foo"] == "bar"

    def test_dunder_copy(self):
        h = Headers([("X-Foo", "bar")])
        h2 = copy.copy(h)
        assert h2["X-Foo"] == "bar"


class TestHeadersStr:
    def test_str(self):
        h = Headers([("Content-Type", "text/html")])
        s = str(h)
        assert "Content-Type: text/html" in s

    def test_str_ends_with_crlf(self):
        h = Headers([("X-Foo", "bar")])
        s = str(h)
        assert s.endswith("\r\n")


class TestHeadersRepr:
    def test_repr(self):
        h = Headers([("X-Foo", "bar")])
        r = repr(h)
        assert "Headers" in r


class TestOptionsHeaderVkw:
    def test_options_header_vkw(self):
        result = _options_header_vkw("attachment", {"filename": "foo.png"})
        assert "attachment" in result
        assert "filename" in result

    def test_options_header_vkw_underscore(self):
        result = _options_header_vkw("text/html", {"charset_utf": "8"})
        assert "charset-utf" in result


class TestStrHeaderValue:
    def test_str_header_value_str(self):
        assert _str_header_value("foo") == "foo"

    def test_str_header_value_non_str(self):
        assert _str_header_value(42) == "42"

    def test_str_header_value_newline_raises(self):
        with pytest.raises(ValueError):
            _str_header_value("foo\nbar")

    def test_str_header_value_cr_raises(self):
        with pytest.raises(ValueError):
            _str_header_value("foo\rbar")


class TestEnvironHeaders:
    def _make_environ(self, **kwargs):
        environ = {
            "REQUEST_METHOD": "GET",
            "SERVER_NAME": "localhost",
            "SERVER_PORT": "80",
            "wsgi.input": None,
        }
        environ.update(kwargs)
        return environ

    def test_init(self):
        environ = self._make_environ(HTTP_X_FOO="bar")
        eh = EnvironHeaders(environ)
        assert eh.environ is environ

    def test_eq_same_environ(self):
        environ = self._make_environ()
        eh1 = EnvironHeaders(environ)
        eh2 = EnvironHeaders(environ)
        assert eh1 == eh2

    def test_eq_different_environ(self):
        eh1 = EnvironHeaders(self._make_environ())
        eh2 = EnvironHeaders(self._make_environ())
        assert eh1 != eh2

    def test_eq_different_type(self):
        eh = EnvironHeaders(self._make_environ())
        assert eh.__eq__("not-environ-headers") is NotImplemented

    def test_getitem(self):
        environ = self._make_environ(HTTP_X_FOO="bar")
        eh = EnvironHeaders(environ)
        assert eh["X-Foo"] == "bar"

    def test_get_key_content_type(self):
        environ = self._make_environ(CONTENT_TYPE="text/html")
        eh = EnvironHeaders(environ)
        assert eh["Content-Type"] == "text/html"

    def test_get_key_content_length(self):
        environ = self._make_environ(CONTENT_LENGTH="42")
        eh = EnvironHeaders(environ)
        assert eh["Content-Length"] == "42"

    def test_get_key_http_header(self):
        environ = self._make_environ(HTTP_X_CUSTOM="value")
        eh = EnvironHeaders(environ)
        assert eh["X-Custom"] == "value"

    def test_get_key_invalid_type(self):
        environ = self._make_environ()
        eh = EnvironHeaders(environ)
        with pytest.raises(Exception):
            eh._get_key(123)

    def test_len(self):
        environ = self._make_environ(HTTP_X_FOO="bar", HTTP_X_BAR="baz")
        eh = EnvironHeaders(environ)
        assert len(eh) == 2

    def test_iter(self):
        environ = self._make_environ(HTTP_X_FOO="bar")
        eh = EnvironHeaders(environ)
        items = list(eh)
        assert ("X-Foo", "bar") in items

    def test_iter_content_type(self):
        environ = self._make_environ(CONTENT_TYPE="text/html")
        eh = EnvironHeaders(environ)
        items = list(eh)
        assert ("Content-Type", "text/html") in items

    def test_iter_content_length_empty_skipped(self):
        environ = self._make_environ(CONTENT_LENGTH="")
        eh = EnvironHeaders(environ)
        items = list(eh)
        assert all(k != "Content-Length" for k, _ in items)

    def test_copy_raises(self):
        environ = self._make_environ()
        eh = EnvironHeaders(environ)
        with pytest.raises(TypeError):
            eh.copy()

    def test_or_raises(self):
        environ = self._make_environ()
        eh = EnvironHeaders(environ)
        with pytest.raises(TypeError):
            eh | {"X-Foo": "bar"}
