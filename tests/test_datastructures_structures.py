import copy

import pytest

from werkzeug.datastructures.structures import (
    CallbackDict,
    CombinedMultiDict,
    HeaderSet,
    ImmutableDict,
    ImmutableList,
    ImmutableMultiDict,
    ImmutableTypeConversionDict,
    MultiDict,
    TypeConversionDict,
    iter_multi_items,
)


# ---- iter_multi_items ----


def test_iter_multi_items_multidict():
    md = MultiDict([("a", "1"), ("a", "2"), ("b", "3")])
    result = list(iter_multi_items(md))
    assert ("a", "1") in result
    assert ("a", "2") in result
    assert ("b", "3") in result


def test_iter_multi_items_mapping_single_values():
    d = {"x": "1", "y": "2"}
    result = list(iter_multi_items(d))
    assert ("x", "1") in result
    assert ("y", "2") in result


def test_iter_multi_items_mapping_list_value():
    d = {"x": ["1", "2"]}
    result = list(iter_multi_items(d))
    assert ("x", "1") in result
    assert ("x", "2") in result


def test_iter_multi_items_mapping_tuple_value():
    d = {"x": ("a", "b")}
    result = list(iter_multi_items(d))
    assert ("x", "a") in result
    assert ("x", "b") in result


def test_iter_multi_items_mapping_set_value():
    d = {"x": {"v"}}
    result = list(iter_multi_items(d))
    assert ("x", "v") in result


def test_iter_multi_items_iterable():
    items = [("a", "1"), ("b", "2")]
    result = list(iter_multi_items(items))
    assert result == items


# ---- ImmutableList ----


def test_immutablelist_repr():
    il = ImmutableList([1, 2, 3])
    assert repr(il) == "ImmutableList([1, 2, 3])"


# ---- TypeConversionDict ----


def test_typeconversiondict_get_existing_no_type():
    d = TypeConversionDict(foo="42")
    assert d.get("foo") == "42"


def test_typeconversiondict_get_missing_key():
    d = TypeConversionDict()
    assert d.get("missing") is None


def test_typeconversiondict_get_missing_with_default():
    d = TypeConversionDict()
    assert d.get("missing", "default") == "default"


def test_typeconversiondict_get_with_type_conversion():
    d = TypeConversionDict(foo="42")
    assert d.get("foo", type=int) == 42


def test_typeconversiondict_get_type_conversion_valueerror():
    d = TypeConversionDict(bar="blub")
    assert d.get("bar", -1, type=int) == -1


def test_typeconversiondict_get_type_conversion_typeerror():
    d = TypeConversionDict(foo="42")

    def bad_type(v):
        raise TypeError("bad")

    assert d.get("foo", "default", type=bad_type) == "default"


# ---- ImmutableTypeConversionDict ----


def test_immutabletypeconversiondict_copy():
    d = ImmutableTypeConversionDict(foo="bar")
    c = d.copy()
    assert isinstance(c, TypeConversionDict)
    assert c["foo"] == "bar"


def test_immutabletypeconversiondict_copy_is_mutable():
    d = ImmutableTypeConversionDict(foo="bar")
    c = d.copy()
    c["new"] = "value"
    assert c["new"] == "value"


def test_immutabletypeconversiondict_copy_dunder():
    d = ImmutableTypeConversionDict(foo="bar")
    c = copy.copy(d)
    assert c is d


# ---- MultiDict ----


def test_multidict_init_none():
    md = MultiDict()
    assert len(md) == 0


def test_multidict_init_multidict():
    original = MultiDict([("a", "1"), ("a", "2")])
    md = MultiDict(original)
    assert md.getlist("a") == ["1", "2"]


def test_multidict_init_mapping():
    md = MultiDict({"a": "1", "b": ["2", "3"]})
    assert md["a"] == "1"
    assert md.getlist("b") == ["2", "3"]


def test_multidict_init_mapping_empty_list_skipped():
    md = MultiDict({"a": []})
    assert "a" not in md


def test_multidict_init_mapping_tuple_value():
    md = MultiDict({"a": ("1", "2")})
    assert md.getlist("a") == ["1", "2"]


def test_multidict_init_iterable():
    md = MultiDict([("a", "1"), ("a", "2"), ("b", "3")])
    assert md.getlist("a") == ["1", "2"]
    assert md["b"] == "3"


def test_multidict_getstate_setstate():
    md = MultiDict([("a", "1"), ("a", "2")])
    state = md.__getstate__()
    md2 = MultiDict()
    md2.__setstate__(state)
    assert md2.getlist("a") == ["1", "2"]


