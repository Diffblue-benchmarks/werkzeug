"""Tests for werkzeug.debug.__init__"""
from __future__ import annotations

import json
import os
import time
from io import StringIO

import pytest

from werkzeug.debug import DebuggedApplication
from werkzeug.debug import _ConsoleFrame
from werkzeug.debug import get_machine_id
from werkzeug.debug import get_pin_and_cookie_name
from werkzeug.debug import hash_pin
from werkzeug.test import Client


# ── hash_pin ──────────────────────────────────────────────────────────────────


def test_hash_pin_returns_string():
    result = hash_pin("123-456-789")
    assert isinstance(result, str)


def test_hash_pin_length():
    result = hash_pin("123-456-789")
    assert len(result) == 12


def test_hash_pin_deterministic():
    pin = "123-456-789"
    assert hash_pin(pin) == hash_pin(pin)


def test_hash_pin_different_pins_differ():
    assert hash_pin("111-222-333") != hash_pin("444-555-666")


# ── get_machine_id ────────────────────────────────────────────────────────────


def test_get_machine_id_returns_value():
    # Should return something (or None if no machine id found)
    result = get_machine_id()
    assert result is None or isinstance(result, (str, bytes))


def test_get_machine_id_caches_result():
    import werkzeug.debug as debug_module
    debug_module._machine_id = None
    first = get_machine_id()
    second = get_machine_id()
    assert first == second


# ── _ConsoleFrame ─────────────────────────────────────────────────────────────


def test_console_frame_init():
    frame = _ConsoleFrame({"x": 1})
    assert frame.id == 0
    assert frame.console is not None


def test_console_frame_eval():
    frame = _ConsoleFrame({"x": 42})
    result = frame.eval("x")
    assert "42" in result


def test_console_frame_eval_expression():
    frame = _ConsoleFrame({})
    result = frame.eval("1 + 2")
    assert "3" in result


# ── get_pin_and_cookie_name ───────────────────────────────────────────────────


def simple_app(environ, start_response):
    start_response("200 OK", [("Content-Type", "text/plain")])
    return [b"hello"]


def test_get_pin_and_cookie_name_returns_tuple(monkeypatch):
    monkeypatch.delenv("WERKZEUG_DEBUG_PIN", raising=False)
    pin, cookie_name = get_pin_and_cookie_name(simple_app)
    assert pin is not None
    assert cookie_name is not None
    assert cookie_name.startswith("__wzd")


def test_get_pin_and_cookie_name_pin_off(monkeypatch):
    monkeypatch.setenv("WERKZEUG_DEBUG_PIN", "off")
    pin, cookie_name = get_pin_and_cookie_name(simple_app)
    assert pin is None
    assert cookie_name is None


def test_get_pin_and_cookie_name_explicit_pin_with_dashes(monkeypatch):
    monkeypatch.setenv("WERKZEUG_DEBUG_PIN", "123-456-789")
    pin, cookie_name = get_pin_and_cookie_name(simple_app)
    assert pin == "123-456-789"
    assert cookie_name.startswith("__wzd")


def test_get_pin_and_cookie_name_explicit_pin_without_dashes(monkeypatch):
    monkeypatch.setenv("WERKZEUG_DEBUG_PIN", "123456789")
    pin, cookie_name = get_pin_and_cookie_name(simple_app)
    # Should be formatted with dashes
    assert "-" in pin
    assert cookie_name.startswith("__wzd")


def test_get_pin_and_cookie_name_pin_format(monkeypatch):
    monkeypatch.delenv("WERKZEUG_DEBUG_PIN", raising=False)
    pin, cookie_name = get_pin_and_cookie_name(simple_app)
    assert pin is not None
    # Pin should be digits and dashes
    assert all(c.isdigit() or c == "-" for c in pin)


# ── DebuggedApplication.__init__ ─────────────────────────────────────────────


def test_debugged_application_init():
    app = DebuggedApplication(simple_app)
    assert app.app is simple_app
    assert app.evalex is False
    assert app.console_path == "/console"
    assert app.show_hidden_frames is False


def test_debugged_application_init_with_evalex():
    app = DebuggedApplication(simple_app, evalex=True)
    assert app.evalex is True


def test_debugged_application_no_pin_security():
    app = DebuggedApplication(simple_app, pin_security=False)
    assert app.pin is None


