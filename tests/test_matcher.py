"""Tests for werkzeug.routing.matcher.StateMachineMatcher."""
from __future__ import annotations

import pytest

from werkzeug.routing import Map
from werkzeug.routing import Rule
from werkzeug.routing.exceptions import DuplicateRuleError
from werkzeug.routing.exceptions import NoMatch
from werkzeug.routing.exceptions import RequestAliasRedirect
from werkzeug.routing.exceptions import RequestPath
from werkzeug.routing.matcher import StateMachineMatcher


def make_matcher(rules, merge_slashes=True, host_matching=False):
    """Helper: create a Map with the given rules and return the internal matcher."""
    m = Map(rules, merge_slashes=merge_slashes, host_matching=host_matching)
    m.update()
    return m._matcher


def do_match(matcher, path, method="GET", domain="", websocket=False):
    """Helper: call matcher.match with the given domain/path/method/websocket."""
    return matcher.match(domain, path, method, websocket)


# ---------------------------------------------------------------------------
# __init__
# ---------------------------------------------------------------------------


def test_init_sets_merge_slashes_true():
    matcher = StateMachineMatcher(merge_slashes=True)
    assert matcher.merge_slashes is True


def test_init_sets_merge_slashes_false():
    matcher = StateMachineMatcher(merge_slashes=False)
    assert matcher.merge_slashes is False


def test_init_creates_root_state():
    matcher = StateMachineMatcher(merge_slashes=True)
    assert matcher._root is not None


# ---------------------------------------------------------------------------
# add / static routes
# ---------------------------------------------------------------------------


def test_add_static_rule_and_match():
    matcher = make_matcher([Rule("/", endpoint="index")])
    rule, values = do_match(matcher, "/")
    assert rule.endpoint == "index"
    assert values == {}


def test_add_multiple_static_rules():
    matcher = make_matcher(
        [
            Rule("/", endpoint="index"),
            Rule("/about", endpoint="about"),
        ]
    )
    rule, _ = do_match(matcher, "/about")
    assert rule.endpoint == "about"


def test_add_duplicate_rule_raises():
    m = Map()
    m.add(Rule("/foo", endpoint="foo"))
    with pytest.raises(DuplicateRuleError):
        m.add(Rule("/foo", endpoint="foo2"))


# ---------------------------------------------------------------------------
# update (sorting dynamic parts by weight)
# ---------------------------------------------------------------------------


def test_update_runs_without_error():
    matcher = make_matcher([Rule("/a", endpoint="a"), Rule("/b", endpoint="b")])
    # update is already called by make_matcher; calling again should be fine
    matcher.update()


def test_update_sorts_dynamic_transitions():
    matcher = make_matcher(
        [
            Rule("/user/<int:id>", endpoint="user_by_id"),
            Rule("/user/<name>", endpoint="user_by_name"),
        ]
    )
    rule, values = do_match(matcher, "/user/42")
    # int converter is more specific and should win
    assert rule.endpoint == "user_by_id"
    assert values["id"] == 42


# ---------------------------------------------------------------------------
# match – basic cases
# ---------------------------------------------------------------------------


def test_match_no_match_raises_no_match():
    matcher = make_matcher([Rule("/", endpoint="index")])
    with pytest.raises(NoMatch):
        do_match(matcher, "/notfound")


def test_match_method_not_allowed_tracks_methods():
    matcher = make_matcher([Rule("/submit", endpoint="submit", methods=["POST"])])
    with pytest.raises(NoMatch) as exc_info:
        do_match(matcher, "/submit", method="GET")
    assert "POST" in exc_info.value.have_match_for


def test_match_websocket_mismatch():
    matcher = make_matcher([Rule("/ws", endpoint="ws", websocket=True)])
    with pytest.raises(NoMatch) as exc_info:
        do_match(matcher, "/ws", websocket=False)
    assert exc_info.value.websocket_mismatch is True


def test_match_websocket_rule_matches():
    matcher = make_matcher([Rule("/ws", endpoint="ws", websocket=True)])
    rule, values = do_match(matcher, "/ws", websocket=True)
    assert rule.endpoint == "ws"


