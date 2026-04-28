"""Tests for werkzeug.datastructures.mixins"""
import pytest

from werkzeug.datastructures import ImmutableList, ImmutableDict, ImmutableMultiDict, CallbackDict
from werkzeug.datastructures.mixins import (
    _immutable_error,
    ImmutableHeadersMixin,
    _always_update,
    UpdateDictMixin,
)
from werkzeug.datastructures.headers import Headers


# ---------------------------------------------------------------------------
# _immutable_error
# ---------------------------------------------------------------------------

def test_immutable_error_raises_type_error():
    obj = ImmutableList([1, 2, 3])
    with pytest.raises(TypeError, match="ImmutableList"):
        _immutable_error(obj)


def test_immutable_error_message_contains_class_name():
    d = ImmutableDict({"a": 1})
    with pytest.raises(TypeError, match="ImmutableDict"):
        _immutable_error(d)


# ---------------------------------------------------------------------------
# ImmutableListMixin
# ---------------------------------------------------------------------------

def test_immutable_list_hash_computed():
    lst = ImmutableList([1, 2, 3])
    h = hash(lst)
    assert isinstance(h, int)


def test_immutable_list_hash_cached():
    lst = ImmutableList([1, 2, 3])
    h1 = hash(lst)
    h2 = hash(lst)
    assert h1 == h2
    assert lst._hash_cache == h1


def test_immutable_list_hash_empty():
    lst = ImmutableList([])
    assert hash(lst) == hash(tuple())


def test_immutable_list_reduce_ex():
    lst = ImmutableList([1, 2, 3])
    tp, (data,) = lst.__reduce_ex__(2)
    assert tp is ImmutableList
    assert data == [1, 2, 3]


def test_immutable_list_delitem_raises():
    lst = ImmutableList([1, 2, 3])
    with pytest.raises(TypeError):
        del lst[0]


def test_immutable_list_iadd_raises():
    lst = ImmutableList([1, 2])
    with pytest.raises(TypeError):
        lst.__iadd__([3])


def test_immutable_list_imul_raises():
    lst = ImmutableList([1, 2])
    with pytest.raises(TypeError):
        lst.__imul__(2)


def test_immutable_list_setitem_raises():
    lst = ImmutableList([1, 2, 3])
    with pytest.raises(TypeError):
        lst[0] = 99


def test_immutable_list_append_raises():
    lst = ImmutableList([1, 2])
    with pytest.raises(TypeError):
        lst.append(3)


def test_immutable_list_remove_raises():
    lst = ImmutableList([1, 2])
    with pytest.raises(TypeError):
        lst.remove(1)


def test_immutable_list_extend_raises():
    lst = ImmutableList([1])
    with pytest.raises(TypeError):
        lst.extend([2, 3])


def test_immutable_list_insert_raises():
    lst = ImmutableList([1, 2])
    with pytest.raises(TypeError):
        lst.insert(0, 0)


def test_immutable_list_pop_raises():
    lst = ImmutableList([1, 2])
    with pytest.raises(TypeError):
        lst.pop()


def test_immutable_list_reverse_raises():
    lst = ImmutableList([1, 2])
    with pytest.raises(TypeError):
        lst.reverse()


def test_immutable_list_sort_raises():
    lst = ImmutableList([2, 1])
    with pytest.raises(TypeError):
        lst.sort()


# ---------------------------------------------------------------------------
# ImmutableDictMixin
# ---------------------------------------------------------------------------

def test_immutable_dict_fromkeys():
    d = ImmutableDict.fromkeys(["a", "b", "c"])
    assert d["a"] is None
    assert d["b"] is None
    assert d["c"] is None


def test_immutable_dict_fromkeys_with_value():
    d = ImmutableDict.fromkeys(["x", "y"], 42)
    assert d["x"] == 42
    assert d["y"] == 42


def test_immutable_dict_reduce_ex():
    d = ImmutableDict({"a": 1})
    tp, (data,) = d.__reduce_ex__(2)
    assert tp is ImmutableDict
    assert data == {"a": 1}


def test_immutable_dict_iter_hashitems():
    d = ImmutableDict({"a": 1, "b": 2})
    items = list(d._iter_hashitems())
    assert set(items) == {("a", 1), ("b", 2)}


def test_immutable_dict_hash():
    d = ImmutableDict({"a": 1})
    h = hash(d)
    assert isinstance(h, int)


def test_immutable_dict_hash_cached():
    d = ImmutableDict({"a": 1})
    h1 = hash(d)
    h2 = hash(d)
    assert h1 == h2
    assert d._hash_cache == h1


