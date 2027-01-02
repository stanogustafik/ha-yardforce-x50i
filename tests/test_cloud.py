"""The cloud connection, against a simulated cloud."""

from collections.abc import AsyncIterator
import hashlib
import logging

from aiohttp import ClientSession
from homeassistant.config_entries import (
    SOURCE_REAUTH,
    SOURCE_USER,
    ConfigEntryState,
    ConfigFlowResult,
)
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.zapny_yardforce.const import DOMAIN
from custom_components.zapny_yardforce.mowap import (
    AccountLockedError,
    MowerAuthError,
    MowerConnectionError,
    MowerOfflineError,
    MowerTimeoutError,
    StateCode,
)
from custom_components.zapny_yardforce.mowap import cloud as cloud_module
from custom_components.zapny_yardforce.mowap.cloud import CloudMowerClient, sign_in

from .conftest import choose_model, value, wait_until
from .simulator import SimulatedCloud, frame

MOWER = "lawn_mower.yard_force_x50i"
USER = "kosa@example.com"
LOGIN = {CONF_USERNAME: USER, CONF_PASSWORD: SimulatedCloud.PASSWORD}
DATA = {
    CONF_USERNAME: USER,
    "alias": SimulatedCloud.ALIAS,
    "password_hash": SimulatedCloud.PASSWORD_HASH,
    "mac": "a1b2c3d4e5f6",
}

pytestmark = pytest.mark.usefixtures("fast_client")


