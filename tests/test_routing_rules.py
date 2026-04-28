from __future__ import annotations

import ast
import pytest

from werkzeug.routing import Map, Rule
from werkzeug.routing.rules import (
    EndpointPrefix,
    RuleFactory,
    RuleTemplate,
    RuleTemplateFactory,
    Subdomain,
    Submount,
    _find,
    _prefix_names,
    _pythonize,
    parse_converter_args,
)


# --- _find ---

def test_find_target_present():
    assert _find("hello world", "world", 0) == 6


def test_find_target_after_pos():
    assert _find("hello world", "o", 5) == 7


def test_find_target_not_found():
    assert _find("hello world", "xyz", 0) == len("hello world")


def test_find_target_not_found_after_pos():
    assert _find("hello", "e", 3) == len("hello")


# --- _pythonize ---

def test_pythonize_none():
    assert _pythonize("None") is None


def test_pythonize_true():
    assert _pythonize("True") is True


def test_pythonize_false():
    assert _pythonize("False") is False


def test_pythonize_int():
    assert _pythonize("42") == 42
    assert isinstance(_pythonize("42"), int)


def test_pythonize_float():
    assert _pythonize("3.14") == pytest.approx(3.14)
    assert isinstance(_pythonize("3.14"), float)


def test_pythonize_double_quoted_string():
    assert _pythonize('"hello"') == "hello"


def test_pythonize_single_quoted_string():
    assert _pythonize("'world'") == "world"


def test_pythonize_plain_string():
    assert _pythonize("myvalue") == "myvalue"


# --- parse_converter_args ---

def test_parse_converter_args_empty():
    args, kwargs = parse_converter_args("")
    assert args == ()
    assert kwargs == {}


def test_parse_converter_args_single_int():
    args, kwargs = parse_converter_args("5")
    assert args == (5,)
    assert kwargs == {}


def test_parse_converter_args_kwarg():
    args, kwargs = parse_converter_args("length=3")
    assert args == ()
    assert kwargs == {"length": 3}


def test_parse_converter_args_mixed():
    args, kwargs = parse_converter_args("5, name='foo'")
    assert args == (5,)
    assert kwargs == {"name": "foo"}


def test_parse_converter_args_multiple_positional():
    args, kwargs = parse_converter_args("1, 2, 3")
    assert args == (1, 2, 3)
    assert kwargs == {}


def test_parse_converter_args_invalid_raises():
    # A string where after a valid match, extra invalid content remains
    with pytest.raises(ValueError, match="Cannot parse converter argument"):
        parse_converter_args("5 bad")


# --- RuleFactory ---

def test_rule_factory_get_rules_raises():
    factory = RuleFactory()
    m = Map()
    with pytest.raises(NotImplementedError):
        list(factory.get_rules(m))


# --- Subdomain ---

def test_subdomain_init():
    rules = [Rule("/", endpoint="index")]
    sd = Subdomain("en", rules)
    assert sd.subdomain == "en"
    assert sd.rules is rules


def test_subdomain_get_rules():
    m = Map([
        Subdomain("en", [
            Rule("/", endpoint="index"),
        ])
    ])
    rules = list(m.iter_rules())
    assert len(rules) == 1
    assert rules[0].subdomain == "en"
    assert rules[0].endpoint == "index"


# --- Submount ---

def test_submount_init():
    rules = [Rule("/entry", endpoint="entry")]
    sm = Submount("/blog", rules)
    assert sm.path == "/blog"
    assert sm.rules is rules


def test_submount_init_strips_trailing_slash():
    sm = Submount("/blog/", [])
    assert sm.path == "/blog"


def test_submount_get_rules():
    m = Map([
        Submount("/blog", [
            Rule("/", endpoint="blog_index"),
            Rule("/entry", endpoint="blog_entry"),
        ])
    ])
    rules = {r.rule: r for r in m.iter_rules()}
    assert "/blog/" in rules
    assert "/blog/entry" in rules


# --- EndpointPrefix ---

def test_endpoint_prefix_init():
    rules = [Rule("/", endpoint="index")]
    ep = EndpointPrefix("blog/", rules)
    assert ep.prefix == "blog/"
    assert ep.rules is rules


def test_endpoint_prefix_get_rules():
    m = Map([
        EndpointPrefix("admin/", [
            Rule("/", endpoint="index"),
            Rule("/users", endpoint="users"),
        ])
    ])
    endpoints = {r.endpoint for r in m.iter_rules()}
    assert "admin/index" in endpoints
    assert "admin/users" in endpoints


