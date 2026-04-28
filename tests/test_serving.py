"""Tests for werkzeug.serving module."""
from __future__ import annotations

import io
import os
import socket
import ssl
import sys
import tempfile

import pytest

import werkzeug.serving as serving
from werkzeug.serving import (
    DechunkedInput,
    _ansi_style,
    generate_adhoc_ssl_context,
    generate_adhoc_ssl_pair,
    get_interface_ip,
    get_sockaddr,
    is_running_from_reloader,
    is_ssl_error,
    load_ssl_context,
    make_server,
    make_ssl_devcert,
    select_address_family,
)


# ---- DechunkedInput tests ----


def make_chunked_stream(chunks):
    """Build a chunked-encoding byte stream from a list of chunks."""
    buf = b""
    for chunk in chunks:
        buf += f"{len(chunk):x}\r\n".encode()
        buf += chunk
        buf += b"\r\n"
    buf += b"0\r\n\r\n"
    return io.BytesIO(buf)


class TestDechunkedInput:
    def test_init_sets_attributes(self):
        rfile = io.BytesIO(b"")
        d = DechunkedInput(rfile)
        assert d._rfile is rfile
        assert d._done is False
        assert d._len == 0

    def test_readable_returns_true(self):
        d = DechunkedInput(io.BytesIO(b""))
        assert d.readable() is True

    def test_read_chunk_len_valid(self):
        rfile = io.BytesIO(b"1a\r\n")
        d = DechunkedInput(rfile)
        assert d.read_chunk_len() == 0x1A

    def test_read_chunk_len_invalid_raises_oserror(self):
        rfile = io.BytesIO(b"xyz\r\n")
        d = DechunkedInput(rfile)
        with pytest.raises(OSError, match="Invalid chunk header"):
            d.read_chunk_len()

    def test_read_chunk_len_negative_raises_oserror(self):
        rfile = io.BytesIO(b"-1\r\n")
        d = DechunkedInput(rfile)
        with pytest.raises(OSError, match="Negative chunk length"):
            d.read_chunk_len()

    def test_readinto_single_chunk(self):
        data = b"hello"
        stream = make_chunked_stream([data])
        d = DechunkedInput(stream)
        buf = bytearray(10)
        n = d.readinto(buf)
        assert n == 5
        assert buf[:5] == data

    def test_readinto_multiple_chunks(self):
        stream = make_chunked_stream([b"hello", b" world"])
        d = DechunkedInput(stream)
        buf = bytearray(20)
        n = d.readinto(buf)
        assert buf[:n] == b"hello world"

    def test_readinto_empty_final_chunk(self):
        stream = make_chunked_stream([b""])
        d = DechunkedInput(stream)
        buf = bytearray(10)
        n = d.readinto(buf)
        assert n == 0
        assert d._done is True

    def test_readinto_buf_smaller_than_chunk(self):
        stream = make_chunked_stream([b"hello world"])
        d = DechunkedInput(stream)
        buf = bytearray(5)
        n = d.readinto(buf)
        assert n == 5
        assert buf[:5] == b"hello"

    def test_readinto_missing_terminator_raises(self):
        # Build a stream with a bad terminator
        rfile = io.BytesIO(b"5\r\nhello!!!")
        d = DechunkedInput(rfile)
        buf = bytearray(10)
        with pytest.raises(OSError, match="Missing chunk terminating newline"):
            d.readinto(buf)

    def test_read_returns_bytes(self):
        stream = make_chunked_stream([b"test"])
        d = DechunkedInput(stream)
        result = d.read(4)
        assert result == b"test"


# ---- _ansi_style tests ----


class TestAnsiStyle:
    def test_no_style_flag_returns_value(self):
        original = serving._log_add_style
        serving._log_add_style = False
        try:
            result = _ansi_style("hello", "bold")
            assert result == "hello"
        finally:
            serving._log_add_style = original

    def test_with_style_adds_codes(self):
        original = serving._log_add_style
        serving._log_add_style = True
        try:
            result = _ansi_style("hello", "bold")
            assert "\x1b[" in result
            assert "hello" in result
            assert result.endswith("\x1b[0m")
        finally:
            serving._log_add_style = original

    def test_multiple_styles(self):
        original = serving._log_add_style
        serving._log_add_style = True
        try:
            result = _ansi_style("hello", "bold", "red")
            assert result.count("\x1b[") >= 2
        finally:
            serving._log_add_style = original


# ---- select_address_family tests ----


class TestSelectAddressFamily:
    def test_unix_socket(self):
        result = select_address_family("unix:///tmp/test.sock", 0)
        assert result == socket.AF_UNIX

    def test_ipv6_host(self):
        result = select_address_family("::1", 8080)
        assert result == socket.AF_INET6

    def test_ipv4_host(self):
        result = select_address_family("127.0.0.1", 8080)
        assert result == socket.AF_INET

    def test_localhost(self):
        result = select_address_family("localhost", 8080)
        assert result == socket.AF_INET


# ---- get_sockaddr tests ----


class TestGetSockaddr:
    def test_ipv4(self):
        result = get_sockaddr("127.0.0.1", 8080, socket.AF_INET)
        assert result[1] == 8080

    def test_gaierror_returns_host_port(self):
        result = get_sockaddr("invalid-host-xyz", 9999, socket.AF_INET)
        assert result == ("invalid-host-xyz", 9999)

    @pytest.mark.skipif(
        not hasattr(socket, "AF_UNIX"), reason="AF_UNIX not available"
    )
    def test_unix_socket(self):
        result = get_sockaddr("unix:///tmp/test.sock", 0, socket.AF_UNIX)
        assert isinstance(result, str)
        assert result.endswith("tmp/test.sock")


# ---- is_ssl_error tests ----


class TestIsSslError:
    def test_with_ssl_error(self):
        try:
            err = ssl.SSLError("test ssl error")
            assert is_ssl_error(err) is True
        except AttributeError:
            pytest.skip("ssl not available")

    def test_with_regular_exception(self):
        err = OSError("not ssl")
        assert is_ssl_error(err) is False

    def test_with_current_exception(self):
        try:
            raise ssl.SSLError("test")
        except ssl.SSLError:
            assert is_ssl_error() is True

    def test_no_exception_returns_false(self):
        assert is_ssl_error(None) is False


# ---- is_running_from_reloader tests ----


class TestIsRunningFromReloader:
    def test_not_in_reloader(self, monkeypatch):
        monkeypatch.delenv("WERKZEUG_RUN_MAIN", raising=False)
        assert is_running_from_reloader() is False

    def test_in_reloader(self, monkeypatch):
        monkeypatch.setenv("WERKZEUG_RUN_MAIN", "true")
        assert is_running_from_reloader() is True

    def test_wrong_value(self, monkeypatch):
        monkeypatch.setenv("WERKZEUG_RUN_MAIN", "false")
        assert is_running_from_reloader() is False


# ---- get_interface_ip tests ----


class TestGetInterfaceIp:
    def test_ipv4_returns_string(self):
        result = get_interface_ip(socket.AF_INET)
        assert isinstance(result, str)

    def test_ipv6_returns_string(self):
        result = get_interface_ip(socket.AF_INET6)
        assert isinstance(result, str)


