"""Tests for werkzeug.routing.map - Map and MapAdapter classes."""

from __future__ import annotations

import io
import warnings

import pytest

from werkzeug.exceptions import MethodNotAllowed
from werkzeug.exceptions import NotFound
from werkzeug.routing.exceptions import BuildError
from werkzeug.routing.exceptions import RequestRedirect
from werkzeug.routing.exceptions import WebsocketMismatch
from werkzeug.routing.map import Map
from werkzeug.routing.map import MapAdapter
from werkzeug.routing.map import _get_wsgi_string
from werkzeug.routing.rules import Rule


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def make_environ(
    path="/",
    method="GET",
    host="example.com",
    script_name="",
    query_string="",
    scheme="http",
):
    return {
        "REQUEST_METHOD": method,
        "PATH_INFO": path,
        "SCRIPT_NAME": script_name,
        "SERVER_NAME": host,
        "SERVER_PORT": "80" if scheme == "http" else "443",
        "HTTP_HOST": host,
        "wsgi.url_scheme": scheme,
        "wsgi.input": io.BytesIO(b""),
        "QUERY_STRING": query_string,
    }


# ---------------------------------------------------------------------------
# _get_wsgi_string
# ---------------------------------------------------------------------------


class TestGetWsgiString:
    def test_returns_decoded_value_when_present(self):
        env = {"PATH_INFO": "/foo"}
        result = _get_wsgi_string(env, "PATH_INFO")
        assert result == "/foo"

    def test_returns_none_when_missing(self):
        result = _get_wsgi_string({}, "PATH_INFO")
        assert result is None

    def test_returns_empty_string_for_empty_value(self):
        env = {"QUERY_STRING": ""}
        result = _get_wsgi_string(env, "QUERY_STRING")
        assert result == ""


# ---------------------------------------------------------------------------
# Map.__init__
# ---------------------------------------------------------------------------


class TestMapInit:
    def test_default_initialization(self):
        m = Map()
        assert m.strict_slashes is True
        assert m.merge_slashes is True
        assert m.redirect_defaults is True
        assert m.host_matching is False
        assert m.sort_parameters is False
        assert m.sort_key is None
        assert m.default_subdomain == ""

    def test_custom_strict_slashes(self):
        m = Map(strict_slashes=False)
        assert m.strict_slashes is False

    def test_custom_merge_slashes(self):
        m = Map(merge_slashes=False)
        assert m.merge_slashes is False

    def test_custom_redirect_defaults(self):
        m = Map(redirect_defaults=False)
        assert m.redirect_defaults is False

    def test_host_matching_disables_subdomain_matching(self):
        m = Map(host_matching=True)
        assert m.host_matching is True
        assert m.subdomain_matching is False

    def test_subdomain_matching_enabled_by_default(self):
        m = Map()
        assert m.subdomain_matching is True

    def test_subdomain_matching_can_be_disabled(self):
        m = Map(subdomain_matching=False)
        assert m.subdomain_matching is False

    def test_custom_converters(self):
        from werkzeug.routing.converters import BaseConverter

        class MyConverter(BaseConverter):
            pass

        m = Map(converters={"mytype": MyConverter})
        assert "mytype" in m.converters

    def test_rules_added_at_init(self):
        m = Map([Rule("/", endpoint="index")])
        rules = list(m.iter_rules())
        assert len(rules) == 1
        assert rules[0].endpoint == "index"

    def test_sort_parameters(self):
        m = Map(sort_parameters=True)
        assert m.sort_parameters is True

    def test_sort_key(self):
        key_fn = lambda x: x
        m = Map(sort_key=key_fn)
        assert m.sort_key is key_fn

    def test_default_subdomain(self):
        m = Map(default_subdomain="api")
        assert m.default_subdomain == "api"


# ---------------------------------------------------------------------------
# Map.merge_slashes property
# ---------------------------------------------------------------------------


class TestMapMergeSlashes:
    def test_getter(self):
        m = Map(merge_slashes=True)
        assert m.merge_slashes is True

    def test_setter(self):
        m = Map(merge_slashes=True)
        m.merge_slashes = False
        assert m.merge_slashes is False


# ---------------------------------------------------------------------------
# Map.is_endpoint_expecting
# ---------------------------------------------------------------------------


