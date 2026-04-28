"""Tests for werkzeug._reloader module."""
from __future__ import annotations

import os
import sys
import threading
import types
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from werkzeug._reloader import (
    ReloaderLoop,
    StatReloaderLoop,
    WatchdogReloaderLoop,
    _find_common_roots,
    _find_stat_paths,
    _find_watchdog_paths,
    _iter_module_paths,
    _remove_by_pattern,
    ensure_echo_on,
    run_with_reloader,
)


# ---------------------------------------------------------------------------
# _iter_module_paths
# ---------------------------------------------------------------------------


def test_iter_module_paths_yields_existing_files():
    paths = list(_iter_module_paths())
    # At least some paths should be returned for the already-imported modules
    assert isinstance(paths, list)
    for p in paths:
        assert os.path.isfile(p) or os.path.isfile(p)


def test_iter_module_paths_skips_none_file():
    mod = types.ModuleType("_test_no_file_mod")
    mod.__file__ = None  # type: ignore[assignment]
    sys.modules["_test_no_file_mod"] = mod
    try:
        paths = list(_iter_module_paths())
        assert all(p is not None for p in paths)
    finally:
        del sys.modules["_test_no_file_mod"]


def test_iter_module_paths_skips_base_prefix():
    mod = types.ModuleType("_test_prefix_mod")
    mod.__file__ = os.path.join(sys.base_prefix, "fake_module.py")
    sys.modules["_test_prefix_mod"] = mod
    try:
        paths = list(_iter_module_paths())
        assert mod.__file__ not in paths
    finally:
        del sys.modules["_test_prefix_mod"]


def test_iter_module_paths_handles_zip_path(tmp_path):
    # Simulate a module whose __file__ points into a zip (non-existent file,
    # but dirname is a real file).
    zip_file = tmp_path / "mylib.zip"
    zip_file.write_bytes(b"PK\x05\x06" + b"\x00" * 18)  # minimal zip
    mod = types.ModuleType("_test_zip_mod")
    mod.__file__ = str(zip_file / "some" / "module.py")
    sys.modules["_test_zip_mod"] = mod
    try:
        paths = list(_iter_module_paths())
        assert str(zip_file) in paths
    finally:
        del sys.modules["_test_zip_mod"]


# ---------------------------------------------------------------------------
# _remove_by_pattern
# ---------------------------------------------------------------------------


def test_remove_by_pattern_removes_matching():
    paths = {"/foo/bar.py", "/foo/baz.py", "/foo/qux.txt"}
    _remove_by_pattern(paths, {"*.py"})
    assert paths == {"/foo/qux.txt"}


def test_remove_by_pattern_no_match_keeps_all():
    paths = {"/foo/bar.py", "/foo/baz.py"}
    _remove_by_pattern(paths, {"*.txt"})
    assert paths == {"/foo/bar.py", "/foo/baz.py"}


def test_remove_by_pattern_empty_patterns():
    paths = {"/foo/bar.py"}
    _remove_by_pattern(paths, set())
    assert paths == {"/foo/bar.py"}


def test_remove_by_pattern_multiple_patterns():
    paths = {"/foo/bar.py", "/foo/baz.txt", "/foo/qux.pyc"}
    _remove_by_pattern(paths, {"*.py", "*.pyc"})
    assert paths == {"/foo/baz.txt"}


# ---------------------------------------------------------------------------
# _find_stat_paths
# ---------------------------------------------------------------------------


def test_find_stat_paths_returns_iterable():
    result = list(_find_stat_paths(set(), set()))
    assert isinstance(result, list)


def test_find_stat_paths_includes_extra_file(tmp_path):
    extra = tmp_path / "extra.py"
    extra.write_text("x = 1")
    result = set(_find_stat_paths({str(extra)}, set()))
    assert str(extra) in result


def test_find_stat_paths_excludes_by_pattern(tmp_path):
    extra = tmp_path / "excluded.py"
    extra.write_text("x = 1")
    result = set(_find_stat_paths({str(extra)}, {"*excluded*"}))
    assert str(extra) not in result


def test_find_stat_paths_scans_directory(tmp_path):
    py_file = tmp_path / "mymod.py"
    py_file.write_text("x = 1")
    result = set(_find_stat_paths({str(tmp_path)}, set()))
    assert str(py_file) in result