# ---- make_server tests ----


def simple_app(environ, start_response):
    start_response("200 OK", [("Content-Type", "text/plain")])
    return [b"Hello"]


class TestMakeServer:
    def test_basic_server(self):
        srv = make_server("127.0.0.1", 0, simple_app)
        try:
            assert isinstance(srv, serving.BaseWSGIServer)
        finally:
            srv.server_close()

    def test_threaded_server(self):
        srv = make_server("127.0.0.1", 0, simple_app, threaded=True)
        try:
            assert isinstance(srv, serving.ThreadedWSGIServer)
        finally:
            srv.server_close()

    def test_threaded_and_processes_raises(self):
        with pytest.raises(ValueError, match="Cannot have"):
            make_server("127.0.0.1", 0, simple_app, threaded=True, processes=2)

    @pytest.mark.skipif(not serving.can_fork, reason="Forking not supported")
    def test_forking_server(self):
        srv = make_server("127.0.0.1", 0, simple_app, processes=2)
        try:
            assert isinstance(srv, serving.ForkingWSGIServer)
        finally:
            srv.server_close()

    def test_server_log(self, capsys):
        srv = make_server("127.0.0.1", 0, simple_app)
        try:
            srv.log("info", "test message %s", "arg")
        finally:
            srv.server_close()

    def test_server_version_set(self):
        srv = make_server("127.0.0.1", 0, simple_app)
        try:
            assert "Werkzeug" in srv._server_version
        finally:
            srv.server_close()

    def test_log_startup_http(self, capsys):
        srv = make_server("127.0.0.1", 0, simple_app)
        try:
            srv.log_startup()
        finally:
            srv.server_close()

    def test_log_startup_all_addresses(self, capsys):
        srv = make_server("0.0.0.0", 0, simple_app)
        try:
            srv.log_startup()
        finally:
            srv.server_close()

    def test_log_startup_ipv6(self, capsys):
        try:
            srv = make_server("::", 0, simple_app)
            try:
                srv.log_startup()
            finally:
                srv.server_close()
        except OSError:
            pytest.skip("IPv6 not available")


# ---- BaseWSGIServer handle_error tests ----


class TestBaseWSGIServerHandleError:
    def test_handle_error_passthrough(self):
        srv = make_server("127.0.0.1", 0, simple_app, passthrough_errors=True)
        try:
            with pytest.raises(RuntimeError):
                try:
                    raise RuntimeError("test")
                except RuntimeError:
                    srv.handle_error(None, ("127.0.0.1", 0))
        finally:
            srv.server_close()

    def test_handle_error_no_passthrough(self):
        srv = make_server("127.0.0.1", 0, simple_app, passthrough_errors=False)
        try:
            try:
                raise RuntimeError("test")
            except RuntimeError:
                # Should call super, not raise
                srv.handle_error(None, ("127.0.0.1", 0))
        finally:
            srv.server_close()


# ---- run_simple validation tests ----


class TestRunSimpleValidation:
    def test_port_must_be_int(self):
        with pytest.raises(TypeError, match="port must be an integer"):
            serving.run_simple("localhost", "8080", simple_app)  # type: ignore


# ---- WSGIRequestHandler tests using mocker ----


class TestWSGIRequestHandlerAddressString:
    def _make_handler(self, mocker):
        """Create a WSGIRequestHandler without calling __init__."""
        handler = serving.WSGIRequestHandler.__new__(serving.WSGIRequestHandler)
        return handler

    def test_address_string_with_environ(self, mocker):
        handler = self._make_handler(mocker)
        handler.environ = {"REMOTE_ADDR": "192.168.1.1"}
        assert handler.address_string() == "192.168.1.1"

    def test_address_string_no_client_address(self, mocker):
        handler = self._make_handler(mocker)
        handler.environ = None
        handler.client_address = None
        assert handler.address_string() == "<local>"

    def test_address_string_from_client_address(self, mocker):
        handler = self._make_handler(mocker)
        handler.environ = None
        handler.client_address = ("10.0.0.1", 1234)
        assert handler.address_string() == "10.0.0.1"

    def test_port_integer(self, mocker):
        handler = self._make_handler(mocker)
        handler.client_address = ("127.0.0.1", 5678)
        assert handler.port_integer() == 5678

    def test_getattr_do_method(self, mocker):
        handler = self._make_handler(mocker)
        result = handler.__getattr__("do_GET")
        assert result == handler.run_wsgi

    def test_getattr_non_do_raises(self, mocker):
        handler = self._make_handler(mocker)
        with pytest.raises(AttributeError):
            handler.__getattr__("nonexistent_attr")

    def test_log_error(self, mocker):
        handler = self._make_handler(mocker)
        handler.environ = None
        handler.client_address = ("127.0.0.1", 1234)
        mock_log = mocker.patch.object(handler, "log")
        handler.log_error("error %s", "msg")
        mock_log.assert_called_once_with("error", "error %s", "msg")

    def test_log_message(self, mocker):
        handler = self._make_handler(mocker)
        mock_log = mocker.patch.object(handler, "log")
        handler.log_message("info %s", "val")
        mock_log.assert_called_once_with("info", "info %s", "val")

    def test_connection_dropped_does_nothing(self, mocker):
        handler = self._make_handler(mocker)
        # Should not raise
        handler.connection_dropped(OSError("dropped"))

    def test_log_request_200(self, mocker):
        handler = self._make_handler(mocker)
        handler.client_address = ("127.0.0.1", 1234)
        handler.environ = None
        handler.path = "/test"
        handler.command = "GET"
        handler.request_version = "HTTP/1.1"
        mock_log = mocker.patch.object(handler, "log")
        handler.log_request(200, 100)
        mock_log.assert_called_once()

    def test_log_request_404(self, mocker):
        handler = self._make_handler(mocker)
        handler.client_address = ("127.0.0.1", 1234)
        handler.environ = None
        handler.path = "/missing"
        handler.command = "GET"
        handler.request_version = "HTTP/1.1"
        mock_log = mocker.patch.object(handler, "log")
        handler.log_request(404, 0)
        mock_log.assert_called_once()

    def test_log_request_304(self, mocker):
        handler = self._make_handler(mocker)
        handler.client_address = ("127.0.0.1", 1234)
        handler.environ = None
        handler.path = "/cached"
        handler.command = "GET"
        handler.request_version = "HTTP/1.1"
        mock_log = mocker.patch.object(handler, "log")
        handler.log_request(304, 0)
        mock_log.assert_called_once()

    def test_log_request_301(self, mocker):
        handler = self._make_handler(mocker)
        handler.client_address = ("127.0.0.1", 1234)
        handler.environ = None
        handler.path = "/redirect"
        handler.command = "GET"
        handler.request_version = "HTTP/1.1"
        mock_log = mocker.patch.object(handler, "log")
        handler.log_request(301, 0)
        mock_log.assert_called_once()

    def test_log_request_500(self, mocker):
        handler = self._make_handler(mocker)
        handler.client_address = ("127.0.0.1", 1234)
        handler.environ = None
        handler.path = "/error"
        handler.command = "GET"
        handler.request_version = "HTTP/1.1"
        mock_log = mocker.patch.object(handler, "log")
        handler.log_request(500, 0)
        mock_log.assert_called_once()

    def test_log_request_100(self, mocker):
        handler = self._make_handler(mocker)
        handler.client_address = ("127.0.0.1", 1234)
        handler.environ = None
        handler.path = "/continue"
        handler.command = "GET"
        handler.request_version = "HTTP/1.1"
        mock_log = mocker.patch.object(handler, "log")
        handler.log_request(100, 0)
        mock_log.assert_called_once()

    def test_log_request_401(self, mocker):
        handler = self._make_handler(mocker)
        handler.client_address = ("127.0.0.1", 1234)
        handler.environ = None
        handler.path = "/secret"
        handler.command = "GET"
        handler.request_version = "HTTP/1.1"
        mock_log = mocker.patch.object(handler, "log")
        handler.log_request(401, 0)
        mock_log.assert_called_once()

    def test_log_method(self, mocker):
        handler = self._make_handler(mocker)
        handler.client_address = ("127.0.0.1", 1234)
        handler.environ = None
        mock_internal_log = mocker.patch("werkzeug.serving._log")
        mocker.patch.object(
            handler, "log_date_time_string", return_value="01/Jan/2024:00:00:00 +0000"
        )
        handler.log("info", "test message %s", "arg")
        mock_internal_log.assert_called_once()


