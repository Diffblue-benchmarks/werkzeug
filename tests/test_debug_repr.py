"""Tests for werkzeug.debug.repr module."""
from __future__ import annotations

import re
import sys
from collections import deque
from unittest.mock import MagicMock

import pytest

from werkzeug.debug.repr import (
    DebugReprGenerator,
    _Helper,
    _add_subclass_info,
    _sequence_repr_maker,
    debug_repr,
    dump,
)


# --- debug_repr ---

def test_debug_repr_basic_int():
    result = debug_repr(42)
    assert "42" in result


def test_debug_repr_string():
    result = debug_repr("hello")
    assert "hello" in result


# --- _Helper.__repr__ ---

def test_helper_repr():
    h = _Helper()
    assert repr(h) == "Type help(object) for help about object."


# --- _Helper.__call__ ---

def test_helper_call_no_topic(mocker):
    h = _Helper()
    mock_write = MagicMock()
    mocker.patch.object(sys, "stdout", create=True)
    sys.stdout._write = mock_write
    h(topic=None)
    mock_write.assert_called_once()
    call_arg = mock_write.call_args[0][0]
    assert "help" in call_arg.lower()


def test_helper_call_with_topic(mocker):
    h = _Helper()
    mock_write = MagicMock()
    mock_reset = MagicMock(return_value="Help for topic\n\nSome text about topic")
    mocker.patch.object(sys, "stdout", create=True)
    sys.stdout._write = mock_write
    sys.stdout.reset = mock_reset
    mock_pydoc_help = mocker.patch("pydoc.help")
    h(topic="os")
    mock_pydoc_help.assert_called_once_with("os")
    mock_write.assert_called_once()


def test_helper_call_with_topic_single_paragraph(mocker):
    h = _Helper()
    mock_write = MagicMock()
    mock_reset = MagicMock(return_value="Single paragraph text")
    mocker.patch.object(sys, "stdout", create=True)
    sys.stdout._write = mock_write
    sys.stdout.reset = mock_reset
    mocker.patch("pydoc.help")
    h(topic="something")
    call_arg = mock_write.call_args[0][0]
    assert "Help" in call_arg


# --- _add_subclass_info ---

def test_add_subclass_info_exact_base_type():
    result = _add_subclass_info("inner", [], list)
    assert result == "inner"


def test_add_subclass_info_subclass():
    class MyList(list):
        pass

    obj = MyList()
    result = _add_subclass_info("inner", obj, list)
    assert "MyList" in result
    assert "inner" in result


def test_add_subclass_info_tuple_of_bases_match():
    result = _add_subclass_info("inner", "hello", (str, bytes))
    assert result == "inner"


def test_add_subclass_info_tuple_of_bases_subclass():
    class MyStr(str):
        pass

    obj = MyStr("hi")
    result = _add_subclass_info("inner", obj, (str, bytes))
    assert "MyStr" in result
    assert "inner" in result


def test_add_subclass_info_module_in_output():
    # Use an object whose class is not in builtins
    from collections import OrderedDict
    obj = OrderedDict()
    result = _add_subclass_info("inner", obj, dict)
    assert "OrderedDict" in result


# --- _sequence_repr_maker / proxy ---

def test_sequence_repr_maker_list():
    gen = DebugReprGenerator()
    result = gen.list_repr([1, 2, 3], False)
    assert "[" in result
    assert "]" in result
    assert "1" in result


def test_sequence_repr_maker_recursive():
    gen = DebugReprGenerator()
    obj = [1, 2, 3]
    result = gen.list_repr(obj, True)
    assert "..." in result


def test_sequence_repr_maker_extended():
    gen = DebugReprGenerator()
    # 9 items should trigger extended section (limit=8)
    obj = list(range(9))
    result = gen.list_repr(obj, False)
    assert "extended" in result


def test_sequence_repr_maker_tuple():
    gen = DebugReprGenerator()
    result = gen.tuple_repr((1, 2), False)
    assert "(" in result
    assert ")" in result


def test_sequence_repr_maker_set():
    gen = DebugReprGenerator()
    result = gen.set_repr({1}, False)
    assert "set" in result


