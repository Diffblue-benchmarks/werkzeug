import pytest
from datetime import datetime, timezone

from werkzeug.sansio.http import (
    is_resource_modified,
    parse_cookie,
    _cookie_unslash_replace,
    _cookie_unslash_re,
)


# Tests for _cookie_unslash_replace

def test_cookie_unslash_replace_single_char():
    m = _cookie_unslash_re.search(rb"\n")
    assert m is not None
    result = _cookie_unslash_replace(m)
    assert result == b"n"


def test_cookie_unslash_replace_octal():
    # octal 101 = 65 = b'A'
    m = _cookie_unslash_re.search(rb"\101")
    assert m is not None
    result = _cookie_unslash_replace(m)
    assert result == b"A"


def test_cookie_unslash_replace_octal_newline():
    # octal 012 = 10 = newline
    m = _cookie_unslash_re.search(rb"\012")
    assert m is not None
    result = _cookie_unslash_replace(m)
    assert result == b"\n"


# Tests for parse_cookie

def test_parse_cookie_none():
    result = parse_cookie(None)
    assert list(result.items()) == []


def test_parse_cookie_empty_string():
    result = parse_cookie("")
    assert list(result.items()) == []


def test_parse_cookie_simple():
    result = parse_cookie("name=value")
    assert result["name"] == "value"


def test_parse_cookie_multiple():
    result = parse_cookie("a=1; b=2")
    assert result["a"] == "1"
    assert result["b"] == "2"


def test_parse_cookie_quoted_value():
    result = parse_cookie('name="value"')
    assert result["name"] == "value"


def test_parse_cookie_quoted_with_octal_escape():
    # \101 in octal = 65 = 'A'
    result = parse_cookie(r'name="\101"')
    assert result["name"] == "A"


def test_parse_cookie_skips_empty_key():
    result = parse_cookie("=value")
    assert len(result) == 0


def test_parse_cookie_custom_cls():
    from werkzeug.datastructures import MultiDict
    result = parse_cookie("a=1", cls=MultiDict)
    assert isinstance(result, MultiDict)
    assert result["a"] == "1"


def test_parse_cookie_returns_multidict_by_default():
    from werkzeug.datastructures import MultiDict
    result = parse_cookie("x=1")
    assert isinstance(result, MultiDict)


def test_parse_cookie_multiple_same_key():
    result = parse_cookie("a=1; a=2")
    assert result.getlist("a") == ["1", "2"]


# Tests for is_resource_modified

def test_is_resource_modified_no_args():
    assert is_resource_modified() is True


def test_is_resource_modified_with_data():
    # data provided, no etag -> generates etag automatically
    assert is_resource_modified(data=b"hello") is True


def test_is_resource_modified_both_data_and_etag_raises():
    with pytest.raises(TypeError):
        is_resource_modified(data=b"hello", etag='"abc"')


def test_is_resource_modified_string_last_modified():
    last_modified = "Thu, 01 Jan 2015 00:00:00 GMT"
    result = is_resource_modified(last_modified=last_modified)
    assert result is True


def test_is_resource_modified_datetime_last_modified():
    last_modified = datetime(2015, 1, 1, tzinfo=timezone.utc)
    result = is_resource_modified(last_modified=last_modified)
    assert result is True


def test_is_resource_modified_not_modified_since():
    # Resource modified 2015, client cached 2020 -> not modified
    result = is_resource_modified(
        last_modified="Thu, 01 Jan 2015 00:00:00 GMT",
        http_if_modified_since="Thu, 01 Jan 2020 00:00:00 GMT",
    )
    assert result is False


def test_is_resource_modified_modified_since():
    # Resource modified 2020, client cached 2015 -> modified
    result = is_resource_modified(
        last_modified="Thu, 01 Jan 2020 00:00:00 GMT",
        http_if_modified_since="Thu, 01 Jan 2015 00:00:00 GMT",
    )
    assert result is True


def test_is_resource_modified_if_none_match_matches():
    # etag matches If-None-Match -> not modified
    result = is_resource_modified(
        etag='"abc"',
        http_if_none_match='"abc"',
    )
    assert result is False


def test_is_resource_modified_if_none_match_no_match():
    # etag does not match If-None-Match -> modified
    result = is_resource_modified(
        etag='"abc"',
        http_if_none_match='"xyz"',
    )
    assert result is True


def test_is_resource_modified_if_match_strong_present():
    # etag is strongly in If-Match -> unmodified = not True = False -> return True
    result = is_resource_modified(
        etag='"abc"',
        http_if_match='"abc"',
    )
    assert result is True


def test_is_resource_modified_if_match_not_present():
    # etag NOT in If-Match -> unmodified = not False = True -> return False
    result = is_resource_modified(
        etag='"abc"',
        http_if_match='"xyz"',
    )
    assert result is False


def test_is_resource_modified_ignore_if_range_false_with_range():
    # ignore_if_range=False, http_range provided -> IfRange computed from http_if_range (None)
    result = is_resource_modified(
        http_range="bytes=0-100",
        ignore_if_range=False,
    )
    assert isinstance(result, bool)


def test_is_resource_modified_data_generates_etag_and_if_none_match():
    # Generate etag from data and match against If-None-Match -> not modified
    from werkzeug.http import generate_etag
    data = b"test content"
    etag_str = generate_etag(data)
    result = is_resource_modified(
        data=data,
        http_if_none_match=f'"{etag_str}"',
    )
    assert result is False


def test_is_resource_modified_with_microsecond_stripped():
    # Microseconds should be stripped from last_modified
    last_modified = datetime(2015, 1, 1, 0, 0, 0, 500000, tzinfo=timezone.utc)
    if_modified_since = "Thu, 01 Jan 2015 00:00:00 GMT"
    result = is_resource_modified(
        last_modified=last_modified,
        http_if_modified_since=if_modified_since,
    )
    assert result is False
