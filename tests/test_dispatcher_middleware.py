"""Tests for DispatcherMiddleware."""
import pytest
from werkzeug.middleware.dispatcher import DispatcherMiddleware


def make_app(name):
    def app(environ, start_response):
        start_response("200 OK", [("Content-Type", "text/plain")])
        return [name.encode()]

    return app


def make_environ(path_info, script_name=""):
    return {
        "PATH_INFO": path_info,
        "SCRIPT_NAME": script_name,
    }


def capture_response(app, environ):
    responses = []
    status_holder = []

    def start_response(status, headers, exc_info=None):
        status_holder.append(status)

    body = b"".join(app(environ, start_response))
    return body, status_holder


def test_init_defaults():
    base = make_app("base")
    mw = DispatcherMiddleware(base)
    assert mw.app is base
    assert mw.mounts == {}


def test_init_with_mounts():
    base = make_app("base")
    api = make_app("api")
    mounts = {"/api": api}
    mw = DispatcherMiddleware(base, mounts)
    assert mw.app is base
    assert mw.mounts is mounts


def test_init_mounts_none_becomes_empty_dict():
    base = make_app("base")
    mw = DispatcherMiddleware(base, None)
    assert mw.mounts == {}


def test_call_dispatches_to_mounted_app():
    base = make_app("base")
    api = make_app("api")
    mw = DispatcherMiddleware(base, {"/api": api})
    environ = make_environ("/api/users")

    body, _ = capture_response(mw, environ)
    assert body == b"api"


def test_call_sets_script_name_and_path_info():
    captured = {}

    def recording_app(environ, start_response):
        captured["SCRIPT_NAME"] = environ["SCRIPT_NAME"]
        captured["PATH_INFO"] = environ["PATH_INFO"]
        start_response("200 OK", [])
        return [b""]

    mw = DispatcherMiddleware(make_app("base"), {"/api": recording_app})
    environ = make_environ("/api/users")
    list(mw(environ, lambda s, h, *a: None))

    assert captured["SCRIPT_NAME"] == "/api"
    assert captured["PATH_INFO"] == "/users"


def test_call_falls_back_to_base_app():
    base = make_app("base")
    api = make_app("api")
    mw = DispatcherMiddleware(base, {"/api": api})
    environ = make_environ("/other")

    body, _ = capture_response(mw, environ)
    assert body == b"base"


def test_call_empty_path_info_falls_back_to_base():
    base = make_app("base")
    mw = DispatcherMiddleware(base, {"/api": make_app("api")})
    environ = make_environ("")

    body, _ = capture_response(mw, environ)
    assert body == b"base"


def test_call_exact_mount_match():
    base = make_app("base")
    api = make_app("api")
    mw = DispatcherMiddleware(base, {"/api": api})
    environ = make_environ("/api")

    body, _ = capture_response(mw, environ)
    assert body == b"api"


def test_call_preserves_existing_script_name():
    captured = {}

    def recording_app(environ, start_response):
        captured["SCRIPT_NAME"] = environ["SCRIPT_NAME"]
        start_response("200 OK", [])
        return [b""]

    mw = DispatcherMiddleware(make_app("base"), {"/api": recording_app})
    environ = make_environ("/api/v1", script_name="/prefix")
    list(mw(environ, lambda s, h, *a: None))

    assert captured["SCRIPT_NAME"] == "/prefix/api"


def test_call_no_mounts_uses_base():
    base = make_app("base")
    mw = DispatcherMiddleware(base)
    environ = make_environ("/anything/here")

    body, _ = capture_response(mw, environ)
    assert body == b"base"


def test_call_nested_path_dispatches_correctly():
    captured = {}

    def recording_app(environ, start_response):
        captured["SCRIPT_NAME"] = environ["SCRIPT_NAME"]
        captured["PATH_INFO"] = environ["PATH_INFO"]
        start_response("200 OK", [])
        return [b"nested"]

    mw = DispatcherMiddleware(make_app("base"), {"/a": recording_app})
    environ = make_environ("/a/b/c")
    list(mw(environ, lambda s, h, *a: None))

    assert captured["SCRIPT_NAME"] == "/a"
    assert captured["PATH_INFO"] == "/b/c"
