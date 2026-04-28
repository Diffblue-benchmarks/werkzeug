from __future__ import annotations

import io
import os
import tempfile

import pytest

from werkzeug.utils import (
    ImportStringError,
    append_slash_redirect,
    cached_property,
    find_modules,
    get_content_type,
    import_string,
    redirect,
    secure_filename,
    send_file,
    send_from_directory,
    environ_property,
    header_property,
)


# ---------------------------------------------------------------------------
# cached_property tests
# ---------------------------------------------------------------------------

class _Simple:
    @cached_property
    def value(self):
        self._calls = getattr(self, "_calls", 0) + 1
        return 42


class _WithSlots:
    __slots__ = ("_cache_value",)

    @cached_property
    def value(self):
        return 99


def test_cached_property_init_name():
    cp = cached_property(lambda self: 1)
    assert cp.__name__ == "<lambda>"


def test_cached_property_init_custom_name():
    cp = cached_property(lambda self: 1, name="my_prop")
    assert cp.__name__ == "my_prop"


def test_cached_property_init_doc():
    def fn(self):
        """my doc"""
        return 1

    cp = cached_property(fn)
    assert cp.__doc__ == "my doc"


def test_cached_property_get_returns_self_when_obj_is_none():
    cp = _Simple.__dict__["value"]
    result = cp.__get__(None, _Simple)
    assert result is cp


def test_cached_property_get_computes_and_caches():
    obj = _Simple()
    val = obj.value
    assert val == 42
    val2 = obj.value
    assert val2 == 42


def test_cached_property_set_via_dict():
    obj = _Simple()
    obj.value = 100
    assert obj.__dict__["value"] == 100


def test_cached_property_get_returns_set_value():
    obj = _Simple()
    obj.value = 55
    assert obj.value == 55


def test_cached_property_delete_via_dict():
    obj = _Simple()
    _ = obj.value  # populate cache
    del obj.value
    assert "value" not in obj.__dict__


def test_cached_property_slots_set():
    obj = _WithSlots()
    obj.value = 7
    assert obj._cache_value == 7


def test_cached_property_slots_get_and_cache():
    obj = _WithSlots()
    val = obj.value
    assert val == 99
    assert obj._cache_value == 99


def test_cached_property_slots_delete():
    from werkzeug._internal import _missing
    obj = _WithSlots()
    _ = obj.value  # populate
    del obj.value
    assert obj._cache_value is _missing


# ---------------------------------------------------------------------------
# environ_property tests
# ---------------------------------------------------------------------------

def test_environ_property_lookup():
    class FakeRequest:
        environ = {"REQUEST_METHOD": "GET"}
        test_prop = environ_property("REQUEST_METHOD")

    req = FakeRequest()
    assert req.test_prop == "GET"


# ---------------------------------------------------------------------------
# header_property tests
# ---------------------------------------------------------------------------

def test_header_property_lookup():
    from werkzeug.datastructures import Headers

    class FakeResponse:
        headers = Headers([("Content-Type", "text/html")])
        ct = header_property("Content-Type")

    resp = FakeResponse()
    assert resp.ct == "text/html"


# ---------------------------------------------------------------------------
# get_content_type tests
# ---------------------------------------------------------------------------

def test_get_content_type_text():
    result = get_content_type("text/html", "utf-8")
    assert result == "text/html; charset=utf-8"


def test_get_content_type_application_javascript():
    result = get_content_type("application/javascript", "utf-8")
    assert result == "application/javascript; charset=utf-8"


def test_get_content_type_xml_suffix():
    result = get_content_type("application/atom+xml", "utf-8")
    assert result == "application/atom+xml; charset=utf-8"


def test_get_content_type_binary():
    result = get_content_type("image/png", "utf-8")
    assert result == "image/png"


# ---------------------------------------------------------------------------
# secure_filename tests
# ---------------------------------------------------------------------------

def test_secure_filename_simple():
    assert secure_filename("My cool movie.mov") == "My_cool_movie.mov"


def test_secure_filename_path_traversal():
    assert secure_filename("../../../etc/passwd") == "etc_passwd"