class TestMapIsEndpointExpecting:
    def test_returns_true_when_argument_expected(self):
        m = Map([Rule("/user/<int:user_id>", endpoint="user")])
        assert m.is_endpoint_expecting("user", "user_id") is True

    def test_returns_false_when_argument_not_expected(self):
        m = Map([Rule("/", endpoint="index")])
        assert m.is_endpoint_expecting("index", "user_id") is False

    def test_multiple_arguments(self):
        m = Map([Rule("/a/<x>/<y>", endpoint="xy")])
        assert m.is_endpoint_expecting("xy", "x", "y") is True

    def test_partial_arguments_false(self):
        m = Map([Rule("/a/<x>", endpoint="x_only")])
        assert m.is_endpoint_expecting("x_only", "x", "y") is False


# ---------------------------------------------------------------------------
# Map._rules property
# ---------------------------------------------------------------------------


class TestMapRulesProperty:
    def test_returns_list_of_rules(self):
        m = Map([Rule("/", endpoint="index"), Rule("/about", endpoint="about")])
        rules = m._rules
        assert isinstance(rules, list)
        assert len(rules) == 2

    def test_empty_map(self):
        m = Map()
        assert m._rules == []


# ---------------------------------------------------------------------------
# Map.iter_rules
# ---------------------------------------------------------------------------


class TestMapIterRules:
    def test_iter_all_rules(self):
        m = Map([Rule("/", endpoint="index"), Rule("/help", endpoint="help")])
        rules = list(m.iter_rules())
        endpoints = [r.endpoint for r in rules]
        assert "index" in endpoints
        assert "help" in endpoints

    def test_iter_rules_for_endpoint(self):
        m = Map([Rule("/", endpoint="index"), Rule("/help", endpoint="help")])
        rules = list(m.iter_rules("index"))
        assert len(rules) == 1
        assert rules[0].endpoint == "index"

    def test_iter_rules_returns_iterator(self):
        m = Map([Rule("/", endpoint="index")])
        result = m.iter_rules()
        assert hasattr(result, "__iter__")


# ---------------------------------------------------------------------------
# Map.add
# ---------------------------------------------------------------------------


class TestMapAdd:
    def test_add_rule(self):
        m = Map()
        rule = Rule("/new", endpoint="new")
        m.add(rule)
        endpoints = [r.endpoint for r in m.iter_rules()]
        assert "new" in endpoints

    def test_add_multiple_rules(self):
        m = Map()
        m.add(Rule("/a", endpoint="a"))
        m.add(Rule("/b", endpoint="b"))
        assert len(list(m.iter_rules())) == 2

    def test_add_sets_remap(self):
        m = Map()
        m._remap = False
        m.add(Rule("/x", endpoint="x"))
        assert m._remap is True


# ---------------------------------------------------------------------------
# Map.bind
# ---------------------------------------------------------------------------


class TestMapBind:
    def test_basic_bind(self):
        m = Map([Rule("/", endpoint="index")])
        adapter = m.bind("example.com")
        assert isinstance(adapter, MapAdapter)
        assert adapter.server_name == "example.com"

    def test_bind_with_script_name(self):
        m = Map([Rule("/", endpoint="index")])
        adapter = m.bind("example.com", script_name="/app")
        assert adapter.script_name == "/app/"

    def test_bind_with_path_info(self):
        m = Map([Rule("/", endpoint="index")])
        adapter = m.bind("example.com", path_info="/test")
        assert adapter.path_info == "/test"

    def test_bind_defaults_script_and_path(self):
        m = Map()
        adapter = m.bind("example.com")
        assert adapter.script_name == "/"
        assert adapter.path_info == "/"

    def test_bind_sets_url_scheme(self):
        m = Map()
        adapter = m.bind("example.com", url_scheme="https")
        assert adapter.url_scheme == "https"

    def test_bind_host_matching_rejects_subdomain(self):
        m = Map(host_matching=True)
        with pytest.raises(RuntimeError):
            m.bind("example.com", subdomain="api")

    def test_bind_uses_default_subdomain(self):
        m = Map(default_subdomain="api")
        adapter = m.bind("example.com")
        assert adapter.subdomain == "api"

    def test_bind_normalizes_server_name_to_lowercase(self):
        m = Map()
        adapter = m.bind("EXAMPLE.COM")
        assert adapter.server_name == "example.com"

    def test_bind_with_query_args(self):
        m = Map()
        adapter = m.bind("example.com", query_args={"key": "val"})
        assert adapter.query_args == {"key": "val"}

    def test_bind_bad_host_raises(self):
        from werkzeug.exceptions import BadHost

        m = Map()
        # A label with invalid characters for IDNA encoding triggers BadHost
        with pytest.raises(BadHost):
            m.bind("xn--invalid\x80label.com")