def test_multidict_iter():
    md = MultiDict([("a", "1"), ("b", "2")])
    keys = list(md)
    assert set(keys) == {"a", "b"}


def test_multidict_getitem_existing():
    md = MultiDict([("a", "1"), ("a", "2")])
    assert md["a"] == "1"


def test_multidict_getitem_missing():
    md = MultiDict()
    with pytest.raises(Exception):
        _ = md["missing"]


def test_multidict_setitem():
    md = MultiDict()
    md["a"] = "1"
    assert md["a"] == "1"
    md["a"] = "2"
    assert md.getlist("a") == ["2"]


def test_multidict_add():
    md = MultiDict()
    md.add("a", "1")
    md.add("a", "2")
    assert md.getlist("a") == ["1", "2"]


def test_multidict_getlist_no_type():
    md = MultiDict([("a", "1"), ("a", "2")])
    assert md.getlist("a") == ["1", "2"]


def test_multidict_getlist_missing_key():
    md = MultiDict()
    assert md.getlist("missing") == []


def test_multidict_getlist_with_type():
    md = MultiDict([("a", "1"), ("a", "2")])
    assert md.getlist("a", type=int) == [1, 2]


def test_multidict_getlist_type_filters_bad_values():
    md = MultiDict([("a", "1"), ("a", "bad")])
    assert md.getlist("a", type=int) == [1]


def test_multidict_setlist():
    md = MultiDict()
    md.setlist("a", ["1", "2", "3"])
    assert md.getlist("a") == ["1", "2", "3"]


def test_multidict_setdefault_missing_key():
    md = MultiDict()
    result = md.setdefault("a", "default")
    assert result == "default"
    assert md["a"] == "default"


def test_multidict_setdefault_existing_key():
    md = MultiDict({"a": "1"})
    result = md.setdefault("a", "default")
    assert result == "1"


def test_multidict_setlistdefault_missing():
    md = MultiDict()
    lst = md.setlistdefault("a", [1, 2, 3])
    assert lst == [1, 2, 3]


def test_multidict_setlistdefault_existing():
    md = MultiDict({"a": "1"})
    lst = md.setlistdefault("a", [2, 3])
    assert lst == ["1"]


def test_multidict_setlistdefault_extend():
    md = MultiDict({"foo": 1})
    md.setlistdefault("foo").extend([2, 3])
    assert md.getlist("foo") == [1, 2, 3]


def test_multidict_items_single():
    md = MultiDict([("a", "1"), ("a", "2")])
    result = list(md.items())
    assert result == [("a", "1")]


def test_multidict_items_multi():
    md = MultiDict([("a", "1"), ("a", "2")])
    result = list(md.items(multi=True))
    assert result == [("a", "1"), ("a", "2")]


def test_multidict_lists():
    md = MultiDict([("a", "1"), ("a", "2"), ("b", "3")])
    result = dict(md.lists())
    assert result["a"] == ["1", "2"]
    assert result["b"] == ["3"]


def test_multidict_values():
    md = MultiDict([("a", "1"), ("a", "2"), ("b", "3")])
    result = list(md.values())
    assert "1" in result
    assert "3" in result


def test_multidict_listvalues():
    md = MultiDict([("a", "1"), ("a", "2")])
    lv = list(md.listvalues())
    assert lv == [["1", "2"]]


def test_multidict_copy():
    md = MultiDict([("a", "1"), ("a", "2")])
    c = md.copy()
    assert c.getlist("a") == ["1", "2"]
    assert c is not md


def test_multidict_deepcopy():
    md = MultiDict([("a", "1"), ("a", "2")])
    c = md.deepcopy()
    assert c.getlist("a") == ["1", "2"]
    assert c is not md


def test_multidict_to_dict_flat():
    md = MultiDict([("a", "1"), ("a", "2")])
    d = md.to_dict()
    assert d == {"a": "1"}


def test_multidict_to_dict_not_flat():
    md = MultiDict([("a", "1"), ("a", "2")])
    d = md.to_dict(flat=False)
    assert d == {"a": ["1", "2"]}


def test_multidict_update_from_multidict():
    a = MultiDict({"x": "1"})
    b = MultiDict({"x": "2", "y": "3"})
    a.update(b)
    assert a.getlist("x") == ["1", "2"]
    assert a["y"] == "3"


def test_multidict_update_empty_list_no_create():
    y = MultiDict()
    y.update({"empty_list": []})
    assert "empty_list" not in y


