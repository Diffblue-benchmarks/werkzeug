import pytest
import warnings
import werkzeug.datastructures


def test_getattr_charset_accept_returns_class():
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        cls = werkzeug.datastructures.CharsetAccept
        assert len(w) == 1
        assert issubclass(w[0].category, DeprecationWarning)
        assert "CharsetAccept" in str(w[0].message)
    from werkzeug.datastructures.accept import _CharsetAccept
    assert cls is _CharsetAccept


def test_getattr_unknown_attribute_raises():
    with pytest.raises(AttributeError):
        _ = werkzeug.datastructures.NonExistentAttribute
