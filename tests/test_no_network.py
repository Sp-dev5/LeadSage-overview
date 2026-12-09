"""The test suite itself never reaches the internet."""

import socket
import time

import pytest

from agent import fetch


def test_a_connection_outside_this_machine_fails_at_once():
    start = time.monotonic()
    with pytest.raises(OSError, match="may not reach the network"):
        socket.create_connection(("93.184.216.34", 443), timeout=10)
    assert time.monotonic() - start < 1


def test_an_unstubbed_homepage_read_gives_nothing_quickly():
    start = time.monotonic()
    assert fetch.site_links("https://acme.example/", ("team",)) == []
    assert time.monotonic() - start < 2