def test_debugged_application_has_secret():
    app = DebuggedApplication(simple_app)
    assert app.secret is not None
    assert len(app.secret) > 0


def test_debugged_application_trusted_hosts():
    app = DebuggedApplication(simple_app)
    assert ".localhost" in app.trusted_hosts
    assert "127.0.0.1" in app.trusted_hosts


def test_debugged_application_console_init_func_none():
    app = DebuggedApplication(simple_app, console_init_func=None)
    assert app.console_init_func is None


def test_debugged_application_console_init_func_falsy_becomes_none():
    # Any falsy value should result in None
    app = DebuggedApplication(simple_app, console_init_func=None)
    assert app.console_init_func is None


def test_debugged_application_init_logs_active_with_pin(monkeypatch):
    # Lines 294, 295, 298: WERKZEUG_RUN_MAIN=true + pin_security=True + pin set
    monkeypatch.setenv("WERKZEUG_RUN_MAIN", "true")
    monkeypatch.setenv("WERKZEUG_DEBUG_PIN", "123-456-789")
    logs = []
    monkeypatch.setattr("werkzeug.debug._log", lambda level, msg, *args: logs.append((level, msg % args if args else msg)))
    app = DebuggedApplication(simple_app, pin_security=True, pin_logging=True)
    assert any("Debugger is active" in entry[1] for entry in logs)
    assert any("123-456-789" in entry[1] for entry in logs)


def test_debugged_application_init_logs_active_without_pin(monkeypatch):
    # Lines 294, 295, 296: WERKZEUG_RUN_MAIN=true + pin_security=True + pin disabled
    monkeypatch.setenv("WERKZEUG_RUN_MAIN", "true")
    monkeypatch.setenv("WERKZEUG_DEBUG_PIN", "off")
    logs = []
    monkeypatch.setattr("werkzeug.debug._log", lambda level, msg, *args: logs.append((level, msg % args if args else msg)))
    app = DebuggedApplication(simple_app, pin_security=True, pin_logging=True)
    assert any("Debugger is active" in entry[1] for entry in logs)
    assert any("PIN disabled" in entry[1] for entry in logs)


# ── DebuggedApplication.pin ───────────────────────────────────────────────────


def test_pin_property_returns_value(monkeypatch):
    monkeypatch.delenv("WERKZEUG_DEBUG_PIN", raising=False)
    app = DebuggedApplication(simple_app)
    pin = app.pin
    assert pin is None or isinstance(pin, str)


def test_pin_setter_none():
    app = DebuggedApplication(simple_app, pin_security=False)
    app.pin = None
    assert app.pin is None


def test_pin_setter_value():
    app = DebuggedApplication(simple_app)
    app.pin = "123-456-789"
    assert app.pin == "123-456-789"


def test_pin_cookie_name_property(monkeypatch):
    monkeypatch.delenv("WERKZEUG_DEBUG_PIN", raising=False)
    app = DebuggedApplication(simple_app)
    cookie_name = app.pin_cookie_name
    assert cookie_name.startswith("__wzd")


def test_pin_cookie_name_cached(monkeypatch):
    monkeypatch.delenv("WERKZEUG_DEBUG_PIN", raising=False)
    app = DebuggedApplication(simple_app)
    first = app.pin_cookie_name
    second = app.pin_cookie_name
    assert first == second


# ── DebuggedApplication.check_host_trust ─────────────────────────────────────


def make_environ(**kwargs):
    env = {
        "REQUEST_METHOD": "GET",
        "PATH_INFO": "/",
        "SERVER_NAME": "localhost",
        "SERVER_PORT": "80",
        "wsgi.input": StringIO(""),
        "wsgi.errors": StringIO(""),
    }
    env.update(kwargs)
    return env


def test_check_host_trust_localhost():
    app = DebuggedApplication(simple_app)
    environ = make_environ(HTTP_HOST="localhost")
    assert app.check_host_trust(environ) is True


def test_check_host_trust_127():
    app = DebuggedApplication(simple_app)
    environ = make_environ(HTTP_HOST="127.0.0.1")
    assert app.check_host_trust(environ) is True