# ---------------------------------------------------------------------------
# Map.bind_to_environ
# ---------------------------------------------------------------------------


class TestMapBindToEnviron:
    def test_basic_bind_to_environ(self):
        m = Map([Rule("/", endpoint="index")])
        env = make_environ(path="/", host="example.com")
        adapter = m.bind_to_environ(env)
        assert isinstance(adapter, MapAdapter)

    def test_bind_to_environ_extracts_path(self):
        m = Map([Rule("/page", endpoint="page")])
        env = make_environ(path="/page", host="example.com")
        adapter = m.bind_to_environ(env)
        assert adapter.path_info == "/page"

    def test_bind_to_environ_websocket_upgrade(self):
        m = Map()
        env = make_environ(host="example.com")
        env["HTTP_CONNECTION"] = "upgrade"
        env["HTTP_UPGRADE"] = "websocket"
        adapter = m.bind_to_environ(env)
        assert adapter.url_scheme == "ws"

    def test_bind_to_environ_https_websocket_upgrade(self):
        m = Map()
        env = make_environ(host="example.com", scheme="https")
        env["SERVER_PORT"] = "443"
        env["HTTP_CONNECTION"] = "upgrade"
        env["HTTP_UPGRADE"] = "websocket"
        adapter = m.bind_to_environ(env)
        assert adapter.url_scheme == "wss"

    def test_bind_to_environ_with_subdomain_matching(self):
        m = Map(subdomain_matching=True)
        env = make_environ(host="api.example.com")
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            adapter = m.bind_to_environ(env, server_name="example.com")
        assert adapter.subdomain == "api"

    def test_bind_to_environ_subdomain_not_suffix_warns(self):
        m = Map(subdomain_matching=True)
        env = make_environ(host="other.com")
        with pytest.warns(UserWarning):
            adapter = m.bind_to_environ(env, server_name="example.com")
        assert adapter.subdomain is None or adapter.subdomain == ""

    def test_bind_to_environ_explicit_subdomain(self):
        m = Map(subdomain_matching=True)
        env = make_environ(host="example.com")
        adapter = m.bind_to_environ(env, subdomain="myapi")
        assert adapter.subdomain == "myapi"

    def test_bind_to_environ_strips_port_80(self):
        m = Map()
        env = make_environ(host="example.com")
        adapter = m.bind_to_environ(env, server_name="example.com:80")
        assert adapter.server_name == "example.com"

    def test_bind_to_environ_strips_port_443_https(self):
        m = Map()
        env = make_environ(host="example.com", scheme="https")
        env["SERVER_PORT"] = "443"
        adapter = m.bind_to_environ(env, server_name="example.com:443")
        assert adapter.server_name == "example.com"

    def test_bind_to_environ_request_object(self):
        from werkzeug.wrappers import Request

        m = Map([Rule("/", endpoint="index")])
        env = make_environ(path="/", host="example.com")
        request = Request(env)
        adapter = m.bind_to_environ(request)
        assert isinstance(adapter, MapAdapter)

    def test_bind_to_environ_query_string(self):
        m = Map()
        env = make_environ(host="example.com", query_string="a=1")
        adapter = m.bind_to_environ(env)
        assert adapter.query_args == "a=1"


# ---------------------------------------------------------------------------
# Map.update
# ---------------------------------------------------------------------------


class TestMapUpdate:
    def test_update_resets_remap_flag(self):
        m = Map([Rule("/", endpoint="index")])
        assert m._remap is True
        m.update()
        assert m._remap is False

    def test_update_is_idempotent(self):
        m = Map([Rule("/", endpoint="index")])
        m.update()
        m.update()
        assert m._remap is False


# ---------------------------------------------------------------------------
# Map.__repr__
# ---------------------------------------------------------------------------


class TestMapRepr:
    def test_repr_contains_class_name(self):
        m = Map()
        assert "Map" in repr(m)

    def test_repr_contains_rules(self):
        m = Map([Rule("/", endpoint="index")])
        r = repr(m)
        assert "index" in r


# ---------------------------------------------------------------------------
# MapAdapter.__init__
# ---------------------------------------------------------------------------


