"""Tests for werkzeug.debug.tbtools module."""
from __future__ import annotations

import sys
import sysconfig
import traceback

import pytest

from werkzeug.debug.tbtools import (
    DebugFrameSummary,
    DebugTraceback,
    _process_traceback,
    render_console_html,
)


def _make_simple_exception() -> BaseException:
    try:
        raise ValueError("test error")
    except ValueError as e:
        return e


def _make_chained_cause_exception() -> BaseException:
    try:
        try:
            raise ValueError("original")
        except ValueError as e:
            raise RuntimeError("derived") from e
    except RuntimeError as exc:
        return exc


def _make_chained_context_exception() -> BaseException:
    try:
        try:
            raise ValueError("original")
        except ValueError:
            raise RuntimeError("context error")
    except RuntimeError as exc:
        return exc


class TestProcessTraceback:
    def test_basic_exception(self):
        exc = _make_simple_exception()
        result = _process_traceback(exc)
        assert isinstance(result, traceback.TracebackException)

    def test_with_explicit_te(self):
        exc = _make_simple_exception()
        te = traceback.TracebackException.from_exception(exc, lookup_lines=False)
        result = _process_traceback(exc, te)
        assert isinstance(result, traceback.TracebackException)

    def test_hide_false(self):
        exc = _make_simple_exception()
        result = _process_traceback(exc, hide=False)
        assert isinstance(result, traceback.TracebackException)

    def test_with_cause(self):
        exc = _make_chained_cause_exception()
        result = _process_traceback(exc)
        assert result.__cause__ is not None

    def test_with_context(self):
        exc = _make_chained_context_exception()
        result = _process_traceback(exc)
        assert result.__context__ is not None

    def test_traceback_hide_before(self):
        def inner():
            __traceback_hide__ = "before"
            raise ValueError("hidden")

        try:
            inner()
        except ValueError as exc:
            result = _process_traceback(exc)

        assert isinstance(result, traceback.TracebackException)

    def test_traceback_hide_before_and_this(self):
        def inner():
            __traceback_hide__ = "before_and_this"
            raise ValueError("hidden")

        try:
            inner()
        except ValueError as exc:
            result = _process_traceback(exc)

        assert isinstance(result, traceback.TracebackException)

    def test_traceback_hide_reset(self):
        def inner():
            __traceback_hide__ = "reset"
            raise ValueError("reset")

        try:
            inner()
        except ValueError as exc:
            result = _process_traceback(exc)

        assert isinstance(result, traceback.TracebackException)

    def test_traceback_hide_reset_and_this(self):
        def inner():
            __traceback_hide__ = "reset_and_this"
            raise ValueError("reset_and_this")

        try:
            inner()
        except ValueError as exc:
            result = _process_traceback(exc)

        assert isinstance(result, traceback.TracebackException)

    def test_traceback_hide_after(self):
        def outer():
            __traceback_hide__ = "after"
            inner()

        def inner():
            raise ValueError("after")

        try:
            outer()
        except ValueError as exc:
            result = _process_traceback(exc)

        assert isinstance(result, traceback.TracebackException)

    def test_traceback_hide_after_and_this(self):
        def outer():
            __traceback_hide__ = "after_and_this"
            inner()

        def inner():
            raise ValueError("after_and_this")

        try:
            outer()
        except ValueError as exc:
            result = _process_traceback(exc)

        assert isinstance(result, traceback.TracebackException)

    def test_traceback_hide_true(self):
        def inner():
            __traceback_hide__ = True
            raise ValueError("hidden true")

        try:
            inner()
        except ValueError as exc:
            result = _process_traceback(exc)

        assert isinstance(result, traceback.TracebackException)

    def test_skip_parameter(self):
        def level1():
            def level2():
                raise ValueError("deep")

            level2()

        try:
            level1()
        except ValueError as exc:
            result = _process_traceback(exc, skip=1)

        assert isinstance(result, traceback.TracebackException)

    def test_tracebacklimit_positive(self, monkeypatch):
        monkeypatch.setattr(sys, "tracebacklimit", 5, raising=False)

        exc = _make_simple_exception()
        result = _process_traceback(exc)

        assert isinstance(result, traceback.TracebackException)

    def test_tracebacklimit_negative(self, monkeypatch):
        monkeypatch.setattr(sys, "tracebacklimit", -1, raising=False)

        exc = _make_simple_exception()
        result = _process_traceback(exc)

        assert isinstance(result, traceback.TracebackException)
        assert len(result.stack) == 0

    def test_tracebacklimit_zero(self, monkeypatch):
        monkeypatch.setattr(sys, "tracebacklimit", 0, raising=False)

        exc = _make_simple_exception()
        result = _process_traceback(exc)

        assert len(result.stack) == 0

    def test_global_ns_no_name_triggers_local_ns_lookup(self):
        # When global_ns has no __name__, local_ns is checked (line 200).
        # Use skip=1 to skip the test frame and make the exec'd frame outermost.
        try:
            exec("raise ValueError('no name in globals')", {})
        except ValueError as exc:
            result = _process_traceback(exc, hide=False, skip=1)

        assert isinstance(result, traceback.TracebackException)

    def test_codeop_frame_removed(self):
        # When the first frame's __name__ is "codeop", it is removed (line 203).
        # Use skip=1 to skip the test frame, making the exec'd frame (with __name__=="codeop") outermost.
        try:
            exec("raise ValueError('codeop frame')", {"__name__": "codeop"})
        except ValueError as exc:
            result = _process_traceback(exc, hide=False, skip=1)

        assert len(result.stack) == 0


