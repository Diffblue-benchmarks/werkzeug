from __future__ import annotations

import io
import os
import tempfile
from io import BytesIO
from pathlib import Path

import pytest

from werkzeug.datastructures.file_storage import FileStorage
from werkzeug.datastructures.file_storage import FileMultiDict
from werkzeug.datastructures.file_storage import _guess_filename
from werkzeug.datastructures.headers import Headers


class TestFileStorageInit:
    def test_default_init(self):
        fs = FileStorage()
        assert fs.name is None
        assert isinstance(fs.stream, BytesIO)
        assert fs.filename is None
        assert isinstance(fs.headers, Headers)

    def test_init_with_stream(self):
        stream = BytesIO(b"hello")
        fs = FileStorage(stream=stream)
        assert fs.stream is stream

    def test_init_with_filename(self):
        fs = FileStorage(filename="test.txt")
        assert fs.filename == "test.txt"

    def test_init_with_name(self):
        fs = FileStorage(name="field_name")
        assert fs.name == "field_name"

    def test_init_with_content_type(self):
        fs = FileStorage(content_type="text/plain")
        assert fs.headers["Content-Type"] == "text/plain"

    def test_init_with_content_length(self):
        fs = FileStorage(content_length=42)
        assert fs.headers["Content-Length"] == "42"

    def test_init_with_headers(self):
        headers = Headers([("X-Custom", "value")])
        fs = FileStorage(headers=headers)
        assert fs.headers is headers

    def test_init_headers_none_creates_empty(self):
        fs = FileStorage()
        assert isinstance(fs.headers, Headers)

    def test_init_content_type_in_existing_headers(self):
        headers = Headers()
        fs = FileStorage(headers=headers, content_type="image/png")
        assert headers["Content-Type"] == "image/png"

    def test_init_content_length_in_existing_headers(self):
        headers = Headers()
        fs = FileStorage(headers=headers, content_length=100)
        assert headers["Content-Length"] == "100"


class TestFileStorageParseContentType:
    def test_parse_content_type_caches(self):
        fs = FileStorage(content_type="text/html; charset=utf-8")
        fs._parse_content_type()
        assert hasattr(fs, "_parsed_content_type")
        cached = fs._parsed_content_type
        fs._parse_content_type()
        assert fs._parsed_content_type is cached

    def test_parse_content_type_no_content_type(self):
        fs = FileStorage()
        fs._parse_content_type()
        assert hasattr(fs, "_parsed_content_type")


class TestFileStorageContentType:
    def test_content_type_set(self):
        fs = FileStorage(content_type="application/json")
        assert fs.content_type == "application/json"

    def test_content_type_none(self):
        fs = FileStorage()
        assert fs.content_type is None


class TestFileStorageContentLength:
    def test_content_length_set(self):
        fs = FileStorage(content_length=512)
        assert fs.content_length == 512

    def test_content_length_not_set(self):
        fs = FileStorage()
        assert fs.content_length == 0

    def test_content_length_invalid(self):
        headers = Headers([("Content-Length", "invalid")])
        fs = FileStorage(headers=headers)
        assert fs.content_length == 0

    def test_content_length_zero(self):
        fs = FileStorage(content_length=0)
        assert fs.content_length == 0


class TestFileStorageMimetype:
    def test_mimetype_lowercase(self):
        fs = FileStorage(content_type="text/HTML; charset=utf-8")
        assert fs.mimetype == "text/html"

    def test_mimetype_no_params(self):
        fs = FileStorage(content_type="application/json")
        assert fs.mimetype == "application/json"

    def test_mimetype_none_content_type(self):
        fs = FileStorage()
        assert fs.mimetype == ""

    def test_mimetype_params(self):
        fs = FileStorage(content_type="text/html; charset=utf-8")
        assert fs.mimetype_params == {"charset": "utf-8"}

    def test_mimetype_params_empty(self):
        fs = FileStorage(content_type="application/json")
        assert fs.mimetype_params == {}

    def test_mimetype_params_none_content_type(self):
        fs = FileStorage()
        assert fs.mimetype_params == {}


class TestFileStorageSave:
    def test_save_to_path(self, tmp_path):
        stream = BytesIO(b"file content")
        fs = FileStorage(stream=stream, filename="test.txt")
        dst = tmp_path / "output.txt"
        fs.save(str(dst))
        assert dst.read_bytes() == b"file content"

    def test_save_to_pathlike(self, tmp_path):
        stream = BytesIO(b"pathlike content")
        fs = FileStorage(stream=stream, filename="test.txt")
        dst = tmp_path / "output.txt"
        fs.save(dst)
        assert dst.read_bytes() == b"pathlike content"

    def test_save_to_file_object(self):
        stream = BytesIO(b"to fileobj")
        fs = FileStorage(stream=stream)
        dst = BytesIO()
        fs.save(dst)
        assert dst.getvalue() == b"to fileobj"

    def test_save_with_buffer_size(self, tmp_path):
        stream = BytesIO(b"buffered content")
        fs = FileStorage(stream=stream, filename="test.txt")
        dst = tmp_path / "output.txt"
        fs.save(str(dst), buffer_size=4)
        assert dst.read_bytes() == b"buffered content"


class TestFileStorageClose:
    def test_close_closes_stream(self):
        stream = BytesIO(b"data")
        fs = FileStorage(stream=stream)
        fs.close()
        assert stream.closed

    def test_close_handles_exception(self):
        class BrokenStream:
            def close(self):
                raise RuntimeError("cannot close")

        fs = FileStorage(stream=BrokenStream())
        # Should not raise
        fs.close()


class TestFileStorageBool:
    def test_bool_true_with_filename(self):
        fs = FileStorage(filename="test.txt")
        assert bool(fs) is True

    def test_bool_false_without_filename(self):
        fs = FileStorage()
        assert bool(fs) is False