def test_find_stat_paths_ignores_common_dirs(tmp_path):
    cache_dir = tmp_path / "__pycache__"
    cache_dir.mkdir()
    cached = cache_dir / "mod.pyc"
    cached.write_bytes(b"")
    result = set(_find_stat_paths({str(tmp_path)}, set()))
    assert str(cached) not in result


# ---------------------------------------------------------------------------
# _find_watchdog_paths
# ---------------------------------------------------------------------------


def test_find_watchdog_paths_returns_iterable():
    result = list(_find_watchdog_paths(set(), set()))
    assert isinstance(result, list)


def test_find_watchdog_paths_includes_dir_from_extra(tmp_path):
    extra_file = tmp_path / "extra.py"
    extra_file.write_text("x = 1")
    result = set(_find_watchdog_paths({str(extra_file)}, set()))
    # The directory containing the extra file should be a common root
    assert any(os.path.commonpath([str(tmp_path), r]) == r for r in result)


# ---------------------------------------------------------------------------
# _find_common_roots
# ---------------------------------------------------------------------------


def test_find_common_roots_returns_paths():
    # Paths with same prefix but all distinct leaves are each returned
    paths = ["/a/b/c", "/a/b/d"]
    result = set(_find_common_roots(paths))
    assert len(result) >= 1


def test_find_common_roots_disjoint_paths():
    paths = ["/a/b", "/c/d"]
    result = set(_find_common_roots(paths))
    # Both disjoint paths should appear
    assert len(result) >= 2


def test_find_common_roots_single_path():
    result = set(_find_common_roots(["/a/b/c"]))
    assert "/a/b/c" in result


def test_find_common_roots_empty():
    result = set(_find_common_roots([]))
    assert result == set()


# ---------------------------------------------------------------------------
# ReloaderLoop
# ---------------------------------------------------------------------------


def test_reloader_loop_init_defaults():
    rl = ReloaderLoop()
    assert rl.extra_files == set()
    assert rl.exclude_patterns == set()
    assert rl.interval == 1


def test_reloader_loop_init_with_args(tmp_path):
    f = tmp_path / "watch.py"
    f.write_text("x=1")
    rl = ReloaderLoop(extra_files=[str(f)], exclude_patterns=["*.pyc"], interval=2)
    assert str(f) in rl.extra_files
    assert "*.pyc" in rl.exclude_patterns
    assert rl.interval == 2


def test_reloader_loop_enter_exit():
    rl = ReloaderLoop()
    with rl as ctx:
        assert ctx is rl


def test_reloader_loop_run_step_noop():
    rl = ReloaderLoop()
    # run_step should not raise
    rl.run_step()


def test_reloader_loop_log_reload(tmp_path, capsys):
    rl = ReloaderLoop()
    f = tmp_path / "changed.py"
    f.write_text("x=1")
    # log_reload should not raise
    rl.log_reload(str(f))


def test_reloader_loop_trigger_reload(tmp_path):
    rl = ReloaderLoop()
    f = tmp_path / "changed.py"
    f.write_text("x=1")
    with pytest.raises(SystemExit) as exc_info:
        rl.trigger_reload(str(f))
    assert exc_info.value.code == 3


def test_reloader_loop_restart_with_reloader(mocker):
    rl = ReloaderLoop()
    mock_call = mocker.patch("subprocess.call", return_value=0)
    result = rl.restart_with_reloader()
    assert result == 0
    mock_call.assert_called_once()


def test_reloader_loop_restart_with_reloader_retries_on_exit_3(mocker):
    rl = ReloaderLoop()
    call_count = 0

    def side_effect(*args, **kwargs):
        nonlocal call_count
        call_count += 1
        return 3 if call_count < 3 else 0

    mocker.patch("subprocess.call", side_effect=side_effect)
    result = rl.restart_with_reloader()
    assert result == 0
    assert call_count == 3


# ---------------------------------------------------------------------------
# StatReloaderLoop
# ---------------------------------------------------------------------------


def test_stat_reloader_loop_enter_initializes_mtimes():
    srl = StatReloaderLoop()
    with srl as ctx:
        assert hasattr(ctx, "mtimes")
        assert isinstance(ctx.mtimes, dict)


def test_stat_reloader_loop_run_step_stores_mtime(tmp_path):
    py_file = tmp_path / "mod.py"
    py_file.write_text("x = 1")
    srl = StatReloaderLoop(extra_files=[str(py_file)])
    srl.mtimes = {}
    srl.run_step()
    assert str(py_file) in srl.mtimes