def test_sequence_repr_maker_frozenset():
    gen = DebugReprGenerator()
    result = gen.frozenset_repr(frozenset([1]), False)
    assert "frozenset" in result


def test_sequence_repr_maker_deque():
    gen = DebugReprGenerator()
    result = gen.deque_repr(deque([1, 2]), False)
    assert "deque" in result


# --- DebugReprGenerator.__init__ ---

def test_debug_repr_generator_init():
    gen = DebugReprGenerator()
    assert gen._stack == []


# --- DebugReprGenerator.regex_repr ---

def test_regex_repr():
    gen = DebugReprGenerator()
    pattern = re.compile(r"\d+")
    result = gen.regex_repr(pattern)
    assert "re.compile" in result
    assert "string regex" in result


# --- DebugReprGenerator.string_repr ---

def test_string_repr_short():
    gen = DebugReprGenerator()
    result = gen.string_repr("hello")
    assert "hello" in result
    assert 'class="string"' in result


def test_string_repr_long():
    gen = DebugReprGenerator()
    long_str = "x" * 200
    result = gen.string_repr(long_str)
    assert "extended" in result


def test_string_repr_bytes_short():
    gen = DebugReprGenerator()
    result = gen.string_repr(b"hello")
    assert "hello" in result


def test_string_repr_bytes_long():
    gen = DebugReprGenerator()
    long_bytes = b"x" * 200
    result = gen.string_repr(long_bytes)
    assert "extended" in result


def test_string_repr_subclass():
    class MyStr(str):
        pass

    gen = DebugReprGenerator()
    result = gen.string_repr(MyStr("hi"))
    assert "MyStr" in result


# --- DebugReprGenerator.dict_repr ---

def test_dict_repr_simple():
    gen = DebugReprGenerator()
    result = gen.dict_repr({"a": 1}, False)
    assert "{" in result
    assert "a" in result


def test_dict_repr_recursive():
    gen = DebugReprGenerator()
    result = gen.dict_repr({"a": 1}, True)
    assert "{...}" in result


def test_dict_repr_extended():
    gen = DebugReprGenerator()
    d = {str(i): i for i in range(10)}
    result = gen.dict_repr(d, False)
    assert "extended" in result


def test_dict_repr_empty():
    gen = DebugReprGenerator()
    result = gen.dict_repr({}, False)
    assert "{}" in result


# --- DebugReprGenerator.object_repr ---

def test_object_repr():
    gen = DebugReprGenerator()
    result = gen.object_repr(object())
    assert 'class="object"' in result


# --- DebugReprGenerator.dispatch_repr ---

def test_dispatch_repr_helper():
    from werkzeug.debug.repr import helper
    gen = DebugReprGenerator()
    result = gen.dispatch_repr(helper, False)
    assert "help" in result


def test_dispatch_repr_int():
    gen = DebugReprGenerator()
    result = gen.dispatch_repr(42, False)
    assert "42" in result
    assert "number" in result


def test_dispatch_repr_float():
    gen = DebugReprGenerator()
    result = gen.dispatch_repr(3.14, False)
    assert "3.14" in result


def test_dispatch_repr_complex():
    gen = DebugReprGenerator()
    result = gen.dispatch_repr(1+2j, False)
    assert "number" in result


def test_dispatch_repr_str():
    gen = DebugReprGenerator()
    result = gen.dispatch_repr("hello", False)
    assert "hello" in result


def test_dispatch_repr_bytes():
    gen = DebugReprGenerator()
    result = gen.dispatch_repr(b"hello", False)
    assert "hello" in result


def test_dispatch_repr_regex():
    gen = DebugReprGenerator()
    result = gen.dispatch_repr(re.compile(r"\d+"), False)
    assert "re.compile" in result


def test_dispatch_repr_list():
    gen = DebugReprGenerator()
    result = gen.dispatch_repr([1, 2, 3], False)
    assert "[" in result


def test_dispatch_repr_tuple():
    gen = DebugReprGenerator()
    result = gen.dispatch_repr((1, 2), False)
    assert "(" in result


def test_dispatch_repr_set():
    gen = DebugReprGenerator()
    result = gen.dispatch_repr({1, 2}, False)
    assert "set" in result


def test_dispatch_repr_frozenset():
    gen = DebugReprGenerator()
    result = gen.dispatch_repr(frozenset([1]), False)
    assert "frozenset" in result


