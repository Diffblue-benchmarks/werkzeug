import pytest
from werkzeug.datastructures.etag import ETags


def test_init_default():
    etags = ETags()
    assert etags._strong == frozenset()
    assert etags._weak == frozenset()
    assert etags.star_tag is False


def test_init_with_strong_etags():
    etags = ETags(strong_etags=["abc", "def"])
    assert etags._strong == frozenset(["abc", "def"])
    assert etags._weak == frozenset()
    assert etags.star_tag is False


def test_init_with_weak_etags():
    etags = ETags(weak_etags=["weak1"])
    assert etags._weak == frozenset(["weak1"])


def test_init_star_tag_ignores_strong():
    etags = ETags(strong_etags=["abc"], star_tag=True)
    assert etags._strong == frozenset()
    assert etags.star_tag is True


def test_init_star_tag_no_strong():
    etags = ETags(star_tag=True)
    assert etags._strong == frozenset()
    assert etags.star_tag is True


def test_as_set_without_weak():
    etags = ETags(strong_etags=["abc"], weak_etags=["weak1"])
    result = etags.as_set()
    assert result == {"abc"}


def test_as_set_with_weak():
    etags = ETags(strong_etags=["abc"], weak_etags=["weak1"])
    result = etags.as_set(include_weak=True)
    assert result == {"abc", "weak1"}


def test_is_weak_true():
    etags = ETags(weak_etags=["weak1"])
    assert etags.is_weak("weak1") is True


def test_is_weak_false():
    etags = ETags(strong_etags=["abc"])
    assert etags.is_weak("abc") is False


def test_is_strong_true():
    etags = ETags(strong_etags=["abc"])
    assert etags.is_strong("abc") is True


def test_is_strong_false():
    etags = ETags(weak_etags=["abc"])
    assert etags.is_strong("abc") is False


def test_contains_weak_via_weak():
    etags = ETags(weak_etags=["weak1"])
    assert etags.contains_weak("weak1") is True


def test_contains_weak_via_strong():
    etags = ETags(strong_etags=["abc"])
    assert etags.contains_weak("abc") is True


def test_contains_weak_false():
    etags = ETags()
    assert etags.contains_weak("abc") is False


def test_contains_star_tag():
    etags = ETags(star_tag=True)
    assert etags.contains("anything") is True


def test_contains_strong():
    etags = ETags(strong_etags=["abc"])
    assert etags.contains("abc") is True


def test_contains_false():
    etags = ETags(strong_etags=["abc"])
    assert etags.contains("xyz") is False


def test_contains_raw_strong_quoted():
    etags = ETags(strong_etags=["abc"])
    assert etags.contains_raw('"abc"') is True


def test_contains_raw_weak_quoted():
    etags = ETags(weak_etags=["abc"])
    assert etags.contains_raw('W/"abc"') is True


def test_contains_raw_not_found():
    etags = ETags(strong_etags=["abc"])
    assert etags.contains_raw('"xyz"') is False


def test_contains_raw_weak_checks_strong_too():
    etags = ETags(strong_etags=["abc"])
    assert etags.contains_raw('W/"abc"') is True


def test_from_header_none():
    etags = ETags.from_header(None)
    assert etags._strong == frozenset()
    assert etags._weak == frozenset()
    assert etags.star_tag is False


def test_from_header_empty_string():
    etags = ETags.from_header("")
    assert etags._strong == frozenset()


def test_from_header_star():
    etags = ETags.from_header("*")
    assert etags.star_tag is True


def test_from_header_strong():
    etags = ETags.from_header('"abc"')
    assert "abc" in etags._strong


def test_from_header_weak():
    etags = ETags.from_header('W/"abc"')
    assert "abc" in etags._weak


def test_from_header_multiple():
    etags = ETags.from_header('"abc", "def"')
    assert etags._strong == frozenset(["abc", "def"])


def test_from_header_mixed():
    etags = ETags.from_header('"strong1", W/"weak1"')
    assert "strong1" in etags._strong
    assert "weak1" in etags._weak


def test_to_header_star():
    etags = ETags(star_tag=True)
    assert etags.to_header() == "*"


def test_to_header_strong():
    etags = ETags(strong_etags=["abc"])
    assert '"abc"' in etags.to_header()


def test_to_header_weak():
    etags = ETags(weak_etags=["abc"])
    assert 'W/"abc"' in etags.to_header()


def test_call_with_etag_in_strong():
    etags = ETags(strong_etags=["abc"])
    assert etags(etag="abc") is True


def test_call_with_etag_not_found():
    etags = ETags(strong_etags=["abc"])
    assert etags(etag="xyz") is False


def test_call_with_weak_include_weak():
    etags = ETags(weak_etags=["weak1"])
    assert etags(etag="weak1", include_weak=True) is True


def test_call_with_weak_not_included():
    etags = ETags(weak_etags=["weak1"])
    assert etags(etag="weak1", include_weak=False) is False


def test_call_with_data():
    etags = ETags(strong_etags=["abc"])
    # data-based call produces a strong etag; not in set
    assert etags(data=b"hello") is False


def test_call_no_etag_no_data():
    etags = ETags()
    with pytest.raises(TypeError):
        etags()


def test_bool_empty():
    etags = ETags()
    assert bool(etags) is False


def test_bool_star():
    etags = ETags(star_tag=True)
    assert bool(etags) is True


def test_bool_strong():
    etags = ETags(strong_etags=["abc"])
    assert bool(etags) is True


def test_bool_weak():
    etags = ETags(weak_etags=["abc"])
    assert bool(etags) is True


def test_str():
    etags = ETags(strong_etags=["abc"])
    assert str(etags) == '"abc"'


def test_len():
    etags = ETags(strong_etags=["abc", "def"])
    assert len(etags) == 2


def test_len_empty():
    etags = ETags()
    assert len(etags) == 0


def test_iter():
    etags = ETags(strong_etags=["abc", "def"])
    assert set(etags) == {"abc", "def"}


def test_contains_operator():
    etags = ETags(strong_etags=["abc"])
    assert "abc" in etags
    assert "xyz" not in etags


def test_repr():
    etags = ETags(strong_etags=["abc"])
    assert repr(etags) == "<ETags '\"abc\"'>"