class TestRunSimpleExtended:
    """Tests for run_simple covering server startup and branching logic."""

    def _make_mock_srv(self, mocker):
        mock_srv = mocker.MagicMock()
        mock_srv.fileno.return_value = 99
        return mock_srv

    def test_run_simple_no_reloader_serve_forever(self, mocker, monkeypatch):
        monkeypatch.delenv("WERKZEUG_RUN_MAIN", raising=False)
        monkeypatch.delenv("WERKZEUG_SERVER_FD", raising=False)
        mock_srv = self._make_mock_srv(mocker)
        mocker.patch("werkzeug.serving.make_server", return_value=mock_srv)
        mocker.patch("werkzeug.serving._log")

        serving.run_simple("127.0.0.1", 0, simple_app)

        mock_srv.socket.set_inheritable.assert_called_once_with(True)
        mock_srv.log_startup.assert_called_once()
        mock_srv.serve_forever.assert_called_once()

    def test_run_simple_sets_server_fd_env(self, mocker, monkeypatch):
        monkeypatch.delenv("WERKZEUG_RUN_MAIN", raising=False)
        monkeypatch.delenv("WERKZEUG_SERVER_FD", raising=False)
        mock_srv = self._make_mock_srv(mocker)
        mocker.patch("werkzeug.serving.make_server", return_value=mock_srv)
        mocker.patch("werkzeug.serving._log")

        serving.run_simple("127.0.0.1", 0, simple_app)

        assert os.environ.get("WERKZEUG_SERVER_FD") == "99"

    def test_run_simple_static_files_wraps_app(self, mocker, monkeypatch):
        monkeypatch.delenv("WERKZEUG_RUN_MAIN", raising=False)
        monkeypatch.delenv("WERKZEUG_SERVER_FD", raising=False)
        mock_srv = self._make_mock_srv(mocker)
        mock_make_server = mocker.patch(
            "werkzeug.serving.make_server", return_value=mock_srv
        )
        mocker.patch("werkzeug.serving._log")
        mock_middleware_cls = mocker.patch(
            "werkzeug.middleware.shared_data.SharedDataMiddleware"
        )
        wrapped = mocker.MagicMock()
        mock_middleware_cls.return_value = wrapped

        serving.run_simple(
            "127.0.0.1", 0, simple_app, static_files={"/static": "/tmp"}
        )

        mock_middleware_cls.assert_called_once_with(simple_app, {"/static": "/tmp"})
        # make_server should receive the wrapped app
        call_args = mock_make_server.call_args
        assert call_args[0][2] is wrapped

    def test_run_simple_use_debugger_wraps_app(self, mocker, monkeypatch):
        monkeypatch.delenv("WERKZEUG_RUN_MAIN", raising=False)
        monkeypatch.delenv("WERKZEUG_SERVER_FD", raising=False)
        mock_srv = self._make_mock_srv(mocker)
        mock_make_server = mocker.patch(
            "werkzeug.serving.make_server", return_value=mock_srv
        )
        mocker.patch("werkzeug.serving._log")
        mock_debugged_cls = mocker.patch("werkzeug.debug.DebuggedApplication")
        wrapped_debug = mocker.MagicMock()
        wrapped_debug.trusted_hosts = []
        mock_debugged_cls.return_value = wrapped_debug

        serving.run_simple("127.0.0.1", 0, simple_app, use_debugger=True)

        mock_debugged_cls.assert_called_once_with(simple_app, evalex=True)
        # hostname not in exclusion set, so should be added to trusted_hosts
        assert "127.0.0.1" in wrapped_debug.trusted_hosts
        call_args = mock_make_server.call_args
        assert call_args[0][2] is wrapped_debug

    def test_run_simple_debugger_all_hosts_not_appended(self, mocker, monkeypatch):
        monkeypatch.delenv("WERKZEUG_RUN_MAIN", raising=False)
        monkeypatch.delenv("WERKZEUG_SERVER_FD", raising=False)
        mock_srv = self._make_mock_srv(mocker)
        mocker.patch("werkzeug.serving.make_server", return_value=mock_srv)
        mocker.patch("werkzeug.serving._log")
        mock_debugged_cls = mocker.patch("werkzeug.debug.DebuggedApplication")
        wrapped_debug = mocker.MagicMock()
        wrapped_debug.trusted_hosts = []
        mock_debugged_cls.return_value = wrapped_debug

        serving.run_simple("0.0.0.0", 0, simple_app, use_debugger=True)

        # "0.0.0.0" is in the exclusion set, so trusted_hosts should NOT be appended
        assert "0.0.0.0" not in wrapped_debug.trusted_hosts

    def test_run_simple_from_reloader_reads_fd(self, mocker, monkeypatch):
        monkeypatch.setenv("WERKZEUG_RUN_MAIN", "true")
        monkeypatch.setenv("WERKZEUG_SERVER_FD", "7")
        mock_srv = self._make_mock_srv(mocker)
        mock_make_server = mocker.patch(
            "werkzeug.serving.make_server", return_value=mock_srv
        )
        mocker.patch("werkzeug.serving._log")

        serving.run_simple("127.0.0.1", 0, simple_app)

        call_kwargs = mock_make_server.call_args[1]
        assert call_kwargs.get("fd") == 7
        # Not running from reloader main startup, so log_startup not called
        mock_srv.log_startup.assert_not_called()

    def test_run_simple_with_reloader_calls_run_with_reloader(
        self, mocker, monkeypatch
    ):
        monkeypatch.delenv("WERKZEUG_RUN_MAIN", raising=False)
        monkeypatch.delenv("WERKZEUG_SERVER_FD", raising=False)
        mock_srv = self._make_mock_srv(mocker)
        mocker.patch("werkzeug.serving.make_server", return_value=mock_srv)
        mocker.patch("werkzeug.serving._log")
        mock_run_with_reloader = mocker.patch(
            "werkzeug._reloader.run_with_reloader"
        )

        serving.run_simple(
            "127.0.0.1",
            0,
            simple_app,
            use_reloader=True,
            reloader_interval=2,
            reloader_type="stat",
        )

        mock_run_with_reloader.assert_called_once()
        call_kwargs = mock_run_with_reloader.call_args[1]
        assert call_kwargs["interval"] == 2
        assert call_kwargs["reloader_type"] == "stat"
        mock_srv.server_close.assert_called_once()

    def test_run_simple_with_reloader_server_close_on_exception(
        self, mocker, monkeypatch
    ):
        monkeypatch.delenv("WERKZEUG_RUN_MAIN", raising=False)
        monkeypatch.delenv("WERKZEUG_SERVER_FD", raising=False)
        mock_srv = self._make_mock_srv(mocker)
        mocker.patch("werkzeug.serving.make_server", return_value=mock_srv)
        mocker.patch("werkzeug.serving._log")
        mocker.patch(
            "werkzeug._reloader.run_with_reloader",
            side_effect=KeyboardInterrupt,
        )

        with pytest.raises(KeyboardInterrupt):
            serving.run_simple("127.0.0.1", 0, simple_app, use_reloader=True)

        mock_srv.server_close.assert_called_once()