def test_stat_reloader_loop_run_step_triggers_reload_on_change(tmp_path):
    py_file = tmp_path / "mod.py"
    py_file.write_text("x = 1")
    srl = StatReloaderLoop(extra_files=[str(py_file)])
    srl.mtimes = {str(py_file): 0}  # pretend old mtime is 0
    with pytest.raises(SystemExit) as exc_info:
        srl.run_step()
    assert exc_info.value.code == 3


def test_stat_reloader_loop_run_step_handles_oserror(tmp_path, mocker):
    py_file = tmp_path / "mod.py"
    py_file.write_text("x = 1")
    srl = StatReloaderLoop(extra_files=[str(py_file)])
    srl.mtimes = {}
    mocker.patch("os.stat", side_effect=OSError("no such file"))
    # Should not raise
    srl.run_step()


# ---------------------------------------------------------------------------
# WatchdogReloaderLoop
# ---------------------------------------------------------------------------


def test_watchdog_reloader_loop_init():
    wrl = WatchdogReloaderLoop()
    assert "watchdog" in wrl.name
    assert hasattr(wrl, "observer")
    assert hasattr(wrl, "event_handler")
    assert hasattr(wrl, "should_reload")


def test_watchdog_reloader_loop_trigger_reload(tmp_path):
    wrl = WatchdogReloaderLoop()
    f = tmp_path / "changed.py"
    f.write_text("x=1")
    assert not wrl.should_reload.is_set()
    wrl.trigger_reload(str(f))
    assert wrl.should_reload.is_set()


def test_watchdog_reloader_loop_enter_exit(mocker):
    wrl = WatchdogReloaderLoop()
    mocker.patch.object(wrl.observer, "start")
    mocker.patch.object(wrl.observer, "stop")
    mocker.patch.object(wrl.observer, "join")
    mocker.patch.object(wrl, "run_step")
    with wrl as ctx:
        assert ctx is wrl
        assert hasattr(wrl, "watches")
    wrl.observer.stop.assert_called_once()
    wrl.observer.join.assert_called_once()


def test_watchdog_reloader_loop_run_exits_on_reload(mocker):
    wrl = WatchdogReloaderLoop()
    # Simulate should_reload being set immediately
    wrl.should_reload.set()
    with pytest.raises(SystemExit) as exc_info:
        wrl.run()
    assert exc_info.value.code == 3


def test_watchdog_reloader_loop_run_step(mocker):
    wrl = WatchdogReloaderLoop()
    wrl.watches = {}
    mocker.patch.object(wrl.observer, "schedule", return_value=MagicMock())
    mocker.patch(
        "werkzeug._reloader._find_watchdog_paths", return_value=["/fake/path"]
    )
    wrl.run_step()
    assert "/fake/path" in wrl.watches


def test_watchdog_reloader_loop_run_step_removes_stale_watches(mocker):
    wrl = WatchdogReloaderLoop()
    fake_watch = MagicMock()
    wrl.watches = {"/old/path": fake_watch}
    mocker.patch.object(wrl.observer, "unschedule")
    mocker.patch(
        "werkzeug._reloader._find_watchdog_paths", return_value=[]
    )
    wrl.run_step()
    assert "/old/path" not in wrl.watches
    wrl.observer.unschedule.assert_called_once_with(fake_watch)


def test_watchdog_event_handler_dispatch_known_event(mocker):
    from watchdog.events import FileCreatedEvent

    wrl = WatchdogReloaderLoop()
    # The event_handler is an instance of the inner EventHandler class
    handler = wrl.event_handler
    mock_super_dispatch = mocker.patch(
        "watchdog.events.PatternMatchingEventHandler.dispatch"
    )
    event = FileCreatedEvent("/some/path.py")
    handler.dispatch(event)
    mock_super_dispatch.assert_called_once()


def test_watchdog_event_handler_dispatch_unknown_event(mocker):
    from watchdog.events import FileSystemEvent

    wrl = WatchdogReloaderLoop()
    handler = wrl.event_handler
    mock_super_dispatch = mocker.patch(
        "watchdog.events.PatternMatchingEventHandler.dispatch"
    )
    # Use an event type not in the allowed set
    event = MagicMock(spec=FileSystemEvent)
    event.event_type = "opened"
    handler.dispatch(event)
    mock_super_dispatch.assert_not_called()