class TestDebugTraceback:
    def test_init(self):
        exc = _make_simple_exception()
        dt = DebugTraceback(exc)
        assert dt._te is not None

    def test_init_with_hide_false(self):
        exc = _make_simple_exception()
        dt = DebugTraceback(exc, hide=False)
        assert dt._te is not None

    def test_str(self):
        exc = _make_simple_exception()
        dt = DebugTraceback(exc)
        result = str(dt)
        assert "DebugTraceback" in result

    def test_all_tracebacks_simple(self):
        exc = _make_simple_exception()
        dt = DebugTraceback(exc)
        tracebacks = dt.all_tracebacks
        assert isinstance(tracebacks, list)
        assert len(tracebacks) >= 1
        msg, te = tracebacks[0]
        assert isinstance(te, traceback.TracebackException)
        assert msg is None

    def test_all_tracebacks_with_cause(self):
        exc = _make_chained_cause_exception()
        dt = DebugTraceback(exc)
        tracebacks = dt.all_tracebacks
        assert len(tracebacks) == 2
        msg, _ = tracebacks[0]
        assert msg is not None
        assert "direct cause" in msg

    def test_all_tracebacks_with_context(self):
        exc = _make_chained_context_exception()
        dt = DebugTraceback(exc)
        tracebacks = dt.all_tracebacks
        assert len(tracebacks) == 2
        msg, _ = tracebacks[0]
        assert msg is not None
        assert "During handling" in msg

    def test_all_frames(self):
        exc = _make_simple_exception()
        dt = DebugTraceback(exc)
        frames = dt.all_frames
        assert isinstance(frames, list)

    def test_render_traceback_text(self):
        exc = _make_simple_exception()
        dt = DebugTraceback(exc)
        text = dt.render_traceback_text()
        assert isinstance(text, str)
        assert "ValueError" in text

    def test_render_traceback_html_with_title(self):
        exc = _make_simple_exception()
        dt = DebugTraceback(exc)
        html = dt.render_traceback_html(include_title=True)
        assert isinstance(html, str)
        assert "traceback" in html
        assert "Traceback" in html

    def test_render_traceback_html_without_title(self):
        exc = _make_simple_exception()
        dt = DebugTraceback(exc)
        html = dt.render_traceback_html(include_title=False)
        assert isinstance(html, str)
        assert "traceback" in html

    def test_render_traceback_html_no_frames_class(self):
        # Exception with no frames gets noframe-traceback class
        exc = ValueError("no traceback")
        dt = DebugTraceback(exc)
        html = dt.render_traceback_html()
        assert "noframe-traceback" in html

    def test_render_traceback_html_syntax_error(self):
        try:
            compile("def foo(:", "<string>", "exec")
        except SyntaxError as exc:
            dt = DebugTraceback(exc)
            html = dt.render_traceback_html()

        assert "Syntax" in html

    def test_render_debugger_html_evalex_true(self):
        exc = _make_simple_exception()
        dt = DebugTraceback(exc)
        html = dt.render_debugger_html(
            evalex=True, secret="testsecret", evalex_trusted=True
        )
        assert isinstance(html, str)
        assert "testsecret" in html
        assert "EVALEX = true" in html
        assert "EVALEX_TRUSTED = true" in html

    def test_render_debugger_html_evalex_false(self):
        exc = _make_simple_exception()
        dt = DebugTraceback(exc)
        html = dt.render_debugger_html(
            evalex=False, secret="mysecret", evalex_trusted=False
        )
        assert "EVALEX = false" in html
        assert "EVALEX_TRUSTED = false" in html

    def test_render_debugger_html_contains_exception_type(self):
        exc = _make_simple_exception()
        dt = DebugTraceback(exc)
        html = dt.render_debugger_html(evalex=True, secret="s", evalex_trusted=True)
        assert "ValueError" in html