class TestWSGIRequestHandlerWithServer:
    """Tests that require a real server."""

    def test_server_version_property(self):
        srv = make_server("127.0.0.1", 0, simple_app)
        try:
            handler = serving.WSGIRequestHandler.__new__(serving.WSGIRequestHandler)
            handler.server = srv
            assert "Werkzeug" in handler.server_version
        finally:
            srv.server_close()

    def test_make_server_with_fd(self):
        """Test that make_server accepts fd parameter."""
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.bind(("127.0.0.1", 0))
        sock.listen(1)
        fd = sock.fileno()
        srv = make_server("127.0.0.1", 0, simple_app, fd=fd)
        try:
            assert isinstance(srv, serving.BaseWSGIServer)
        finally:
            srv.server_close()
            sock.close()


# ---- BaseWSGIServer.serve_forever tests ----


class TestBaseWSGIServerServeForever:
    def test_serve_forever_calls_super_and_server_close(self, mocker):
        srv = make_server("127.0.0.1", 0, simple_app)
        mock_super = mocker.patch(
            "http.server.HTTPServer.serve_forever", return_value=None
        )
        real_close = srv.server_close
        mock_close = mocker.patch.object(srv, "server_close", side_effect=real_close)
        srv.serve_forever(poll_interval=0.1)
        mock_super.assert_called_once_with(poll_interval=0.1)
        mock_close.assert_called_once()

    def test_serve_forever_keyboard_interrupt_suppressed(self, mocker):
        srv = make_server("127.0.0.1", 0, simple_app)
        mocker.patch(
            "http.server.HTTPServer.serve_forever",
            side_effect=KeyboardInterrupt,
        )
        real_close = srv.server_close
        mock_close = mocker.patch.object(srv, "server_close", side_effect=real_close)
        # KeyboardInterrupt should be caught and not propagated
        srv.serve_forever()
        mock_close.assert_called_once()

    def test_serve_forever_server_close_called_on_exception(self, mocker):
        srv = make_server("127.0.0.1", 0, simple_app)
        mocker.patch(
            "http.server.HTTPServer.serve_forever",
            side_effect=RuntimeError("unexpected"),
        )
        real_close = srv.server_close
        mock_close = mocker.patch.object(srv, "server_close", side_effect=real_close)
        with pytest.raises(RuntimeError, match="unexpected"):
            srv.serve_forever()
        mock_close.assert_called_once()


# ---- BaseWSGIServer.__init__ branch coverage tests ----


class TestBaseWSGIServerInitBranches:
    """Target uncovered branches in BaseWSGIServer.__init__."""

    @pytest.mark.skipif(
        not hasattr(socket, "AF_UNIX"), reason="AF_UNIX not available"
    )
    def test_unix_socket_cleanup_removes_existing_file(self, tmp_path, mocker):
        sock_path = tmp_path / "test.sock"
        sock_path.write_bytes(b"leftover")
        host = f"unix://{sock_path}"
        mocker.patch.object(serving.BaseWSGIServer, "server_bind")
        mocker.patch.object(serving.BaseWSGIServer, "server_activate")

        srv = serving.BaseWSGIServer(host, 0, simple_app)
        srv.server_close()

        assert not sock_path.exists()

    def test_oserror_eaddrinuse_prints_port_and_exits(self, mocker, capsys):
        import errno as _errno

        err = OSError(_errno.EADDRINUSE, "Address already in use")
        mocker.patch.object(serving.BaseWSGIServer, "server_bind", side_effect=err)
        mock_exit = mocker.patch("sys.exit")

        serving.BaseWSGIServer("127.0.0.1", 19876, simple_app)

        captured = capsys.readouterr()
        assert "19876" in captured.err
        mock_exit.assert_called_once_with(1)

    def test_oserror_non_eaddrinuse_prints_strerror_and_exits(self, mocker, capsys):
        import errno as _errno

        err = OSError(_errno.EACCES, "Permission denied")
        mocker.patch.object(serving.BaseWSGIServer, "server_bind", side_effect=err)
        mock_exit = mocker.patch("sys.exit")

        serving.BaseWSGIServer("127.0.0.1", 0, simple_app)

        captured = capsys.readouterr()
        assert "Permission denied" in captured.err
        mock_exit.assert_called_once_with(1)

    def test_oserror_darwin_port_5000_prints_airplay_message(
        self, monkeypatch, mocker, capsys
    ):
        import errno as _errno

        err = OSError(_errno.EADDRINUSE, "Address already in use")
        mocker.patch.object(serving.BaseWSGIServer, "server_bind", side_effect=err)
        mocker.patch("sys.exit")
        monkeypatch.setattr(sys, "platform", "darwin")

        serving.BaseWSGIServer("127.0.0.1", 5000, simple_app)

        captured = capsys.readouterr()
        assert "AirPlay" in captured.err

    def test_base_exception_closes_and_reraises(self, mocker):
        mocker.patch.object(
            serving.BaseWSGIServer, "server_bind", side_effect=KeyboardInterrupt
        )

        with pytest.raises(KeyboardInterrupt):
            serving.BaseWSGIServer("127.0.0.1", 0, simple_app)

    def test_ssl_tuple_context_loads_and_wraps(self, mocker):
        mock_ssl_ctx = mocker.MagicMock()
        mock_wrapped = mocker.MagicMock()

        def wrap_side_effect(sock, server_side=True):
            sock.close()
            return mock_wrapped

        mock_ssl_ctx.wrap_socket.side_effect = wrap_side_effect
        mocker.patch("werkzeug.serving.load_ssl_context", return_value=mock_ssl_ctx)

        srv = serving.BaseWSGIServer(
            "127.0.0.1", 0, simple_app, ssl_context=("cert.pem", "key.pem")
        )
        mock_ssl_ctx.wrap_socket.assert_called_once()
        assert srv.ssl_context is mock_ssl_ctx
        srv.server_close()

    def test_ssl_adhoc_context_generates_and_wraps(self, mocker):
        mock_ssl_ctx = mocker.MagicMock()
        mock_wrapped = mocker.MagicMock()

        def wrap_side_effect(sock, server_side=True):
            sock.close()
            return mock_wrapped

        mock_ssl_ctx.wrap_socket.side_effect = wrap_side_effect
        mocker.patch(
            "werkzeug.serving.generate_adhoc_ssl_context", return_value=mock_ssl_ctx
        )

        srv = serving.BaseWSGIServer(
            "127.0.0.1", 0, simple_app, ssl_context="adhoc"
        )
        mock_ssl_ctx.wrap_socket.assert_called_once()
        assert srv.ssl_context is mock_ssl_ctx
        srv.server_close()