@pytest.fixture
async def cloud(
    socket_enabled: None, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[SimulatedCloud]:
    async with SimulatedCloud() as simulated:
        monkeypatch.setattr(cloud_module, "API_URL", simulated.api_url)
        defaults = (simulated.host, simulated.port)
        monkeypatch.setattr(CloudMowerClient.__init__, "__defaults__", defaults)
        yield simulated


@pytest.fixture
async def entry(hass: HomeAssistant, cloud: SimulatedCloud) -> MockConfigEntry:
    config_entry = MockConfigEntry(
        domain=DOMAIN,
        title="Yard Force X50i",
        data=DATA,
        unique_id="a1:b2:c3:d4:e5:f6",
    )
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    return config_entry


def create(cloud: SimulatedCloud, password_hash: str | None = None) -> CloudMowerClient:
    return CloudMowerClient(
        cloud.ALIAS, password_hash or cloud.PASSWORD_HASH, cloud.mac
    )


# --- Library ---


async def test_sign_in(cloud: SimulatedCloud) -> None:
    cloud.devices += [(f"{n:012X}", f"Mower {n}") for n in range(1, 9)]
    async with ClientSession() as session:
        account = await sign_in(session, USER, cloud.PASSWORD)
    assert account.alias == cloud.ALIAS
    assert account.password_hash == cloud.PASSWORD_HASH
    assert account.mowers[cloud.mac] == "Kosa"
    assert len(account.mowers) == 9  # from two pages
    sign = hashlib.md5(f"{USER}54F65734A59C4D44B18F5F7AC29FB104".encode()).hexdigest()
    assert {request[2] for request in cloud.http} == {sign.upper()}
    assert "token" not in cloud.http[0][1]
    assert cloud.http[1][1]["token"] == "token-1"


@pytest.mark.parametrize(
    ("answer", "error"),
    [
        ({"success": False, "code": 104}, MowerAuthError),
        ({"success": False, "code": 105}, MowerAuthError),
        ({"success": False, "code": 124}, AccountLockedError),
        ({"success": False, "code": 999}, MowerConnectionError),
        ({"success": True}, MowerConnectionError),
    ],
)
async def test_sign_in_errors(
    cloud: SimulatedCloud, answer: dict, error: type[Exception]
) -> None:
    cloud.login_answer = answer
    async with ClientSession() as session:
        with pytest.raises(error):
            await sign_in(session, USER, cloud.PASSWORD)


async def test_reads_and_commands(
    cloud: SimulatedCloud, caplog: pytest.LogCaptureFixture
) -> None:
    cloud.enforces_hours = False
    caplog.set_level(logging.DEBUG)
    async with create(cloud) as client:
        data = await client.update()
        assert data.battery_level == 77
        assert client.online
        await client.start()
        await wait_until(lambda: client.data.state_code == StateCode.CUTTING)
        await wait_until(lambda: cloud.heartbeats > 0)
    assert cloud.logins == [2, 3]
    assert cloud.commands.count(0x05) == 1
    # The hash is as good as the password.
    assert cloud.PASSWORD_HASH not in caplog.text
    assert cloud.PASSWORD_HASH.encode().hex(" ") not in caplog.text


async def test_refused_account_is_not_tried_again(cloud: SimulatedCloud) -> None:
    client = create(cloud, "0" * 32)
    for _ in range(3):
        with pytest.raises(MowerAuthError):
            await client.connect()
    assert cloud.logins == [2, 3]
    assert not client.connected


async def test_offline_mower_gets_no_commands(cloud: SimulatedCloud) -> None:
    async with create(cloud) as client:
        await client.update()
        cloud.set_online(False)
        await wait_until(lambda: client.online is False)
        with pytest.raises(MowerOfflineError):
            await client.start()
        assert 0x05 not in cloud.commands
        cloud.set_online(True)
        await wait_until(lambda: client.online is True)
        await client.start()


async def test_other_mowers_are_ignored(cloud: SimulatedCloud) -> None:
    async with create(cloud) as client:
        await client.update()
        other = bytes.fromhex("000000000001")
        cloud._write(frame(0, 0x81, other + bytes([StateCode.LIFTED])))
        cloud._write(frame(0x20, 2, other + b"\x00"))
        cloud.set_state(StateCode.CHARGING)
        await wait_until(lambda: client.data.state_code == StateCode.CHARGING)
        assert client.online
        assert client.mac == cloud.mac


async def test_split_frames(cloud: SimulatedCloud) -> None:
    cloud.split_replies = True
    async with create(cloud) as client:
        assert (await client.update()).battery_level == 77


async def test_silent_mower(cloud: SimulatedCloud) -> None:
    cloud.silent_commands = set(range(256))
    async with create(cloud) as client:
        with pytest.raises(MowerTimeoutError):
            await client.update()


async def test_unreachable(cloud: SimulatedCloud) -> None:
    await SimulatedCloud.__aexit__(cloud)
    with pytest.raises(MowerConnectionError):
        await create(cloud).connect()
    async with ClientSession() as session:
        with pytest.raises(MowerConnectionError) as error:
            await sign_in(session, USER, cloud.PASSWORD)
    assert error.value.__cause__ is None
    # Leaving the fixture closes it again.


# --- Integration ---


async def test_entities_and_push(
    hass: HomeAssistant, cloud: SimulatedCloud, entry: MockConfigEntry
) -> None:
    assert entry.state is ConfigEntryState.LOADED
    assert value(hass, "sensor.yard_force_x50i_battery") == "77"
    assert not cloud.http  # the app stays signed in
    await hass.services.async_call(
        "lawn_mower", "start_mowing", {"entity_id": MOWER}, blocking=True
    )
    await wait_until(lambda: value(hass, MOWER) == "mowing")


async def test_offline_and_back(
    hass: HomeAssistant, cloud: SimulatedCloud, entry: MockConfigEntry
) -> None:
    coordinator = entry.runtime_data.coordinator
    cloud.set_online(False)
    await wait_until(lambda: value(hass, MOWER) == STATE_UNAVAILABLE)
    with pytest.raises(HomeAssistantError):
        await coordinator.async_execute(coordinator.client.start())
    await coordinator.async_refresh()
    assert cloud.logins == [2, 3]  # no new login while the mower is off
    cloud.set_online(True)
    await wait_until(lambda: coordinator.client.online is True)
    await coordinator.async_refresh()
    assert value(hass, MOWER) == "paused"


async def start_cloud_flow(hass: HomeAssistant) -> ConfigFlowResult:
    menu = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    return await hass.config_entries.flow.async_configure(
        menu["flow_id"], {"next_step_id": "cloud"}
    )


async def test_add_mower(hass: HomeAssistant, cloud: SimulatedCloud) -> None:
    flow = await start_cloud_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        flow["flow_id"], LOGIN | {CONF_PASSWORD: "wrong"}
    )
    assert result["errors"] == {"base": "invalid_auth"}
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], LOGIN)
    result = await choose_model(hass, result)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == DATA  # without the password itself
    assert result["result"].unique_id == "a1:b2:c3:d4:e5:f6"
    assert value(hass, MOWER) == "paused"
    assert 0x05 not in cloud.commands

    flow = await start_cloud_flow(hass)
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], LOGIN)
    assert result["reason"] == "already_configured"