class TestDebugFrameSummary:
    def _make_frame_summary(self, **kwargs):
        defaults = {
            "filename": __file__.replace(".pyc", ".py"),
            "lineno": 1,
            "name": "test_func",
            "locals": {},
            "globals": {},
        }
        defaults.update(kwargs)
        return DebugFrameSummary(**defaults)

    def test_init_stores_locals_and_globals(self):
        local_ns = {"x": 1, "y": 2}
        global_ns = {"__name__": "mymodule"}
        fs = self._make_frame_summary(locals=local_ns, globals=global_ns)
        assert fs.local_ns == local_ns
        assert fs.global_ns == global_ns

    def test_init_filename(self):
        fs = self._make_frame_summary(filename="myfile.py", lineno=42)
        assert fs.filename == "myfile.py"
        assert fs.lineno == 42

    def test_init_name(self):
        fs = self._make_frame_summary(name="my_function")
        assert fs.name == "my_function"

    def test_info_none_when_not_set(self):
        fs = self._make_frame_summary(locals={})
        assert fs.info is None

    def test_info_returns_value_when_set(self):
        fs = self._make_frame_summary(
            locals={"__traceback_info__": "request: GET /path"}
        )
        assert fs.info == "request: GET /path"

    def test_is_library_false_for_user_file(self):
        fs = self._make_frame_summary(
            filename="/home/user/myproject/app.py"
        )
        assert fs.is_library is False

    def test_is_library_true_for_stdlib(self):
        stdlib_path = sysconfig.get_paths()["stdlib"]
        fs = self._make_frame_summary(filename=f"{stdlib_path}/os.py")
        assert fs.is_library is True

    def test_console_returns_console_instance(self):
        from werkzeug.debug.console import Console

        fs = self._make_frame_summary(
            locals={"x": 1},
            globals={"__builtins__": __builtins__},
        )
        assert isinstance(fs.console, Console)

    def test_eval_executes_expression(self):
        fs = self._make_frame_summary(
            locals={},
            globals={"__builtins__": __builtins__},
        )
        result = fs.eval("x = 1")
        assert isinstance(result, str)

    def test_render_html_returns_string(self):
        fs = self._make_frame_summary(
            filename=__file__.replace(".pyc", ".py"),
            lineno=1,
        )
        html = fs.render_html(mark_library=False)
        assert isinstance(html, str)
        assert "frame" in html

    def test_render_html_includes_filename(self):
        test_file = __file__.replace(".pyc", ".py")
        fs = self._make_frame_summary(filename=test_file, lineno=1)
        html = fs.render_html(mark_library=False)
        assert "test_debug_tbtools" in html

    def test_render_html_mark_library(self):
        test_file = __file__.replace(".pyc", ".py")
        fs = self._make_frame_summary(filename=test_file, lineno=1)
        html_no_lib = fs.render_html(mark_library=False)
        assert "library" not in html_no_lib

    def test_render_html_mark_library_true_for_lib_file(self):
        stdlib_path = sysconfig.get_paths()["purelib"]
        lib_files = list(__import__("pathlib").Path(stdlib_path).glob("*.py"))
        if not lib_files:
            pytest.skip("No stdlib files found for test")
        lib_file = str(lib_files[0])
        import linecache

        lines = linecache.getlines(lib_file)
        if not lines:
            pytest.skip("No lines in library file")
        fs = self._make_frame_summary(filename=lib_file, lineno=1)
        html = fs.render_html(mark_library=True)
        assert "library" in html

    def test_render_html_with_colno(self):
        test_file = __file__.replace(".pyc", ".py")
        fs = DebugFrameSummary(
            filename=test_file,
            lineno=10,
            name="test_func",
            locals={},
            globals={},
            colno=4,
            end_colno=10,
        )
        html = fs.render_html(mark_library=False)
        assert isinstance(html, str)

    def test_render_html_invalid_lineno(self):
        fs = self._make_frame_summary(lineno=999999)
        html = fs.render_html(mark_library=False)
        assert isinstance(html, str)
        assert "frame" in html


class TestRenderConsoleHtml:
    def test_returns_string(self):
        html = render_console_html(secret="mysecret", evalex_trusted=True)
        assert isinstance(html, str)

    def test_contains_secret(self):
        html = render_console_html(secret="supersecret123", evalex_trusted=True)
        assert "supersecret123" in html

    def test_evalex_trusted_true(self):
        html = render_console_html(secret="s", evalex_trusted=True)
        assert "EVALEX_TRUSTED = true" in html

    def test_evalex_trusted_false(self):
        html = render_console_html(secret="s", evalex_trusted=False)
        assert "EVALEX_TRUSTED = false" in html

    def test_console_mode_true(self):
        html = render_console_html(secret="s", evalex_trusted=True)
        assert "CONSOLE_MODE = true" in html

    def test_evalex_always_true(self):
        html = render_console_html(secret="s", evalex_trusted=False)
        assert "EVALEX = true" in html
