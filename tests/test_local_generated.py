"""Unit tests for werkzeug.local module."""
from __future__ import annotations

import pytest
from contextvars import ContextVar

from werkzeug.local import (
    Local,
    LocalManager,
    LocalProxy,
    LocalStack,
    release_local,
    _l_to_r_op,
    _identity,
    _ProxyLookup,
    _ProxyIOp,
)


# ---- release_local ----

def test_release_local_clears_local():
    local = Local()
    local.foo = "bar"
    assert local.foo == "bar"
    release_local(local)
    with pytest.raises(AttributeError):
        _ = local.foo


def test_release_local_clears_local_stack():
    stack = LocalStack()
    stack.push("item")
    assert stack.top == "item"
    release_local(stack)
    assert stack.top is None


# ---- Local ----

def test_local_init_default():
    local = Local()
    # Should not raise
    assert list(local) == []


def test_local_init_with_context_var():
    cv: ContextVar[dict] = ContextVar("test_cv", default={})
    local = Local(context_var=cv)
    assert list(local) == []


def test_local_iter():
    local = Local()
    local.x = 1
    local.y = 2
    items = dict(local)
    assert items == {"x": 1, "y": 2}


def test_local_iter_empty():
    local = Local()
    assert list(local) == []


def test_local_call_returns_proxy():
    local = Local()
    proxy = local("value")
    assert isinstance(proxy, LocalProxy)


def test_local_call_with_unbound_message():
    local = Local()
    proxy = local("missing", unbound_message="not set")
    with pytest.raises(RuntimeError, match="not set"):
        _ = proxy._get_current_object()


def test_local_release_local():
    local = Local()
    local.attr = "hello"
    local.__release_local__()
    with pytest.raises(AttributeError):
        _ = local.attr


def test_local_getattr_existing():
    local = Local()
    local.key = "val"
    assert local.key == "val"


def test_local_getattr_missing():
    local = Local()
    with pytest.raises(AttributeError):
        _ = local.nonexistent


def test_local_setattr():
    local = Local()
    local.name = "test"
    assert local.name == "test"
    local.name = "updated"
    assert local.name == "updated"


def test_local_delattr_existing():
    local = Local()
    local.to_delete = "bye"
    del local.to_delete
    with pytest.raises(AttributeError):
        _ = local.to_delete


def test_local_delattr_missing():
    local = Local()
    with pytest.raises(AttributeError):
        del local.nonexistent


# ---- LocalStack ----

def test_local_stack_init_default():
    stack = LocalStack()
    assert stack.top is None


def test_local_stack_init_with_context_var():
    cv: ContextVar[list] = ContextVar("stack_cv", default=[])
    stack = LocalStack(context_var=cv)
    assert stack.top is None


def test_local_stack_release_local():
    stack = LocalStack()
    stack.push("a")
    stack.__release_local__()
    assert stack.top is None


def test_local_stack_push():
    stack = LocalStack()
    result = stack.push("first")
    assert result == ["first"]
    result2 = stack.push("second")
    assert result2 == ["first", "second"]


def test_local_stack_pop_returns_top():
    stack = LocalStack()
    stack.push("a")
    stack.push("b")
    assert stack.pop() == "b"
    assert stack.pop() == "a"


def test_local_stack_pop_empty():
    stack = LocalStack()
    assert stack.pop() is None


def test_local_stack_top_non_empty():
    stack = LocalStack()
    stack.push("x")
    assert stack.top == "x"
    stack.push("y")
    assert stack.top == "y"


def test_local_stack_top_empty():
    stack = LocalStack()
    assert stack.top is None


def test_local_stack_call_returns_proxy():
    stack = LocalStack()
    proxy = stack()
    assert isinstance(proxy, LocalProxy)


def test_local_stack_call_with_name_and_message():
    stack = LocalStack()
    proxy = stack(unbound_message="stack is empty")
    with pytest.raises(RuntimeError, match="stack is empty"):
        _ = proxy._get_current_object()


# ---- LocalManager ----

def test_local_manager_init_none():
    mgr = LocalManager()
    assert mgr.locals == []


def test_local_manager_init_single_local():
    local = Local()
    mgr = LocalManager(local)
    assert mgr.locals == [local]


