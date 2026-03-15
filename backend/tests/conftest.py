"""Shared test fixtures for ProtoNeo."""

import pytest

from protoneo.config.schema import ProtoNeoConfig


@pytest.fixture
def default_config():
    """A minimal ProtoNeoConfig for tests that need one."""
    return ProtoNeoConfig()


@pytest.fixture
def venuea26_profile():
    """Load the Venue A 2026 conference profile."""
    from applications.pc_panel.conference import load_profile
    return load_profile("venuea26")


@pytest.fixture
def venueb26_profile():
    """Load the Venue B 2026 conference profile."""
    from applications.pc_panel.conference import load_profile
    return load_profile("venueb26")