# ---------------------------------------------------------------------------
# match – dynamic routes
# ---------------------------------------------------------------------------


def test_match_dynamic_string_converter():
    matcher = make_matcher([Rule("/user/<name>", endpoint="user")])
    rule, values = do_match(matcher, "/user/alice")
    assert rule.endpoint == "user"
    assert values["name"] == "alice"


def test_match_dynamic_int_converter():
    matcher = make_matcher([Rule("/item/<int:id>", endpoint="item")])
    rule, values = do_match(matcher, "/item/99")
    assert rule.endpoint == "item"
    assert values["id"] == 99


def test_match_dynamic_int_converter_invalid_raises_no_match():
    matcher = make_matcher([Rule("/item/<int:id>", endpoint="item")])
    with pytest.raises(NoMatch):
        do_match(matcher, "/item/notanint")


def test_match_path_converter():
    matcher = make_matcher([Rule("/files/<path:filename>", endpoint="files")])
    rule, values = do_match(matcher, "/files/a/b/c.txt")
    assert rule.endpoint == "files"
    assert values["filename"] == "a/b/c.txt"


# ---------------------------------------------------------------------------
# match – strict slashes / trailing slash redirect
# ---------------------------------------------------------------------------


def test_match_strict_slashes_raises_request_path():
    matcher = make_matcher([Rule("/folder/", endpoint="folder", strict_slashes=True)])
    with pytest.raises(RequestPath) as exc_info:
        do_match(matcher, "/folder")
    assert exc_info.value.path_info == "/folder/"


def test_match_no_strict_slashes_matches_without_slash():
    matcher = make_matcher(
        [Rule("/folder/", endpoint="folder", strict_slashes=False)]
    )
    rule, _ = do_match(matcher, "/folder")
    assert rule.endpoint == "folder"


# ---------------------------------------------------------------------------
# match – merge slashes
# ---------------------------------------------------------------------------


def test_match_merge_slashes_redirects():
    matcher = make_matcher([Rule("/a/b", endpoint="ab")], merge_slashes=True)
    with pytest.raises(RequestPath) as exc_info:
        do_match(matcher, "/a//b")
    assert exc_info.value.path_info == "/a/b"


def test_match_no_merge_slashes_raises_no_match():
    matcher = make_matcher(
        [Rule("/a/b", endpoint="ab")], merge_slashes=False
    )
    with pytest.raises(NoMatch):
        do_match(matcher, "/a//b")


# ---------------------------------------------------------------------------
# match – defaults and alias redirect
# ---------------------------------------------------------------------------


def test_match_defaults_included_in_result():
    matcher = make_matcher(
        [
            Rule("/all/", defaults={"page": 1}, endpoint="all_entries"),
            Rule("/all/page/<int:page>", endpoint="all_entries"),
        ]
    )
    rule, values = do_match(matcher, "/all/")
    assert values.get("page") == 1


def test_match_alias_raises_request_alias_redirect():
    # A rule with alias=True causes RequestAliasRedirect when matched
    # and rule.map.redirect_defaults is True.
    m = Map(
        [
            Rule("/canonical/<int:id>", endpoint="ep"),
            Rule("/alias/<int:id>", endpoint="ep", alias=True),
        ],
        redirect_defaults=True,
    )
    m.update()
    matcher = m._matcher
    with pytest.raises(RequestAliasRedirect):
        do_match(matcher, "/alias/5")


# ---------------------------------------------------------------------------
# match – multiple methods
# ---------------------------------------------------------------------------


def test_match_allows_multiple_methods():
    matcher = make_matcher(
        [Rule("/resource", endpoint="resource", methods=["GET", "POST"])]
    )
    rule_get, _ = do_match(matcher, "/resource", method="GET")
    rule_post, _ = do_match(matcher, "/resource", method="POST")
    assert rule_get.endpoint == "resource"
    assert rule_post.endpoint == "resource"


# ---------------------------------------------------------------------------
# match – trailing slash with non-strict rule (parts == [""])
# ---------------------------------------------------------------------------