def test_local_manager_init_single_local_stack():
    stack = LocalStack()
    mgr = LocalManager([stack])
    assert mgr.locals == [stack]


def test_local_manager_init_iterable():
    local = Local()
    stack = LocalStack()
    mgr = LocalManager([local, stack])
    assert mgr.locals == [local, stack]


def test_local_manager_cleanup():
    local = Local()
    local.data = "something"
    mgr = LocalManager(local)
    mgr.cleanup()
    with pytest.raises(AttributeError):
        _ = local.data


def test_local_manager_make_middleware():
    local = Local()
    local.data = "x"
    mgr = LocalManager(local)

    def simple_app(environ, start_response):
        start_response("200 OK", [])
        return [b"hello"]

    wrapped = mgr.make_middleware(simple_app)
    responses = []
    headers_sent = []

    def start_response(status, headers):
        headers_sent.append((status, headers))

    result = wrapped({}, start_response)
    # Consume the iterator to trigger cleanup
    body = b"".join(result)
    assert body == b"hello"


def test_local_manager_middleware_decorator():
    mgr = LocalManager()

    def simple_app(environ, start_response):
        start_response("200 OK", [])
        return [b"data"]

    wrapped = mgr.middleware(simple_app)
    assert callable(wrapped)


def test_local_manager_repr():
    mgr = LocalManager()
    r = repr(mgr)
    assert "LocalManager" in r
    assert "0" in r

    local = Local()
    mgr2 = LocalManager(local)
    assert "1" in repr(mgr2)


# ---- _identity ----

def test_identity_returns_same_object():
    obj = object()
    assert _identity(obj) is obj


def test_identity_with_string():
    assert _identity("hello") == "hello"


# ---- _l_to_r_op ----

def test_l_to_r_op_swaps_arguments():
    def subtract(a, b):
        return a - b

    r_subtract = _l_to_r_op(subtract)
    # r_subtract(obj, other) == subtract(other, obj)
    assert r_subtract(3, 10) == 7  # subtract(10, 3) == 7


# ---- LocalProxy ----

def test_local_proxy_with_context_var():
    cv: ContextVar[str] = ContextVar("test_proxy_cv")
    cv.set("hello")
    proxy = LocalProxy(cv)
    assert proxy._get_current_object() == "hello"


def test_local_proxy_with_context_var_unbound():
    cv: ContextVar[str] = ContextVar("unbound_cv")
    proxy = LocalProxy(cv)
    with pytest.raises(RuntimeError):
        _ = proxy._get_current_object()


def test_local_proxy_with_context_var_name():
    class Obj:
        key = "value"

    cv: ContextVar[Obj] = ContextVar("obj_cv")
    cv.set(Obj())
    proxy = LocalProxy(cv, "key")
    assert proxy._get_current_object() == "value"


def test_local_proxy_with_local():
    local = Local()
    local.user = "alice"
    proxy = LocalProxy(local, "user")
    assert proxy._get_current_object() == "alice"


def test_local_proxy_with_local_requires_name():
    local = Local()
    with pytest.raises(TypeError, match="'name' is required"):
        _ = LocalProxy(local)


def test_local_proxy_with_local_unbound():
    local = Local()
    proxy = LocalProxy(local, "missing", unbound_message="not here")
    with pytest.raises(RuntimeError, match="not here"):
        _ = proxy._get_current_object()


def test_local_proxy_with_local_stack():
    class Obj:
        data = 42

    stack = LocalStack()
    stack.push(Obj())
    proxy = LocalProxy(stack, "data")
    assert proxy._get_current_object() == 42


def test_local_proxy_with_local_stack_unbound():
    stack = LocalStack()
    proxy = LocalProxy(stack, unbound_message="stack empty")
    with pytest.raises(RuntimeError, match="stack empty"):
        _ = proxy._get_current_object()


def test_local_proxy_with_callable():
    value = [10]
    proxy = LocalProxy(lambda: value[0])
    assert proxy._get_current_object() == 10
    value[0] = 20
    assert proxy._get_current_object() == 20


def test_local_proxy_with_callable_name():
    class Obj:
        attr = "result"

    proxy = LocalProxy(lambda: Obj(), "attr")
    assert proxy._get_current_object() == "result"


