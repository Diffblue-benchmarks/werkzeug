"""Tests for werkzeug.serving.generate_adhoc_ssl_pair."""
from __future__ import annotations

import sys

import pytest

from werkzeug.serving import generate_adhoc_ssl_pair


def test_generate_adhoc_ssl_pair_returns_cert_and_pkey():
    cert, pkey = generate_adhoc_ssl_pair(cn="localhost")
    from cryptography import x509
    from cryptography.hazmat.primitives.asymmetric import rsa

    assert isinstance(cert, x509.Certificate)
    assert isinstance(pkey, rsa.RSAPrivateKey)


def test_generate_adhoc_ssl_pair_default_cn_is_wildcard():
    cert, pkey = generate_adhoc_ssl_pair()
    cn = cert.subject.get_attributes_for_oid(
        __import__(
            "cryptography.x509.oid", fromlist=["NameOID"]
        ).NameOID.COMMON_NAME
    )[0].value
    assert cn == "*"


def test_generate_adhoc_ssl_pair_custom_cn():
    cert, pkey = generate_adhoc_ssl_pair(cn="example.com")
    from cryptography.x509.oid import NameOID

    cn = cert.subject.get_attributes_for_oid(NameOID.COMMON_NAME)[0].value
    assert cn == "example.com"


def test_generate_adhoc_ssl_pair_cert_has_expected_extensions():
    cert, pkey = generate_adhoc_ssl_pair(cn="testhost")
    from cryptography import x509

    san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName)
    dns_names = san.value.get_values_for_type(x509.DNSName)
    assert "testhost" in dns_names
    assert "*.testhost" in dns_names


def test_generate_adhoc_ssl_pair_cert_has_extended_key_usage():
    cert, pkey = generate_adhoc_ssl_pair(cn="testhost")
    from cryptography import x509

    eku = cert.extensions.get_extension_for_class(x509.ExtendedKeyUsage)
    assert x509.OID_SERVER_AUTH in eku.value


def test_generate_adhoc_ssl_pair_raises_type_error_without_cryptography(mocker):
    mocker.patch.dict(sys.modules, {"cryptography": None})
    with pytest.raises(TypeError, match="cryptography library"):
        generate_adhoc_ssl_pair()
