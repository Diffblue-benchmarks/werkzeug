from __future__ import annotations

import io
import pytest
from werkzeug.formparser import (
    default_stream_factory,
    parse_form_data,
    FormDataParser,
    MultiPartParser,
    _chunk_iter,
)
from werkzeug.datastructures import MultiDict
from werkzeug.exceptions import RequestEntityTooLarge


# ---- default_stream_factory ----

def test_default_stream_factory_returns_file_like():
    f = default_stream_factory(
        total_content_length=100,
        content_type="text/plain",
        filename="test.txt",
    )
    assert hasattr(f, "read")
    assert hasattr(f, "write")
    f.close()


def test_default_stream_factory_with_none_args():
    f = default_stream_factory(
        total_content_length=None,
        content_type=None,
        filename=None,
        content_length=None,
    )
    assert hasattr(f, "read")
    f.close()


# ---- parse_form_data ----

def test_parse_form_data_urlencoded():
    body = b"foo=bar&baz=qux"
    environ = {
        "REQUEST_METHOD": "POST",
        "CONTENT_TYPE": "application/x-www-form-urlencoded",
        "CONTENT_LENGTH": str(len(body)),
        "wsgi.input": io.BytesIO(body),
    }
    stream, form, files = parse_form_data(environ)
    assert form["foo"] == "bar"
    assert form["baz"] == "qux"
    assert len(files) == 0


def test_parse_form_data_unknown_mimetype():
    body = b"raw data"
    environ = {
        "REQUEST_METHOD": "POST",
        "CONTENT_TYPE": "application/octet-stream",
        "CONTENT_LENGTH": str(len(body)),
        "wsgi.input": io.BytesIO(body),
    }
    stream, form, files = parse_form_data(environ)
    assert len(form) == 0
    assert len(files) == 0


def test_parse_form_data_multipart():
    boundary = b"boundary123"
    body = (
        b"--boundary123\r\n"
        b"Content-Disposition: form-data; name=\"field1\"\r\n\r\n"
        b"value1\r\n"
        b"--boundary123--\r\n"
    )
    environ = {
        "REQUEST_METHOD": "POST",
        "CONTENT_TYPE": "multipart/form-data; boundary=boundary123",
        "CONTENT_LENGTH": str(len(body)),
        "wsgi.input": io.BytesIO(body),
    }
    stream, form, files = parse_form_data(environ)
    assert form["field1"] == "value1"


# ---- FormDataParser.__init__ ----

def test_formdataparser_defaults():
    parser = FormDataParser()
    assert parser.stream_factory is not None
    assert parser.max_form_memory_size is None
    assert parser.max_content_length is None
    assert parser.max_form_parts is None
    assert parser.silent is True
    assert parser.cls is MultiDict


def test_formdataparser_custom_cls():
    class MyDict(MultiDict):
        pass

    parser = FormDataParser(cls=MyDict)
    assert parser.cls is MyDict


def test_formdataparser_silent_false():
    parser = FormDataParser(silent=False)
    assert parser.silent is False


def test_formdataparser_custom_stream_factory():
    def my_factory(total_content_length, content_type, filename, content_length=None):
        return io.BytesIO()

    parser = FormDataParser(stream_factory=my_factory)
    assert parser.stream_factory is my_factory


# ---- FormDataParser.parse_from_environ ----

def test_parse_from_environ_basic():
    body = b"key=value"
    environ = {
        "REQUEST_METHOD": "POST",
        "CONTENT_TYPE": "application/x-www-form-urlencoded",
        "CONTENT_LENGTH": str(len(body)),
        "wsgi.input": io.BytesIO(body),
    }
    parser = FormDataParser()
    stream, form, files = parser.parse_from_environ(environ)
    assert form["key"] == "value"


def test_parse_from_environ_no_content_type():
    body = b"data"
    environ = {
        "REQUEST_METHOD": "POST",
        "CONTENT_LENGTH": str(len(body)),
        "wsgi.input": io.BytesIO(body),
    }
    parser = FormDataParser()
    stream, form, files = parser.parse_from_environ(environ)
    assert len(form) == 0


# ---- FormDataParser.parse ----

def test_parse_unknown_mimetype_returns_empty():
    parser = FormDataParser()
    stream = io.BytesIO(b"data")
    result_stream, form, files = parser.parse(stream, "application/octet-stream", None)
    assert len(form) == 0
    assert len(files) == 0


def test_parse_urlencoded():
    parser = FormDataParser()
    body = b"a=1&b=2"
    stream = io.BytesIO(body)
    result_stream, form, files = parser.parse(
        stream, "application/x-www-form-urlencoded", len(body)
    )
    assert form["a"] == "1"
    assert form["b"] == "2"


def test_parse_multipart():
    body = (
        b"--bound\r\n"
        b"Content-Disposition: form-data; name=\"x\"\r\n\r\n"
        b"hello\r\n"
        b"--bound--\r\n"
    )
    parser = FormDataParser()
    stream = io.BytesIO(body)
    result_stream, form, files = parser.parse(
        stream, "multipart/form-data", len(body), {"boundary": "bound"}
    )
    assert form["x"] == "hello"