# --- RuleTemplate ---

def test_rule_template_init():
    rules = [Rule("/$name/", endpoint="$name.list")]
    rt = RuleTemplate(rules)
    assert len(rt.rules) == 1


def test_rule_template_call_returns_factory():
    resource = RuleTemplate([
        Rule("/$name/", endpoint="$name.list"),
        Rule("/$name/<int:id>", endpoint="$name.show"),
    ])
    factory = resource(name="user")
    assert isinstance(factory, RuleTemplateFactory)


# --- RuleTemplateFactory ---

def test_rule_template_factory_init():
    rules = [Rule("/user/", endpoint="user.list")]
    context = {"name": "user"}
    rtf = RuleTemplateFactory(rules, context)
    assert rtf.rules is rules
    assert rtf.context == context


def test_rule_template_factory_get_rules():
    resource = RuleTemplate([
        Rule("/$name/", endpoint="$name.list"),
        Rule("/$name/<int:id>", endpoint="$name.show"),
    ])
    m = Map([resource(name="user"), resource(name="page")])
    rules = {r.rule: r for r in m.iter_rules()}
    assert "/user/" in rules
    assert "/user/<int:id>" in rules
    assert "/page/" in rules
    assert rules["/user/"].endpoint == "user.list"
    assert rules["/user/<int:id>"].endpoint == "user.show"


def test_rule_template_factory_get_rules_with_subdomain():
    resource = RuleTemplate([
        Rule("/$name/", endpoint="$name.list", subdomain="$sub"),
    ])
    m = Map([resource(name="user", sub="api")], subdomain_matching=True)
    rules = list(m.iter_rules())
    assert rules[0].subdomain == "api"


def test_rule_template_factory_get_rules_with_defaults():
    resource = RuleTemplate([
        Rule("/$name/", endpoint="$name.list", defaults={"page": "$val"}),
    ])
    m = Map([resource(name="user", val="1")])
    rules = list(m.iter_rules())
    assert rules[0].defaults["page"] == "1"


# --- _prefix_names ---

def test_prefix_names_expr():
    result = _prefix_names("x + y", ast.BinOp)
    assert isinstance(result, ast.BinOp)


def test_prefix_names_wrong_type_raises():
    with pytest.raises(TypeError):
        _prefix_names("x = 1", ast.BinOp)


def test_prefix_names_name_prefixed():
    result = _prefix_names("foo", ast.Name)
    assert result.id == ".foo"


# --- Rule.__init__ ---

def test_rule_init_basic():
    r = Rule("/path")
    assert r.rule == "/path"
    assert r.is_leaf is True
    assert r.is_branch is False


def test_rule_init_branch():
    r = Rule("/path/")
    assert r.is_leaf is False
    assert r.is_branch is True


def test_rule_init_no_leading_slash_raises():
    with pytest.raises(ValueError, match="must start with a slash"):
        Rule("no-slash")


def test_rule_init_methods_uppercase():
    r = Rule("/path", methods=["get", "post"])
    assert "GET" in r.methods
    assert "POST" in r.methods


def test_rule_init_get_adds_head():
    r = Rule("/path", methods=["GET"])
    assert "HEAD" in r.methods


def test_rule_init_methods_string_raises():
    with pytest.raises(TypeError, match="should be a list"):
        Rule("/path", methods="GET")


def test_rule_init_websocket_invalid_methods_raises():
    with pytest.raises(ValueError, match="WebSocket"):
        Rule("/path", methods=["GET", "POST"], websocket=True)


def test_rule_init_websocket_valid():
    r = Rule("/path", methods=["GET"], websocket=True)
    assert r.websocket is True


def test_rule_init_defaults():
    r = Rule("/all/", defaults={"page": 1}, endpoint="all_entries")
    assert r.defaults == {"page": 1}
    assert "page" in r.arguments


def test_rule_init_no_methods():
    r = Rule("/path")
    assert r.methods is None


# --- Rule.empty ---

def test_rule_empty_returns_unbound_copy():
    r = Rule("/foo", endpoint="foo_ep")
    copy = r.empty()
    assert copy.rule == "/foo"
    assert copy.endpoint == "foo_ep"
    assert copy.map is None


# --- Rule.get_empty_kwargs ---

def test_rule_get_empty_kwargs():
    r = Rule("/foo", endpoint="ep", methods=["GET"], defaults={"x": 1})
    kwargs = r.get_empty_kwargs()
    assert kwargs["endpoint"] == "ep"
    assert kwargs["defaults"] == {"x": 1}
    assert "GET" in kwargs["methods"]