def test_multidict_or_operator():
    a = MultiDict({"x": "1"})
    b = MultiDict({"x": "2", "y": "3"})
    c = a | b
    assert c.getlist("x") == ["1", "2"]
    assert c["y"] == "3"


def test_multidict_or_operator_not_mapping():
    a = MultiDict({"x": "1"})
    result = a.__or__(42)  # type: ignore[arg-type]
    assert result is NotImplemented


def test_multidict_ior_operator():
    a = MultiDict({"x": "1"})
    a |= MultiDict({"x": "2"})
    assert a.getlist("x") == ["1", "2"]


def test_multidict_ior_operator_not_iterable():
    a = MultiDict({"x": "1"})
    result = a.__ior__(42)  # type: ignore[arg-type]
    assert result is NotImplemented


def test_multidict_pop_existing():
    md = MultiDict([("a", "1"), ("a", "2")])
    v = md.pop("a")
    assert v == "1"
    assert "a" not in md


def test_multidict_pop_missing_with_default():
    md = MultiDict()
    v = md.pop("a", "default")
    assert v == "default"


def test_multidict_pop_missing_raises():
    md = MultiDict()
    with pytest.raises(Exception):
        md.pop("missing")


def test_multidict_popitem():
    md = MultiDict([("a", "1")])
    k, v = md.popitem()
    assert k == "a"
    assert v == "1"


def test_multidict_popitem_empty_raises():
    md = MultiDict()
    with pytest.raises(Exception):
        md.popitem()


def test_multidict_poplist():
    md = MultiDict([("a", "1"), ("a", "2")])
    lst = md.poplist("a")
    assert lst == ["1", "2"]
    assert "a" not in md


def test_multidict_poplist_missing():
    md = MultiDict()
    assert md.poplist("missing") == []


def test_multidict_popitemlist():
    md = MultiDict([("a", "1"), ("a", "2")])
    k, lst = md.popitemlist()
    assert k == "a"
    assert lst == ["1", "2"]


def test_multidict_popitemlist_empty_raises():
    md = MultiDict()
    with pytest.raises(Exception):
        md.popitemlist()


def test_multidict_copy_dunder():
    md = MultiDict([("a", "1")])
    c = copy.copy(md)
    assert c.getlist("a") == ["1"]
    assert c is not md


def test_multidict_deepcopy_dunder():
    md = MultiDict([("a", "1")])
    c = copy.deepcopy(md)
    assert c.getlist("a") == ["1"]
    assert c is not md


def test_multidict_repr():
    md = MultiDict([("a", "1"), ("a", "2")])
    assert repr(md) == "MultiDict([('a', '1'), ('a', '2')])"


# ---- CombinedMultiDict ----


def test_combinedmultidict_reduce_ex():
    post = MultiDict([("foo", "bar")])
    get = MultiDict([("blub", "blah")])
    combined = CombinedMultiDict([get, post])
    cls, args = combined.__reduce_ex__(2)
    assert cls is CombinedMultiDict
    assert args == ([get, post],)


def test_combinedmultidict_init():
    post = MultiDict([("foo", "bar")])
    get = MultiDict([("blub", "blah")])
    combined = CombinedMultiDict([get, post])
    assert combined.dicts == [get, post]


def test_combinedmultidict_fromkeys_raises():
    with pytest.raises(TypeError):
        CombinedMultiDict.fromkeys(["a", "b"])


def test_combinedmultidict_getitem_existing():
    post = MultiDict([("foo", "bar")])
    get = MultiDict([("blub", "blah")])
    combined = CombinedMultiDict([get, post])
    assert combined["foo"] == "bar"
    assert combined["blub"] == "blah"


def test_combinedmultidict_getitem_missing():
    combined = CombinedMultiDict([MultiDict()])
    with pytest.raises(Exception):
        _ = combined["missing"]


def test_combinedmultidict_get_existing():
    d1 = MultiDict([("a", "1")])
    combined = CombinedMultiDict([d1])
    assert combined.get("a") == "1"


def test_combinedmultidict_get_missing():
    combined = CombinedMultiDict([MultiDict()])
    assert combined.get("missing") is None


def test_combinedmultidict_get_with_default():
    combined = CombinedMultiDict([MultiDict()])
    assert combined.get("missing", "default") == "default"


def test_combinedmultidict_get_with_type():
    d1 = MultiDict([("a", "42")])
    combined = CombinedMultiDict([d1])
    assert combined.get("a", type=int) == 42