def test_parse_silent_true_swallows_value_error():
    parser = FormDataParser(silent=True)
    stream = io.BytesIO(b"data")
    # multipart with no boundary raises ValueError internally
    result_stream, form, files = parser.parse(
        stream, "multipart/form-data", 4, {}
    )
    assert len(form) == 0


def test_parse_silent_false_raises_value_error():
    parser = FormDataParser(silent=False)
    stream = io.BytesIO(b"data")
    with pytest.raises(ValueError, match="Missing boundary"):
        parser.parse(stream, "multipart/form-data", 4, {})


def test_parse_options_none_treated_as_empty():
    parser = FormDataParser()
    body = b"k=v"
    stream = io.BytesIO(body)
    result_stream, form, files = parser.parse(
        stream, "application/x-www-form-urlencoded", len(body), None
    )
    assert form["k"] == "v"


# ---- FormDataParser._parse_multipart ----

def test_parse_multipart_missing_boundary_raises():
    parser = FormDataParser(silent=False)
    stream = io.BytesIO(b"")
    with pytest.raises(ValueError, match="Missing boundary"):
        parser._parse_multipart(stream, "multipart/form-data", 0, {})


def test_parse_multipart_with_file():
    body = (
        b"--sep\r\n"
        b"Content-Disposition: form-data; name=\"file\"; filename=\"test.txt\"\r\n"
        b"Content-Type: text/plain\r\n\r\n"
        b"file contents\r\n"
        b"--sep--\r\n"
    )
    parser = FormDataParser()
    stream = io.BytesIO(body)
    result_stream, form, files = parser._parse_multipart(
        stream, "multipart/form-data", len(body), {"boundary": "sep"}
    )
    assert "file" in files
    assert files["file"].filename == "test.txt"
    files["file"].close()


# ---- FormDataParser._parse_urlencoded ----

def test_parse_urlencoded_basic():
    parser = FormDataParser()
    body = b"foo=bar"
    stream = io.BytesIO(body)
    result_stream, form, files = parser._parse_urlencoded(
        stream, "application/x-www-form-urlencoded", len(body), {}
    )
    assert form["foo"] == "bar"
    assert len(files) == 0


def test_parse_urlencoded_exceeds_max_form_memory_size():
    parser = FormDataParser(max_form_memory_size=5)
    body = b"foo=barbazqux"
    stream = io.BytesIO(body)
    with pytest.raises(RequestEntityTooLarge):
        parser._parse_urlencoded(
            stream, "application/x-www-form-urlencoded", len(body), {}
        )


def test_parse_urlencoded_content_length_none_does_not_raise():
    parser = FormDataParser(max_form_memory_size=5)
    body = b"a=b"
    stream = io.BytesIO(body)
    result_stream, form, files = parser._parse_urlencoded(
        stream, "application/x-www-form-urlencoded", None, {}
    )
    assert form["a"] == "b"


def test_parse_urlencoded_blank_values():
    parser = FormDataParser()
    body = b"foo=&bar="
    stream = io.BytesIO(body)
    result_stream, form, files = parser._parse_urlencoded(
        stream, "application/x-www-form-urlencoded", len(body), {}
    )
    assert form["foo"] == ""
    assert form["bar"] == ""


# ---- MultiPartParser.__init__ ----

def test_multipartparser_defaults():
    p = MultiPartParser()
    assert p.max_form_memory_size is None
    assert p.max_form_parts is None
    assert p.stream_factory is not None
    assert p.cls is MultiDict
    assert p.buffer_size == 64 * 1024


def test_multipartparser_custom_params():
    def sf(total_content_length, content_type, filename, content_length=None):
        return io.BytesIO()

    class MyDict(MultiDict):
        pass

    p = MultiPartParser(
        stream_factory=sf,
        max_form_memory_size=1024,
        cls=MyDict,
        buffer_size=4096,
        max_form_parts=10,
    )
    assert p.max_form_memory_size == 1024
    assert p.max_form_parts == 10
    assert p.stream_factory is sf
    assert p.cls is MyDict
    assert p.buffer_size == 4096


# ---- MultiPartParser.__enter__ / __exit__ ----

def test_multipartparser_context_manager():
    with MultiPartParser() as p:
        assert p is not None


def test_multipartparser_exit_closes_files_on_error():
    p = MultiPartParser()
    f = io.BytesIO(b"data")
    p._files.append(f)

    # Simulate exception in context
    try:
        with p:
            raise ValueError("test error")
    except ValueError:
        pass

    # File should have been closed
    assert f.closed


def test_multipartparser_exit_no_error_leaves_files_open():
    p = MultiPartParser()
    f = io.BytesIO(b"data")
    p._files.append(f)

    with p:
        pass

    assert not f.closed
    f.close()


# ---- MultiPartParser.get_part_charset ----