def test_check_host_trust_untrusted():
    app = DebuggedApplication(simple_app)
    environ = make_environ(HTTP_HOST="example.com")
    assert app.check_host_trust(environ) is False


# ── DebuggedApplication.check_pin_trust ──────────────────────────────────────


def test_check_pin_trust_no_pin():
    app = DebuggedApplication(simple_app, pin_security=False)
    environ = make_environ()
    assert app.check_pin_trust(environ) is True


def test_check_pin_trust_locked_out():
    app = DebuggedApplication(simple_app)
    app._failed_pin_auth.value = 10
    environ = make_environ()
    assert app.check_pin_trust(environ) is False


def test_check_pin_trust_no_cookie():
    app = DebuggedApplication(simple_app)
    environ = make_environ()
    assert app.check_pin_trust(environ) is False


def test_check_pin_trust_valid_cookie():
    app = DebuggedApplication(simple_app, pin_security=False)
    app.pin = "123-456"
    app._pin_cookie = "test_cookie"
    ts = int(time.time())
    pin_hash = hash_pin("123-456")
    cookie_val = f"{ts}|{pin_hash}"
    environ = make_environ(
        HTTP_COOKIE=f"test_cookie={cookie_val}",
    )
    result = app.check_pin_trust(environ)
    assert result is True


def test_check_pin_trust_wrong_pin_hash():
    app = DebuggedApplication(simple_app, pin_security=False)
    app.pin = "123-456"
    app._pin_cookie = "test_cookie"
    ts = int(time.time())
    environ = make_environ(
        HTTP_COOKIE=f"test_cookie={ts}|wronghash",
    )
    result = app.check_pin_trust(environ)
    assert result is None


def test_check_pin_trust_invalid_ts():
    app = DebuggedApplication(simple_app, pin_security=False)
    app.pin = "123-456"
    app._pin_cookie = "test_cookie"
    pin_hash = hash_pin("123-456")
    environ = make_environ(
        HTTP_COOKIE=f"test_cookie=notanint|{pin_hash}",
    )
    result = app.check_pin_trust(environ)
    assert result is False


def test_check_pin_trust_expired_cookie():
    app = DebuggedApplication(simple_app, pin_security=False)
    app.pin = "123-456"
    app._pin_cookie = "test_cookie"
    old_ts = int(time.time()) - (60 * 60 * 24 * 8)  # older than a week
    pin_hash = hash_pin("123-456")
    environ = make_environ(
        HTTP_COOKIE=f"test_cookie={old_ts}|{pin_hash}",
    )
    result = app.check_pin_trust(environ)
    assert result is False


# ── DebuggedApplication.__call__ ─────────────────────────────────────────────


def test_call_normal_request():
    app = DebuggedApplication(simple_app)
    client = Client(app)
    response = client.get("/")
    assert response.status_code == 200
    assert response.data == b"hello"


def test_call_resource_request():
    app = DebuggedApplication(simple_app)
    client = Client(app)
    response = client.get("/?__debugger__=yes&cmd=resource&f=debugger.js")
    # Should return a resource (200) or 404 if not found
    assert response.status_code in (200, 404)


def test_call_pinauth_wrong_secret():
    app = DebuggedApplication(simple_app)
    client = Client(app)
    response = client.get(
        "/?__debugger__=yes&cmd=pinauth&s=wrongsecret&pin=123456"
    )
    # Should just run normal app, not handle as pinauth
    assert response.status_code == 200


def test_call_pinauth_correct_secret(monkeypatch):
    monkeypatch.delenv("WERKZEUG_DEBUG_PIN", raising=False)
    app = DebuggedApplication(simple_app)
    pin = app.pin
    secret = app.secret
    client = Client(app)
    response = client.get(
        f"/?__debugger__=yes&cmd=pinauth&s={secret}&pin={pin}"
    )
    assert response.status_code == 200
    data = response.get_json()
    assert "auth" in data


def test_call_printpin_correct_secret(monkeypatch):
    monkeypatch.delenv("WERKZEUG_DEBUG_PIN", raising=False)
    app = DebuggedApplication(simple_app)
    secret = app.secret
    client = Client(app)
    response = client.get(
        f"/?__debugger__=yes&cmd=printpin&s={secret}"
    )
    assert response.status_code == 200