def test_combinedmultidict_get_type_error_falls_through():
    d1 = MultiDict([("a", "bad")])
    combined = CombinedMultiDict([d1])
    result = combined.get("a", "default", type=int)
    assert result == "default"


def test_combinedmultidict_getlist():
    d1 = MultiDict([("a", "1"), ("a", "2")])
    d2 = MultiDict([("a", "3")])
    combined = CombinedMultiDict([d1, d2])
    assert combined.getlist("a") == ["1", "2", "3"]


def test_combinedmultidict_keys():
    d1 = MultiDict([("a", "1")])
    d2 = MultiDict([("b", "2")])
    combined = CombinedMultiDict([d1, d2])
    assert set(combined.keys()) == {"a", "b"}


def test_combinedmultidict_iter():
    d1 = MultiDict([("a", "1")])
    d2 = MultiDict([("b", "2")])
    combined = CombinedMultiDict([d1, d2])
    assert set(combined) == {"a", "b"}


def test_combinedmultidict_items_single():
    d1 = MultiDict([("a", "1"), ("a", "2")])
    d2 = MultiDict([("b", "3")])
    combined = CombinedMultiDict([d1, d2])
    result = dict(combined.items())
    assert result["a"] == "1"
    assert result["b"] == "3"


def test_combinedmultidict_items_multi():
    d1 = MultiDict([("a", "1"), ("a", "2")])
    combined = CombinedMultiDict([d1])
    result = list(combined.items(multi=True))
    assert ("a", "1") in result
    assert ("a", "2") in result


def test_combinedmultidict_values():
    d1 = MultiDict([("a", "1")])
    d2 = MultiDict([("b", "2")])
    combined = CombinedMultiDict([d1, d2])
    result = list(combined.values())
    assert "1" in result
    assert "2" in result


def test_combinedmultidict_lists():
    d1 = MultiDict([("a", "1"), ("a", "2")])
    d2 = MultiDict([("a", "3"), ("b", "4")])
    combined = CombinedMultiDict([d1, d2])
    result = dict(combined.lists())
    assert result["a"] == ["1", "2", "3"]
    assert result["b"] == ["4"]


def test_combinedmultidict_listvalues():
    d1 = MultiDict([("a", "1"), ("a", "2")])
    combined = CombinedMultiDict([d1])
    result = list(combined.listvalues())
    assert result == [["1", "2"]]


def test_combinedmultidict_copy():
    d1 = MultiDict([("a", "1")])
    combined = CombinedMultiDict([d1])
    c = combined.copy()
    assert isinstance(c, MultiDict)
    assert c["a"] == "1"


def test_combinedmultidict_len():
    d1 = MultiDict([("a", "1"), ("b", "2")])
    combined = CombinedMultiDict([d1])
    assert len(combined) == 2


def test_combinedmultidict_contains_true():
    d1 = MultiDict([("a", "1")])
    combined = CombinedMultiDict([d1])
    assert "a" in combined


def test_combinedmultidict_contains_false():
    combined = CombinedMultiDict([MultiDict()])
    assert "missing" not in combined


def test_combinedmultidict_repr():
    d1 = MultiDict([("a", "1")])
    combined = CombinedMultiDict([d1])
    assert "CombinedMultiDict" in repr(combined)


# ---- ImmutableDict ----


def test_immutabledict_repr():
    d = ImmutableDict(foo="bar")
    assert "ImmutableDict" in repr(d)
    assert "foo" in repr(d)


def test_immutabledict_copy():
    d = ImmutableDict(foo="bar")
    c = d.copy()
    assert isinstance(c, dict)
    assert c["foo"] == "bar"


def test_immutabledict_copy_dunder():
    d = ImmutableDict(foo="bar")
    c = copy.copy(d)
    assert c is d


# ---- ImmutableMultiDict ----


def test_immutablemultidict_copy():
    md = ImmutableMultiDict([("a", "1"), ("a", "2")])
    c = md.copy()
    assert isinstance(c, MultiDict)
    assert c.getlist("a") == ["1", "2"]


def test_immutablemultidict_copy_dunder():
    md = ImmutableMultiDict([("a", "1")])
    c = copy.copy(md)
    assert c is md


# ---- CallbackDict ----


def test_callbackdict_init_no_initial():
    cd = CallbackDict()
    assert len(cd) == 0


def test_callbackdict_init_with_mapping():
    cd = CallbackDict({"a": "1"})
    assert cd["a"] == "1"