def test_get_part_charset_default_utf8():
    from werkzeug.datastructures import Headers
    p = MultiPartParser()
    headers = Headers()
    assert p.get_part_charset(headers) == "utf-8"


def test_get_part_charset_utf8():
    from werkzeug.datastructures import Headers
    p = MultiPartParser()
    headers = Headers([("Content-Type", "text/plain; charset=utf-8")])
    assert p.get_part_charset(headers) == "utf-8"


def test_get_part_charset_ascii():
    from werkzeug.datastructures import Headers
    p = MultiPartParser()
    headers = Headers([("Content-Type", "text/plain; charset=ascii")])
    assert p.get_part_charset(headers) == "ascii"


def test_get_part_charset_iso8859():
    from werkzeug.datastructures import Headers
    p = MultiPartParser()
    headers = Headers([("Content-Type", "text/plain; charset=iso-8859-1")])
    assert p.get_part_charset(headers) == "iso-8859-1"


def test_get_part_charset_unknown_falls_back_to_utf8():
    from werkzeug.datastructures import Headers
    p = MultiPartParser()
    headers = Headers([("Content-Type", "text/plain; charset=utf-16")])
    assert p.get_part_charset(headers) == "utf-8"


# ---- MultiPartParser.start_file_streaming ----

def test_start_file_streaming():
    from werkzeug.sansio.multipart import File
    from werkzeug.datastructures import Headers

    p = MultiPartParser()
    headers = Headers([("Content-Disposition", "form-data; name=\"f\"; filename=\"x.txt\"")])
    event = File(name="f", filename="x.txt", headers=headers)
    container = p.start_file_streaming(event, total_content_length=100)
    assert container is not None
    assert len(p._files) == 1
    container.close()


def test_start_file_streaming_no_content_length():
    from werkzeug.sansio.multipart import File
    from werkzeug.datastructures import Headers

    p = MultiPartParser()
    headers = Headers([("Content-Disposition", "form-data; name=\"f\"; filename=\"x.txt\"")])
    event = File(name="f", filename="x.txt", headers=headers)
    container = p.start_file_streaming(event, total_content_length=None)
    assert container is not None
    container.close()


# ---- MultiPartParser.parse ----

def test_multipartparser_parse_field():
    body = (
        b"--boundary\r\n"
        b"Content-Disposition: form-data; name=\"myfield\"\r\n\r\n"
        b"myvalue\r\n"
        b"--boundary--\r\n"
    )
    with MultiPartParser() as p:
        form, files = p.parse(io.BytesIO(body), b"boundary", len(body))
    assert form["myfield"] == "myvalue"
    assert len(files) == 0


def test_multipartparser_parse_file():
    body = (
        b"--boundary\r\n"
        b"Content-Disposition: form-data; name=\"upload\"; filename=\"hello.txt\"\r\n"
        b"Content-Type: text/plain\r\n\r\n"
        b"hello world\r\n"
        b"--boundary--\r\n"
    )
    with MultiPartParser() as p:
        form, files = p.parse(io.BytesIO(body), b"boundary", len(body))
    assert len(form) == 0
    assert "upload" in files
    assert files["upload"].filename == "hello.txt"
    files["upload"].close()


def test_multipartparser_parse_max_form_parts_exceeded():
    body = (
        b"--b\r\n"
        b"Content-Disposition: form-data; name=\"f1\"\r\n\r\n"
        b"v1\r\n"
        b"--b\r\n"
        b"Content-Disposition: form-data; name=\"f2\"\r\n\r\n"
        b"v2\r\n"
        b"--b--\r\n"
    )
    with pytest.raises(RequestEntityTooLarge):
        with MultiPartParser(max_form_parts=1) as p:
            p.parse(io.BytesIO(body), b"b", len(body))


def test_multipartparser_parse_field_exceeds_memory():
    big_value = b"x" * 200
    body = (
        b"--b\r\n"
        b"Content-Disposition: form-data; name=\"f\"\r\n\r\n"
        + big_value + b"\r\n"
        b"--b--\r\n"
    )
    with pytest.raises(RequestEntityTooLarge):
        with MultiPartParser(max_form_memory_size=10) as p:
            p.parse(io.BytesIO(body), b"b", len(body))


# ---- _chunk_iter ----

def test_chunk_iter_basic():
    data = b"hello world"
    stream = io.BytesIO(data)
    chunks = list(_chunk_iter(stream.read, 4))
    # Should yield chunks then None
    assert None in chunks
    # Concatenate non-None chunks
    result = b"".join(c for c in chunks if c is not None)
    assert result == data


def test_chunk_iter_empty():
    stream = io.BytesIO(b"")
    chunks = list(_chunk_iter(stream.read, 4))
    assert chunks == [None]


def test_chunk_iter_exact_size():
    data = b"1234"
    stream = io.BytesIO(data)
    chunks = list(_chunk_iter(stream.read, 4))
    assert chunks[0] == b"1234"
    assert chunks[-1] is None