def test_match_trailing_slash_non_strict():
    matcher = make_matcher(
        [Rule("/items", endpoint="items", strict_slashes=False)]
    )
    rule, _ = do_match(matcher, "/items/")
    assert rule.endpoint == "items"


# ---------------------------------------------------------------------------
# match – suffixed path converter (lines 141-143)
# ---------------------------------------------------------------------------


def test_match_path_converter_with_trailing_slash():
    # Rule with path converter ending in /; accessing with trailing slash triggers
    # the suffixed branch (lines 141-143) where suffix=="/" → remaining=[""]
    matcher = make_matcher([Rule("/<path:filename>/", endpoint="files")])
    rule, values = do_match(matcher, "/foo/bar/")
    assert rule.endpoint == "files"
    assert values["filename"] == "foo/bar"


def test_match_path_converter_without_trailing_slash_redirects():
    # Same rule accessed without trailing slash should raise RequestPath
    matcher = make_matcher([Rule("/<path:filename>/", endpoint="files")])
    with pytest.raises(RequestPath) as exc_info:
        do_match(matcher, "/foo/bar")
    assert exc_info.value.path_info == "/foo/bar/"


# ---------------------------------------------------------------------------
# match – trailing slash strict_slashes=True skips rule (line 164)
# ---------------------------------------------------------------------------


def test_match_trailing_slash_strict_slashes_skipped():
    # A rule with strict_slashes=True (default) should NOT match when URL has
    # trailing slash that isn't part of the rule (triggers `continue` at line 164)
    matcher = make_matcher([Rule("/items", endpoint="items", strict_slashes=True)])
    with pytest.raises(NoMatch):
        do_match(matcher, "/items/")


# ---------------------------------------------------------------------------
# match – trailing slash block: method not allowed (line 166)
# ---------------------------------------------------------------------------


def test_match_trailing_slash_method_not_allowed():
    # Rule with non-strict slashes but restricted methods; accessing with trailing
    # slash and wrong method triggers have_match_for.update (line 166)
    matcher = make_matcher(
        [Rule("/submit", endpoint="submit", methods=["POST"], strict_slashes=False)]
    )
    with pytest.raises(NoMatch) as exc_info:
        do_match(matcher, "/submit/", method="GET")
    assert "POST" in exc_info.value.have_match_for


# ---------------------------------------------------------------------------
# match – trailing slash block: websocket mismatch (line 168)
# ---------------------------------------------------------------------------


def test_match_trailing_slash_websocket_mismatch():
    # Rule with non-strict slashes and websocket=True; accessing with trailing
    # slash as HTTP triggers websocket_mismatch=True (line 168)
    matcher = make_matcher(
        [Rule("/ws", endpoint="ws", websocket=True, strict_slashes=False)]
    )
    with pytest.raises(NoMatch) as exc_info:
        do_match(matcher, "/ws/", websocket=False)
    assert exc_info.value.websocket_mismatch is True


# ---------------------------------------------------------------------------
# match – merge_slashes retry raises SlashRequired (lines 184-185)
# ---------------------------------------------------------------------------


def test_match_merge_slashes_retry_raises_request_path_with_slash():
    # With merge_slashes=True and a double-slash URL, after merging the
    # normalized path triggers SlashRequired (lines 184-185) → RequestPath
    matcher = make_matcher(
        [Rule("/a/b/", endpoint="ab", strict_slashes=True)], merge_slashes=True
    )
    with pytest.raises(RequestPath) as exc_info:
        do_match(matcher, "/a//b")
    assert exc_info.value.path_info == "/a/b/"


# ---------------------------------------------------------------------------
# match – ValidationError from to_python raises NoMatch (lines 197-198)
# ---------------------------------------------------------------------------


def test_match_converter_to_python_validation_error_raises_no_match():
    # IntegerConverter with min enforces validation in to_python; a value that
    # matches the regex but falls below min raises ValidationError → NoMatch
    matcher = make_matcher([Rule("/count/<int(min=10):n>", endpoint="count")])
    with pytest.raises(NoMatch):
        do_match(matcher, "/count/5")