def test_dispatch_repr_dict():
    gen = DebugReprGenerator()
    result = gen.dispatch_repr({"a": 1}, False)
    assert "{" in result


def test_dispatch_repr_deque():
    gen = DebugReprGenerator()
    result = gen.dispatch_repr(deque([1, 2]), False)
    assert "deque" in result


def test_dispatch_repr_object():
    gen = DebugReprGenerator()
    result = gen.dispatch_repr(object(), False)
    assert "object" in result


# --- DebugReprGenerator.fallback_repr ---

def test_fallback_repr_outside_exception():
    gen = DebugReprGenerator()
    result = gen.fallback_repr()
    assert "brokenrepr" in result


def test_fallback_repr_inside_exception():
    gen = DebugReprGenerator()
    try:
        raise ValueError("test error")
    except ValueError:
        result = gen.fallback_repr()
    assert "brokenrepr" in result
    assert "ValueError" in result


# --- DebugReprGenerator.repr ---

def test_repr_basic():
    gen = DebugReprGenerator()
    result = gen.repr(42)
    assert "42" in result


def test_repr_recursive():
    gen = DebugReprGenerator()
    lst = [1, 2, 3]
    # Simulate recursive by manually pushing to stack
    gen._stack.append(lst)
    result = gen.repr(lst)
    assert "..." in result


def test_repr_broken_object():
    class Broken:
        def __repr__(self):
            raise RuntimeError("broken")

    gen = DebugReprGenerator()
    result = gen.repr(Broken())
    assert "brokenrepr" in result


# --- DebugReprGenerator.dump_object ---

def test_dump_object_dict_with_str_keys():
    gen = DebugReprGenerator()
    result = gen.dump_object({"key": "value"})
    assert "Contents of" in result
    assert "key" in result


def test_dump_object_dict_with_non_str_keys():
    gen = DebugReprGenerator()
    result = gen.dump_object({1: "value"})
    assert "Details for" in result


def test_dump_object_regular_object():
    gen = DebugReprGenerator()
    result = gen.dump_object(42)
    assert "Details for" in result


def test_dump_object_returns_html():
    gen = DebugReprGenerator()
    result = gen.dump_object({"a": 1})
    assert "<div" in result
    assert "</div>" in result


# --- DebugReprGenerator.dump_locals ---

def test_dump_locals():
    gen = DebugReprGenerator()
    result = gen.dump_locals({"x": 1, "y": "hello"})
    assert "Local variables in frame" in result
    assert "x" in result
    assert "y" in result


# --- DebugReprGenerator.render_object_dump ---

def test_render_object_dump_with_items():
    gen = DebugReprGenerator()
    items = [("key1", "<span>value1</span>"), ("key2", "<span>value2</span>")]
    result = gen.render_object_dump(items, "Test Title")
    assert "Test Title" in result
    assert "key1" in result
    assert "key2" in result


def test_render_object_dump_empty_items():
    gen = DebugReprGenerator()
    result = gen.render_object_dump([], "Empty")
    assert "Nothing" in result


def test_render_object_dump_with_repr():
    gen = DebugReprGenerator()
    result = gen.render_object_dump([], "Title", repr="<span>42</span>")
    assert "42" in result


# --- dump ---

def test_dump_with_object(mocker):
    mock_write = MagicMock()
    mocker.patch.object(sys, "stdout", create=True)
    sys.stdout._write = mock_write
    dump({"key": "value"})
    mock_write.assert_called_once()
    call_arg = mock_write.call_args[0][0]
    assert "key" in call_arg


def test_dump_without_argument(mocker):
    mock_write = MagicMock()
    mocker.patch.object(sys, "stdout", create=True)
    sys.stdout._write = mock_write
    dump()
    mock_write.assert_called_once()
    call_arg = mock_write.call_args[0][0]
    assert "Local variables" in call_arg


def test_dump_with_integer(mocker):
    mock_write = MagicMock()
    mocker.patch.object(sys, "stdout", create=True)
    sys.stdout._write = mock_write
    dump(42)
    mock_write.assert_called_once()
    call_arg = mock_write.call_args[0][0]
    assert "42" in call_arg