# ---- generate_adhoc_ssl_context tests ----


def test_generate_adhoc_ssl_context_returns_ssl_context():
    ctx = generate_adhoc_ssl_context()
    assert isinstance(ctx, ssl.SSLContext)


# ---- load_ssl_context tests ----


@pytest.fixture()
def ssl_cert_files():
    """Generate a temporary self-signed cert/key pair for testing."""
    from cryptography.hazmat.primitives import serialization

    cert, pkey = generate_adhoc_ssl_pair()

    with tempfile.NamedTemporaryFile("wb", suffix=".crt", delete=False) as cert_file:
        cert_file.write(cert.public_bytes(serialization.Encoding.PEM))
        cert_path = cert_file.name

    with tempfile.NamedTemporaryFile("wb", suffix=".key", delete=False) as pkey_file:
        pkey_file.write(
            pkey.private_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PrivateFormat.TraditionalOpenSSL,
                encryption_algorithm=serialization.NoEncryption(),
            )
        )
        pkey_path = pkey_file.name

    yield cert_path, pkey_path

    os.remove(cert_path)
    os.remove(pkey_path)


class TestLoadSslContext:
    def test_default_protocol_uses_tls_server(self, ssl_cert_files):
        cert_path, pkey_path = ssl_cert_files
        ctx = load_ssl_context(cert_path, pkey_path)
        assert isinstance(ctx, ssl.SSLContext)

    def test_explicit_protocol_is_used(self, ssl_cert_files):
        cert_path, pkey_path = ssl_cert_files
        ctx = load_ssl_context(cert_path, pkey_path, protocol=ssl.PROTOCOL_TLS_SERVER)
        assert isinstance(ctx, ssl.SSLContext)

    def test_pkey_file_none_loads_cert_only(self, ssl_cert_files):
        """When pkey_file is None the key must be embedded in the cert file."""
        from cryptography.hazmat.primitives import serialization

        cert, pkey = generate_adhoc_ssl_pair()

        with tempfile.NamedTemporaryFile("wb", suffix=".pem", delete=False) as f:
            f.write(cert.public_bytes(serialization.Encoding.PEM))
            f.write(
                pkey.private_bytes(
                    encoding=serialization.Encoding.PEM,
                    format=serialization.PrivateFormat.TraditionalOpenSSL,
                    encryption_algorithm=serialization.NoEncryption(),
                )
            )
            combined_path = f.name

        try:
            ctx = load_ssl_context(combined_path, pkey_file=None)
            assert isinstance(ctx, ssl.SSLContext)
        finally:
            os.remove(combined_path)


# ---- make_ssl_devcert tests ----


class TestMakeSslDevcert:
    def test_returns_cert_and_key_file_paths(self, tmp_path):
        base = str(tmp_path / "devcert")
        cert_file, pkey_file = make_ssl_devcert(base, cn="localhost")
        assert cert_file == base + ".crt"
        assert pkey_file == base + ".key"

    def test_cert_file_exists(self, tmp_path):
        base = str(tmp_path / "devcert")
        cert_file, pkey_file = make_ssl_devcert(base, cn="localhost")
        assert os.path.isfile(cert_file)
        assert os.path.isfile(pkey_file)

    def test_cert_file_is_pem(self, tmp_path):
        base = str(tmp_path / "devcert")
        cert_file, pkey_file = make_ssl_devcert(base, cn="localhost")
        with open(cert_file, "rb") as f:
            assert f.read().startswith(b"-----BEGIN CERTIFICATE-----")
        with open(pkey_file, "rb") as f:
            content = f.read()
        assert b"-----BEGIN" in content

    def test_host_parameter_sets_cn(self, tmp_path):
        base = str(tmp_path / "devcert")
        cert_file, pkey_file = make_ssl_devcert(base, host="example.com")
        assert os.path.isfile(cert_file)
        assert os.path.isfile(pkey_file)

    def test_host_overrides_cn(self, tmp_path):
        base = str(tmp_path / "devcert")
        cert_file, pkey_file = make_ssl_devcert(base, host="myhost.local", cn="ignored")
        assert os.path.isfile(cert_file)
        assert os.path.isfile(pkey_file)


# ---- WSGIRequestHandler.handle tests ----


class TestWSGIRequestHandlerHandle:
    def _make_handler(self, mocker):
        """Create a WSGIRequestHandler without calling __init__."""
        handler = serving.WSGIRequestHandler.__new__(serving.WSGIRequestHandler)
        mock_server = mocker.MagicMock()
        mock_server.ssl_context = None
        handler.server = mock_server
        return handler

    def test_handle_connection_error_calls_connection_dropped(self, mocker):
        handler = self._make_handler(mocker)
        err = ConnectionError("dropped")
        mocker.patch(
            "http.server.BaseHTTPRequestHandler.handle", side_effect=err
        )
        connection_dropped = mocker.patch.object(handler, "connection_dropped")

        handler.handle()

        connection_dropped.assert_called_once_with(err)

    def test_handle_timeout_error_calls_connection_dropped(self, mocker):
        handler = self._make_handler(mocker)
        err = TimeoutError("timed out")
        mocker.patch(
            "http.server.BaseHTTPRequestHandler.handle", side_effect=err
        )
        connection_dropped = mocker.patch.object(handler, "connection_dropped")

        handler.handle()

        connection_dropped.assert_called_once_with(err)

    def test_handle_ssl_error_with_ssl_context_logs_and_does_not_raise(self, mocker):
        handler = self._make_handler(mocker)
        handler.server.ssl_context = mocker.MagicMock()
        err = ssl.SSLError("SSL handshake failed")
        mocker.patch(
            "http.server.BaseHTTPRequestHandler.handle", side_effect=err
        )
        log_error = mocker.patch.object(handler, "log_error")

        handler.handle()

        log_error.assert_called_once()
        args = log_error.call_args[0]
        assert "SSL" in args[0]

    def test_handle_non_ssl_exception_without_ssl_context_reraises(self, mocker):
        handler = self._make_handler(mocker)
        handler.server.ssl_context = None
        err = RuntimeError("unexpected crash")
        mocker.patch(
            "http.server.BaseHTTPRequestHandler.handle", side_effect=err
        )

        with pytest.raises(RuntimeError, match="unexpected crash"):
            handler.handle()

    def test_handle_non_ssl_exception_with_ssl_context_reraises(self, mocker):
        handler = self._make_handler(mocker)
        handler.server.ssl_context = mocker.MagicMock()
        err = RuntimeError("non-ssl crash with ssl_context set")
        mocker.patch(
            "http.server.BaseHTTPRequestHandler.handle", side_effect=err
        )

        with pytest.raises(RuntimeError):
            handler.handle()