def test_watchdog_event_handler_on_any_event(tmp_path, mocker):
    from watchdog.events import FileModifiedEvent

    wrl = WatchdogReloaderLoop()
    handler = wrl.event_handler
    f = tmp_path / "changed.py"
    f.write_text("x=1")
    event = FileModifiedEvent(str(f))
    assert not wrl.should_reload.is_set()
    handler.on_any_event(event)
    assert wrl.should_reload.is_set()


# ---------------------------------------------------------------------------
# ensure_echo_on
# ---------------------------------------------------------------------------


def test_ensure_echo_on_no_stdin(mocker):
    mocker.patch("sys.stdin", None)
    # Should return without error
    ensure_echo_on()


def test_ensure_echo_on_not_a_tty(mocker):
    mock_stdin = MagicMock()
    mock_stdin.isatty.return_value = False
    mocker.patch("sys.stdin", mock_stdin)
    ensure_echo_on()


def test_ensure_echo_on_already_echo(mocker):
    import termios

    mock_stdin = MagicMock()
    mock_stdin.isatty.return_value = True
    mocker.patch("sys.stdin", mock_stdin)
    # Echo flag already set
    attrs = [0, 0, 0, termios.ECHO, 0, 0, 0]
    mocker.patch("termios.tcgetattr", return_value=attrs)
    mock_tcsetattr = mocker.patch("termios.tcsetattr")
    ensure_echo_on()
    mock_tcsetattr.assert_not_called()


def test_ensure_echo_on_restores_echo(mocker):
    import termios

    mock_stdin = MagicMock()
    mock_stdin.isatty.return_value = True
    mocker.patch("sys.stdin", mock_stdin)
    # Echo flag NOT set
    attrs = [0, 0, 0, 0, 0, 0, 0]
    mocker.patch("termios.tcgetattr", return_value=attrs)
    mock_tcsetattr = mocker.patch("termios.tcsetattr")
    ensure_echo_on()
    mock_tcsetattr.assert_called_once()


# ---------------------------------------------------------------------------
# run_with_reloader
# ---------------------------------------------------------------------------


def test_run_with_reloader_main_process(mocker):
    """When WERKZEUG_RUN_MAIN is not set, should call restart_with_reloader."""
    mocker.patch.dict(os.environ, {}, clear=False)
    os.environ.pop("WERKZEUG_RUN_MAIN", None)

    mock_reloader = MagicMock()
    mock_reloader.restart_with_reloader.return_value = 0
    mock_reloader_class = mocker.patch(
        "werkzeug._reloader.reloader_loops",
        {"stat": lambda **kw: mock_reloader},
    )

    with pytest.raises(SystemExit) as exc_info:
        run_with_reloader(lambda: None, reloader_type="stat")

    assert exc_info.value.code == 0


def test_run_with_reloader_worker_process(mocker):
    """When WERKZEUG_RUN_MAIN=true, should start thread and call reloader.run()."""
    mocker.patch.dict(os.environ, {"WERKZEUG_RUN_MAIN": "true"})

    mock_reloader = MagicMock()
    mock_reloader.__enter__ = MagicMock(return_value=mock_reloader)
    mock_reloader.__exit__ = MagicMock(return_value=False)
    mock_reloader.run.side_effect = KeyboardInterrupt

    mocker.patch(
        "werkzeug._reloader.reloader_loops",
        {"stat": lambda **kw: mock_reloader},
    )
    mocker.patch("werkzeug._reloader.ensure_echo_on")

    main_called = []

    def main():
        main_called.append(True)

    # Should exit gracefully on KeyboardInterrupt
    run_with_reloader(main, reloader_type="stat")


def test_run_with_reloader_keyboard_interrupt(mocker):
    mocker.patch.dict(os.environ, {}, clear=False)
    os.environ.pop("WERKZEUG_RUN_MAIN", None)

    mock_reloader = MagicMock()
    mock_reloader.restart_with_reloader.side_effect = KeyboardInterrupt

    mocker.patch(
        "werkzeug._reloader.reloader_loops",
        {"stat": lambda **kw: mock_reloader},
    )

    # Should not raise
    run_with_reloader(lambda: None, reloader_type="stat")
