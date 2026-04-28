"""Unit tests for werkzeug.datastructures.auth module."""
from __future__ import annotations

import pytest

from werkzeug.datastructures.auth import Authorization
from werkzeug.datastructures.auth import WWWAuthenticate


# ---------------------------------------------------------------------------
# Authorization tests
# ---------------------------------------------------------------------------


class TestAuthorizationInit:
    def test_basic_init(self):
        auth = Authorization("basic", {"username": "user", "password": "pass"})
        assert auth.type == "basic"
        assert auth.parameters == {"username": "user", "password": "pass"}
        assert auth.token is None

    def test_init_with_token(self):
        auth = Authorization("bearer", token="mytoken")
        assert auth.type == "bearer"
        assert auth.token == "mytoken"
        assert auth.parameters == {}

    def test_init_none_data_defaults_to_empty_dict(self):
        auth = Authorization("digest", None)
        assert auth.parameters == {}


class TestAuthorizationGetattr:
    def test_getattr_existing_key(self):
        auth = Authorization("basic", {"username": "alice"})
        assert auth.username == "alice"

    def test_getattr_missing_key_returns_none(self):
        auth = Authorization("basic", {})
        assert auth.missing_key is None


class TestAuthorizationGetitem:
    def test_getitem_existing_key(self):
        auth = Authorization("basic", {"realm": "example"})
        assert auth["realm"] == "example"

    def test_getitem_missing_key_returns_none(self):
        auth = Authorization("basic", {})
        assert auth["missing"] is None


class TestAuthorizationGet:
    def test_get_existing_key(self):
        auth = Authorization("basic", {"realm": "test"})
        assert auth.get("realm") == "test"

    def test_get_missing_key_with_default(self):
        auth = Authorization("basic", {})
        assert auth.get("missing", "default") == "default"


class TestAuthorizationContains:
    def test_contains_existing_key(self):
        auth = Authorization("basic", {"realm": "test"})
        assert "realm" in auth

    def test_contains_missing_key(self):
        auth = Authorization("basic", {})
        assert "realm" not in auth


class TestAuthorizationEq:
    def test_equal_instances(self):
        a = Authorization("bearer", token="tok")
        b = Authorization("bearer", token="tok")
        assert a == b

    def test_not_equal_different_type(self):
        a = Authorization("bearer", token="tok")
        b = Authorization("basic", token="tok")
        assert a != b

    def test_not_equal_different_token(self):
        a = Authorization("bearer", token="tok1")
        b = Authorization("bearer", token="tok2")
        assert a != b

    def test_not_equal_non_authorization(self):
        auth = Authorization("bearer", token="tok")
        assert auth.__eq__("not an auth") is NotImplemented


class TestAuthorizationFromHeader:
    def test_returns_none_for_empty_value(self):
        assert Authorization.from_header(None) is None
        assert Authorization.from_header("") is None

    def test_basic_scheme(self):
        import base64
        credentials = base64.b64encode(b"alice:secret").decode()
        auth = Authorization.from_header(f"Basic {credentials}")
        assert auth is not None
        assert auth.type == "basic"
        assert auth.parameters["username"] == "alice"
        assert auth.parameters["password"] == "secret"

    def test_basic_invalid_base64_returns_none(self):
        auth = Authorization.from_header("Basic not!valid!base64!!!")
        assert auth is None

    def test_bearer_token(self):
        auth = Authorization.from_header("Bearer mytoken123")
        assert auth is not None
        assert auth.type == "bearer"
        assert auth.token == "mytoken123"

    def test_digest_with_parameters(self):
        auth = Authorization.from_header('Digest realm="testrealm", nonce="abc123"')
        assert auth is not None
        assert auth.type == "digest"
        assert auth.parameters.get("realm") == "testrealm"
        assert auth.parameters.get("nonce") == "abc123"