class TestMapAdapterInit:
    def test_script_name_gets_trailing_slash(self):
        m = Map()
        adapter = m.bind("example.com", script_name="/app")
        assert adapter.script_name.endswith("/")

    def test_script_name_already_has_slash(self):
        m = Map()
        adapter = m.bind("example.com", script_name="/app/")
        assert adapter.script_name == "/app/"

    def test_subdomain_default_empty_string(self):
        m = Map()
        adapter = m.bind("example.com")
        assert adapter.subdomain == ""

    def test_websocket_flag_for_ws_scheme(self):
        m = Map()
        adapter = m.bind("example.com", url_scheme="ws")
        assert adapter.websocket is True

    def test_websocket_flag_for_http_scheme(self):
        m = Map()
        adapter = m.bind("example.com", url_scheme="http")
        assert adapter.websocket is False

    def test_default_method(self):
        m = Map()
        adapter = m.bind("example.com", default_method="POST")
        assert adapter.default_method == "POST"


# ---------------------------------------------------------------------------
# MapAdapter.match
# ---------------------------------------------------------------------------


class TestMapAdapterMatch:
    def test_basic_match(self):
        m = Map([Rule("/", endpoint="index")])
        adapter = m.bind("example.com", path_info="/")
        endpoint, values = adapter.match()
        assert endpoint == "index"
        assert values == {}

    def test_match_with_variable(self):
        m = Map([Rule("/user/<int:id>", endpoint="user")])
        adapter = m.bind("example.com", path_info="/user/42")
        endpoint, values = adapter.match()
        assert endpoint == "user"
        assert values == {"id": 42}

    def test_match_not_found_raises(self):
        m = Map([Rule("/", endpoint="index")])
        adapter = m.bind("example.com", path_info="/missing")
        with pytest.raises(NotFound):
            adapter.match()

    def test_match_method_not_allowed(self):
        m = Map([Rule("/", endpoint="index", methods=["GET"])])
        adapter = m.bind("example.com", path_info="/", default_method="POST")
        with pytest.raises(MethodNotAllowed):
            adapter.match()

    def test_match_strict_slashes_redirect(self):
        m = Map([Rule("/docs/", endpoint="docs", strict_slashes=True)])
        adapter = m.bind("example.com", path_info="/docs")
        with pytest.raises(RequestRedirect):
            adapter.match()

    def test_match_return_rule(self):
        m = Map([Rule("/", endpoint="index")])
        adapter = m.bind("example.com", path_info="/")
        rule, values = adapter.match(return_rule=True)
        assert isinstance(rule, Rule)
        assert rule.endpoint == "index"

    def test_match_uses_path_info_arg(self):
        m = Map([Rule("/about", endpoint="about")])
        adapter = m.bind("example.com", path_info="/")
        endpoint, values = adapter.match("/about")
        assert endpoint == "about"

    def test_match_uses_method_arg(self):
        m = Map([Rule("/post", endpoint="post", methods=["POST"])])
        adapter = m.bind("example.com", path_info="/post", default_method="GET")
        endpoint, values = adapter.match(method="POST")
        assert endpoint == "post"

    def test_match_host_matching(self):
        m = Map([Rule("/", endpoint="index", host="example.com")], host_matching=True)
        adapter = m.bind("example.com", path_info="/")
        endpoint, values = adapter.match()
        assert endpoint == "index"

    def test_match_with_redirect_to_string(self):
        m = Map([Rule("/old", endpoint="old", redirect_to="/new")])
        adapter = m.bind("example.com", path_info="/old")
        with pytest.raises(RequestRedirect) as exc_info:
            adapter.match()
        assert "/new" in exc_info.value.new_url

    def test_match_merge_slashes_redirect(self):
        m = Map([Rule("/a/<x>", endpoint="ax")], merge_slashes=True)
        adapter = m.bind("example.com", path_info="/a//foo")
        with pytest.raises(RequestRedirect):
            adapter.match()

    def test_match_no_subdomain_no_host_matching(self):
        m = Map([Rule("/", endpoint="index")], subdomain_matching=False)
        assert m.subdomain_matching is False
        assert m.host_matching is False
        adapter = m.bind("example.com", path_info="/")
        endpoint, values = adapter.match()
        assert endpoint == "index"
        assert values == {}

    def test_match_alias_redirect(self):
        m = Map(
            [
                Rule("/canonical/<int:id>", endpoint="item"),
                Rule("/old/<int:id>", endpoint="item", alias=True),
            ]
        )
        adapter = m.bind("example.com", path_info="/old/42")
        with pytest.raises(RequestRedirect) as exc_info:
            adapter.match()
        assert "/canonical/42" in exc_info.value.new_url

    def test_match_websocket_mismatch(self):
        m = Map([Rule("/ws", endpoint="ws", websocket=True)])
        adapter = m.bind("example.com", path_info="/ws")
        with pytest.raises(WebsocketMismatch):
            adapter.match()

    def test_match_redirect_defaults(self):
        m = Map(
            [
                Rule("/home", endpoint="home", defaults={"page": 1}),
                Rule("/home/page/<int:page>", endpoint="home"),
            ]
        )
        adapter = m.bind("example.com", path_info="/home/page/1")
        with pytest.raises(RequestRedirect) as exc_info:
            adapter.match()
        assert "/home" in exc_info.value.new_url

    def test_match_redirect_to_string_with_variable(self):
        m = Map([Rule("/old/<slug>", endpoint="old", redirect_to="new/<slug>")])
        adapter = m.bind("example.com", path_info="/old/my-post")
        with pytest.raises(RequestRedirect) as exc_info:
            adapter.match()
        assert "/new/my-post" in exc_info.value.new_url

    def test_match_redirect_to_callable(self):
        def my_redirect(adapter, **values):
            return "/new/" + values["id"]

        m = Map([Rule("/old/<id>", endpoint="old", redirect_to=my_redirect)])
        adapter = m.bind("example.com", path_info="/old/42")
        with pytest.raises(RequestRedirect) as exc_info:
            adapter.match()
        assert "/new/42" in exc_info.value.new_url

    def test_match_redirect_to_with_subdomain(self):
        m = Map(
            [Rule("/old", endpoint="old", redirect_to="/new", subdomain="api")],
            subdomain_matching=True,
        )
        adapter = m.bind("example.com", path_info="/old", subdomain="api")
        with pytest.raises(RequestRedirect) as exc_info:
            adapter.match()
        assert "api.example.com" in exc_info.value.new_url
        assert "/new" in exc_info.value.new_url


