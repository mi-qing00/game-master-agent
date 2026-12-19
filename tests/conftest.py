"""The suite runs offline with no API key (CI and every local run): no setting reaches a real model and no test
opens a network connection. A test that needs settings sets fake ones itself."""

import os
import socket

import pytest


class NetworkBlocked(RuntimeError):
    pass


def _refuse(*args, **kwargs):
    raise NetworkBlocked("the test suite is offline: a test tried to open a network connection")


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    for name in [n for n in os.environ if n.startswith("ZAI_")]:
        monkeypatch.delenv(name)
    monkeypatch.setattr("gm.agents.profiles.load_dotenv", lambda: None)
    monkeypatch.setattr(socket.socket, "connect", _refuse)
    monkeypatch.setattr(socket, "create_connection", _refuse)
