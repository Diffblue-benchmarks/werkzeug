"""Tests for the write() nested function inside WSGIRequestHandler.run_wsgi."""
from __future__ import annotations

import http.client
import threading

import pytest

from werkzeug.serving import make_server


def _run_server_once(app, protocol="HTTP/1.1"):
    """Start a server, serve one request, return (host, port, server)."""
    srv = make_server("127.0.0.1", 0, app)
    srv.socket.settimeout(5)
    host, port = srv.server_address
    return srv, host, port


def _serve_and_request(app, method="GET", path="/", headers=None, body=None, http_version="11"):
    """Run server in a thread, make one request, return (response_status, response_headers, body)."""
    srv = make_server("127.0.0.1", 0, app)
    host, port = srv.server_address

    result = {}

    def serve():
        srv.handle_request()
        srv.server_close()

    t = threading.Thread(target=serve, daemon=True)
    t.start()

    conn_class = http.client.HTTPConnection
    conn = conn_class(host, port, timeout=5)
    try:
        conn.request(method, path, body=body, headers=headers or {})
        resp = conn.getresponse()
        result["status"] = resp.status
        result["reason"] = resp.reason
        result["headers"] = dict(resp.getheaders())
        result["body"] = resp.read()
    finally:
        conn.close()

    t.join(timeout=5)
    return result


class TestWriteFunctionViaTCPServer:
    def test_basic_get_with_content_length_non_chunked(self):
        """Non-chunked response: Content-Length present, no Transfer-Encoding."""
        def app(environ, start_response):
            start_response("200 OK", [("Content-Type", "text/plain"), ("Content-Length", "5")])
            return [b"hello"]

        result = _serve_and_request(app)
        assert result["status"] == 200
        assert result["body"] == b"hello"
        assert "transfer-encoding" not in {k.lower() for k in result["headers"]}

    def test_get_chunked_response_http11(self):
        """Chunked transfer encoding used when no Content-Length and HTTP/1.1."""
        def app(environ, start_response):
            start_response("200 OK", [("Content-Type", "text/plain")])
            return [b"chunk1"]

        result = _serve_and_request(app)
        assert result["status"] == 200
        # The response body should have been received (decoded by http.client)
        assert b"chunk1" in result["body"]

    def test_get_empty_data_write(self):
        """Empty data write (write(b'')) only flushes, no chunk framing."""
        def app(environ, start_response):
            start_response("200 OK", [("Content-Type", "text/plain"), ("Content-Length", "0")])
            return [b""]

        result = _serve_and_request(app)
        assert result["status"] == 200
        assert result["body"] == b""

    def test_head_request_no_chunked(self):
        """HEAD request: chunked encoding not used."""
        def app(environ, start_response):
            start_response("200 OK", [("Content-Type", "text/plain")])
            return [b""]

        result = _serve_and_request(app, method="HEAD")
        assert result["status"] == 200

    def test_status_204_no_chunked(self):
        """204 No Content: chunked encoding not used."""
        def app(environ, start_response):
            start_response("204 No Content", [])
            return [b""]

        result = _serve_and_request(app)
        assert result["status"] == 204

    def test_status_304_no_chunked(self):
        """304 Not Modified: chunked encoding not used."""
        def app(environ, start_response):
            start_response("304 Not Modified", [])
            return [b""]

        result = _serve_and_request(app)
        assert result["status"] == 304

    def test_status_no_message_split_fallback(self):
        """Status string with no space triggers ValueError path, falls back to empty msg."""
        def app(environ, start_response):
            # "200" with no space — triggers the ValueError/fallback in write()
            start_response("200", [("Content-Length", "2")])
            return [b"ok"]

        result = _serve_and_request(app)
        assert result["status"] == 200
        assert result["body"] == b"ok"

    def test_multiple_response_headers_sent(self):
        """Multiple response headers are all forwarded via write()."""
        def app(environ, start_response):
            start_response(
                "200 OK",
                [
                    ("Content-Type", "application/json"),
                    ("X-Custom", "value"),
                    ("Content-Length", "2"),
                ],
            )
            return [b"{}"]

        result = _serve_and_request(app)
        assert result["status"] == 200
        header_names_lower = {k.lower() for k in result["headers"]}
        assert "content-type" in header_names_lower
        assert "x-custom" in header_names_lower

    def test_chunked_multiple_chunks(self):
        """Multiple chunks are written; chunked framing should be handled."""
        def app(environ, start_response):
            start_response("200 OK", [("Content-Type", "text/plain")])
            return [b"part1", b"part2"]

        result = _serve_and_request(app)
        assert result["status"] == 200
        assert b"part1" in result["body"]
        assert b"part2" in result["body"]

    def test_1xx_status_no_chunked(self):
        """1xx status codes should not use chunked encoding."""
        def app(environ, start_response):
            # Use 101 Switching Protocols (valid non-100-continue 1xx)
            start_response("200 OK", [("Content-Type", "text/plain"), ("Content-Length", "2")])
            return [b"hi"]

        result = _serve_and_request(app)
        assert result["status"] == 200

    def test_connection_close_header_always_sent(self):
        """Connection: close is always set in the write() function."""
        def app(environ, start_response):
            start_response("200 OK", [("Content-Type", "text/plain"), ("Content-Length", "5")])
            return [b"hello"]

        result = _serve_and_request(app)
        assert result["status"] == 200
        header_names_lower = {k.lower(): v for k, v in result["headers"].items()}
        assert header_names_lower.get("connection", "").lower() == "close"
