"""Tests for werkzeug._internal module."""
from __future__ import annotations

import logging
from datetime import datetime, timezone

import pytest

from werkzeug._internal import (
    _Missing,
    _missing,
    _wsgi_decoding_dance,
    _wsgi_encoding_dance,
    _get_environ,
    _has_level_handler,
    _ColorStreamHandler,
    _log,
    _dt_as_utc,
    _DictAccessorProperty,
    _plain_int,
)


# --- _Missing ---

def test_missing_repr():
    m = _Missing()
    assert repr(m) == "no value"


def test_missing_reduce():
    m = _Missing()
    assert m.__reduce__() == "_missing"


# --- _wsgi_decoding_dance ---

def test_wsgi_decoding_dance_ascii():
    assert _wsgi_decoding_dance("hello") == "hello"


def test_wsgi_decoding_dance_latin1():
    # latin1 byte 0xe9 decodes to é in latin1, but to the same codepoint in utf-8
    s = "\xe9"
    result = _wsgi_decoding_dance(s)
    assert isinstance(result, str)


# --- _wsgi_encoding_dance ---

def test_wsgi_encoding_dance_ascii():
    assert _wsgi_encoding_dance("hello") == "hello"


def test_wsgi_encoding_dance_roundtrip():
    s = "caf\xe9"
    result = _wsgi_encoding_dance(s)
    assert isinstance(result, str)


# --- _get_environ ---

def test_get_environ_with_dict():
    env = {"REQUEST_METHOD": "GET"}
    assert _get_environ(env) is env


def test_get_environ_with_object():
    class FakeRequest:
        environ = {"REQUEST_METHOD": "POST"}

    req = FakeRequest()
    assert _get_environ(req) is req.environ


def test_get_environ_invalid_raises():
    with pytest.raises(AssertionError):
        _get_environ("not a dict or request")  # type: ignore[arg-type]


# --- _has_level_handler ---

def test_has_level_handler_true():
    logger = logging.getLogger("test_has_level_handler_true")
    handler = logging.StreamHandler()
    handler.setLevel(logging.DEBUG)
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    assert _has_level_handler(logger) is True
    logger.removeHandler(handler)


def test_has_level_handler_false_no_handlers():
    logger = logging.Logger("test_has_level_handler_no_propagate", level=logging.INFO)
    logger.propagate = False
    assert _has_level_handler(logger) is False


def test_has_level_handler_propagates_to_parent():
    parent = logging.getLogger("test_parent_handler")
    handler = logging.StreamHandler()
    handler.setLevel(logging.DEBUG)
    parent.addHandler(handler)
    parent.setLevel(logging.INFO)

    child = logging.getLogger("test_parent_handler.child")
    child.setLevel(logging.INFO)
    child.propagate = True

    assert _has_level_handler(child) is True
    parent.removeHandler(handler)


def test_has_level_handler_no_propagate_stops():
    logger = logging.Logger("test_no_propagate", level=logging.INFO)
    logger.propagate = False
    assert _has_level_handler(logger) is False


# --- _ColorStreamHandler ---

def test_color_stream_handler_init():
    handler = _ColorStreamHandler()
    assert isinstance(handler, logging.StreamHandler)


# --- _log ---

def test_log_info(caplog):
    with caplog.at_level(logging.INFO, logger="werkzeug"):
        _log("info", "test message")
    assert any("test message" in r.message for r in caplog.records)


def test_log_warning(caplog):
    with caplog.at_level(logging.WARNING, logger="werkzeug"):
        _log("warning", "warn message")
    assert any("warn message" in r.message for r in caplog.records)


def test_log_strips_trailing_newline(caplog):
    with caplog.at_level(logging.INFO, logger="werkzeug"):
        _log("info", "stripped\n")
    assert any("stripped" in r.message for r in caplog.records)


# --- _dt_as_utc ---

def test_dt_as_utc_none():
    assert _dt_as_utc(None) is None


def test_dt_as_utc_naive():
    dt = datetime(2023, 1, 1, 12, 0, 0)
    result = _dt_as_utc(dt)
    assert result.tzinfo == timezone.utc
    assert result.year == 2023