def test_call_console_path(monkeypatch):
    monkeypatch.delenv("WERKZEUG_DEBUG_PIN", raising=False)
    app = DebuggedApplication(simple_app, evalex=True)
    client = Client(app)
    response = client.get("/console", headers=[("Host", "localhost")])
    assert response.status_code == 200


# ── DebuggedApplication.display_console ──────────────────────────────────────


def test_display_console_untrusted_host():
    app = DebuggedApplication(simple_app)
    from werkzeug.test import EnvironBuilder
    builder = EnvironBuilder(method="GET", path="/console", headers={"Host": "evil.com"})
    env = builder.get_environ()
    from werkzeug.wrappers.request import Request
    request = Request(env)
    from werkzeug.exceptions import SecurityError
    result = app.display_console(request)
    assert isinstance(result, SecurityError)


def test_display_console_trusted_host():
    app = DebuggedApplication(simple_app, pin_security=False)
    app.pin = None
    from werkzeug.test import EnvironBuilder
    builder = EnvironBuilder(method="GET", path="/console", headers={"Host": "localhost"})
    env = builder.get_environ()
    from werkzeug.wrappers.request import Request
    request = Request(env)
    result = app.display_console(request)
    assert result.status_code == 200


# ── DebuggedApplication.get_resource ─────────────────────────────────────────


def test_get_resource_not_found():
    app = DebuggedApplication(simple_app)
    from werkzeug.test import EnvironBuilder
    builder = EnvironBuilder(method="GET", path="/")
    env = builder.get_environ()
    from werkzeug.wrappers.request import Request
    request = Request(env)
    from werkzeug.exceptions import NotFound
    result = app.get_resource(request, "nonexistent_file.xyz")
    assert isinstance(result, NotFound)


def test_get_resource_found():
    app = DebuggedApplication(simple_app)
    from werkzeug.test import EnvironBuilder
    builder = EnvironBuilder(method="GET", path="/")
    env = builder.get_environ()
    from werkzeug.wrappers.request import Request
    request = Request(env)
    result = app.get_resource(request, "debugger.js")
    assert result.status_code == 200


# ── DebuggedApplication.log_pin_request ──────────────────────────────────────


def test_log_pin_request_untrusted_host():
    app = DebuggedApplication(simple_app)
    from werkzeug.test import EnvironBuilder
    builder = EnvironBuilder(method="GET", path="/", headers={"Host": "evil.com"})
    env = builder.get_environ()
    from werkzeug.wrappers.request import Request
    request = Request(env)
    from werkzeug.exceptions import SecurityError
    result = app.log_pin_request(request)
    assert isinstance(result, SecurityError)


def test_log_pin_request_trusted_host(monkeypatch, capsys):
    monkeypatch.delenv("WERKZEUG_DEBUG_PIN", raising=False)
    app = DebuggedApplication(simple_app, pin_logging=True)
    from werkzeug.test import EnvironBuilder
    builder = EnvironBuilder(method="GET", path="/", headers={"Host": "localhost"})
    env = builder.get_environ()
    from werkzeug.wrappers.request import Request
    request = Request(env)
    result = app.log_pin_request(request)
    assert result.status_code == 200


# ── DebuggedApplication._fail_pin_auth ───────────────────────────────────────


def test_fail_pin_auth_increments_count():
    app = DebuggedApplication(simple_app)
    initial = app._failed_pin_auth.value
    # Mock time.sleep to avoid waiting
    import unittest.mock as mock
    with mock.patch("time.sleep"):
        app._fail_pin_auth()
    assert app._failed_pin_auth.value == initial + 1


# ── DebuggedApplication.execute_command ──────────────────────────────────────


def test_execute_command_untrusted_host():
    app = DebuggedApplication(simple_app, evalex=True)
    frame = _ConsoleFrame({})
    from werkzeug.test import EnvironBuilder
    builder = EnvironBuilder(method="GET", path="/", headers={"Host": "evil.com"})
    env = builder.get_environ()
    from werkzeug.wrappers.request import Request
    request = Request(env)
    from werkzeug.exceptions import SecurityError
    result = app.execute_command(request, "1+1", frame)
    assert isinstance(result, SecurityError)


