from __future__ import annotations

import pytest

from werkzeug.security import (
    SALT_CHARS,
    check_password_hash,
    gen_salt,
    generate_password_hash,
    safe_join,
)
from werkzeug.security import _hash_internal


# gen_salt tests

def test_gen_salt_returns_correct_length():
    salt = gen_salt(16)
    assert len(salt) == 16


def test_gen_salt_characters_from_salt_chars():
    salt = gen_salt(32)
    assert all(c in SALT_CHARS for c in salt)


def test_gen_salt_length_one():
    salt = gen_salt(1)
    assert len(salt) == 1


def test_gen_salt_raises_for_zero_length():
    with pytest.raises(ValueError, match="Salt length must be at least 1"):
        gen_salt(0)


def test_gen_salt_raises_for_negative_length():
    with pytest.raises(ValueError, match="Salt length must be at least 1"):
        gen_salt(-5)


# _hash_internal tests

def test_hash_internal_scrypt_default_params():
    hashval, method = _hash_internal("scrypt", "testsalt", "password")
    assert method == "scrypt:32768:8:1"
    assert isinstance(hashval, str)
    assert len(hashval) > 0


def test_hash_internal_scrypt_custom_params():
    hashval, method = _hash_internal("scrypt:1024:8:1", "testsalt", "password")
    assert method == "scrypt:1024:8:1"
    assert isinstance(hashval, str)


def test_hash_internal_scrypt_invalid_args():
    with pytest.raises(ValueError, match="'scrypt' takes 3 arguments"):
        _hash_internal("scrypt:bad:args", "testsalt", "password")


def test_hash_internal_pbkdf2_default():
    hashval, method = _hash_internal("pbkdf2", "testsalt", "password")
    assert method.startswith("pbkdf2:sha256:")
    assert isinstance(hashval, str)


def test_hash_internal_pbkdf2_with_hash_name():
    hashval, method = _hash_internal("pbkdf2:sha512", "testsalt", "password")
    assert method.startswith("pbkdf2:sha512:")
    assert isinstance(hashval, str)


def test_hash_internal_pbkdf2_with_hash_name_and_iterations():
    hashval, method = _hash_internal("pbkdf2:sha256:10000", "testsalt", "password")
    assert method == "pbkdf2:sha256:10000"
    assert isinstance(hashval, str)


def test_hash_internal_pbkdf2_too_many_args():
    with pytest.raises(ValueError, match="'pbkdf2' takes 2 arguments"):
        _hash_internal("pbkdf2:sha256:10000:extra", "testsalt", "password")


def test_hash_internal_invalid_method():
    with pytest.raises(ValueError, match="Invalid hash method"):
        _hash_internal("md5", "testsalt", "password")


# generate_password_hash tests

def test_generate_password_hash_scrypt():
    pwhash = generate_password_hash("mypassword")
    parts = pwhash.split("$")
    assert len(parts) == 3
    assert parts[0].startswith("scrypt")


def test_generate_password_hash_pbkdf2():
    pwhash = generate_password_hash("mypassword", method="pbkdf2:sha256:10000")
    parts = pwhash.split("$")
    assert len(parts) == 3
    assert parts[0].startswith("pbkdf2")


def test_generate_password_hash_custom_salt_length():
    pwhash = generate_password_hash("mypassword", method="pbkdf2:sha256:10000", salt_length=8)
    parts = pwhash.split("$")
    assert len(parts[1]) == 8


# check_password_hash tests

def test_check_password_hash_valid():
    pwhash = generate_password_hash("correctpassword", method="pbkdf2:sha256:10000")
    assert check_password_hash(pwhash, "correctpassword") is True


def test_check_password_hash_invalid_password():
    pwhash = generate_password_hash("correctpassword", method="pbkdf2:sha256:10000")
    assert check_password_hash(pwhash, "wrongpassword") is False


def test_check_password_hash_malformed_hash_no_dollar():
    assert check_password_hash("notahash", "password") is False


def test_check_password_hash_malformed_hash_single_dollar():
    assert check_password_hash("method$salt", "password") is False


def test_check_password_hash_scrypt():
    pwhash = generate_password_hash("mypassword", method="scrypt:1024:8:1")
    assert check_password_hash(pwhash, "mypassword") is True
    assert check_password_hash(pwhash, "wrongpassword") is False


# safe_join tests

def test_safe_join_basic():
    result = safe_join("/base", "file.txt")
    assert result == "/base/file.txt"


def test_safe_join_multiple_parts():
    result = safe_join("/base", "subdir", "file.txt")
    assert result == "/base/subdir/file.txt"


def test_safe_join_no_untrusted():
    result = safe_join("/base")
    assert result == "/base"


def test_safe_join_empty_directory():
    result = safe_join("", "file.txt")
    assert result == "./file.txt"


def test_safe_join_absolute_path_returns_none():
    result = safe_join("/base", "/etc/passwd")
    assert result is None


def test_safe_join_parent_traversal_returns_none():
    result = safe_join("/base", "..")
    assert result is None


def test_safe_join_parent_traversal_prefix_returns_none():
    result = safe_join("/base", "../etc/passwd")
    assert result is None


def test_safe_join_empty_part_is_skipped():
    result = safe_join("/base", "", "file.txt")
    assert result == "/base/file.txt"


def test_safe_join_normalizes_path():
    result = safe_join("/base", "subdir/../file.txt")
    assert result == "/base/file.txt"
