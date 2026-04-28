"""Tests for werkzeug.testapp module."""

from __future__ import annotations

import os
import sys
from unittest.mock import patch

import pytest

import werkzeug.testapp as testapp_module
from werkzeug.test import Client
from werkzeug.testapp import _get_werkzeug_version, iter_sys_path
from werkzeug.testapp import test_app as werkzeug_test_app


def test_iter_sys_path_returns_tuples():
    results = list(iter_sys_path())
    assert isinstance(results, list)
    for item, virtual, expanded in results:
        assert isinstance(item, str)
        assert isinstance(virtual, bool)
        assert isinstance(expanded, bool)


def test_iter_sys_path_virtual_for_missing_path():
    fake_path = ["/nonexistent_path_xyz_12345"]
    with patch.object(sys, "path", fake_path):
        results = list(iter_sys_path())
    assert len(results) == 1
    item, virtual, expanded = results[0]
    assert virtual is True


def test_iter_sys_path_expanded_for_relative():
    # An empty string in sys.path represents current directory (relative)
    fake_path = [""]
    with patch.object(sys, "path", fake_path):
        results = list(iter_sys_path())
    assert len(results) == 1
    item, virtual, expanded = results[0]
    # expanded is True because path != item (normalized != "")
    assert expanded is True


@pytest.mark.skipif(os.name != "posix", reason="posix-only strip logic")
def test_iter_sys_path_strips_home_on_posix():
    home = os.path.expanduser("~")
    # Use a path that starts with home directory
    home_subpath = os.path.join(home, "some_fake_subdir_xyz")
    fake_path = [home_subpath]
    with patch.object(sys, "path", fake_path):
        results = list(iter_sys_path())
    assert len(results) == 1
    item, virtual, expanded = results[0]
    assert item.startswith("~")


@pytest.mark.skipif(os.name == "posix", reason="non-posix strip logic")
def test_iter_sys_path_no_strip_on_non_posix():
    fake_path = [r"C:\some\path"]
    with patch.object(sys, "path", fake_path):
        results = list(iter_sys_path())
    assert len(results) == 1
    item, virtual, expanded = results[0]
    # On non-posix, strip returns x unchanged
    assert "~" not in item or not item.startswith("~")


def test_test_app_returns_200():
    client = Client(werkzeug_test_app)
    response = client.get("/")
    assert response.status_code == 200


def test_test_app_content_type_html():
    client = Client(werkzeug_test_app)
    response = client.get("/")
    assert "text/html" in response.content_type


def test_test_app_contains_wsgi_info():
    client = Client(werkzeug_test_app)
    response = client.get("/")
    data = response.data.decode("utf-8")
    assert "WSGI Information" in data


def test_test_app_contains_python_version():
    client = Client(werkzeug_test_app)
    response = client.get("/")
    data = response.data.decode("utf-8")
    assert "Python Version" in data


def test_test_app_contains_sys_path():
    client = Client(werkzeug_test_app)
    response = client.get("/")
    data = response.data.decode("utf-8")
    assert "System Path" in data


def test_test_app_contains_wsgi_env():
    client = Client(werkzeug_test_app)
    response = client.get("/")
    data = response.data.decode("utf-8")
    assert "WSGI Environment" in data


def test_test_app_contains_werkzeug_version():
    client = Client(werkzeug_test_app)
    response = client.get("/")
    data = response.data.decode("utf-8")
    assert "Werkzeug Version" in data


def test_get_werkzeug_version_returns_string():
    # Reset the cached version
    original = testapp_module._werkzeug_version
    testapp_module._werkzeug_version = ""
    try:
        version = _get_werkzeug_version()
        assert isinstance(version, str)
        assert len(version) > 0
    finally:
        testapp_module._werkzeug_version = original


def test_get_werkzeug_version_caches():
    original = testapp_module._werkzeug_version
    testapp_module._werkzeug_version = ""
    try:
        v1 = _get_werkzeug_version()
        # Second call should return same cached value
        v2 = _get_werkzeug_version()
        assert v1 == v2
        assert testapp_module._werkzeug_version == v1
    finally:
        testapp_module._werkzeug_version = original