def test_immutable_dict_hash_empty():
    d = ImmutableDict({})
    assert hash(d) == hash(frozenset())


def test_immutable_dict_setdefault_raises():
    d = ImmutableDict({"a": 1})
    with pytest.raises(TypeError):
        d.setdefault("b", 2)


def test_immutable_dict_update_raises():
    d = ImmutableDict({"a": 1})
    with pytest.raises(TypeError):
        d.update({"b": 2})


def test_immutable_dict_ior_raises():
    d = ImmutableDict({"a": 1})
    with pytest.raises(TypeError):
        d.__ior__({"b": 2})


def test_immutable_dict_pop_raises():
    d = ImmutableDict({"a": 1})
    with pytest.raises(TypeError):
        d.pop("a")


def test_immutable_dict_popitem_raises():
    d = ImmutableDict({"a": 1})
    with pytest.raises(TypeError):
        d.popitem()


def test_immutable_dict_setitem_raises():
    d = ImmutableDict({"a": 1})
    with pytest.raises(TypeError):
        d["b"] = 2


def test_immutable_dict_delitem_raises():
    d = ImmutableDict({"a": 1})
    with pytest.raises(TypeError):
        del d["a"]


def test_immutable_dict_clear_raises():
    d = ImmutableDict({"a": 1})
    with pytest.raises(TypeError):
        d.clear()


# ---------------------------------------------------------------------------
# ImmutableMultiDictMixin
# ---------------------------------------------------------------------------

def test_immutable_multidict_reduce_ex():
    d = ImmutableMultiDict([("a", 1), ("a", 2), ("b", 3)])
    tp, (data,) = d.__reduce_ex__(2)
    assert tp is ImmutableMultiDict
    assert ("a", 1) in data
    assert ("a", 2) in data


def test_immutable_multidict_iter_hashitems():
    d = ImmutableMultiDict([("a", 1), ("a", 2)])
    items = list(d._iter_hashitems())
    assert ("a", 1) in items
    assert ("a", 2) in items


def test_immutable_multidict_add_raises():
    d = ImmutableMultiDict([("a", 1)])
    with pytest.raises(TypeError):
        d.add("a", 2)


def test_immutable_multidict_popitemlist_raises():
    d = ImmutableMultiDict([("a", 1)])
    with pytest.raises(TypeError):
        d.popitemlist()


def test_immutable_multidict_poplist_raises():
    d = ImmutableMultiDict([("a", 1)])
    with pytest.raises(TypeError):
        d.poplist("a")


def test_immutable_multidict_setlist_raises():
    d = ImmutableMultiDict([("a", 1)])
    with pytest.raises(TypeError):
        d.setlist("a", [2, 3])


def test_immutable_multidict_setlistdefault_raises():
    d = ImmutableMultiDict([("a", 1)])
    with pytest.raises(TypeError):
        d.setlistdefault("b")


# ---------------------------------------------------------------------------
# ImmutableHeadersMixin
# ---------------------------------------------------------------------------

class SimpleImmutableHeaders(ImmutableHeadersMixin, Headers):
    def __init__(self):
        # Bypass Headers.__init__ to avoid calling mutable extend
        self._list = []


@pytest.fixture
def immutable_headers():
    return SimpleImmutableHeaders()


def test_immutable_headers_delitem_raises(immutable_headers):
    with pytest.raises(TypeError):
        del immutable_headers["Content-Type"]


def test_immutable_headers_setitem_raises(immutable_headers):
    with pytest.raises(TypeError):
        immutable_headers["Content-Type"] = "application/json"


def test_immutable_headers_set_raises(immutable_headers):
    with pytest.raises(TypeError):
        immutable_headers.set("Content-Type", "text/plain")


def test_immutable_headers_setlist_raises(immutable_headers):
    with pytest.raises(TypeError):
        immutable_headers.setlist("Accept", ["text/html"])


def test_immutable_headers_add_raises(immutable_headers):
    with pytest.raises(TypeError):
        immutable_headers.add("X-Custom", "value")


def test_immutable_headers_add_header_raises(immutable_headers):
    with pytest.raises(TypeError):
        immutable_headers.add_header("X-Custom", "value")


def test_immutable_headers_remove_raises(immutable_headers):
    with pytest.raises(TypeError):
        immutable_headers.remove("X-Custom")


def test_immutable_headers_extend_raises(immutable_headers):
    with pytest.raises(TypeError):
        immutable_headers.extend({"X-Custom": "value"})