# ---------------------------------------------------------------------------
# MapAdapter.test
# ---------------------------------------------------------------------------


class TestMapAdapterTest:
    def test_returns_true_for_existing_path(self):
        m = Map([Rule("/", endpoint="index")])
        adapter = m.bind("example.com", path_info="/")
        assert adapter.test("/") is True

    def test_returns_false_for_missing_path(self):
        m = Map([Rule("/", endpoint="index")])
        adapter = m.bind("example.com")
        assert adapter.test("/missing") is False

    def test_returns_true_on_redirect(self):
        m = Map([Rule("/docs/", endpoint="docs")])
        adapter = m.bind("example.com")
        assert adapter.test("/docs") is True

    def test_returns_false_on_method_not_allowed(self):
        m = Map([Rule("/", endpoint="index", methods=["GET"])])
        adapter = m.bind("example.com", default_method="DELETE")
        assert adapter.test("/") is False


# ---------------------------------------------------------------------------
# MapAdapter.allowed_methods
# ---------------------------------------------------------------------------


class TestMapAdapterAllowedMethods:
    def test_returns_allowed_methods(self):
        m = Map([Rule("/", endpoint="index", methods=["GET", "POST"])])
        adapter = m.bind("example.com")
        methods = adapter.allowed_methods("/")
        assert "GET" in methods
        assert "POST" in methods

    def test_returns_empty_for_missing_path(self):
        m = Map([Rule("/", endpoint="index")])
        adapter = m.bind("example.com")
        methods = adapter.allowed_methods("/missing")
        assert list(methods) == []


# ---------------------------------------------------------------------------
# MapAdapter.get_host
# ---------------------------------------------------------------------------


class TestMapAdapterGetHost:
    def test_no_host_matching_no_subdomain(self):
        m = Map()
        adapter = m.bind("example.com")
        assert adapter.get_host(None) == "example.com"

    def test_no_host_matching_with_subdomain(self):
        m = Map()
        adapter = m.bind("example.com")
        assert adapter.get_host("api") == "api.example.com"

    def test_host_matching_none_returns_server_name(self):
        m = Map(host_matching=True)
        adapter = m.bind("example.com")
        assert adapter.get_host(None) == "example.com"

    def test_host_matching_with_domain_part(self):
        m = Map(host_matching=True)
        adapter = m.bind("example.com")
        assert adapter.get_host("other.com") == "other.com"

    def test_empty_subdomain_returns_server_name(self):
        m = Map()
        adapter = m.bind("example.com")
        assert adapter.get_host("") == "example.com"