def test_rule_get_empty_kwargs_no_defaults():
    r = Rule("/foo", endpoint="ep")
    kwargs = r.get_empty_kwargs()
    assert kwargs["defaults"] is None


# --- Rule.get_rules ---

def test_rule_get_rules_yields_self():
    r = Rule("/path", endpoint="ep")
    m = Map()
    result = list(r.get_rules(m))
    assert result == [r]


# --- Rule.refresh ---

def test_rule_refresh():
    m = Map()
    r = Rule("/path", endpoint="ep")
    m.add(r)
    # Should not raise
    r.refresh()


# --- Rule.bind ---

def test_rule_bind_sets_map():
    m = Map()
    r = Rule("/path", endpoint="ep")
    r.bind(m)
    assert r.map is m


def test_rule_bind_already_bound_raises():
    m = Map()
    r = Rule("/path", endpoint="ep")
    r.bind(m)
    with pytest.raises(RuntimeError, match="already bound"):
        r.bind(m)


def test_rule_bind_rebind():
    m = Map()
    r = Rule("/path", endpoint="ep")
    r.bind(m)
    # rebind should not raise
    r.bind(m, rebind=True)


def test_rule_bind_inherits_strict_slashes():
    m = Map(strict_slashes=False)
    r = Rule("/path", endpoint="ep")
    r.bind(m)
    assert r.strict_slashes is False


def test_rule_bind_inherits_merge_slashes():
    m = Map(merge_slashes=True)
    r = Rule("/path", endpoint="ep")
    r.bind(m)
    assert r.merge_slashes is True


def test_rule_bind_inherits_default_subdomain():
    m = Map(default_subdomain="www")
    r = Rule("/path", endpoint="ep")
    r.bind(m)
    assert r.subdomain == "www"


# --- Rule.get_converter ---

def test_rule_get_converter_valid():
    m = Map()
    r = Rule("/path/<int:id>", endpoint="ep")
    r.bind(m)
    conv = r.get_converter("id", "int", (), {})
    assert conv is not None


def test_rule_get_converter_invalid_raises():
    m = Map()
    r = Rule("/path", endpoint="ep")
    r.bind(m)
    with pytest.raises(LookupError, match="does not exist"):
        r.get_converter("x", "nonexistent_converter", (), {})


# --- Rule._encode_query_vars ---

def test_encode_query_vars_basic():
    m = Map()
    r = Rule("/path", endpoint="ep")
    r.bind(m)
    result = r._encode_query_vars({"key": "value"})
    assert "key=value" in result


def test_encode_query_vars_sorted():
    m = Map(sort_parameters=True, sort_key=lambda x: x[0])
    r = Rule("/path", endpoint="ep")
    r.bind(m)
    result = r._encode_query_vars({"b": "2", "a": "1"})
    assert result.index("a") < result.index("b")


# --- Rule._parse_rule (via compile/bind) ---

def test_parse_rule_static():
    m = Map()
    r = Rule("/static/path", endpoint="ep")
    r.bind(m)
    assert r._parts is not None
    assert len(r._parts) > 0


def test_parse_rule_with_variable():
    m = Map()
    r = Rule("/user/<int:user_id>", endpoint="ep")
    r.bind(m)
    assert "user_id" in r._converters
    assert "user_id" in r.arguments


def test_parse_rule_invalid_raises():
    m = Map()
    r = Rule.__new__(Rule)
    r.rule = "bad_rule"
    r.map = m
    r.strict_slashes = True
    r.merge_slashes = False
    r.subdomain = ""
    r._trace = []
    r._parts = []
    r._converters = {}
    r.arguments = set()
    with pytest.raises(ValueError, match="malformed"):
        list(r._parse_rule("<unclosed"))


# --- Rule.compile ---

def test_rule_compile():
    m = Map()
    r = Rule("/path/<name>", endpoint="ep")
    r.bind(m)
    # After compile, _build and _build_unknown should be set
    assert callable(r._build)
    assert callable(r._build_unknown)


# --- Rule.build ---

def test_rule_build_basic():
    m = Map()
    r = Rule("/user/<int:id>", endpoint="ep")
    r.bind(m)
    result = r.build({"id": 5})
    assert result is not None
    domain, path = result
    assert "5" in path


def test_rule_build_with_unknown():
    m = Map()
    r = Rule("/path", endpoint="ep")
    r.bind(m)
    result = r.build({"extra": "val"}, append_unknown=True)
    assert result is not None
    _, path = result
    assert "extra=val" in path


