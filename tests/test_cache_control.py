"""Tests for werkzeug.datastructures.cache_control."""
import pytest

from werkzeug.datastructures.cache_control import (
    _CacheControl,
    ResponseCacheControl,
    RequestCacheControl,
    cache_control_property,
)


# ── cache_control_property ────────────────────────────────────────────────────


def test_cache_control_property_bool_doc():
    prop = cache_control_property("no-store", None, bool)
    assert "bool" in str(prop.__doc__)


def test_cache_control_property_custom_doc():
    prop = cache_control_property("no-store", None, bool, doc="Custom doc.")
    assert "Custom" in prop.__doc__


def test_cache_control_property_none_type_doc():
    prop = cache_control_property("my-key", None, None)
    assert "str" in prop.__doc__


def test_cache_control_property_typed_doc():
    prop = cache_control_property("max-age", None, int)
    assert "int" in prop.__doc__


def test_cache_control_property_with_empty_doc():
    prop = cache_control_property("max-age", 0, int)
    assert "0" in prop.__doc__


def test_cache_control_property_returns_property():
    prop = cache_control_property("no-store", None, bool)
    assert isinstance(prop, property)
    assert prop.fget is not None
    assert prop.fset is not None
    assert prop.fdel is not None


# ── _CacheControl.__init__ ────────────────────────────────────────────────────


def test_init_no_values():
    cc = ResponseCacheControl()
    assert cc.provided is False


def test_init_with_values():
    cc = ResponseCacheControl({"max-age": "300"})
    assert cc.provided is True
    assert cc["max-age"] == "300"


def test_init_with_none():
    cc = ResponseCacheControl(None)
    assert cc.provided is False


# ── _CacheControl._get_cache_value ────────────────────────────────────────────


def test_get_cache_value_bool_present():
    cc = ResponseCacheControl({"no-store": None})
    assert cc.no_store is True


def test_get_cache_value_bool_absent():
    cc = ResponseCacheControl()
    assert cc.no_store is False


def test_get_cache_value_key_absent():
    cc = ResponseCacheControl()
    assert cc.max_age is None


def test_get_cache_value_none_value_returns_empty():
    cc = ResponseCacheControl({"max-stale": None})
    # max_stale has empty=True
    assert cc._get_cache_value("max-stale", True, int) is True


def test_get_cache_value_typed_conversion():
    cc = ResponseCacheControl({"max-age": "300"})
    assert cc.max_age == 300


def test_get_cache_value_invalid_type_returns_none():
    cc = ResponseCacheControl({"max-age": "bad"})
    assert cc.max_age is None


def test_get_cache_value_no_type():
    cc = ResponseCacheControl({"no-cache": "field1"})
    assert cc.no_cache == "field1"


# ── _CacheControl._set_cache_value ────────────────────────────────────────────


def test_set_cache_value_bool_true():
    cc = ResponseCacheControl()
    cc.no_store = True
    assert "no-store" in cc
    assert cc["no-store"] is None


def test_set_cache_value_bool_false():
    cc = ResponseCacheControl({"no-store": None})
    cc.no_store = False
    assert "no-store" not in cc


def test_set_cache_value_none_removes_key():
    cc = ResponseCacheControl({"max-age": "300"})
    cc.max_age = None
    assert "max-age" not in cc


def test_set_cache_value_false_removes_key():
    cc = ResponseCacheControl({"max-age": "300"})
    cc._set_cache_value("max-age", False, int)
    assert "max-age" not in cc


def test_set_cache_value_true_sets_none():
    cc = ResponseCacheControl()
    cc._set_cache_value("max-age", True, int)
    assert cc["max-age"] is None


def test_set_cache_value_typed():
    cc = ResponseCacheControl()
    cc.max_age = 600
    assert cc["max-age"] == "600"


def test_set_cache_value_no_type():
    cc = ResponseCacheControl()
    cc._set_cache_value("no-cache", "field1", None)
    assert cc["no-cache"] == "field1"


# ── _CacheControl._del_cache_value ────────────────────────────────────────────


def test_del_cache_value_existing():
    cc = ResponseCacheControl({"max-age": "300"})
    cc._del_cache_value("max-age")
    assert "max-age" not in cc


def test_del_cache_value_missing():
    cc = ResponseCacheControl()
    cc._del_cache_value("max-age")  # should not raise


# ── _CacheControl.from_header ─────────────────────────────────────────────────


def test_from_header_empty_string():
    cc = ResponseCacheControl.from_header("")
    assert len(cc) == 0
    assert cc.provided is False


def test_from_header_none():
    cc = ResponseCacheControl.from_header(None)
    assert len(cc) == 0


def test_from_header_valid():
    cc = ResponseCacheControl.from_header("max-age=300, no-store")
    assert cc.max_age == 300
    assert cc.no_store is True


# ── _CacheControl.to_header ───────────────────────────────────────────────────


def test_to_header_empty():
    cc = ResponseCacheControl()
    assert cc.to_header() == ""


def test_to_header_values():
    cc = ResponseCacheControl({"max-age": "300", "no-store": None})
    header = cc.to_header()
    assert "max-age=300" in header
    assert "no-store" in header


# ── _CacheControl.__str__ ─────────────────────────────────────────────────────


def test_str_equals_to_header():
    cc = ResponseCacheControl({"max-age": "300"})
    assert str(cc) == cc.to_header()


# ── _CacheControl.__repr__ ────────────────────────────────────────────────────


def test_repr_contains_class_name():
    cc = ResponseCacheControl({"max-age": "300"})
    r = repr(cc)
    assert "ResponseCacheControl" in r


def test_repr_contains_key_value():
    cc = ResponseCacheControl({"max-age": "300"})
    r = repr(cc)
    assert "max-age" in r


def test_repr_empty():
    cc = ResponseCacheControl()
    r = repr(cc)
    assert "ResponseCacheControl" in r