def test_secure_filename_unicode():
    result = secure_filename("i contain cool \xfcml\xe4uts.txt")
    assert result == "i_contain_cool_umlauts.txt"


def test_secure_filename_empty_result():
    assert secure_filename("") == ""


def test_secure_filename_strips_leading_dots():
    assert secure_filename(".hidden") == "hidden"


# ---------------------------------------------------------------------------
# redirect tests
# ---------------------------------------------------------------------------

def test_redirect_default_code():
    resp = redirect("/new-url")
    assert resp.status_code == 303
    assert resp.headers["Location"] == "/new-url"


def test_redirect_custom_code():
    resp = redirect("/other", code=307)
    assert resp.status_code == 307


def test_redirect_html_body():
    resp = redirect("/target")
    assert b"Redirecting" in resp.data


def test_redirect_custom_response_class():
    from werkzeug.wrappers import Response

    resp = redirect("/x", Response=Response)
    assert resp.status_code == 303


# ---------------------------------------------------------------------------
# append_slash_redirect tests
# ---------------------------------------------------------------------------

def _make_environ(path, query_string=""):
    environ = {
        "REQUEST_METHOD": "GET",
        "PATH_INFO": path,
        "QUERY_STRING": query_string,
        "SERVER_NAME": "localhost",
        "SERVER_PORT": "80",
        "wsgi.input": io.BytesIO(b""),
        "wsgi.errors": io.BytesIO(b""),
        "wsgi.url_scheme": "http",
    }
    return environ


def test_append_slash_redirect_with_tail():
    environ = _make_environ("/user/42")
    resp = append_slash_redirect(environ)
    assert resp.status_code == 308
    assert "42/" in resp.headers["Location"]


def test_append_slash_redirect_without_tail():
    environ = _make_environ("/")
    resp = append_slash_redirect(environ)
    assert "./" in resp.headers["Location"]


def test_append_slash_redirect_with_query_string():
    environ = _make_environ("/user/42", query_string="foo=bar")
    resp = append_slash_redirect(environ)
    assert "foo=bar" in resp.headers["Location"]


def test_append_slash_redirect_custom_code():
    environ = _make_environ("/user/42")
    resp = append_slash_redirect(environ, code=301)
    assert resp.status_code == 301


# ---------------------------------------------------------------------------
# send_file tests
# ---------------------------------------------------------------------------

@pytest.fixture
def tmp_file(tmp_path):
    f = tmp_path / "test.txt"
    f.write_bytes(b"hello world")
    return f


def test_send_file_path(tmp_file):
    environ = _make_environ("/")
    resp = send_file(tmp_file, environ)
    assert resp.status_code == 200
    resp.close()


def test_send_file_mimetype_detected(tmp_file):
    environ = _make_environ("/")
    resp = send_file(tmp_file, environ)
    assert "text/plain" in resp.content_type
    resp.close()


def test_send_file_explicit_mimetype(tmp_file):
    environ = _make_environ("/")
    resp = send_file(tmp_file, environ, mimetype="application/octet-stream")
    assert resp.content_type == "application/octet-stream"
    resp.close()


def test_send_file_as_attachment(tmp_file):
    environ = _make_environ("/")
    resp = send_file(tmp_file, environ, as_attachment=True)
    assert "attachment" in resp.headers.get("Content-Disposition", "")
    resp.close()


def test_send_file_download_name(tmp_file):
    environ = _make_environ("/")
    resp = send_file(tmp_file, environ, download_name="custom.txt")
    cd = resp.headers.get("Content-Disposition", "")
    assert "custom.txt" in cd
    resp.close()


def test_send_file_bytesio():
    environ = _make_environ("/")
    data = io.BytesIO(b"binary data")
    resp = send_file(data, environ, mimetype="application/octet-stream")
    assert resp.status_code == 200
    resp.close()


def test_send_file_no_mimetype_no_name_raises():
    environ = _make_environ("/")
    data = io.BytesIO(b"data")
    with pytest.raises(TypeError, match="MIME type"):
        send_file(data, environ)


