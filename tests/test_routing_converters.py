"""Tests for werkzeug.routing.converters to improve coverage."""
import uuid

import pytest

from werkzeug.routing import Map
from werkzeug.routing.converters import (
    AnyConverter,
    BaseConverter,
    FloatConverter,
    IntegerConverter,
    NumberConverter,
    UnicodeConverter,
    UUIDConverter,
    ValidationError,
)


@pytest.fixture
def url_map():
    return Map()


# ---------------------------------------------------------------------------
# BaseConverter.__init_subclass__
# ---------------------------------------------------------------------------


def test_base_converter_subclass_with_slash_in_regex_sets_part_isolating_false():
    class SlashConverter(BaseConverter):
        regex = "[^/]+/[^/]+"

    assert SlashConverter.part_isolating is False


def test_base_converter_subclass_without_slash_in_regex_sets_part_isolating_true():
    class NoSlashConverter(BaseConverter):
        regex = r"\d+"

    assert NoSlashConverter.part_isolating is True


def test_base_converter_subclass_inherits_regex_does_not_set_part_isolating():
    class InheritedConverter(BaseConverter):
        pass

    assert InheritedConverter.part_isolating is True


def test_base_converter_subclass_with_explicit_part_isolating_not_overridden():
    class ExplicitConverter(BaseConverter):
        regex = "[^/]+/[^/]+"
        part_isolating = True

    assert ExplicitConverter.part_isolating is True


# ---------------------------------------------------------------------------
# BaseConverter.__init__
# ---------------------------------------------------------------------------


def test_base_converter_init_stores_map(url_map):
    converter = BaseConverter(url_map)
    assert converter.map is url_map


# ---------------------------------------------------------------------------
# BaseConverter.to_python
# ---------------------------------------------------------------------------


def test_base_converter_to_python_returns_value(url_map):
    converter = BaseConverter(url_map)
    assert converter.to_python("hello") == "hello"


# ---------------------------------------------------------------------------
# BaseConverter.to_url
# ---------------------------------------------------------------------------


def test_base_converter_to_url_returns_quoted_string(url_map):
    converter = BaseConverter(url_map)
    assert converter.to_url("hello world") == "hello%20world"


def test_base_converter_to_url_safe_chars(url_map):
    converter = BaseConverter(url_map)
    assert converter.to_url("a/b") == "a/b"


# ---------------------------------------------------------------------------
# UnicodeConverter.__init__
# ---------------------------------------------------------------------------


def test_unicode_converter_default(url_map):
    c = UnicodeConverter(url_map)
    assert c.regex == "[^/]{1,}"


def test_unicode_converter_with_minlength(url_map):
    c = UnicodeConverter(url_map, minlength=2)
    assert c.regex == "[^/]{2,}"


def test_unicode_converter_with_maxlength(url_map):
    c = UnicodeConverter(url_map, maxlength=5)
    assert c.regex == "[^/]{1,5}"


def test_unicode_converter_with_minlength_and_maxlength(url_map):
    c = UnicodeConverter(url_map, minlength=2, maxlength=5)
    assert c.regex == "[^/]{2,5}"


def test_unicode_converter_with_length(url_map):
    c = UnicodeConverter(url_map, length=3)
    assert c.regex == "[^/]{3}"


def test_unicode_converter_map_stored(url_map):
    c = UnicodeConverter(url_map)
    assert c.map is url_map


# ---------------------------------------------------------------------------
# AnyConverter.__init__
# ---------------------------------------------------------------------------


def test_any_converter_init(url_map):
    c = AnyConverter(url_map, "a", "b", "c")
    assert c.items == {"a", "b", "c"}
    assert "a" in c.regex
    assert "b" in c.regex
    assert "c" in c.regex


def test_any_converter_regex_format(url_map):
    c = AnyConverter(url_map, "foo", "bar")
    assert c.regex.startswith("(?:")
    assert c.regex.endswith(")")


# ---------------------------------------------------------------------------
# AnyConverter.to_url
# ---------------------------------------------------------------------------


def test_any_converter_to_url_valid(url_map):
    c = AnyConverter(url_map, "foo", "bar")
    assert c.to_url("foo") == "foo"


def test_any_converter_to_url_invalid_raises(url_map):
    c = AnyConverter(url_map, "foo", "bar")
    with pytest.raises(ValueError, match="'baz' is not one of"):
        c.to_url("baz")