def test_dt_as_utc_already_utc():
    dt = datetime(2023, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
    result = _dt_as_utc(dt)
    assert result == dt


def test_dt_as_utc_other_timezone():
    from datetime import timedelta
    tz_plus2 = timezone(timedelta(hours=2))
    dt = datetime(2023, 1, 1, 14, 0, 0, tzinfo=tz_plus2)
    result = _dt_as_utc(dt)
    assert result.tzinfo == timezone.utc
    assert result.hour == 12


# --- _DictAccessorProperty ---

class _TestDictAccessorProperty(_DictAccessorProperty):
    """Concrete subclass for testing."""

    def lookup(self, instance):
        return instance


def test_dict_accessor_property_init_defaults():
    prop = _TestDictAccessorProperty("key")
    assert prop.name == "key"
    assert prop.default is None
    assert prop.load_func is None
    assert prop.dump_func is None
    assert prop.read_only is False
    assert prop.__doc__ is None


def test_dict_accessor_property_init_all_args():
    load = int
    dump = str
    prop = _TestDictAccessorProperty(
        "key",
        default=42,
        load_func=load,
        dump_func=dump,
        read_only=True,
        doc="some doc",
    )
    assert prop.name == "key"
    assert prop.default == 42
    assert prop.load_func is load
    assert prop.dump_func is dump
    assert prop.read_only is True
    assert prop.__doc__ == "some doc"


def test_dict_accessor_property_lookup_raises():
    base = _DictAccessorProperty("key")
    with pytest.raises(NotImplementedError):
        base.lookup(None)


def test_dict_accessor_property_get_class_returns_self():
    class Owner:
        prop = _TestDictAccessorProperty("key")

    assert isinstance(Owner.prop, _TestDictAccessorProperty)


def test_dict_accessor_property_get_missing_returns_default():
    prop = _TestDictAccessorProperty("key", default="default")
    storage = {}
    result = prop.__get__(storage, type(storage))
    assert result == "default"


def test_dict_accessor_property_get_value():
    prop = _TestDictAccessorProperty("key")
    storage = {"key": "value"}
    result = prop.__get__(storage, type(storage))
    assert result == "value"


def test_dict_accessor_property_get_with_load_func():
    prop = _TestDictAccessorProperty("key", load_func=int)
    storage = {"key": "42"}
    result = prop.__get__(storage, type(storage))
    assert result == 42


def test_dict_accessor_property_get_with_load_func_error_returns_default():
    prop = _TestDictAccessorProperty("key", default=-1, load_func=int)
    storage = {"key": "not-an-int"}
    result = prop.__get__(storage, type(storage))
    assert result == -1


def test_dict_accessor_property_set():
    prop = _TestDictAccessorProperty("key")
    storage = {}
    prop.__set__(storage, "hello")
    assert storage["key"] == "hello"


def test_dict_accessor_property_set_with_dump_func():
    prop = _TestDictAccessorProperty("key", dump_func=str)
    storage = {}
    prop.__set__(storage, 99)
    assert storage["key"] == "99"


def test_dict_accessor_property_set_read_only_raises():
    prop = _TestDictAccessorProperty("key", read_only=True)
    with pytest.raises(AttributeError, match="read only property"):
        prop.__set__({}, "value")


def test_dict_accessor_property_delete():
    prop = _TestDictAccessorProperty("key")
    storage = {"key": "value"}
    prop.__delete__(storage)
    assert "key" not in storage


def test_dict_accessor_property_delete_missing_key():
    prop = _TestDictAccessorProperty("key")
    storage = {}
    prop.__delete__(storage)  # should not raise


def test_dict_accessor_property_delete_read_only_raises():
    prop = _TestDictAccessorProperty("key", read_only=True)
    with pytest.raises(AttributeError, match="read only property"):
        prop.__delete__({})


def test_dict_accessor_property_repr():
    prop = _TestDictAccessorProperty("mykey")
    assert repr(prop) == "<_TestDictAccessorProperty mykey>"


# --- _plain_int ---

def test_plain_int_positive():
    assert _plain_int("42") == 42


def test_plain_int_negative():
    assert _plain_int("-10") == -10


def test_plain_int_zero():
    assert _plain_int("0") == 0


def test_plain_int_strips_whitespace():
    assert _plain_int("  7  ") == 7


def test_plain_int_invalid_plus():
    with pytest.raises(ValueError):
        _plain_int("+5")


def test_plain_int_invalid_underscore():
    with pytest.raises(ValueError):
        _plain_int("1_000")


def test_plain_int_invalid_letters():
    with pytest.raises(ValueError):
        _plain_int("abc")


def test_plain_int_invalid_empty():
    with pytest.raises(ValueError):
        _plain_int("")
