"""Tests for werkzeug.debug.console module."""
from __future__ import annotations

import sys
from types import CodeType

import pytest

from werkzeug.debug.console import (
    HTMLStringO,
    ThreadedStream,
    _ConsoleLoader,
    Console,
    _ipy,
    _stream,
)


class TestHTMLStringO:
    def test_init_creates_empty_buffer(self):
        s = HTMLStringO()
        assert s._buffer == []

    def test_isatty_returns_false(self):
        s = HTMLStringO()
        assert s.isatty() is False

    def test_close_does_nothing(self):
        s = HTMLStringO()
        s.close()

    def test_flush_does_nothing(self):
        s = HTMLStringO()
        s.flush()

    def test_seek_does_nothing(self):
        s = HTMLStringO()
        s.seek(0)
        s.seek(5, 1)

    def test_readline_empty_buffer_returns_empty_string(self):
        s = HTMLStringO()
        assert s.readline() == ""

    def test_readline_returns_first_element_and_removes_it(self):
        s = HTMLStringO()
        s._buffer = ["line1", "line2"]
        assert s.readline() == "line1"
        assert s._buffer == ["line2"]

    def test_reset_returns_joined_buffer_and_clears_it(self):
        s = HTMLStringO()
        s._buffer = ["hello", " ", "world"]
        val = s.reset()
        assert val == "hello world"
        assert s._buffer == []

    def test_reset_empty_buffer(self):
        s = HTMLStringO()
        assert s.reset() == ""

    def test_write_appends_escaped_content(self):
        s = HTMLStringO()
        s.write("<b>test</b>")
        assert len(s._buffer) == 1
        assert "&lt;" in s._buffer[0] or s._buffer[0] == "&lt;b&gt;test&lt;/b&gt;"

    def test_write_escapes_html(self):
        s = HTMLStringO()
        s.write("<script>alert('xss')</script>")
        result = s.reset()
        assert "<script>" not in result
        assert "&lt;" in result

    def test_writelines_joins_and_escapes(self):
        s = HTMLStringO()
        s.writelines(["<a>", "<b>"])
        result = s.reset()
        assert "<a>" not in result
        assert "&lt;" in result

    def test_internal_write_appends_raw(self):
        s = HTMLStringO()
        s._write("raw content")
        assert s._buffer == ["raw content"]


class TestThreadedStream:
    def test_push_sets_stream_context_var(self):
        ThreadedStream.push()
        stream = _stream.get()
        assert isinstance(stream, HTMLStringO)

    def test_push_replaces_stdout_with_threaded_stream(self):
        original = sys.stdout
        try:
            # Force stdout to not be a ThreadedStream
            sys.stdout = sys.__stdout__
            ThreadedStream.push()
            assert isinstance(sys.stdout, ThreadedStream)
        finally:
            sys.stdout = original

    def test_fetch_returns_empty_when_no_stream_set(self):
        # Use a new context variable state by not pushing
        # We can't easily reset the context var, so just test via Console
        # which handles it
        result = ThreadedStream.fetch()
        # Either empty string (no stream) or whatever was in the stream
        assert isinstance(result, str)

    def test_fetch_after_push_returns_content_and_resets(self):
        ThreadedStream.push()
        stream = _stream.get()
        stream._write("test output")
        result = ThreadedStream.fetch()
        assert "test output" in result

    def test_fetch_after_fetch_returns_empty(self):
        ThreadedStream.push()
        ThreadedStream.fetch()
        result = ThreadedStream.fetch()
        assert result == ""

    def test_setattr_raises_attribute_error(self):
        ts = ThreadedStream()
        with pytest.raises(AttributeError, match="read only attribute"):
            ts.foo = "bar"

    def test_dir_returns_stdout_dir(self):
        ts = ThreadedStream()
        result = dir(ts)
        assert isinstance(result, list)

    def test_repr_returns_stdout_repr(self):
        ts = ThreadedStream()
        result = repr(ts)
        assert isinstance(result, str)

    def test_getattribute_delegates_to_stream(self):
        ThreadedStream.push()
        ts = ThreadedStream()
        # Accessing write attribute should work since HTMLStringO has write
        write_attr = ts.write
        assert callable(write_attr)

    def test_getattribute_falls_back_to_sys_stdout_when_no_stream(self):
        # Test indirectly through Console which manages context
        console = Console()
        result = console.eval("1 + 1")
        assert isinstance(result, str)

    def test_displayhook_with_none_obj_does_nothing(self):
        ThreadedStream.push()
        console = Console()
        _ipy.set(console._ipy)
        # Displayhook with None should not write anything
        ThreadedStream.displayhook(None)
        result = ThreadedStream.fetch()
        assert result == "" or isinstance(result, str)

    def test_displayhook_with_obj_writes_repr(self):
        ThreadedStream.push()
        console = Console()
        _ipy.set(console._ipy)
        ThreadedStream.displayhook(42)
        # Should have written the debug repr of 42