# ---------------------------------------------------------------------------
# MapAdapter.encode_query_args
# ---------------------------------------------------------------------------


class TestMapAdapterEncodeQueryArgs:
    def test_string_passthrough(self):
        m = Map()
        adapter = m.bind("example.com")
        assert adapter.encode_query_args("a=1&b=2") == "a=1&b=2"

    def test_dict_encoded(self):
        m = Map()
        adapter = m.bind("example.com")
        result = adapter.encode_query_args({"key": "value"})
        assert "key=value" in result


# ---------------------------------------------------------------------------
# MapAdapter.make_redirect_url
# ---------------------------------------------------------------------------


class TestMapAdapterMakeRedirectUrl:
    def test_basic_redirect_url(self):
        m = Map()
        adapter = m.bind("example.com", script_name="/", url_scheme="http")
        url = adapter.make_redirect_url("/path")
        assert url == "http://example.com/path"

    def test_with_query_args_string(self):
        m = Map()
        adapter = m.bind("example.com", url_scheme="http")
        url = adapter.make_redirect_url("/path", query_args="a=1")
        assert "a=1" in url

    def test_with_query_args_dict(self):
        m = Map()
        adapter = m.bind("example.com", url_scheme="http")
        url = adapter.make_redirect_url("/path", query_args={"x": "y"})
        assert "x=y" in url

    def test_with_script_name(self):
        m = Map()
        adapter = m.bind("example.com", script_name="/app", url_scheme="http")
        url = adapter.make_redirect_url("/page")
        assert "/app/page" in url


# ---------------------------------------------------------------------------
# MapAdapter._partial_build
# ---------------------------------------------------------------------------


class TestMapAdapterPartialBuild:
    def test_builds_path_for_endpoint(self):
        m = Map([Rule("/home", endpoint="home")])
        adapter = m.bind("example.com")
        result = adapter._partial_build("home", {}, "GET", True)
        assert result is not None
        _, path, _ = result
        assert "home" in path

    def test_returns_none_for_unknown_endpoint(self):
        m = Map([Rule("/home", endpoint="home")])
        adapter = m.bind("example.com")
        result = adapter._partial_build("unknown", {}, "GET", True)
        assert result is None

    def test_method_none_tries_default(self):
        m = Map([Rule("/item", endpoint="item")])
        adapter = m.bind("example.com")
        result = adapter._partial_build("item", {}, None, True)
        assert result is not None

    def test_host_matching_returns_rv_when_host_matches_server_name(self):
        m = Map(
            [Rule("/page", endpoint="page", host="example.com")],
            host_matching=True,
        )
        adapter = m.bind("example.com")
        result = adapter._partial_build("page", {}, "GET", True)
        assert result is not None
        host, path, websocket = result
        assert host == "example.com"
        assert "page" in path

    def test_host_matching_sets_first_match_when_host_does_not_match_server_name(self):
        m = Map(
            [Rule("/page", endpoint="page", host="other.com")],
            host_matching=True,
        )
        adapter = m.bind("example.com")
        result = adapter._partial_build("page", {}, "GET", True)
        # The host does not match the server name, so first_match is set and returned
        assert result is not None
        host, path, websocket = result
        assert host == "other.com"


# ---------------------------------------------------------------------------
# MapAdapter.build
# ---------------------------------------------------------------------------