async def test_choose_mower(hass: HomeAssistant, cloud: SimulatedCloud) -> None:
    cloud.devices.insert(0, ("000000000001", "Other"))
    flow = await start_cloud_flow(hass)
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], LOGIN)
    assert result["step_id"] == "mower"
    assert result["errors"] == {}
    result = await hass.config_entries.flow.async_configure(
        flow["flow_id"], {"mac": "a1b2c3d4e5f6"}
    )
    result = await choose_model(hass, result)
    assert result["data"] == DATA


@pytest.mark.parametrize(
    ("reported", "suggested"),
    [("X100i", "x100i"), ("Yard Force AMIRO400i", "amiro_400i"), ("NX60i", None)]
    + [("", None), (None, None)],
)
async def test_model_from_the_cloud(
    hass: HomeAssistant,
    cloud: SimulatedCloud,
    reported: str | None,
    suggested: str | None,
) -> None:
    cloud.model = reported
    flow = await start_cloud_flow(hass)
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], LOGIN)
    (field,) = result["data_schema"].schema
    assert (field.description or {}).get("suggested_value") == suggested


async def test_retry_needs_no_new_sign_in(
    hass: HomeAssistant, cloud: SimulatedCloud
) -> None:
    cloud.online = False
    flow = await start_cloud_flow(hass)
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], LOGIN)
    assert result["errors"] == {"base": "mower_offline"}
    cloud.online = None  # the cloud does not say
    cloud.silent_commands = set(range(256))
    choice = {"mac": "a1b2c3d4e5f6"}
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], choice)
    assert result["errors"] == {"base": "cloud_no_reply"}
    cloud.silent_commands = set()
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], choice)
    result = await choose_model(hass, result)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert [request[0] for request in cloud.http] == ["login", "devices"]


async def test_account_without_mowers(
    hass: HomeAssistant, cloud: SimulatedCloud
) -> None:
    cloud.devices = []
    flow = await start_cloud_flow(hass)
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], LOGIN)
    assert result["errors"] == {"base": "no_mowers"}


async def test_changed_password(hass: HomeAssistant, cloud: SimulatedCloud) -> None:
    config_entry = MockConfigEntry(
        domain=DOMAIN,
        title="Yard Force X50i",
        data=DATA | {"password_hash": "0" * 32},
        unique_id="a1:b2:c3:d4:e5:f6",
    )
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.state is ConfigEntryState.SETUP_ERROR
    (flow,) = hass.config_entries.flow.async_progress()
    assert flow["context"]["source"] == SOURCE_REAUTH
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], LOGIN)
    await hass.async_block_till_done()
    assert result["reason"] == "account_updated"
    assert config_entry.data == DATA
    assert value(hass, MOWER) == "paused"


async def test_reconfigure_with_another_account(
    hass: HomeAssistant, cloud: SimulatedCloud, entry: MockConfigEntry
) -> None:
    flow = await entry.start_reconfigure_flow(hass)
    assert flow["step_id"] == "account"
    devices, cloud.devices = cloud.devices, [("000000000001", "Other")]
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], LOGIN)
    assert result["errors"] == {"base": "mower_not_in_account"}
    cloud.devices = devices
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], LOGIN)
    await hass.async_block_till_done()
    assert result["reason"] == "account_updated"