def test_get_werkzeug_version_uses_cached():
    original = testapp_module._werkzeug_version
    testapp_module._werkzeug_version = "test-cached-version"
    try:
        version = _get_werkzeug_version()
        assert version == "test-cached-version"
    finally:
        testapp_module._werkzeug_version = original


def test_test_app_with_pkg_resources_import_error():
    """Test that test_app works even if pkg_resources is unavailable."""
    import builtins
    real_import = builtins.__import__

    def mock_import(name, *args, **kwargs):
        if name == "pkg_resources":
            raise ImportError("no pkg_resources")
        return real_import(name, *args, **kwargs)

    with patch("builtins.__import__", side_effect=mock_import):
        client = Client(werkzeug_test_app)
        response = client.get("/")
    assert response.status_code == 200


def test_test_app_with_pkg_resources_eggs():
    """Test that test_app processes eggs from pkg_resources when available."""
    from unittest.mock import MagicMock

    mock_egg = MagicMock()
    mock_egg.project_name = "some-package"
    mock_egg.version = "1.2.3"

    mock_pkg_resources = MagicMock()
    mock_pkg_resources.working_set = [mock_egg]

    import builtins
    real_import = builtins.__import__

    def mock_import(name, *args, **kwargs):
        if name == "pkg_resources":
            return mock_pkg_resources
        return real_import(name, *args, **kwargs)

    with patch("builtins.__import__", side_effect=mock_import):
        client = Client(werkzeug_test_app)
        response = client.get("/")

    assert response.status_code == 200
    data = response.data.decode("utf-8")
    assert "some-package" in data
    assert "1.2.3" in data


def test_test_app_with_pkg_resources_egg_version_error():
    """Test that test_app handles eggs where .version raises ValueError or AttributeError."""
    from unittest.mock import MagicMock

    class BrokenVersionEgg:
        project_name = "broken-package"

        @property
        def version(self):
            raise ValueError("bad version")

    mock_pkg_resources = MagicMock()
    mock_pkg_resources.working_set = [BrokenVersionEgg()]

    import builtins
    real_import = builtins.__import__

    def mock_import(name, *args, **kwargs):
        if name == "pkg_resources":
            return mock_pkg_resources
        return real_import(name, *args, **kwargs)

    with patch("builtins.__import__", side_effect=mock_import):
        client = Client(werkzeug_test_app)
        response = client.get("/")

    assert response.status_code == 200
    data = response.data.decode("utf-8")
    assert "broken-package" in data
    assert "unknown" in data


def test_test_app_with_pkg_resources_egg_attribute_error():
    """Test that test_app handles eggs where .version raises AttributeError."""
    from unittest.mock import MagicMock

    class BrokenVersionEgg:
        project_name = "attr-error-package"

        @property
        def version(self):
            raise AttributeError("no version")

    mock_pkg_resources = MagicMock()
    mock_pkg_resources.working_set = [BrokenVersionEgg()]

    import builtins
    real_import = builtins.__import__

    def mock_import(name, *args, **kwargs):
        if name == "pkg_resources":
            return mock_pkg_resources
        return real_import(name, *args, **kwargs)

    with patch("builtins.__import__", side_effect=mock_import):
        client = Client(werkzeug_test_app)
        response = client.get("/")

    assert response.status_code == 200
    data = response.data.decode("utf-8")
    assert "attr-error-package" in data
    assert "unknown" in data


def test_test_app_sys_path_expanded_entry():
    """Test that test_app correctly marks expanded (relative) entries in sys path."""
    # An empty string in sys.path represents a relative path (cwd), which becomes expanded
    fake_path = [""]
    with patch.object(sys, "path", fake_path):
        client = Client(werkzeug_test_app)
        response = client.get("/")

    assert response.status_code == 200
    data = response.data.decode("utf-8")
    # The expanded entry should have class "exp" in the HTML
    assert 'class="exp"' in data or "exp" in data
