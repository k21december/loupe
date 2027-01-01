from urllib.parse import parse_qs, urlsplit

import pytest

from friday import pair


def fields(url):
    parts = urlsplit(url)
    assert (parts.scheme, parts.netloc) == ("claudevision", "pair")
    return {k: v[0] for k, v in parse_qs(parts.query).items()}


def test_link_carries_both_addresses():
    assert fields(pair.link("a&b=c", "192.168.1.5", "100.64.0.9")) == {
        "host": "192.168.1.5", "away": "100.64.0.9", "port": "18790", "token": "a&b=c"}


def test_tailscale_only():
    assert fields(pair.link("t", None, "100.64.0.9"))["host"] == "100.64.0.9"


def test_no_address_is_an_error():
    with pytest.raises(ValueError):
        pair.link("t", None, None)
