from collections.abc import AsyncIterator

import pytest

from .simulator import SimulatedMower


@pytest.fixture(autouse=True)
def custom_integrations(enable_custom_integrations: None) -> None:
    """Let Home Assistant load the integration from this repository."""


@pytest.fixture
async def mower(socket_enabled: None) -> AsyncIterator[SimulatedMower]:
    async with SimulatedMower() as simulated:
        yield simulated
