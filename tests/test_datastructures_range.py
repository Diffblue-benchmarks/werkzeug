"""Tests for werkzeug.datastructures.range module."""
from __future__ import annotations

from datetime import datetime, timezone

import pytest

from werkzeug.datastructures.range import ContentRange, IfRange, Range


class TestIfRange:
    def test_init_default(self):
        ir = IfRange()
        assert ir.etag is None
        assert ir.date is None

    def test_init_with_etag(self):
        ir = IfRange(etag="abc123")
        assert ir.etag == "abc123"
        assert ir.date is None

    def test_init_with_date(self):
        dt = datetime(2023, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
        ir = IfRange(date=dt)
        assert ir.etag is None
        assert ir.date == dt

    def test_from_header_none(self):
        ir = IfRange.from_header(None)
        assert ir.etag is None
        assert ir.date is None

    def test_from_header_empty(self):
        ir = IfRange.from_header("")
        assert ir.etag is None
        assert ir.date is None

    def test_from_header_date(self):
        ir = IfRange.from_header("Sun, 01 Jan 2023 12:00:00 GMT")
        assert ir.date is not None
        assert ir.etag is None

    def test_from_header_strong_etag(self):
        ir = IfRange.from_header('"abc123"')
        assert ir.etag == "abc123"
        assert ir.date is None

    def test_from_header_weak_etag(self):
        ir = IfRange.from_header('W/"abc123"')
        assert ir.etag is None
        assert ir.date is None

    def test_to_header_empty(self):
        ir = IfRange()
        assert ir.to_header() == ""

    def test_to_header_with_date(self):
        dt = datetime(2023, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
        ir = IfRange(date=dt)
        header = ir.to_header()
        assert "2023" in header or "Jan" in header

    def test_to_header_with_etag(self):
        ir = IfRange(etag="abc123")
        assert ir.to_header() == '"abc123"'

    def test_str(self):
        ir = IfRange(etag="abc123")
        assert str(ir) == '"abc123"'

    def test_repr(self):
        ir = IfRange(etag="abc123")
        assert "IfRange" in repr(ir)
        assert '"abc123"' in repr(ir)


class TestRange:
    def test_init_basic(self):
        r = Range("bytes", [(0, 100)])
        assert r.units == "bytes"
        assert r.ranges == [(0, 100)]

    def test_init_multiple_ranges(self):
        r = Range("bytes", [(0, 100), (200, 300)])
        assert len(r.ranges) == 2

    def test_init_invalid_range_start_equals_end(self):
        with pytest.raises(ValueError):
            Range("bytes", [(100, 100)])

    def test_init_invalid_range_start_gt_end(self):
        with pytest.raises(ValueError):
            Range("bytes", [(200, 100)])

    def test_range_for_length_not_bytes(self):
        r = Range("items", [(0, 10)])
        assert r.range_for_length(100) is None

    def test_range_for_length_no_length(self):
        r = Range("bytes", [(0, 10)])
        assert r.range_for_length(None) is None

    def test_range_for_length_multiple_ranges(self):
        r = Range("bytes", [(0, 10), (20, 30)])
        assert r.range_for_length(100) is None

    def test_range_for_length_satisfiable(self):
        r = Range("bytes", [(0, 100)])
        result = r.range_for_length(200)
        assert result == (0, 100)

    def test_range_for_length_end_none(self):
        r = Range("bytes", [(50, None)])
        result = r.range_for_length(200)
        assert result is not None
        assert result[0] == 50

    def test_range_for_length_negative_start(self):
        r = Range("bytes", [(-50, None)])
        result = r.range_for_length(200)
        assert result is not None
        assert result[0] == 150

    def test_range_for_length_not_satisfiable(self):
        r = Range("bytes", [(500, 600)])
        assert r.range_for_length(100) is None

    def test_make_content_range_satisfiable(self):
        r = Range("bytes", [(0, 100)])
        cr = r.make_content_range(200)
        assert cr is not None
        assert isinstance(cr, ContentRange)

    def test_make_content_range_not_satisfiable(self):
        r = Range("bytes", [(500, 600)])
        assert r.make_content_range(100) is None

    def test_from_header_none(self):
        assert Range.from_header(None) is None

    def test_from_header_empty(self):
        assert Range.from_header("") is None

    def test_from_header_no_equals(self):
        assert Range.from_header("bytes0-100") is None

    def test_from_header_basic(self):
        r = Range.from_header("bytes=0-99")
        assert r is not None
        assert r.units == "bytes"
        assert r.ranges == [(0, 100)]

    def test_from_header_multiple_ranges(self):
        r = Range.from_header("bytes=0-99,200-299")
        assert r is not None
        assert len(r.ranges) == 2

    def test_from_header_suffix_range(self):
        r = Range.from_header("bytes=-500")
        assert r is not None

    def test_from_header_open_end(self):
        r = Range.from_header("bytes=500-")
        assert r is not None

    def test_from_header_invalid_no_dash(self):
        assert Range.from_header("bytes=100") is None

    def test_from_header_invalid_begin_nonnumeric(self):
        assert Range.from_header("bytes=abc-100") is None

    def test_from_header_invalid_end_nonnumeric(self):
        assert Range.from_header("bytes=0-abc") is None

    def test_from_header_begin_ge_end(self):
        assert Range.from_header("bytes=100-99") is None

    def test_from_header_overlapping(self):
        assert Range.from_header("bytes=200-299,0-99") is None

    def test_from_header_two_suffix_ranges(self):
        assert Range.from_header("bytes=-100,-200") is None

    def test_to_header_with_end(self):
        r = Range("bytes", [(0, 100)])
        assert r.to_header() == "bytes=0-99"

    def test_to_header_without_end(self):
        r = Range("bytes", [(500, None)])
        assert r.to_header() == "bytes=500-"

    def test_to_header_negative_start(self):
        r = Range("bytes", [(-500, None)])
        assert r.to_header() == "bytes=-500"

    def test_to_header_multiple(self):
        r = Range("bytes", [(0, 100), (200, 300)])
        assert r.to_header() == "bytes=0-99,200-299"

    def test_to_content_range_header_satisfiable(self):
        r = Range("bytes", [(0, 100)])
        result = r.to_content_range_header(200)
        assert result == "bytes 0-99/200"

    def test_to_content_range_header_not_satisfiable(self):
        r = Range("bytes", [(500, 600)])
        assert r.to_content_range_header(100) is None

    def test_str(self):
        r = Range("bytes", [(0, 100)])
        assert str(r) == "bytes=0-99"

    def test_repr(self):
        r = Range("bytes", [(0, 100)])
        assert "Range" in repr(r)
        assert "bytes=0-99" in repr(r)


class TestContentRange:
    def test_init_basic(self):
        cr = ContentRange("bytes", 0, 100, 200)
        assert cr.units == "bytes"
        assert cr.start == 0
        assert cr.stop == 100
        assert cr.length == 200

    def test_init_none_range(self):
        cr = ContentRange("bytes", None, None, 200)
        assert cr.start is None
        assert cr.stop is None

    def test_set(self):
        cr = ContentRange("bytes", 0, 100, 200)
        cr.set(0, 50, 200)
        assert cr.start == 0
        assert cr.stop == 50

    def test_set_with_on_update(self):
        calls = []
        cr = ContentRange("bytes", 0, 100, 200)
        cr._on_update = lambda c: calls.append(c)
        cr.set(0, 50, 200)
        assert len(calls) == 1

    def test_unset(self):
        cr = ContentRange("bytes", 0, 100, 200)
        cr.unset()
        assert cr.units is None

    def test_from_header_none(self):
        assert ContentRange.from_header(None) is None

    def test_from_header_empty(self):
        assert ContentRange.from_header("") is None

    def test_from_header_missing_slash(self):
        assert ContentRange.from_header("bytes 0-99") is None

    def test_from_header_basic(self):
        cr = ContentRange.from_header("bytes 0-99/200")
        assert cr is not None
        assert cr.units == "bytes"
        assert cr.start == 0
        assert cr.stop == 100
        assert cr.length == 200

    def test_from_header_unknown_length(self):
        cr = ContentRange.from_header("bytes 0-99/*")
        assert cr is not None
        assert cr.length is None

    def test_from_header_unset_range(self):
        cr = ContentRange.from_header("bytes */200")
        assert cr is not None
        assert cr.start is None
        assert cr.stop is None
        assert cr.length == 200

    def test_from_header_invalid_length(self):
        assert ContentRange.from_header("bytes 0-99/abc") is None

    def test_from_header_no_range_dash(self):
        assert ContentRange.from_header("bytes 099/200") is None

    def test_from_header_invalid_start(self):
        assert ContentRange.from_header("bytes abc-99/200") is None

    def test_from_header_invalid_stop(self):
        assert ContentRange.from_header("bytes 0-abc/200") is None

    def test_from_header_invalid_range_values(self):
        assert ContentRange.from_header("bytes 100-99/200") is None

    def test_to_header_unset(self):
        cr = ContentRange("bytes", 0, 100, 200)
        cr.unset()
        assert cr.to_header() == ""

    def test_to_header_with_range(self):
        cr = ContentRange("bytes", 0, 100, 200)
        assert cr.to_header() == "bytes 0-99/200"

    def test_to_header_unknown_length(self):
        cr = ContentRange("bytes", 0, 100, None)
        assert cr.to_header() == "bytes 0-99/*"

    def test_to_header_star_range(self):
        cr = ContentRange("bytes", None, None, 200)
        assert cr.to_header() == "bytes */200"

    def test_bool_truthy(self):
        cr = ContentRange("bytes", 0, 100, 200)
        assert bool(cr) is True

    def test_bool_falsy(self):
        cr = ContentRange("bytes", 0, 100, 200)
        cr.unset()
        assert bool(cr) is False

    def test_str(self):
        cr = ContentRange("bytes", 0, 100, 200)
        assert str(cr) == "bytes 0-99/200"

    def test_repr(self):
        cr = ContentRange("bytes", 0, 100, 200)
        assert "ContentRange" in repr(cr)

    def test_callback_property_get_on_class(self):
        prop = ContentRange.__dict__["units"]
        assert prop is ContentRange.units  # type: ignore[comparison-overlap]

    def test_callback_property_set_triggers_update(self):
        calls = []
        cr = ContentRange("bytes", 0, 100, 200)
        cr._on_update = lambda c: calls.append(c)
        cr.units = "items"
        assert len(calls) == 1
        assert cr.units == "items"