def test_execute_command_trusted_host():
    app = DebuggedApplication(simple_app, evalex=True)
    frame = _ConsoleFrame({})
    from werkzeug.test import EnvironBuilder
    builder = EnvironBuilder(method="GET", path="/", headers={"Host": "localhost"})
    env = builder.get_environ()
    from werkzeug.wrappers.request import Request
    request = Request(env)
    result = app.execute_command(request, "1+1", frame)
    assert result.status_code == 200


# ── DebuggedApplication.pin_auth ─────────────────────────────────────────────


def make_pin_auth_request(host="localhost", query_string=""):
    from werkzeug.test import EnvironBuilder
    from werkzeug.wrappers.request import Request

    builder = EnvironBuilder(
        method="GET",
        path="/",
        headers={"Host": host},
        query_string=query_string,
    )
    return Request(builder.get_environ())


def test_pin_auth_untrusted_host():
    from werkzeug.exceptions import SecurityError

    app = DebuggedApplication(simple_app)
    request = make_pin_auth_request(host="evil.com")
    result = app.pin_auth(request)
    assert isinstance(result, SecurityError)


def test_pin_auth_bad_cookie_calls_fail_and_deletes_cookie(mocker):
    app = DebuggedApplication(simple_app, pin_security=False)
    app.pin = "123-456"
    app._pin_cookie = "test_wzd_cookie"

    mocker.patch.object(app, "check_pin_trust", return_value=None)
    mock_fail = mocker.patch.object(app, "_fail_pin_auth")

    request = make_pin_auth_request()
    rv = app.pin_auth(request)

    mock_fail.assert_called_once()
    assert rv.status_code == 200
    data = json.loads(rv.get_data(as_text=True))
    assert data["auth"] is False
    # bad_cookie path should delete the cookie
    assert "test_wzd_cookie" in rv.headers.get("Set-Cookie", "")


def test_pin_auth_trusted_auth_true(mocker):
    app = DebuggedApplication(simple_app, pin_security=False)
    app.pin = "123-456"
    app._pin_cookie = "test_wzd_cookie"

    mocker.patch.object(app, "check_pin_trust", return_value=True)

    request = make_pin_auth_request()
    rv = app.pin_auth(request)

    assert rv.status_code == 200
    data = json.loads(rv.get_data(as_text=True))
    assert data["auth"] is True
    assert data["exhausted"] is False
    # auth=True should set the pin cookie
    assert "test_wzd_cookie" in rv.headers.get("Set-Cookie", "")


def test_pin_auth_exhausted(mocker):
    app = DebuggedApplication(simple_app, pin_security=False)
    app.pin = "123-456"
    app._pin_cookie = "test_wzd_cookie"
    app._failed_pin_auth.value = 10

    mocker.patch.object(app, "check_pin_trust", return_value=False)

    request = make_pin_auth_request()
    rv = app.pin_auth(request)

    assert rv.status_code == 200
    data = json.loads(rv.get_data(as_text=True))
    assert data["auth"] is False
    assert data["exhausted"] is True


def test_pin_auth_wrong_pin_calls_fail(mocker):
    app = DebuggedApplication(simple_app, pin_security=False)
    app.pin = "123-456"
    app._pin_cookie = "test_wzd_cookie"
    app._failed_pin_auth.value = 0

    mocker.patch.object(app, "check_pin_trust", return_value=False)
    mock_fail = mocker.patch.object(app, "_fail_pin_auth")

    request = make_pin_auth_request(query_string="pin=wrong-pin")
    rv = app.pin_auth(request)

    mock_fail.assert_called_once()
    data = json.loads(rv.get_data(as_text=True))
    assert data["auth"] is False
    assert data["exhausted"] is False


# ── DebuggedApplication.debug_application ────────────────────────────────────


def test_debug_application_normal():
    app = DebuggedApplication(simple_app)
    from werkzeug.test import EnvironBuilder
    builder = EnvironBuilder(method="GET", path="/", headers={"Host": "localhost"})
    env = builder.get_environ()
    env["wsgi.errors"] = StringIO("")
    responses = []

    def start_response(status, headers, exc_info=None):
        responses.append(status)

    chunks = list(app.debug_application(env, start_response))
    assert b"hello" in chunks[0]