def test_rule_build_no_unknown():
    m = Map()
    r = Rule("/path", endpoint="ep")
    r.bind(m)
    result = r.build({}, append_unknown=False)
    assert result is not None


def test_rule_build_validation_error_returns_none():
    from werkzeug.routing.converters import ValidationError

    m = Map()
    r = Rule("/user/<int:id>", endpoint="ep")
    r.bind(m)
    # Trigger ValidationError by passing a value that fails converter validation
    # Patch the converter to raise ValidationError
    class FailConverter:
        def to_url(self, value):
            raise ValidationError()
    r._converters["id"] = FailConverter()
    r._build = r._compile_builder(False).__get__(r, None)
    r._build_unknown = r._compile_builder(True).__get__(r, None)
    result = r.build({"id": "anything"})
    assert result is None


# --- Rule.provides_defaults_for ---

def test_provides_defaults_for_true():
    m = Map([
        Rule("/all/", defaults={"page": 1}, endpoint="all_entries"),
        Rule("/all/page/<int:page>", endpoint="all_entries"),
    ])
    rules = list(m.iter_rules())
    r_defaults = next(r for r in rules if r.defaults)
    r_paged = next(r for r in rules if not r.defaults)
    assert r_defaults.provides_defaults_for(r_paged)


def test_provides_defaults_for_false_same_rule():
    m = Map()
    r = Rule("/all/", defaults={"page": 1}, endpoint="ep")
    r.bind(m)
    assert not r.provides_defaults_for(r)


def test_provides_defaults_for_false_build_only():
    m = Map()
    r1 = Rule("/all/", defaults={"page": 1}, endpoint="ep", build_only=True)
    r2 = Rule("/all/page/<int:page>", endpoint="ep")
    r1.bind(m)
    r2.bind(m)
    assert not r1.provides_defaults_for(r2)


# --- Rule.suitable_for ---

def test_suitable_for_no_method_constraint():
    m = Map()
    r = Rule("/path", endpoint="ep")
    r.bind(m)
    assert r.suitable_for({})


def test_suitable_for_method_match():
    m = Map()
    r = Rule("/path", methods=["GET"], endpoint="ep")
    r.bind(m)
    assert r.suitable_for({}, method="GET")


def test_suitable_for_method_mismatch():
    m = Map()
    r = Rule("/path", methods=["GET"], endpoint="ep")
    r.bind(m)
    assert not r.suitable_for({}, method="POST")


def test_suitable_for_missing_argument():
    m = Map()
    r = Rule("/user/<int:id>", endpoint="ep")
    r.bind(m)
    assert not r.suitable_for({})


def test_suitable_for_with_argument():
    m = Map()
    r = Rule("/user/<int:id>", endpoint="ep")
    r.bind(m)
    assert r.suitable_for({"id": 5})


def test_suitable_for_default_mismatch():
    m = Map([
        Rule("/all/", defaults={"page": 1}, endpoint="ep"),
        Rule("/all/page/<int:page>", endpoint="ep"),
    ])
    rules = list(m.iter_rules())
    r_defaults = next(r for r in rules if r.defaults)
    assert not r_defaults.suitable_for({"page": 2})


def test_suitable_for_default_match():
    m = Map([
        Rule("/all/", defaults={"page": 1}, endpoint="ep"),
        Rule("/all/page/<int:page>", endpoint="ep"),
    ])
    rules = list(m.iter_rules())
    r_defaults = next(r for r in rules if r.defaults)
    assert r_defaults.suitable_for({"page": 1})


def test_suitable_for_default_key_not_in_values():
    m = Map([
        Rule("/all/", defaults={"page": 1}, endpoint="ep"),
        Rule("/all/page/<int:page>", endpoint="ep"),
    ])
    rules = list(m.iter_rules())
    r_defaults = next(r for r in rules if r.defaults)
    assert r_defaults.suitable_for({})


# --- Rule.build_compare_key ---

def test_build_compare_key_non_alias():
    m = Map()
    r = Rule("/path", endpoint="ep")
    r.bind(m)
    key = r.build_compare_key()
    assert key[0] == 0


def test_build_compare_key_alias():
    m = Map()
    r = Rule("/path", endpoint="ep", alias=True)
    r.bind(m)
    key = r.build_compare_key()
    assert key[0] == 1