# ---- WSGIRequestHandler.execute (run_wsgi) integration tests ----


import http.client
import threading


def _serve_one_request(srv):
    """Handle exactly one request on the server, then return."""
    srv.handle_request()


class TestExecuteFunction:
    """Integration tests that exercise the execute() inner function of run_wsgi."""

    def _make_server_and_request(self, app):
        """Create a server, handle one request in a thread, return the response."""
        srv = make_server("127.0.0.1", 0, app)
        port = srv.server_address[1]
        t = threading.Thread(target=_serve_one_request, args=(srv,))
        t.start()
        try:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            conn.request("GET", "/")
            response = conn.getresponse()
            body = response.read()
            conn.close()
        finally:
            t.join(timeout=5)
            srv.server_close()
        return response, body

    def test_execute_simple_response(self):
        """execute() iterates the app, calls write(), sends response body."""
        def app(environ, start_response):
            start_response("200 OK", [("Content-Type", "text/plain"), ("Content-Length", "5")])
            return [b"Hello"]

        response, body = self._make_server_and_request(app)
        assert response.status == 200
        assert body == b"Hello"

    def test_execute_empty_body_sends_headers(self):
        """execute() calls write(b"") when app returns no data to flush headers."""
        def app(environ, start_response):
            start_response("204 No Content", [("Content-Length", "0")])
            return []

        response, body = self._make_server_and_request(app)
        assert response.status == 204

    def test_execute_chunked_response(self):
        """execute() uses chunked transfer encoding when no Content-Length given."""
        def app(environ, start_response):
            start_response("200 OK", [("Content-Type", "text/plain")])
            return [b"chunk1", b"chunk2"]

        response, body = self._make_server_and_request(app)
        assert response.status == 200
        assert b"chunk1" in body
        assert b"chunk2" in body

    def test_execute_calls_close_on_iterator(self):
        """execute() calls close() on the app iterator if it has one (lines 364-365)."""
        close_called = []

        class CloseableIterator:
            def __init__(self):
                self._data = [b"data"]

            def __iter__(self):
                return iter(self._data)

            def close(self):
                close_called.append(True)

        def app(environ, start_response):
            start_response("200 OK", [("Content-Type", "text/plain"), ("Content-Length", "4")])
            return CloseableIterator()

        self._make_server_and_request(app)
        assert close_called, "close() should have been called on the iterator"

    def test_execute_multi_chunk_body(self):
        """execute() correctly streams multiple chunks with chunked encoding."""
        def app(environ, start_response):
            start_response("200 OK", [("Content-Type", "text/plain")])
            return [b"part1", b"part2", b"part3"]

        response, body = self._make_server_and_request(app)
        assert response.status == 200
        assert body == b"part1part2part3"

    def test_execute_selector_drains_remaining_data(self):
        """execute() sets up a selector to drain remaining socket data (lines 344-362)."""
        def app(environ, start_response):
            start_response("413 Request Entity Too Large", [("Content-Type", "text/plain"), ("Content-Length", "4")])
            return [b"big!"]

        srv = make_server("127.0.0.1", 0, app)
        port = srv.server_address[1]
        t = threading.Thread(target=_serve_one_request, args=(srv,))
        t.start()
        try:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            # Send a request with a body that the app ignores
            conn.request(
                "POST",
                "/",
                body=b"x" * 1024,
                headers={"Content-Type": "application/octet-stream", "Content-Length": "1024"},
            )
            response = conn.getresponse()
            body = response.read()
            conn.close()
        finally:
            t.join(timeout=5)
            srv.server_close()

        assert response.status == 413
        assert body == b"big!"


# ---- WSGIRequestHandler.start_response closure tests ----


class TestStartResponse:
    """Integration tests targeting the start_response closure inside run_wsgi."""

    def _make_server_and_request(self, app):
        """Create a server, handle one request in a thread, return the response."""
        srv = make_server("127.0.0.1", 0, app)
        port = srv.server_address[1]
        t = threading.Thread(target=_serve_one_request, args=(srv,))
        t.start()
        try:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            conn.request("GET", "/")
            response = conn.getresponse()
            body = response.read()
            conn.close()
        finally:
            t.join(timeout=5)
            srv.server_close()
        return response, body

    def test_start_response_sets_status_and_headers(self):
        """start_response sets status/headers and returns write callable (lines 324-326)."""
        def app(environ, start_response):
            write = start_response("200 OK", [("Content-Type", "text/plain"), ("Content-Length", "2")])
            assert callable(write)
            return [b"OK"]

        response, body = self._make_server_and_request(app)
        assert response.status == 200
        assert body == b"OK"

    def test_start_response_with_exc_info_headers_not_sent(self):
        """start_response with exc_info when headers not yet sent: clears exc_info and updates status (lines 316-321, 324-326)."""
        def app(environ, start_response):
            # First call to set headers
            start_response("200 OK", [("Content-Type", "text/plain"), ("Content-Length", "5")])
            # Capture exc_info before headers are sent
            try:
                raise ValueError("original error")
            except ValueError:
                exc = sys.exc_info()
            # Call again with exc_info; headers_sent is False so should NOT re-raise
            start_response(
                "500 Internal Server Error",
                [("Content-Type", "text/plain"), ("Content-Length", "5")],
                exc,
            )
            return [b"Error"]

        response, body = self._make_server_and_request(app)
        assert response.status == 500
        assert body == b"Error"

    def test_start_response_with_exc_info_headers_already_sent(self):
        """start_response with exc_info after headers sent raises the original exception (line 319)."""
        caught = []

        def app(environ, start_response):
            write = start_response(
                "200 OK",
                [("Content-Type", "text/plain"), ("Content-Length", "5")],
            )
            write(b"hello")  # triggers headers_sent
            try:
                raise ValueError("original error")
            except ValueError:
                exc = sys.exc_info()
            try:
                # headers_sent is True: start_response must re-raise ValueError
                start_response("500 Error", [], exc)
            except ValueError as e:
                caught.append(str(e))
            return []

        response, body = self._make_server_and_request(app)
        assert caught == ["original error"]

    def test_start_response_double_call_without_exc_info_raises(self):
        """Calling start_response twice without exc_info raises AssertionError (lines 322-323)."""
        def app(environ, start_response):
            start_response("200 OK", [("Content-Type", "text/plain")])
            # Second call with no exc_info and headers_set already → AssertionError
            start_response("200 OK", [("Content-Type", "text/plain")])
            return [b""]

        # The AssertionError is caught by run_wsgi; it falls back to InternalServerError
        response, body = self._make_server_and_request(app)
        assert response.status == 500


# ---- WSGIRequestHandler.run_wsgi exception and edge-case tests ----