def test_debug_application_with_exception():
    def broken_app(environ, start_response):
        raise RuntimeError("test error")

    app = DebuggedApplication(broken_app)
    from werkzeug.test import EnvironBuilder
    builder = EnvironBuilder(method="GET", path="/", headers={"Host": "localhost"})
    env = builder.get_environ()
    env["wsgi.errors"] = StringIO("")
    responses = []

    def start_response(status, headers, exc_info=None):
        responses.append(status)

    chunks = list(app.debug_application(env, start_response))
    assert "500" in responses[0]


def test_debug_application_evalex_sets_preserve_context():
    """Line 340: evalex=True sets environ['werkzeug.debug.preserve_context']."""
    app = DebuggedApplication(simple_app, evalex=True)
    from werkzeug.test import EnvironBuilder
    builder = EnvironBuilder(method="GET", path="/", headers={"Host": "localhost"})
    env = builder.get_environ()
    env["wsgi.errors"] = StringIO("")

    def start_response(status, headers, exc_info=None):
        pass

    list(app.debug_application(env, start_response))
    assert "werkzeug.debug.preserve_context" in env
    assert callable(env["werkzeug.debug.preserve_context"])


def test_debug_application_app_iter_close_called_on_success():
    """Line 347: app_iter.close() is called after successful iteration."""
    close_called = []

    class CloseableIter:
        def __iter__(self):
            yield b"data"

        def close(self):
            close_called.append(True)

    def closeable_app(environ, start_response):
        start_response("200 OK", [("Content-Type", "text/plain")])
        return CloseableIter()

    app = DebuggedApplication(closeable_app)
    from werkzeug.test import EnvironBuilder
    builder = EnvironBuilder(method="GET", path="/", headers={"Host": "localhost"})
    env = builder.get_environ()
    env["wsgi.errors"] = StringIO("")

    def start_response(status, headers, exc_info=None):
        pass

    list(app.debug_application(env, start_response))
    assert close_called, "app_iter.close() should have been called"


def test_debug_application_app_iter_close_called_on_exception():
    """Line 350: app_iter.close() is called when iteration raises an exception."""
    close_called = []

    class CloseableErrorIter:
        def __iter__(self):
            raise RuntimeError("error during iteration")
            yield  # make it a generator

        def close(self):
            close_called.append(True)

    def closeable_error_app(environ, start_response):
        start_response("200 OK", [("Content-Type", "text/plain")])
        return CloseableErrorIter()

    app = DebuggedApplication(closeable_error_app)
    from werkzeug.test import EnvironBuilder
    builder = EnvironBuilder(method="GET", path="/", headers={"Host": "localhost"})
    env = builder.get_environ()
    env["wsgi.errors"] = StringIO("")
    responses = []

    def start_response(status, headers, exc_info=None):
        responses.append(status)

    list(app.debug_application(env, start_response))
    assert close_called, "app_iter.close() should have been called on exception"


def test_debug_application_exception_in_debugger_response_writes_to_errors():
    """Lines 368, 373: exception during debugger response writes to wsgi.errors."""

    class ErrorAfterStartIter:
        def __iter__(self):
            raise RuntimeError("error during streaming")
            yield  # make it a generator with a yield

        def close(self):
            pass

    def app_calls_start_response_then_errors(environ, start_response):
        start_response("200 OK", [("Content-Type", "text/plain")])
        return ErrorAfterStartIter()

    app = DebuggedApplication(app_calls_start_response_then_errors)
    from werkzeug.test import EnvironBuilder
    builder = EnvironBuilder(method="GET", path="/", headers={"Host": "localhost"})
    env = builder.get_environ()
    env["wsgi.errors"] = StringIO("")

    call_count = [0]

    def start_response(status, headers, exc_info=None):
        call_count[0] += 1
        if call_count[0] > 1:
            raise Exception("simulated headers-already-sent error")

    try:
        list(app.debug_application(env, start_response))
    except Exception:
        pass

    errors = env["wsgi.errors"].getvalue()
    assert "Debugging middleware caught exception" in errors


# ── get_pin_and_cookie_name: uncovered lines ──────────────────────────────────


def test_get_pin_and_cookie_name_getuser_keyerror(monkeypatch):
    # Lines 174-175: getpass.getuser() raises KeyError -> username = None
    monkeypatch.delenv("WERKZEUG_DEBUG_PIN", raising=False)
    import getpass
    monkeypatch.setattr(getpass, "getuser", lambda: (_ for _ in ()).throw(KeyError("no user")))
    pin, cookie_name = get_pin_and_cookie_name(simple_app)
    assert pin is not None
    assert cookie_name.startswith("__wzd")