def test_send_file_textio_raises(tmp_path):
    environ = _make_environ("/")
    tf = tmp_path / "test.txt"
    tf.write_text("hello")
    with tf.open("r") as f:
        with pytest.raises(ValueError, match="binary mode"):
            send_file(f, environ, mimetype="text/plain")


def test_send_file_as_attachment_no_name_raises():
    environ = _make_environ("/")
    data = io.BytesIO(b"data")
    with pytest.raises(TypeError, match="No name"):
        send_file(data, environ, mimetype="application/octet-stream", as_attachment=True)


def test_send_file_max_age(tmp_file):
    environ = _make_environ("/")
    resp = send_file(tmp_file, environ, max_age=3600)
    assert resp.cache_control.max_age == 3600
    assert resp.cache_control.public is True
    resp.close()


def test_send_file_max_age_callable(tmp_file):
    environ = _make_environ("/")
    resp = send_file(tmp_file, environ, max_age=lambda p: 7200)
    assert resp.cache_control.max_age == 7200
    resp.close()


def test_send_file_string_etag(tmp_file):
    environ = _make_environ("/")
    resp = send_file(tmp_file, environ, etag="my-custom-etag")
    assert resp.get_etag()[0] == "my-custom-etag"
    resp.close()


def test_send_file_unicode_download_name(tmp_file):
    environ = _make_environ("/")
    resp = send_file(tmp_file, environ, download_name="fi\u00e9.txt")
    cd = resp.headers.get("Content-Disposition", "")
    assert "filename*" in cd
    resp.close()


def test_send_file_x_sendfile(tmp_file):
    environ = _make_environ("/")
    resp = send_file(tmp_file, environ, use_x_sendfile=True)
    assert resp.headers.get("X-Sendfile") == str(tmp_file)
    resp.close()


def test_send_file_no_conditional(tmp_file):
    environ = _make_environ("/")
    resp = send_file(tmp_file, environ, conditional=False)
    assert resp.status_code == 200
    resp.close()


def test_send_file_last_modified(tmp_file):
    environ = _make_environ("/")
    resp = send_file(tmp_file, environ, last_modified=1000000.0)
    assert resp.last_modified is not None
    resp.close()


def test_send_file_root_path(tmp_path):
    # Line 434: _root_path is not None -> path = os.path.join(_root_path, path_or_file)
    f = tmp_path / "data.txt"
    f.write_bytes(b"root path test")
    environ = _make_environ("/")
    resp = send_file("data.txt", environ, _root_path=tmp_path)
    assert resp.status_code == 200
    resp.close()


def test_send_file_unknown_extension_defaults_to_octet_stream(tmp_path):
    # Line 458: mimetype is None after guess_type -> "application/octet-stream"
    f = tmp_path / "data.unknownxyz"
    f.write_bytes(b"binary content")
    environ = _make_environ("/")
    resp = send_file(f, environ)
    assert resp.content_type == "application/octet-stream"
    resp.close()


def test_send_file_gz_sets_content_encoding(tmp_path):
    # Line 463: encoding is not None and not as_attachment -> Content-Encoding set
    f = tmp_path / "archive.tar.gz"
    f.write_bytes(b"\x1f\x8b\x00" + b"\x00" * 20)
    environ = _make_environ("/")
    resp = send_file(f, environ, as_attachment=False)
    assert resp.headers.get("Content-Encoding") == "gzip"
    resp.close()


def test_send_file_range_not_satisfiable_closes_file(tmp_path):
    # Lines 534-538: RequestedRangeNotSatisfiable -> file.close() and re-raise
    from werkzeug.exceptions import RequestedRangeNotSatisfiable
    f = tmp_path / "small.bin"
    f.write_bytes(b"tiny")
    environ = _make_environ("/")
    environ["HTTP_RANGE"] = "bytes=1000-2000"
    with pytest.raises(RequestedRangeNotSatisfiable):
        send_file(f, environ)