class TestAuthorizationToHeader:
    def test_basic_to_header(self):
        import base64
        auth = Authorization("basic", {"username": "alice", "password": "secret"})
        header = auth.to_header()
        assert header.startswith("Basic ")
        decoded = base64.b64decode(header[6:]).decode()
        assert decoded == "alice:secret"

    def test_bearer_to_header(self):
        auth = Authorization("bearer", token="mytoken")
        assert auth.to_header() == "Bearer mytoken"

    def test_digest_to_header(self):
        auth = Authorization("digest", {"realm": "test"})
        header = auth.to_header()
        assert header.startswith("Digest")

    def test_str_equals_to_header(self):
        auth = Authorization("bearer", token="mytoken")
        assert str(auth) == auth.to_header()

    def test_repr(self):
        auth = Authorization("bearer", token="mytoken")
        r = repr(auth)
        assert "Authorization" in r
        assert "Bearer mytoken" in r


# ---------------------------------------------------------------------------
# WWWAuthenticate tests
# ---------------------------------------------------------------------------


class TestWWWAuthenticateInit:
    def test_basic_init(self):
        www = WWWAuthenticate("basic", {"realm": "example"})
        assert www.type == "basic"
        assert www.parameters.get("realm") == "example"
        assert www.token is None

    def test_init_with_token(self):
        www = WWWAuthenticate("bearer", token="mytoken")
        assert www.token == "mytoken"

    def test_init_none_values_defaults_to_empty(self):
        www = WWWAuthenticate("basic", None)
        assert www.parameters == {}


class TestWWWAuthenticateTriggerOnUpdate:
    def test_on_update_called_on_token_set(self):
        updates = []
        www = WWWAuthenticate("bearer")
        www._on_update = lambda w: updates.append(1)
        # Use property setter directly since __setattr__ intercepts normal assignment
        type(www).token.fset(www, "newtoken")
        assert len(updates) == 1

    def test_on_update_called_on_type_set(self):
        updates = []
        www = WWWAuthenticate("bearer")
        www._on_update = lambda w: updates.append(1)
        # Use property setter directly since __setattr__ intercepts normal assignment
        type(www).type.fset(www, "basic")
        assert len(updates) == 1

    def test_no_on_update_does_not_raise(self):
        www = WWWAuthenticate("bearer")
        www._trigger_on_update()  # should not raise


class TestWWWAuthenticateType:
    def test_type_getter(self):
        www = WWWAuthenticate("Digest")
        assert www.type == "digest"

    def test_type_setter(self):
        www = WWWAuthenticate("basic")
        # Use property setter directly since __setattr__ intercepts normal assignment
        type(www).type.fset(www, "bearer")
        assert www.type == "bearer"


class TestWWWAuthenticateParameters:
    def test_parameters_getter(self):
        www = WWWAuthenticate("basic", {"realm": "test"})
        assert www.parameters["realm"] == "test"

    def test_parameters_setter(self):
        www = WWWAuthenticate("basic", {"realm": "old"})
        # Use property setter directly since __setattr__ intercepts normal assignment
        type(www).parameters.fset(www, {"realm": "new"})
        assert www.parameters["realm"] == "new"


class TestWWWAuthenticateToken:
    def test_token_getter_none_by_default(self):
        www = WWWAuthenticate("basic")
        assert www.token is None

    def test_token_setter(self):
        www = WWWAuthenticate("bearer")
        # Use property setter directly since __setattr__ intercepts normal assignment
        type(www).token.fset(www, "tok123")
        assert www.token == "tok123"

    def test_token_setter_none(self):
        www = WWWAuthenticate("bearer", token="tok")
        # Use property setter directly since __setattr__ intercepts normal assignment
        type(www).token.fset(www, None)
        assert www.token is None


class TestWWWAuthenticateGetSetDelItem:
    def test_getitem_existing(self):
        www = WWWAuthenticate("basic", {"realm": "test"})
        assert www["realm"] == "test"

    def test_getitem_missing(self):
        www = WWWAuthenticate("basic")
        assert www["missing"] is None

    def test_setitem_value(self):
        www = WWWAuthenticate("basic")
        www["realm"] = "example"
        assert www["realm"] == "example"

    def test_setitem_none_removes_key(self):
        www = WWWAuthenticate("basic", {"realm": "test"})
        www["realm"] = None
        assert "realm" not in www.parameters

    def test_setitem_none_missing_key_no_error(self):
        www = WWWAuthenticate("basic")
        www["missing"] = None  # should not raise

    def test_delitem_existing(self):
        www = WWWAuthenticate("basic", {"realm": "test"})
        del www["realm"]
        assert "realm" not in www.parameters

    def test_delitem_missing_no_error(self):
        www = WWWAuthenticate("basic")
        del www["missing"]  # should not raise


