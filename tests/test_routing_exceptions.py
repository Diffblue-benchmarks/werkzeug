from __future__ import annotations

import pytest
from unittest.mock import MagicMock

from werkzeug.routing import Map, Rule
from werkzeug.routing.exceptions import (
    BuildError,
    DuplicateRuleError,
    NoMatch,
    RequestAliasRedirect,
    RequestPath,
    RequestRedirect,
)


def test_duplicate_rule_error_init():
    rule1 = Rule("/foo")
    rule2 = Rule("/foo")
    exc = DuplicateRuleError(rule1, rule2)
    assert exc.existing is rule1
    assert exc.duplicate is rule2


def test_duplicate_rule_error_str():
    rule1 = Rule("/foo")
    rule2 = Rule("/foo")
    exc = DuplicateRuleError(rule1, rule2)
    assert str(exc) == repr(rule1)


def test_request_redirect_init():
    exc = RequestRedirect("http://example.com/new")
    assert exc.new_url == "http://example.com/new"


def test_request_redirect_get_response():
    exc = RequestRedirect("http://example.com/new")
    response = exc.get_response()
    assert response.status_code == 308
    assert response.headers["Location"] == "http://example.com/new"


def test_request_path_init():
    exc = RequestPath("/new/path")
    assert exc.path_info == "/new/path"


def test_request_alias_redirect_init():
    values = {"key": "value"}
    endpoint = "my_endpoint"
    exc = RequestAliasRedirect(values, endpoint)
    assert exc.matched_values == values
    assert exc.endpoint == endpoint


def test_build_error_init_no_adapter():
    exc = BuildError("endpoint", {"key": "val"}, "GET")
    assert exc.endpoint == "endpoint"
    assert exc.values == {"key": "val"}
    assert exc.method == "GET"
    assert exc.adapter is None


def test_build_error_init_with_adapter():
    adapter = MagicMock()
    exc = BuildError("endpoint", {}, "POST", adapter=adapter)
    assert exc.adapter is adapter


def test_build_error_suggested_no_adapter():
    exc = BuildError("endpoint", {}, "GET")
    assert exc.suggested is None


def test_build_error_closest_rule_none_adapter():
    exc = BuildError("endpoint", {}, "GET")
    assert exc.closest_rule(None) is None


def test_build_error_closest_rule_with_adapter():
    url_map = Map([Rule("/foo", endpoint="foo"), Rule("/bar", endpoint="bar")])
    adapter = url_map.bind("example.com")
    exc = BuildError("foo", {}, "GET", adapter=adapter)
    rule = exc.closest_rule(adapter)
    assert rule is not None
    assert rule.endpoint == "foo"


def test_build_error_suggested_with_adapter():
    url_map = Map([Rule("/foo", endpoint="foo")])
    adapter = url_map.bind("example.com")
    exc = BuildError("foo", {}, "GET", adapter=adapter)
    assert exc.suggested is not None
    assert exc.suggested.endpoint == "foo"


def test_build_error_str_basic():
    exc = BuildError("myendpoint", {}, None)
    result = str(exc)
    assert "Could not build url" in result
    assert "myendpoint" in result


def test_build_error_str_with_method():
    exc = BuildError("myendpoint", {}, "GET")
    result = str(exc)
    assert "'GET'" in result


def test_build_error_str_with_values():
    exc = BuildError("myendpoint", {"foo": "bar"}, None)
    result = str(exc)
    assert "foo" in result


def test_build_error_str_suggests_different_endpoint():
    url_map = Map([Rule("/bar", endpoint="bar_endpoint", methods=["GET"])])
    adapter = url_map.bind("example.com")
    exc = BuildError("foo_endpoint", {}, "GET", adapter=adapter)
    result = str(exc)
    assert "Did you mean" in result


def test_build_error_str_suggests_wrong_method():
    url_map = Map([Rule("/foo", endpoint="foo", methods=["POST"])])
    adapter = url_map.bind("example.com")
    exc = BuildError("foo", {}, "GET", adapter=adapter)
    result = str(exc)
    assert "methods" in result.lower()


def test_build_error_str_suggests_missing_values():
    url_map = Map([Rule("/foo/<name>", endpoint="foo")])
    adapter = url_map.bind("example.com")
    exc = BuildError("foo", {}, "GET", adapter=adapter)
    result = str(exc)
    assert "values" in result.lower()


def test_no_match_init():
    exc = NoMatch({"GET", "POST"}, False)
    assert exc.have_match_for == {"GET", "POST"}
    assert exc.websocket_mismatch is False


def test_no_match_init_websocket():
    exc = NoMatch(set(), True)
    assert exc.websocket_mismatch is True
    assert exc.have_match_for == set()