def test_immutable_headers_update_raises(immutable_headers):
    with pytest.raises(TypeError):
        immutable_headers.update({"X-Custom": "value"})


def test_immutable_headers_ior_raises(immutable_headers):
    with pytest.raises(TypeError):
        immutable_headers.__ior__({"X-Custom": "value"})


def test_immutable_headers_insert_raises(immutable_headers):
    with pytest.raises(TypeError):
        immutable_headers.insert(0, ("X-Custom", "value"))


def test_immutable_headers_pop_raises(immutable_headers):
    with pytest.raises(TypeError):
        immutable_headers.pop("X-Custom")


def test_immutable_headers_popitem_raises(immutable_headers):
    with pytest.raises(TypeError):
        immutable_headers.popitem()


def test_immutable_headers_setdefault_raises(immutable_headers):
    with pytest.raises(TypeError):
        immutable_headers.setdefault("X-Custom", "value")


def test_immutable_headers_setlistdefault_raises(immutable_headers):
    with pytest.raises(TypeError):
        immutable_headers.setlistdefault("X-Custom", ["value"])


# ---------------------------------------------------------------------------
# _always_update decorator and UpdateDictMixin
# ---------------------------------------------------------------------------

def test_always_update_calls_on_update():
    called = []
    d = CallbackDict({"a": 1}, on_update=lambda s: called.append(True))
    d["b"] = 2
    assert called == [True]


def test_always_update_no_on_update():
    d = CallbackDict({"a": 1})
    d["b"] = 2  # should not raise


def test_update_dict_mixin_setdefault_new_key():
    called = []
    d = CallbackDict({"a": 1}, on_update=lambda s: called.append(True))
    rv = d.setdefault("b", 99)
    assert rv == 99
    assert called == [True]


def test_update_dict_mixin_setdefault_existing_key():
    called = []
    d = CallbackDict({"a": 1}, on_update=lambda s: called.append(True))
    rv = d.setdefault("a", 99)
    assert rv == 1
    assert called == []


def test_update_dict_mixin_pop_existing():
    called = []
    d = CallbackDict({"a": 1}, on_update=lambda s: called.append(True))
    rv = d.pop("a")
    assert rv == 1
    assert called == [True]


def test_update_dict_mixin_pop_missing_with_default():
    called = []
    d = CallbackDict({}, on_update=lambda s: called.append(True))
    rv = d.pop("missing", "default")
    assert rv == "default"
    assert called == []


def test_update_dict_mixin_pop_missing_no_default():
    d = CallbackDict({})
    with pytest.raises(KeyError):
        d.pop("missing")


def test_update_dict_mixin_setitem():
    called = []
    d = CallbackDict({}, on_update=lambda s: called.append(True))
    d["key"] = "value"
    assert d["key"] == "value"
    assert called == [True]


def test_update_dict_mixin_delitem():
    called = []
    d = CallbackDict({"a": 1}, on_update=lambda s: called.append(True))
    del d["a"]
    assert "a" not in d
    assert called == [True]


def test_update_dict_mixin_clear():
    called = []
    d = CallbackDict({"a": 1, "b": 2}, on_update=lambda s: called.append(True))
    d.clear()
    assert len(d) == 0
    assert called == [True]


def test_update_dict_mixin_popitem():
    called = []
    d = CallbackDict({"a": 1}, on_update=lambda s: called.append(True))
    key, val = d.popitem()
    assert key == "a"
    assert val == 1
    assert called == [True]


def test_update_dict_mixin_update_with_mapping():
    called = []
    d = CallbackDict({}, on_update=lambda s: called.append(True))
    d.update({"a": 1})
    assert d["a"] == 1
    assert called == [True]


def test_update_dict_mixin_update_with_kwargs():
    called = []
    d = CallbackDict({}, on_update=lambda s: called.append(True))
    d.update(a=1, b=2)
    assert d["a"] == 1
    assert called == [True]


def test_update_dict_mixin_update_with_none():
    called = []
    d = CallbackDict({}, on_update=lambda s: called.append(True))
    d.update(None)
    assert called == [True]


def test_update_dict_mixin_ior():
    called = []
    d = CallbackDict({"a": 1}, on_update=lambda s: called.append(True))
    d |= {"b": 2}
    assert d["b"] == 2
    assert called == [True]


def test_update_dict_mixin_ior_no_on_update():
    d = CallbackDict({"a": 1})
    d |= {"b": 2}
    assert d["b"] == 2