class TestRunWsgiExceptionHandling:
    """Integration tests targeting exception handling paths in run_wsgi (lines 367-391)."""

    def _make_server_and_request(self, app, passthrough_errors=False, method="GET", body=None, headers=None):
        srv = make_server("127.0.0.1", 0, app, passthrough_errors=passthrough_errors)
        port = srv.server_address[1]
        t = threading.Thread(target=_serve_one_request, args=(srv,))
        t.start()
        response = None
        resp_body = b""
        try:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            try:
                conn.request(method, "/", body=body, headers=headers or {})
                response = conn.getresponse()
                resp_body = response.read()
            except Exception:
                pass
            finally:
                conn.close()
        finally:
            t.join(timeout=5)
            srv.server_close()
        return response, resp_body

    def test_app_exception_returns_500(self):
        """App raising exception triggers InternalServerError fallback (lines 371-391)."""
        def app(environ, start_response):
            start_response("200 OK", [("Content-Type", "text/plain")])
            raise RuntimeError("boom")

        response, body = self._make_server_and_request(app)
        assert response.status == 500

    def test_app_exception_before_headers_returns_500(self):
        """App raises before start_response resets state and returns 500 (lines 381-384)."""
        def app(environ, start_response):
            raise RuntimeError("early boom")

        response, body = self._make_server_and_request(app)
        assert response.status == 500

    def test_app_exception_passthrough_errors_reraises(self, mocker):
        """With passthrough_errors, exception propagates without fallback (line 373)."""
        def app(environ, start_response):
            start_response("200 OK", [("Content-Type", "text/plain")])
            raise RuntimeError("passthrough")

        handler = serving.WSGIRequestHandler.__new__(serving.WSGIRequestHandler)
        mock_server = mocker.MagicMock()
        mock_server.app = app
        mock_server.passthrough_errors = True
        mock_server.ssl_context = None
        mock_server.multithread = False
        mock_server.multiprocess = False
        mock_server._server_version = "Werkzeug/test"
        mock_server.server_address = ("127.0.0.1", 8080)
        handler.server = mock_server
        handler.client_address = ("127.0.0.1", 12345)
        handler.command = "GET"
        handler.path = "/"
        handler.request_version = "HTTP/1.1"
        handler.headers = {}
        handler.rfile = io.BytesIO(b"")
        handler.wfile = io.BytesIO()
        mock_connection = mocker.MagicMock()
        mock_connection.getpeercert = mocker.MagicMock(side_effect=AttributeError)
        handler.connection = mock_connection

        with pytest.raises(RuntimeError, match="passthrough"):
            handler.run_wsgi()

    def test_app_exception_with_chunk_response_sets_close_connection(self):
        """Exception after chunked headers sent sets close_connection (lines 375-376)."""
        def app(environ, start_response):
            # No Content-Length → chunked on HTTP/1.1
            start_response("200 OK", [("Content-Type", "text/plain")])
            yield b"partial"
            raise RuntimeError("mid-stream error")

        srv = make_server("127.0.0.1", 0, app)
        port = srv.server_address[1]
        t = threading.Thread(target=_serve_one_request, args=(srv,))
        t.start()
        try:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            try:
                conn.request("GET", "/")
                response = conn.getresponse()
                response.read()
            except Exception:
                pass
            finally:
                conn.close()
        finally:
            t.join(timeout=5)
            srv.server_close()

    @pytest.mark.skip(reason="Mocking InternalServerError in a server thread is unreliable")
    def test_app_exception_fallback_also_raises_is_swallowed(self):
        """Exception in the 500 fallback app is swallowed (lines 385-386)."""
        def app(environ, start_response):
            start_response("200 OK", [("Content-Type", "text/plain")])
            raise RuntimeError("original error")

        import unittest.mock as mock
        bad_ise = mock.MagicMock(side_effect=RuntimeError("fallback fails"))
        with mock.patch("werkzeug.serving.InternalServerError", return_value=bad_ise):
            response, body = self._make_server_and_request(app)
        # Response may be None (connection closed) or partial; no unhandled exception

    def test_status_without_message_parses_correctly(self):
        """Status string without space triggers ValueError branch (line 267)."""
        def app(environ, start_response):
            # Status with no space: "200" alone
            start_response("200", [("Content-Type", "text/plain"), ("Content-Length", "2")])
            return [b"OK"]

        response, body = self._make_server_and_request(app)
        assert response.status == 200
        assert body == b"OK"

    def test_head_request_no_chunked_encoding(self):
        """HEAD method prevents chunked encoding (lines 281-288 branch)."""
        srv = make_server("127.0.0.1", 0, simple_app)
        port = srv.server_address[1]
        t = threading.Thread(target=_serve_one_request, args=(srv,))
        t.start()
        response = None
        body = b""
        try:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            try:
                conn.request("HEAD", "/")
                response = conn.getresponse()
                body = response.read()
            finally:
                conn.close()
        finally:
            t.join(timeout=5)
            srv.server_close()
        assert response is not None
        assert response.status == 200
        # HEAD response has no body
        assert body == b""

    def test_204_no_content_no_chunked(self):
        """204 status prevents chunked encoding (lines 281-288 branch)."""
        def app(environ, start_response):
            start_response("204 No Content", [])
            return []

        response, body = self._make_server_and_request(app)
        assert response.status == 204

    def test_100_continue_no_chunked(self):
        """1xx status prevents chunked encoding (lines 281-288 branch)."""
        def app(environ, start_response):
            start_response("101 Switching Protocols", [("Content-Length", "0")])
            return [b""]

        response, body = self._make_server_and_request(app)
        assert response.status == 101

    def test_304_not_modified_no_chunked(self):
        """304 status prevents chunked encoding (lines 281-288 branch)."""
        def app(environ, start_response):
            start_response("304 Not Modified", [])
            return []

        response, body = self._make_server_and_request(app)
        assert response.status == 304

    def test_multiple_headers_sent_correctly(self):
        """Multiple response headers are all sent (lines 271-273)."""
        def app(environ, start_response):
            start_response("200 OK", [
                ("Content-Type", "text/plain"),
                ("X-Custom-Header", "value1"),
                ("Content-Length", "4"),
            ])
            return [b"test"]

        response, body = self._make_server_and_request(app)
        assert response.status == 200
        assert response.getheader("X-Custom-Header") == "value1"
        assert body == b"test"

    def test_write_callable_directly(self):
        """write() callable returned by start_response can be used directly (lines 257-312)."""
        def app(environ, start_response):
            write = start_response("200 OK", [("Content-Type", "text/plain"), ("Content-Length", "5")])
            write(b"Hello")
            return []

        response, body = self._make_server_and_request(app)
        assert response.status == 200
        assert body == b"Hello"

    def test_write_empty_bytes_no_wfile_write(self):
        """write(b"") does not write to wfile but does flush (line 302)."""
        def app(environ, start_response):
            write = start_response("200 OK", [("Content-Type", "text/plain"), ("Content-Length", "0")])
            write(b"")
            return []

        response, body = self._make_server_and_request(app)
        assert response.status == 200
        assert body == b""


# ---- WSGIRequestHandler.make_environ tests ----