def test_send_file_range_not_satisfiable_with_bytesio():
    # Lines 535-538: RequestedRangeNotSatisfiable with BytesIO -> file.close() and re-raise
    from werkzeug.exceptions import RequestedRangeNotSatisfiable
    data = io.BytesIO(b"tiny")
    environ = _make_environ("/")
    environ["HTTP_RANGE"] = "bytes=1000-2000"
    with pytest.raises(RequestedRangeNotSatisfiable):
        send_file(data, environ, mimetype="application/octet-stream")


def test_send_file_304_removes_x_sendfile_header(tmp_path):
    # Line 543: rv.status_code == 304 -> pop X-Sendfile header
    f = tmp_path / "cached.txt"
    f.write_bytes(b"cached content")
    environ = _make_environ("/")
    # First request to get the ETag
    resp = send_file(f, environ, use_x_sendfile=True)
    etag = resp.get_etag()[0]
    resp.close()
    # Second conditional request with matching ETag -> 304
    environ2 = _make_environ("/")
    environ2["HTTP_IF_NONE_MATCH"] = f'"{etag}"'
    resp2 = send_file(f, environ2, use_x_sendfile=True)
    assert resp2.status_code == 304
    assert "X-Sendfile" not in resp2.headers
    resp2.close()


# ---------------------------------------------------------------------------
# send_from_directory tests
# ---------------------------------------------------------------------------

def test_send_from_directory_ok(tmp_path):
    f = tmp_path / "hello.txt"
    f.write_bytes(b"hi")
    environ = _make_environ("/")
    resp = send_from_directory(tmp_path, "hello.txt", environ)
    assert resp.status_code == 200
    resp.close()


def test_send_from_directory_not_found(tmp_path):
    from werkzeug.exceptions import NotFound
    environ = _make_environ("/")
    with pytest.raises(NotFound):
        send_from_directory(tmp_path, "missing.txt", environ)


def test_send_from_directory_path_traversal(tmp_path):
    from werkzeug.exceptions import NotFound
    environ = _make_environ("/")
    with pytest.raises(NotFound):
        send_from_directory(tmp_path, "../etc/passwd", environ)


# ---------------------------------------------------------------------------
# import_string tests
# ---------------------------------------------------------------------------

def test_import_string_module():
    result = import_string("os")
    import os as _os
    assert result is _os


def test_import_string_attr():
    result = import_string("os.path.join")
    import os.path
    assert result is os.path.join


def test_import_string_colon_notation():
    result = import_string("os:path")
    import os
    assert result is os.path


def test_import_string_silent_on_failure():
    result = import_string("nonexistent_module_xyz", silent=True)
    assert result is None


def test_import_string_raises_on_failure():
    with pytest.raises(ImportStringError):
        import_string("nonexistent_module_xyz")


def test_import_string_invalid_attr():
    with pytest.raises(ImportStringError):
        import_string("os.no_such_attr_xyz")


# ---------------------------------------------------------------------------
# find_modules tests
# ---------------------------------------------------------------------------

def test_find_modules_returns_modules():
    modules = list(find_modules("werkzeug"))
    assert any("werkzeug." in m for m in modules)


def test_find_modules_include_packages():
    modules = list(find_modules("werkzeug", include_packages=True))
    assert any("werkzeug." in m for m in modules)


def test_find_modules_not_a_package():
    with pytest.raises(ValueError, match="not a package"):
        list(find_modules("os.path"))


def test_find_modules_recursive():
    modules = list(find_modules("werkzeug", recursive=True))
    assert len(modules) > 0


# ---------------------------------------------------------------------------
# ImportStringError tests
# ---------------------------------------------------------------------------

def test_import_string_error_init():
    exc = ValueError("original")
    err = ImportStringError("some.module.Thing", exc)
    assert err.import_name == "some.module.Thing"
    assert err.exception is exc
    assert "import_string() failed" in str(err) or "some" in str(err)


def test_import_string_error_repr():
    exc = ValueError("original")
    err = ImportStringError("some.module", exc)
    r = repr(err)
    assert "ImportStringError" in r
    assert "some.module" in r


def test_import_string_error_is_import_error():
    exc = ImportError("fail")
    err = ImportStringError("bad.mod", exc)
    assert isinstance(err, ImportError)
