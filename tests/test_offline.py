"""The guard in conftest.py holds: no API key is visible and no connection can be opened during the suite."""

import socket

import pytest

from gm.agents.profiles import AgentSettings
from tests.conftest import NetworkBlocked


def test_no_api_key_reaches_the_suite_even_with_a_local_env_file():
    with pytest.raises(RuntimeError, match="ZAI_API_KEY"):
        AgentSettings.from_env()


def test_a_network_connection_fails_loudly():
    with pytest.raises(NetworkBlocked):
        socket.create_connection(("example.com", 443), timeout=1)