class TestWWWAuthenticateGetSetDelAttr:
    def test_getattr_via_parameters(self):
        www = WWWAuthenticate("basic", {"realm": "test"})
        assert www.realm == "test"

    def test_setattr_via_parameters(self):
        www = WWWAuthenticate("basic")
        www.realm = "example"
        assert www["realm"] == "example"

    def test_delattr_via_parameters(self):
        www = WWWAuthenticate("basic", {"realm": "test"})
        del www.realm
        assert "realm" not in www.parameters

    def test_setattr_internal_names(self):
        www = WWWAuthenticate("basic")
        www._type = "digest"
        assert www._type == "digest"


class TestWWWAuthenticateContainsEqGet:
    def test_contains_existing_key(self):
        www = WWWAuthenticate("basic", {"realm": "test"})
        assert "realm" in www

    def test_contains_missing_key(self):
        www = WWWAuthenticate("basic")
        assert "realm" not in www

    def test_equal_instances(self):
        a = WWWAuthenticate("bearer", token="tok")
        b = WWWAuthenticate("bearer", token="tok")
        assert a == b

    def test_not_equal_different_type(self):
        a = WWWAuthenticate("bearer")
        b = WWWAuthenticate("basic")
        assert a != b

    def test_not_equal_non_wwwauthenticate(self):
        www = WWWAuthenticate("bearer")
        assert www.__eq__("not a www") is NotImplemented

    def test_get_existing_key(self):
        www = WWWAuthenticate("basic", {"realm": "test"})
        assert www.get("realm") == "test"

    def test_get_missing_with_default(self):
        www = WWWAuthenticate("basic")
        assert www.get("realm", "default") == "default"


class TestWWWAuthenticateFromHeader:
    def test_returns_none_for_empty(self):
        assert WWWAuthenticate.from_header(None) is None
        assert WWWAuthenticate.from_header("") is None

    def test_bearer_with_token(self):
        www = WWWAuthenticate.from_header("Bearer sometoken")
        assert www is not None
        assert www.type == "bearer"
        assert www.token == "sometoken"

    def test_basic_with_realm_parameters(self):
        www = WWWAuthenticate.from_header('Basic realm="example"')
        assert www is not None
        assert www.type == "basic"
        assert www.parameters.get("realm") == "example"

    def test_digest_with_parameters(self):
        www = WWWAuthenticate.from_header('Digest realm="testrealm", nonce="abc"')
        assert www is not None
        assert www.type == "digest"


class TestWWWAuthenticateToHeader:
    def test_bearer_with_token(self):
        www = WWWAuthenticate("bearer", token="tok")
        assert www.to_header() == "Bearer tok"

    def test_empty_parameters(self):
        www = WWWAuthenticate("basic")
        assert www.to_header() == "Basic"

    def test_basic_with_realm(self):
        www = WWWAuthenticate("basic", {"realm": "example"})
        header = www.to_header()
        assert header.startswith("Basic")
        assert "realm" in header

    def test_digest_with_parameters(self):
        www = WWWAuthenticate("digest", {"realm": "test", "nonce": "abc"})
        header = www.to_header()
        assert header.startswith("Digest")
        assert "realm" in header

    def test_digest_non_quoted_param(self):
        www = WWWAuthenticate("digest", {"algorithm": "MD5"})
        header = www.to_header()
        assert "algorithm" in header

    def test_str_equals_to_header(self):
        www = WWWAuthenticate("bearer", token="tok")
        assert str(www) == www.to_header()

    def test_repr(self):
        www = WWWAuthenticate("bearer", token="tok")
        r = repr(www)
        assert "WWWAuthenticate" in r
        assert "Bearer tok" in r