def test_any_converter_to_url_error_message_sorted(url_map):
    c = AnyConverter(url_map, "zebra", "apple")
    with pytest.raises(ValueError, match="'apple', 'zebra'"):
        c.to_url("missing")


# ---------------------------------------------------------------------------
# NumberConverter.__init__
# ---------------------------------------------------------------------------


def test_number_converter_init_defaults(url_map):
    c = IntegerConverter(url_map)
    assert c.fixed_digits == 0
    assert c.min is None
    assert c.max is None
    assert c.signed is False


def test_number_converter_init_with_params(url_map):
    c = IntegerConverter(url_map, fixed_digits=4, min=0, max=100, signed=False)
    assert c.fixed_digits == 4
    assert c.min == 0
    assert c.max == 100
    assert c.signed is False


def test_number_converter_init_signed_sets_regex(url_map):
    c = IntegerConverter(url_map, signed=True)
    assert c.signed is True
    assert c.regex.startswith("-?")


# ---------------------------------------------------------------------------
# NumberConverter.to_python
# ---------------------------------------------------------------------------


def test_number_converter_to_python_basic(url_map):
    c = IntegerConverter(url_map)
    assert c.to_python("42") == 42


def test_number_converter_to_python_fixed_digits_valid(url_map):
    c = IntegerConverter(url_map, fixed_digits=4)
    assert c.to_python("0042") == 42


def test_number_converter_to_python_fixed_digits_invalid(url_map):
    c = IntegerConverter(url_map, fixed_digits=4)
    with pytest.raises(ValidationError):
        c.to_python("42")


def test_number_converter_to_python_min_validation(url_map):
    c = IntegerConverter(url_map, min=10)
    with pytest.raises(ValidationError):
        c.to_python("5")


def test_number_converter_to_python_max_validation(url_map):
    c = IntegerConverter(url_map, max=10)
    with pytest.raises(ValidationError):
        c.to_python("15")


def test_number_converter_to_python_within_range(url_map):
    c = IntegerConverter(url_map, min=1, max=100)
    assert c.to_python("50") == 50


# ---------------------------------------------------------------------------
# NumberConverter.to_url
# ---------------------------------------------------------------------------


def test_number_converter_to_url_basic(url_map):
    c = IntegerConverter(url_map)
    assert c.to_url(42) == "42"


def test_number_converter_to_url_fixed_digits(url_map):
    c = IntegerConverter(url_map, fixed_digits=4)
    assert c.to_url(42) == "0042"


def test_number_converter_to_url_no_fixed_digits(url_map):
    c = IntegerConverter(url_map, fixed_digits=0)
    assert c.to_url(7) == "7"


# ---------------------------------------------------------------------------
# NumberConverter.signed_regex
# ---------------------------------------------------------------------------


def test_number_converter_signed_regex(url_map):
    c = IntegerConverter(url_map)
    assert c.signed_regex == f"-?{c.regex}"


# ---------------------------------------------------------------------------
# FloatConverter.__init__
# ---------------------------------------------------------------------------


def test_float_converter_init_defaults(url_map):
    c = FloatConverter(url_map)
    assert c.min is None
    assert c.max is None
    assert c.signed is False


def test_float_converter_init_with_params(url_map):
    c = FloatConverter(url_map, min=0.0, max=1.0, signed=False)
    assert c.min == 0.0
    assert c.max == 1.0


# ---------------------------------------------------------------------------
# FloatConverter.to_url
# ---------------------------------------------------------------------------


def test_float_converter_to_url(url_map):
    c = FloatConverter(url_map)
    result = c.to_url(3.14)
    assert result == "3.14"


def test_float_converter_to_url_strips_trailing_zeros(url_map):
    c = FloatConverter(url_map)
    result = c.to_url(1.5)
    assert result == "1.5"


# ---------------------------------------------------------------------------
# UUIDConverter.to_python
# ---------------------------------------------------------------------------


def test_uuid_converter_to_python(url_map):
    c = UUIDConverter(url_map)
    uid_str = "12345678-1234-5678-1234-567812345678"
    result = c.to_python(uid_str)
    assert isinstance(result, uuid.UUID)
    assert str(result) == uid_str


# ---------------------------------------------------------------------------
# UUIDConverter.to_url
# ---------------------------------------------------------------------------


def test_uuid_converter_to_url(url_map):
    c = UUIDConverter(url_map)
    uid = uuid.UUID("12345678-1234-5678-1234-567812345678")
    result = c.to_url(uid)
    assert result == "12345678-1234-5678-1234-567812345678"