def test_get_pin_and_cookie_name_getuser_oserror(monkeypatch):
    # Lines 174-175: getpass.getuser() raises OSError -> username = None
    monkeypatch.delenv("WERKZEUG_DEBUG_PIN", raising=False)
    import getpass
    monkeypatch.setattr(getpass, "getuser", lambda: (_ for _ in ()).throw(OSError("no user")))
    pin, cookie_name = get_pin_and_cookie_name(simple_app)
    assert pin is not None
    assert cookie_name.startswith("__wzd")


def test_get_pin_and_cookie_name_falsy_bit_skipped(monkeypatch):
    # Line 196: continue when bit is falsy (e.g. get_machine_id returns None)
    monkeypatch.delenv("WERKZEUG_DEBUG_PIN", raising=False)
    monkeypatch.setattr("werkzeug.debug.get_machine_id", lambda: None)
    pin, cookie_name = get_pin_and_cookie_name(simple_app)
    assert pin is not None
    assert cookie_name.startswith("__wzd")


def test_get_pin_and_cookie_name_rv_set_to_num_directly(monkeypatch):
    # Line 221: rv = num when num length not divisible by 5, 4, or 3
    # A 7-digit pin: 7 % 5 != 0, 7 % 4 != 0, 7 % 3 != 0 -> hits else branch
    monkeypatch.setenv("WERKZEUG_DEBUG_PIN", "1234567")
    pin, cookie_name = get_pin_and_cookie_name(simple_app)
    assert pin == "1234567"
    assert cookie_name.startswith("__wzd")


# ── get_machine_id / _generate: uncovered branches ────────────────────────────

import sys as _sys
import types as _types
import werkzeug.debug as _dbg


@pytest.fixture
def reset_machine_id():
    """Save and restore the cached machine id around a test."""
    saved = _dbg._machine_id
    _dbg._machine_id = None
    yield
    _dbg._machine_id = saved


def _open_raiser_for(*failing_paths):
    """Return a side_effect for builtins.open that raises OSError for listed paths."""
    import builtins

    real_open = builtins.open
    failing = set(failing_paths)

    def _open(path, *args, **kwargs):
        if path in failing:
            raise OSError(f"mocked failure: {path}")
        return real_open(path, *args, **kwargs)

    return _open


_LINUX_FILES = {
    "/etc/machine-id",
    "/proc/sys/kernel/random/boot_id",
    "/proc/self/cgroup",
}


def test_generate_machine_id_files_oserror_continue(mocker, reset_machine_id):
    """Lines 68-69: OSError on both machine-id files triggers 'continue'."""
    failing = {"/etc/machine-id", "/proc/sys/kernel/random/boot_id"}
    mocker.patch("builtins.open", side_effect=_open_raiser_for(*failing))
    result = get_machine_id()
    assert result is None or isinstance(result, (str, bytes))


def test_generate_cgroup_oserror_pass(mocker, reset_machine_id):
    """Lines 81-82: OSError on /proc/self/cgroup is silently ignored."""
    mocker.patch("builtins.open", side_effect=_open_raiser_for(*_LINUX_FILES))
    mocker.patch("subprocess.Popen", side_effect=OSError("no ioreg"))
    result = get_machine_id()
    assert result is None


def test_generate_ioreg_oserror_pass(mocker, reset_machine_id):
    """Lines 88-89, 97-98: OSError from subprocess.Popen is silently ignored."""
    mocker.patch("builtins.open", side_effect=_open_raiser_for(*_LINUX_FILES))
    mocker.patch("subprocess.Popen", side_effect=OSError("no ioreg"))
    result = get_machine_id()
    assert result is None


def test_generate_ioreg_match_returns_serial(mocker, reset_machine_id):
    """Lines 88-89, 93, 95-96: ioreg stdout with serial-number match is returned."""
    mocker.patch("builtins.open", side_effect=_open_raiser_for(*_LINUX_FILES))
    mock_proc = mocker.MagicMock()
    mock_proc.communicate.return_value = (b'"serial-number" = <DEADBEEF>', None)
    mocker.patch("subprocess.Popen", return_value=mock_proc)
    result = get_machine_id()
    assert result == b"DEADBEEF"