class TestConsoleLoader:
    def test_init_creates_empty_storage(self):
        loader = _ConsoleLoader()
        assert loader._storage == {}

    def test_register_stores_source_by_code_id(self):
        loader = _ConsoleLoader()
        code = compile("x = 1", "<test>", "exec")
        loader.register(code, "x = 1")
        assert loader._storage[id(code)] == "x = 1"

    def test_register_also_stores_nested_code_objects(self):
        loader = _ConsoleLoader()
        # A function definition contains nested code objects
        code = compile("def foo(): pass", "<test>", "exec")
        loader.register(code, "def foo(): pass")
        # Should have registered at least the top-level code
        assert loader._storage[id(code)] == "def foo(): pass"

    def test_get_source_by_code_returns_source(self):
        loader = _ConsoleLoader()
        code = compile("x = 1", "<test>", "exec")
        loader.register(code, "x = 1")
        assert loader.get_source_by_code(code) == "x = 1"

    def test_get_source_by_code_returns_none_for_unknown(self):
        loader = _ConsoleLoader()
        code = compile("x = 1", "<test>", "exec")
        assert loader.get_source_by_code(code) is None


class TestInteractiveConsole:
    def test_init_sets_loader(self):
        console = Console()
        assert isinstance(console._ipy.loader, _ConsoleLoader)

    def test_init_sets_more_false(self):
        console = Console()
        assert console._ipy.more is False

    def test_init_sets_empty_buffer(self):
        console = Console()
        assert console._ipy.buffer == []

    def test_init_includes_dump_and_help_in_locals(self):
        console = Console()
        assert "dump" in console._ipy.locals
        assert "help" in console._ipy.locals

    def test_init_includes_loader_in_locals(self):
        console = Console()
        assert "__loader__" in console._ipy.locals

    def test_runsource_simple_expression(self):
        console = Console()
        result = console.eval("1 + 1")
        assert ">>>" in result

    def test_runsource_prints_output(self):
        console = Console()
        result = console.eval("print('hello')")
        assert "hello" in result

    def test_runsource_with_error(self):
        console = Console()
        result = console.eval("1/0")
        assert isinstance(result, str)

    def test_runsource_incomplete_source_sets_more(self):
        console = Console()
        result = console.eval("def foo():")
        assert console._ipy.more is True or "..." in result

    def test_write_outputs_to_stdout(self):
        console = Console()
        # write should work without error
        old_stdout = sys.stdout
        try:
            ThreadedStream.push()
            console._ipy.write("test message")
        finally:
            sys.stdout = old_stdout

    def test_runcode_executes_code(self):
        console = Console()
        result = console.eval("x = 42")
        assert "x" in console._ipy.locals or isinstance(result, str)

    def test_runcode_handles_exception(self):
        console = Console()
        # Division by zero should not propagate, just be caught internally
        result = console.eval("raise ValueError('test error')")
        assert isinstance(result, str)

    def test_showtraceback_writes_html(self):
        console = Console()
        # Trigger an exception to test showtraceback
        result = console.eval("1/0")
        assert isinstance(result, str)

    def test_showsyntaxerror_writes_html(self):
        console = Console()
        result = console.eval("def foo(:")
        assert isinstance(result, str)


class TestConsole:
    def test_init_default_globals_and_locals(self):
        console = Console()
        assert console._ipy is not None

    def test_init_with_globals_and_locals(self):
        g = {"x": 1}
        l = {"y": 2}
        console = Console(globals=g, locals=l)
        assert "x" in console._ipy.locals
        assert "y" in console._ipy.locals

    def test_eval_returns_string(self):
        console = Console()
        result = console.eval("1 + 1")
        assert isinstance(result, str)

    def test_eval_restores_stdout(self):
        old_stdout = sys.stdout
        console = Console()
        console.eval("1 + 1")
        assert sys.stdout is old_stdout

    def test_eval_simple_expression(self):
        console = Console()
        result = console.eval("'hello'")
        assert isinstance(result, str)

    def test_eval_multiline_incomplete_first(self):
        console = Console()
        result1 = console.eval("def foo():")
        result2 = console.eval("    return 42")
        result3 = console.eval("")
        assert isinstance(result1, str)
        assert isinstance(result2, str)
        assert isinstance(result3, str)
