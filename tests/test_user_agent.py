from werkzeug.user_agent import UserAgent


def test_init_sets_string():
    ua = UserAgent("Mozilla/5.0")
    assert ua.string == "Mozilla/5.0"


def test_repr_default():
    ua = UserAgent("Mozilla/5.0")
    assert repr(ua) == "<UserAgent None/None>"


def test_repr_with_browser_and_version():
    ua = UserAgent("Mozilla/5.0")
    ua.browser = "firefox"
    ua.version = "100.0"
    assert repr(ua) == "<UserAgent firefox/100.0>"


def test_str():
    ua = UserAgent("TestAgent/1.0")
    assert str(ua) == "TestAgent/1.0"


def test_bool_false_when_no_browser():
    ua = UserAgent("unknown")
    assert not ua


def test_bool_true_when_browser_set():
    ua = UserAgent("Mozilla/5.0")
    ua.browser = "chrome"
    assert ua


def test_to_header():
    ua = UserAgent("SomeAgent/2.0")
    assert ua.to_header() == "SomeAgent/2.0"