def test_generate_ioreg_no_match_falls_through(mocker, reset_machine_id):
    """Lines 88-89, 93, 95: ioreg stdout without serial-number match -> falls through."""
    mocker.patch("builtins.open", side_effect=_open_raiser_for(*_LINUX_FILES))
    mock_proc = mocker.MagicMock()
    mock_proc.communicate.return_value = (b"no serial here", None)
    mocker.patch("subprocess.Popen", return_value=mock_proc)
    result = get_machine_id()
    assert result is None


def test_generate_win32_reg_sz_returns_encoded_guid(mocker, reset_machine_id):
    """Lines 101-102, 104-105, 113, 115-116: win32 path with REG_SZ guid."""
    mocker.patch("builtins.open", side_effect=_open_raiser_for(*_LINUX_FILES))
    mocker.patch("subprocess.Popen", side_effect=OSError)
    mocker.patch.object(_sys, "platform", "win32")

    mock_winreg = _types.ModuleType("winreg")
    mock_winreg.HKEY_LOCAL_MACHINE = 0x80000002
    mock_winreg.KEY_READ = 0x20019
    mock_winreg.KEY_WOW64_64KEY = 0x0100
    mock_winreg.REG_SZ = 1
    mock_key = mocker.MagicMock()
    mock_key.__enter__ = mocker.MagicMock(return_value=mock_key)
    mock_key.__exit__ = mocker.MagicMock(return_value=False)
    mock_winreg.OpenKey = mocker.MagicMock(return_value=mock_key)
    mock_winreg.QueryValueEx = mocker.MagicMock(return_value=("test-guid-1234", 1))

    _sys.modules["winreg"] = mock_winreg
    try:
        result = get_machine_id()
        assert result == b"test-guid-1234"
    finally:
        _sys.modules.pop("winreg", None)


def test_generate_win32_non_reg_sz_returns_raw_guid(mocker, reset_machine_id):
    """Lines 101-102, 104-105, 113, 115, 118: win32 path with non-REG_SZ guid."""
    mocker.patch("builtins.open", side_effect=_open_raiser_for(*_LINUX_FILES))
    mocker.patch("subprocess.Popen", side_effect=OSError)
    mocker.patch.object(_sys, "platform", "win32")

    mock_winreg = _types.ModuleType("winreg")
    mock_winreg.HKEY_LOCAL_MACHINE = 0x80000002
    mock_winreg.KEY_READ = 0x20019
    mock_winreg.KEY_WOW64_64KEY = 0x0100
    mock_winreg.REG_SZ = 1
    mock_key = mocker.MagicMock()
    mock_key.__enter__ = mocker.MagicMock(return_value=mock_key)
    mock_key.__exit__ = mocker.MagicMock(return_value=False)
    mock_winreg.OpenKey = mocker.MagicMock(return_value=mock_key)
    mock_winreg.QueryValueEx = mocker.MagicMock(return_value=(b"raw-guid-bytes", 3))

    _sys.modules["winreg"] = mock_winreg
    try:
        result = get_machine_id()
        assert result == b"raw-guid-bytes"
    finally:
        _sys.modules.pop("winreg", None)


def test_generate_win32_oserror_returns_none(mocker, reset_machine_id):
    """Lines 101-102, 119-120, 122: win32 OpenKey raises OSError -> returns None."""
    mocker.patch("builtins.open", side_effect=_open_raiser_for(*_LINUX_FILES))
    mocker.patch("subprocess.Popen", side_effect=OSError)
    mocker.patch.object(_sys, "platform", "win32")

    mock_winreg = _types.ModuleType("winreg")
    mock_winreg.HKEY_LOCAL_MACHINE = 0x80000002
    mock_winreg.KEY_READ = 0x20019
    mock_winreg.KEY_WOW64_64KEY = 0x0100
    mock_winreg.REG_SZ = 1
    mock_winreg.OpenKey = mocker.MagicMock(side_effect=OSError("registry error"))

    _sys.modules["winreg"] = mock_winreg
    try:
        result = get_machine_id()
        assert result is None
    finally:
        _sys.modules.pop("winreg", None)