class TestMapAdapterBuild:
    def test_basic_build(self):
        m = Map([Rule("/home", endpoint="home")])
        adapter = m.bind("example.com", url_scheme="http")
        url = adapter.build("home")
        assert url == "/home"

    def test_build_with_variable(self):
        m = Map([Rule("/user/<int:id>", endpoint="user")])
        adapter = m.bind("example.com", url_scheme="http")
        url = adapter.build("user", {"id": 5})
        assert url == "/user/5"

    def test_build_unknown_endpoint_raises(self):
        m = Map([Rule("/", endpoint="index")])
        adapter = m.bind("example.com")
        with pytest.raises(BuildError):
            adapter.build("missing")

    def test_build_force_external(self):
        m = Map([Rule("/page", endpoint="page")])
        adapter = m.bind("example.com", url_scheme="http")
        url = adapter.build("page", force_external=True)
        assert url.startswith("http://")

    def test_build_appends_unknown_as_query(self):
        m = Map([Rule("/page", endpoint="page")])
        adapter = m.bind("example.com", url_scheme="http")
        url = adapter.build("page", {"extra": "val"})
        assert "extra=val" in url

    def test_build_no_append_unknown(self):
        m = Map([Rule("/page", endpoint="page")])
        adapter = m.bind("example.com", url_scheme="http")
        url = adapter.build("page", {"extra": "val"}, append_unknown=False)
        assert "extra" not in url

    def test_build_websocket_route_is_external(self):
        m = Map([Rule("/ws", endpoint="ws", websocket=True)])
        adapter = m.bind("example.com", url_scheme="ws")
        url = adapter.build("ws")
        assert url.startswith("ws://")

    def test_build_with_none_values_ignored(self):
        m = Map([Rule("/page", endpoint="page")])
        adapter = m.bind("example.com", url_scheme="http")
        url = adapter.build("page", {"key": None})
        assert "key" not in url

    def test_build_with_multidict(self):
        from werkzeug.datastructures import MultiDict

        m = Map([Rule("/page", endpoint="page")])
        adapter = m.bind("example.com", url_scheme="http")
        values = MultiDict([("x", "1")])
        url = adapter.build("page", values)
        assert "x=1" in url


# ---------------------------------------------------------------------------
# MapAdapter.dispatch
# ---------------------------------------------------------------------------


class TestMapAdapterDispatch:
    def test_basic_dispatch(self):
        m = Map([Rule("/", endpoint="index")])
        adapter = m.bind("example.com", path_info="/")

        def view_func(endpoint, values):
            return f"called {endpoint}"

        result = adapter.dispatch(view_func)
        assert result == "called index"

    def test_dispatch_catches_redirect(self):
        m = Map([Rule("/docs/", endpoint="docs")])
        adapter = m.bind("example.com", path_info="/docs")

        def view_func(endpoint, values):
            return "called"

        result = adapter.dispatch(view_func)
        assert isinstance(result, RequestRedirect)

    def test_dispatch_catch_http_exceptions(self):
        m = Map([Rule("/", endpoint="index")])
        adapter = m.bind("example.com", path_info="/missing")

        def view_func(endpoint, values):
            return "called"

        result = adapter.dispatch(view_func, catch_http_exceptions=True)
        assert isinstance(result, NotFound)

    def test_dispatch_raises_http_exception_by_default(self):
        m = Map([Rule("/", endpoint="index")])
        adapter = m.bind("example.com", path_info="/missing")

        def view_func(endpoint, values):
            return "called"

        with pytest.raises(NotFound):
            adapter.dispatch(view_func)


# ---------------------------------------------------------------------------
# MapAdapter.get_default_redirect
# ---------------------------------------------------------------------------


class TestMapAdapterGetDefaultRedirect:
    def test_no_redirect_when_no_defaults(self):
        m = Map([Rule("/", endpoint="index")])
        adapter = m.bind("example.com")
        rule = list(m.iter_rules("index"))[0]
        result = adapter.get_default_redirect(rule, "GET", {}, {})
        assert result is None

    def test_redirect_when_defaults_available(self):
        m = Map(
            [
                Rule("/en/", endpoint="page", defaults={"lang": "en"}),
                Rule("/<lang>/", endpoint="page"),
            ]
        )
        adapter = m.bind("example.com", url_scheme="http")
        rules = list(m.iter_rules("page"))
        rule_with_defaults = next(r for r in rules if r.defaults)
        other_rule = next(r for r in rules if not r.defaults)
        result = adapter.get_default_redirect(other_rule, "GET", {"lang": "en"}, {})
        assert result is not None


# ---------------------------------------------------------------------------
# MapAdapter.make_alias_redirect_url
# ---------------------------------------------------------------------------


class TestMapAdapterMakeAliasRedirectUrl:
    def test_alias_redirect_url(self):
        m = Map(
            [
                Rule("/en/", endpoint="page", defaults={"lang": "en"}),
                Rule("/<lang>/", endpoint="page"),
            ]
        )
        adapter = m.bind("example.com", url_scheme="http")
        rules = list(m.iter_rules("page"))
        other_rule = next(r for r in rules if not r.defaults)
        url = adapter.make_alias_redirect_url(
            "|/de/", "page", {"lang": "de"}, "GET", {}
        )
        assert "de" in url
