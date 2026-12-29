import asyncio
from collections.abc import AsyncIterator, Callable

from homeassistant.config_entries import ConfigFlowResult
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.zapny_yardforce.const import CONF_MODEL, DOMAIN
from custom_components.zapny_yardforce.mowap import client

from .simulator import SimulatedMower


@pytest.fixture(autouse=True)
def custom_integrations(enable_custom_integrations: None) -> None:
    """Let Home Assistant load the integration from this repository."""


@pytest.fixture
async def mower(socket_enabled: None) -> AsyncIterator[SimulatedMower]:
    async with SimulatedMower() as simulated:
        yield simulated


@pytest.fixture
def fast_client(monkeypatch: pytest.MonkeyPatch) -> None:
    defaults = client.MowerClient.__init__.__kwdefaults__
    monkeypatch.setitem(defaults, "command_gap", 0)
    monkeypatch.setitem(defaults, "reply_timeout", 0.1)


def address(mower: SimulatedMower) -> dict[str, str | int]:
    return {CONF_HOST: mower.host, CONF_PORT: mower.port}


@pytest.fixture
async def entry(
    hass: HomeAssistant, mower: SimulatedMower, fast_client: None
) -> MockConfigEntry:
    config_entry = MockConfigEntry(
        domain=DOMAIN,
        title="Yard Force X50i",
        data=address(mower),
        unique_id="a1:b2:c3:d4:e5:f6",
    )
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    return config_entry


def value(hass: HomeAssistant, entity_id: str) -> str:
    state = hass.states.get(entity_id)
    assert state, f"{entity_id} does not exist"
    return state.state


async def wait_until(condition: Callable[[], bool]) -> None:
    async with asyncio.timeout(3):
        while not condition():  # noqa: ASYNC110
            await asyncio.sleep(0.005)


async def choose_model(
    hass: HomeAssistant, step: ConfigFlowResult, model: str = "x50i"
) -> ConfigFlowResult:
    """Finish the setup dialog once the mower answered."""
    assert step["step_id"] == "model", step
    result = await hass.config_entries.flow.async_configure(
        step["flow_id"], {CONF_MODEL: model}
    )
    await hass.async_block_till_done()
    return result