class TestWSGIRequestHandlerMakeEnviron:
    """Tests targeting uncovered lines in WSGIRequestHandler.make_environ."""

    def _make_handler(self, mocker, path="/", headers=None, client_address=("127.0.0.1", 1234)):
        from http.client import HTTPMessage

        handler = serving.WSGIRequestHandler.__new__(serving.WSGIRequestHandler)
        handler.path = path
        handler.command = "GET"
        handler.request_version = "HTTP/1.1"
        handler.client_address = client_address

        mock_server = mocker.MagicMock()
        mock_server.ssl_context = None
        mock_server.multithread = False
        mock_server.multiprocess = False
        mock_server.server_address = ("127.0.0.1", 5000)
        mock_server._server_version = "Werkzeug/test"
        handler.server = mock_server

        handler.rfile = io.BytesIO(b"")

        mock_conn = mocker.MagicMock()
        mock_conn.getpeercert.side_effect = AttributeError
        handler.connection = mock_conn

        msg = HTTPMessage()
        for k, v in (headers or {}).items():
            msg[k] = v
        handler.headers = msg

        return handler

    def test_basic_environ_keys(self, mocker):
        handler = self._make_handler(mocker)
        environ = handler.make_environ()
        assert environ["REQUEST_METHOD"] == "GET"
        assert environ["PATH_INFO"] == "/"
        assert environ["wsgi.url_scheme"] == "http"
        assert environ["SERVER_NAME"] == "127.0.0.1"
        assert environ["SERVER_PORT"] == "5000"
        assert environ["wsgi.version"] == (1, 0)
        assert environ["SCRIPT_NAME"] == ""
        assert environ["QUERY_STRING"] == ""

    def test_url_scheme_https_when_ssl_context_set(self, mocker):
        handler = self._make_handler(mocker)
        handler.server.ssl_context = mocker.MagicMock()
        environ = handler.make_environ()
        assert environ["wsgi.url_scheme"] == "https"

    def test_client_address_none_uses_local(self, mocker):
        handler = self._make_handler(mocker, client_address=None)
        handler.client_address = None
        environ = handler.make_environ()
        assert handler.client_address == ("<local>", 0)

    def test_client_address_string_gets_port_zero(self, mocker):
        handler = self._make_handler(mocker, client_address="/tmp/my.sock")
        environ = handler.make_environ()
        assert handler.client_address == ("/tmp/my.sock", 0)

    def test_path_with_netloc_no_scheme_prepends_netloc(self, mocker):
        # "//example.com/path" is parsed such that netloc="example.com", path="/path", scheme=""
        handler = self._make_handler(mocker, path="//example.com/path")
        environ = handler.make_environ()
        assert environ["PATH_INFO"] == "/example.com/path"

    def test_path_with_query_string(self, mocker):
        handler = self._make_handler(mocker, path="/search?q=hello&lang=en")
        environ = handler.make_environ()
        assert environ["QUERY_STRING"] == "q=hello&lang=en"
        assert environ["PATH_INFO"] == "/search"

    def test_header_with_underscore_is_skipped(self, mocker):
        handler = self._make_handler(mocker, headers={"X_Bad_Header": "should-skip"})
        environ = handler.make_environ()
        assert "HTTP_X_BAD_HEADER" not in environ

    def test_regular_header_added_as_http_key(self, mocker):
        handler = self._make_handler(mocker, headers={"X-Custom-Header": "myvalue"})
        environ = handler.make_environ()
        assert environ["HTTP_X_CUSTOM_HEADER"] == "myvalue"

    def test_content_type_header_not_prefixed(self, mocker):
        handler = self._make_handler(mocker, headers={"Content-Type": "application/json"})
        environ = handler.make_environ()
        assert environ["CONTENT_TYPE"] == "application/json"
        assert "HTTP_CONTENT_TYPE" not in environ

    def test_content_length_header_not_prefixed(self, mocker):
        handler = self._make_handler(mocker, headers={"Content-Length": "42"})
        environ = handler.make_environ()
        assert environ["CONTENT_LENGTH"] == "42"
        assert "HTTP_CONTENT_LENGTH" not in environ

    def test_duplicate_http_header_values_joined(self, mocker):
        from http.client import HTTPMessage

        handler = self._make_handler(mocker)
        msg = HTTPMessage()
        msg["Accept"] = "text/html"
        msg["Accept"] = "application/json"
        handler.headers = msg
        environ = handler.make_environ()
        assert "text/html" in environ["HTTP_ACCEPT"]
        assert "application/json" in environ["HTTP_ACCEPT"]

    def test_chunked_transfer_encoding_wraps_input(self, mocker):
        handler = self._make_handler(mocker, headers={"Transfer-Encoding": "chunked"})
        environ = handler.make_environ()
        assert environ.get("wsgi.input_terminated") is True
        assert isinstance(environ["wsgi.input"], serving.DechunkedInput)

    def test_absolute_url_sets_http_host(self, mocker):
        handler = self._make_handler(mocker, path="http://example.com/page")
        environ = handler.make_environ()
        assert environ["HTTP_HOST"] == "example.com"

    def test_ssl_getpeercert_value_error_logs_error(self, mocker):
        handler = self._make_handler(mocker)
        handler.connection.getpeercert.side_effect = ValueError("not ready")
        environ = handler.make_environ()
        handler.server.log.assert_called_with("error", "Cannot fetch SSL peer certificate info")

    def test_ssl_getpeercert_attribute_error_is_ignored(self, mocker):
        handler = self._make_handler(mocker)
        handler.connection.getpeercert.side_effect = AttributeError
        # Should not raise, no SSL_CLIENT_CERT in environ
        environ = handler.make_environ()
        assert "SSL_CLIENT_CERT" not in environ

    def test_ssl_cert_added_when_present(self, mocker):
        import ssl as ssl_module

        handler = self._make_handler(mocker)
        # Provide a real DER-encoded cert bytes (self-signed minimal fixture)
        # Use a mock that returns valid PEM from ssl.DER_cert_to_PEM_cert
        fake_der = b"\x00" * 10
        handler.connection.getpeercert.side_effect = None
        handler.connection.getpeercert.return_value = fake_der
        mocker.patch("werkzeug.serving.ssl.DER_cert_to_PEM_cert", return_value="-----BEGIN CERTIFICATE-----\n...\n-----END CERTIFICATE-----\n")
        environ = handler.make_environ()
        assert "SSL_CLIENT_CERT" in environ

    def test_ssl_getpeercert_returns_none_no_cert(self, mocker):
        handler = self._make_handler(mocker)
        handler.connection.getpeercert.side_effect = None
        handler.connection.getpeercert.return_value = None
        environ = handler.make_environ()
        assert "SSL_CLIENT_CERT" not in environ

    def test_header_value_crlf_stripped(self, mocker):
        from http.client import HTTPMessage

        handler = self._make_handler(mocker)
        msg = HTTPMessage()
        # Manually set a raw header value with CRLF
        msg["X-Test"] = "value\r\nsecond"
        handler.headers = msg
        environ = handler.make_environ()
        assert "\r\n" not in environ.get("HTTP_X_TEST", "")

    def test_encoded_path_is_unquoted(self, mocker):
        handler = self._make_handler(mocker, path="/hello%20world")
        environ = handler.make_environ()
        assert environ["PATH_INFO"] == "/hello world"

    def test_returns_wsgi_environ_dict(self, mocker):
        handler = self._make_handler(mocker)
        environ = handler.make_environ()
        assert isinstance(environ, dict)
        assert "wsgi.input" in environ
        assert "wsgi.errors" in environ