class TestFileStorageGetattr:
    def test_getattr_proxied_to_stream(self):
        stream = BytesIO(b"hello")
        fs = FileStorage(stream=stream)
        assert fs.read() == b"hello"

    def test_getattr_missing_attribute_raises(self):
        fs = FileStorage()
        with pytest.raises(AttributeError):
            _ = fs.nonexistent_attr_xyz

    def test_getattr_spooled_file_fallback(self):
        class FakeFile:
            def read(self):
                return b"from _file"

        class SpooledLike:
            _file = FakeFile()

            def __getattr__(self, name):
                raise AttributeError(name)

        fs = FileStorage(stream=SpooledLike())
        assert fs.read() == b"from _file"


class TestFileStorageIter:
    def test_iter(self):
        stream = BytesIO(b"line1\nline2\n")
        fs = FileStorage(stream=stream)
        lines = list(fs)
        assert b"line1\n" in lines

    def test_iter_empty(self):
        fs = FileStorage()
        assert list(fs) == []


class TestFileStorageRepr:
    def test_repr(self):
        fs = FileStorage(filename="test.txt", content_type="text/plain")
        r = repr(fs)
        assert "FileStorage" in r
        assert "test.txt" in r
        assert "text/plain" in r

    def test_repr_no_filename(self):
        fs = FileStorage()
        r = repr(fs)
        assert "None" in r


class TestFileMultiDictAddFile:
    def test_add_filestorage_directly(self):
        fmd = FileMultiDict()
        fs = FileStorage(stream=BytesIO(b"data"), filename="a.txt")
        fmd.add_file("field", fs)
        assert fmd["field"] is fs

    def test_add_by_path_string(self, tmp_path):
        fmd = FileMultiDict()
        f = tmp_path / "sample.txt"
        f.write_bytes(b"sample")
        fmd.add_file("field", str(f))
        stored = fmd["field"]
        assert stored.filename == str(f)
        stored.close()

    def test_add_by_pathlike(self, tmp_path):
        fmd = FileMultiDict()
        f = tmp_path / "sample.txt"
        f.write_bytes(b"sample")
        fmd.add_file("field", f)
        stored = fmd["field"]
        assert stored.filename is not None
        stored.close()

    def test_add_by_path_with_explicit_filename(self, tmp_path):
        fmd = FileMultiDict()
        f = tmp_path / "sample.txt"
        f.write_bytes(b"content")
        fmd.add_file("field", str(f), filename="renamed.txt")
        stored = fmd["field"]
        assert stored.filename == "renamed.txt"
        stored.close()

    def test_add_io_object(self):
        fmd = FileMultiDict()
        stream = BytesIO(b"io content")
        fmd.add_file("field", stream)
        stored = fmd["field"]
        assert stored.stream is stream

    def test_add_io_with_filename(self):
        fmd = FileMultiDict()
        stream = BytesIO(b"io content")
        fmd.add_file("field", stream, filename="named.bin")
        stored = fmd["field"]
        assert stored.filename == "named.bin"

    def test_add_file_sets_content_type(self, tmp_path):
        fmd = FileMultiDict()
        f = tmp_path / "image.png"
        f.write_bytes(b"\x89PNG")
        fmd.add_file("field", str(f))
        stored = fmd["field"]
        assert stored.content_type is not None
        stored.close()

    def test_add_io_without_name_uses_octet_stream(self):
        fmd = FileMultiDict()
        stream = BytesIO(b"data")
        fmd.add_file("field", stream, filename="noextension")
        stored = fmd["field"]
        assert stored.content_type == "application/octet-stream"


class TestFileMultiDictClose:
    def test_close_closes_all_files(self):
        fmd = FileMultiDict()
        s1 = BytesIO(b"a")
        s2 = BytesIO(b"b")
        fmd.add_file("f1", FileStorage(stream=s1, filename="a.txt"))
        fmd.add_file("f2", FileStorage(stream=s2, filename="b.txt"))
        fmd.close()
        assert s1.closed
        assert s2.closed

    def test_close_skips_already_closed(self):
        fmd = FileMultiDict()
        s1 = BytesIO(b"a")
        fs = FileStorage(stream=s1, filename="a.txt")
        fmd.add_file("f1", fs)
        fs.close()
        # Should not raise
        fmd.close()


class TestFileMultiDictClear:
    def test_clear_removes_items(self):
        fmd = FileMultiDict()
        s1 = BytesIO(b"a")
        fmd.add_file("f1", FileStorage(stream=s1, filename="a.txt"))
        fmd.clear()
        assert len(fmd) == 0

    def test_clear_closes_files(self):
        fmd = FileMultiDict()
        s1 = BytesIO(b"a")
        fmd.add_file("f1", FileStorage(stream=s1, filename="a.txt"))
        fmd.clear()
        assert s1.closed


class TestGuessFilename:
    def test_filename_provided(self):
        stream = BytesIO()
        assert _guess_filename(stream, "test.txt") == "test.txt"

    def test_filename_from_stream_name(self, tmp_path):
        f = tmp_path / "real.txt"
        f.write_bytes(b"")
        with open(f, "rb") as fh:
            result = _guess_filename(fh, None)
        assert result is not None
        assert "real.txt" in result

    def test_filename_none_bytesio(self):
        stream = BytesIO()
        assert _guess_filename(stream, None) is None

    def test_filename_special_stream_ignored(self):
        class FakeStream:
            name = "<stderr>"

        result = _guess_filename(FakeStream(), None)
        assert result is None

    def test_filename_not_special_stream(self):
        class FakeStream:
            name = "myfile.txt"

        result = _guess_filename(FakeStream(), None)
        assert result == "myfile.txt"