def test_local_proxy_invalid_type():
    with pytest.raises(TypeError, match="Don't know how to proxy"):
        _ = LocalProxy(42)  # type: ignore[arg-type]


# ---- _ProxyLookup ----

def test_proxy_lookup_repr():
    class FakeLookup:
        name = "test_attr"

    lookup = _ProxyLookup.__new__(_ProxyLookup)
    lookup.name = "my_name"
    assert repr(lookup) == "proxy my_name"


def test_proxy_lookup_set_name():
    class Owner:
        pass

    lookup = _ProxyLookup()
    lookup.__set_name__(Owner, "my_attr")  # type: ignore[arg-type]
    assert lookup.name == "my_attr"


def test_proxy_lookup_get_from_class_returns_self():
    lookup = _ProxyLookup()
    lookup.__set_name__(object, "test")  # type: ignore[arg-type]
    result = lookup.__get__(None, object)
    assert result is lookup


def test_proxy_lookup_get_from_class_with_class_value():
    lookup = _ProxyLookup(class_value="class_doc")
    lookup.__set_name__(object, "test")  # type: ignore[arg-type]
    result = lookup.__get__(None, object)
    assert result == "class_doc"


def test_proxy_iop_bind_f_returns_proxy():
    proxy = LocalProxy(lambda: [1, 2, 3])
    result = proxy + [4]
    assert result == [1, 2, 3, 4]


def test_proxy_iop_iadd_modifies_underlying_and_returns_proxy():
    value = [1, 2, 3]
    proxy = LocalProxy(lambda: value)
    proxy += [4]
    assert value == [1, 2, 3, 4]
    assert isinstance(proxy, LocalProxy)


def test_proxy_iop_isub_modifies_underlying_and_returns_proxy():
    value = {1, 2, 3}
    proxy = LocalProxy(lambda: value)
    proxy -= {2}
    assert value == {1, 3}
    assert isinstance(proxy, LocalProxy)


def test_proxy_iop_ior_modifies_underlying_and_returns_proxy():
    value = {1, 2}
    proxy = LocalProxy(lambda: value)
    proxy |= {3}
    assert value == {1, 2, 3}
    assert isinstance(proxy, LocalProxy)


def test_proxy_iop_iand_modifies_underlying_and_returns_proxy():
    value = {1, 2, 3}
    proxy = LocalProxy(lambda: value)
    proxy &= {2, 3}
    assert value == {2, 3}
    assert isinstance(proxy, LocalProxy)


# ---- _ProxyLookup.__get__ uncovered paths ----

def test_proxy_lookup_get_raises_when_unbound_no_fallback():
    """Lines 319-321: except RuntimeError, fallback is None → re-raise."""
    cv: ContextVar[str] = ContextVar("unbound_no_fallback_cv")
    proxy = LocalProxy(cv)
    # __str__ = _ProxyLookup(str) has no fallback
    with pytest.raises(RuntimeError):
        str(proxy)


def test_proxy_lookup_get_fallback_not_attr_when_unbound():
    """Lines 319-320, 323, 325, 330: fallback exists, is_attr=False → return fallback."""
    cv: ContextVar[str] = ContextVar("unbound_repr_cv")
    proxy = LocalProxy(cv)
    # __repr__ = _ProxyLookup(repr, fallback=lambda self: f"<{type(self).__name__} unbound>")
    result = repr(proxy)
    assert "unbound" in result
    assert "LocalProxy" in result


def test_proxy_lookup_get_fallback_is_attr_when_unbound():
    """Lines 319-320, 323, 325, 328: fallback exists, is_attr=True → call fallback()."""
    cv: ContextVar[str] = ContextVar("unbound_wrapped_cv")
    proxy = LocalProxy(cv)
    # __wrapped__ = _ProxyLookup(fallback=lambda self: self._LocalProxy__wrapped, is_attr=True)
    wrapped = proxy.__wrapped__
    assert wrapped is cv


def test_proxy_lookup_get_uses_getattr_when_bind_f_is_none():
    """Line 335: bind_f is None → return getattr(obj, self.name)."""
    value = "hello world"
    proxy = LocalProxy(lambda: value)
    # __format__ = _ProxyLookup() has bind_f=None
    result = format(proxy, "")
    assert result == "hello world"