def test_build_compare_key_arguments_order():
    m = Map()
    r1 = Rule("/path/<a>/<b>", endpoint="ep")
    r2 = Rule("/path/<a>", endpoint="ep2")
    r1.bind(m)
    r2.bind(m)
    k1 = r1.build_compare_key()
    k2 = r2.build_compare_key()
    assert k1[1] < k2[1]  # more args -> more negative


# --- Rule.is_duplicate ---

def test_is_duplicate_same_rule():
    m = Map()
    r1 = Rule("/path", endpoint="ep")
    r2 = Rule("/path", endpoint="ep")
    r1.bind(m)
    r2.bind(m)
    assert r1.is_duplicate(r2)


def test_is_duplicate_different_rules():
    m = Map()
    r1 = Rule("/path", endpoint="ep")
    r2 = Rule("/other", endpoint="ep2")
    r1.bind(m)
    r2.bind(m)
    assert not r1.is_duplicate(r2)


def test_is_duplicate_different_websocket():
    m = Map()
    r1 = Rule("/path", endpoint="ep", methods=["GET"])
    r2 = Rule("/path", endpoint="ep", websocket=True, methods=["GET"])
    r1.bind(m)
    r2.bind(m)
    assert not r1.is_duplicate(r2)


# --- Rule.__eq__ ---

def test_rule_eq_same_trace():
    m = Map()
    r1 = Rule("/path", endpoint="ep")
    r2 = Rule("/path", endpoint="ep")
    r1.bind(m)
    r2.bind(m)
    assert r1 == r2


def test_rule_eq_different_trace():
    m = Map()
    r1 = Rule("/path", endpoint="ep")
    r2 = Rule("/other", endpoint="ep2")
    r1.bind(m)
    r2.bind(m)
    assert r1 != r2


def test_rule_eq_not_implemented_for_non_rule():
    m = Map()
    r = Rule("/path", endpoint="ep")
    r.bind(m)
    assert r.__eq__("not a rule") is NotImplemented


# --- Rule.__repr__ ---

def test_rule_repr_unbound():
    r = Rule("/path", endpoint="ep")
    assert repr(r) == "<Rule (unbound)>"


def test_rule_repr_bound():
    m = Map()
    r = Rule("/path", endpoint="ep")
    r.bind(m)
    result = repr(r)
    assert "Rule" in result
    assert "ep" in result
    assert "/path" in result


def test_rule_repr_bound_with_methods():
    m = Map()
    r = Rule("/path", methods=["GET"], endpoint="ep")
    r.bind(m)
    result = repr(r)
    assert "GET" in result


def test_rule_repr_bound_with_variable():
    m = Map()
    r = Rule("/user/<int:id>", endpoint="ep")
    r.bind(m)
    result = repr(r)
    assert "<id>" in result


# --- Rule._parse_rule ---

def test_parse_rule_path_converter_sets_final():
    """Path converter (part_isolating=False) causes final=True in the yielded part."""
    rule = Rule("/<path:name>", endpoint="test")
    Map([rule])
    # The last _part is the path-converter segment; it should be final
    dynamic_parts = [p for p in rule._parts if not p.static]
    assert len(dynamic_parts) == 1
    assert dynamic_parts[0].final is True


def test_parse_rule_path_converter_with_trailing_slash_yields_suffixed_part():
    """Rule ending in /<path:var>/ yields a suffixed RulePart and a trailing empty part."""
    rule = Rule("/<path:name>/", endpoint="test")
    Map([rule])
    suffixed_parts = [p for p in rule._parts if p.suffixed]
    assert len(suffixed_parts) == 1
    # The suffixed part content should contain the redirect-capable regex
    assert "(?<!/)" in suffixed_parts[0].content
    # A trailing empty static part is yielded after the suffixed part (line 694)
    trailing = [p for p in rule._parts if p.content == "" and p.static and not p.suffixed]
    assert len(trailing) >= 1


def test_parse_rule_path_converter_trailing_slash_slash_in_content():
    """Slash after a non-part-isolating converter is added to content (line 646)."""
    rule_with_slash = Rule("/<path:name>/", endpoint="test")
    rule_no_slash = Rule("/<path:name>", endpoint="test")
    Map([rule_with_slash])
    Map([rule_no_slash])
    suffixed_with = [p for p in rule_with_slash._parts if p.suffixed]
    suffixed_without = [p for p in rule_no_slash._parts if p.suffixed]
    # trailing slash variant should produce a suffixed part; no-slash should not
    assert len(suffixed_with) == 1
    assert len(suffixed_without) == 0
