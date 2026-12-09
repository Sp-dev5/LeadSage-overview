import ipaddress
import socket

import pytest

from agent import fetch

_connect = socket.socket.connect


def _local(address) -> bool:
    if not isinstance(address, tuple):
        return True
    try:
        return ipaddress.ip_address(address[0]).is_loopback
    except ValueError:
        return address[0] == "localhost"


@pytest.fixture(autouse=True)
def no_outside_network(monkeypatch):
    """Tests never reach the internet. A connection outside this machine fails at once instead of
    waiting for a timeout; loopback stays open for the event loop and in-process servers."""
    def connect(self, address):
        if not _local(address):
            raise OSError(f"tests may not reach the network: {address}")
        return _connect(self, address)

    monkeypatch.setattr(socket.socket, "connect", connect)


@pytest.fixture(autouse=True)
def public_dns(monkeypatch):
    monkeypatch.setattr(fetch, "_resolve", lambda host: ["93.184.216.34"])


@pytest.fixture(autouse=True)
def fresh_fetch_state(monkeypatch):
    monkeypatch.setattr(fetch, "_ROBOTS", {})
    monkeypatch.setattr(fetch, "_ROBOTS_FETCHING", {})
    monkeypatch.setattr(fetch, "_NEXT_REQUEST", {})
    monkeypatch.setattr(fetch, "HOST_DELAY", 0.0)