def test_callbackdict_init_with_iterable():
    cd = CallbackDict([("a", "1"), ("b", "2")])
    assert cd["a"] == "1"


def test_callbackdict_init_on_update():
    calls = []
    cd = CallbackDict({"a": "1"}, on_update=lambda d: calls.append(1))
    assert cd.on_update is not None


def test_callbackdict_repr():
    cd = CallbackDict({"a": "1"})
    assert "CallbackDict" in repr(cd)


# ---- HeaderSet ----


def test_headerset_init():
    hs = HeaderSet(["foo", "bar"])
    assert "foo" in hs
    assert "bar" in hs


def test_headerset_init_empty():
    hs = HeaderSet()
    assert len(hs) == 0


def test_headerset_add():
    hs = HeaderSet()
    hs.add("foo")
    assert "foo" in hs


def test_headerset_remove_existing():
    hs = HeaderSet(["foo", "bar"])
    hs.remove("foo")
    assert "foo" not in hs
    assert "bar" in hs


def test_headerset_remove_missing_raises():
    hs = HeaderSet(["foo"])
    with pytest.raises(KeyError):
        hs.remove("missing")


def test_headerset_update():
    hs = HeaderSet(["foo"])
    hs.update(["bar", "baz"])
    assert "bar" in hs
    assert "baz" in hs


def test_headerset_update_no_duplicates():
    hs = HeaderSet(["foo"])
    hs.update(["foo", "bar"])
    assert len(hs) == 2


def test_headerset_discard_existing():
    hs = HeaderSet(["foo"])
    hs.discard("foo")
    assert "foo" not in hs


def test_headerset_discard_missing():
    hs = HeaderSet()
    hs.discard("missing")  # should not raise


def test_headerset_find_existing():
    hs = HeaderSet(["foo", "bar"])
    assert hs.find("foo") == 0
    assert hs.find("bar") == 1


def test_headerset_find_missing():
    hs = HeaderSet(["foo"])
    assert hs.find("missing") == -1


def test_headerset_index_existing():
    hs = HeaderSet(["foo", "bar"])
    assert hs.index("foo") == 0


def test_headerset_index_missing_raises():
    hs = HeaderSet(["foo"])
    with pytest.raises(IndexError):
        hs.index("missing")


def test_headerset_clear():
    hs = HeaderSet(["foo", "bar"])
    hs.clear()
    assert len(hs) == 0


def test_headerset_as_set_lowercase():
    hs = HeaderSet(["Foo", "Bar"])
    result = hs.as_set()
    assert "foo" in result
    assert "bar" in result


def test_headerset_as_set_preserve_casing():
    hs = HeaderSet(["Foo", "Bar"])
    result = hs.as_set(preserve_casing=True)
    assert "Foo" in result
    assert "Bar" in result


def test_headerset_from_header_with_value():
    hs = HeaderSet.from_header("foo, bar")
    assert "foo" in hs
    assert "bar" in hs


def test_headerset_from_header_empty():
    hs = HeaderSet.from_header(None)
    assert len(hs) == 0


def test_headerset_to_header():
    hs = HeaderSet(["foo", "bar"])
    h = hs.to_header()
    assert "foo" in h
    assert "bar" in h


def test_headerset_getitem():
    hs = HeaderSet(["foo", "bar"])
    assert hs[0] == "foo"
    assert hs[1] == "bar"


def test_headerset_delitem():
    hs = HeaderSet(["foo", "bar"])
    del hs[0]
    assert "foo" not in hs
    assert len(hs) == 1


def test_headerset_setitem():
    hs = HeaderSet(["foo", "bar"])
    hs[0] = "baz"
    assert "baz" in hs
    assert "foo" not in hs


def test_headerset_contains_case_insensitive():
    hs = HeaderSet(["Foo"])
    assert "foo" in hs
    assert "FOO" in hs


def test_headerset_len():
    hs = HeaderSet(["a", "b", "c"])
    assert len(hs) == 3


def test_headerset_iter():
    hs = HeaderSet(["foo", "bar"])
    assert list(hs) == ["foo", "bar"]


def test_headerset_bool_true():
    hs = HeaderSet(["foo"])
    assert bool(hs) is True


def test_headerset_bool_false():
    hs = HeaderSet()
    assert bool(hs) is False


def test_headerset_str():
    hs = HeaderSet(["foo"])
    assert "foo" in str(hs)


def test_headerset_repr():
    hs = HeaderSet(["foo", "bar"])
    assert repr(hs) == "HeaderSet(['foo', 'bar'])"
