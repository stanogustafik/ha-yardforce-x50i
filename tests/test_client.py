import asyncio
from collections.abc import AsyncIterator, Callable
from datetime import datetime, time

import pytest

from custom_components.zapny_yardforce.mowap import (
    EMPTY_INTERVAL,
    Activity,
    Command,
    MowerClient,
    MowerConnectionError,
    MowerTimeoutError,
    StateCode,
    TimeInterval,
)

from .simulator import SimulatedMower


def make_client(mower: SimulatedMower, **options: float) -> MowerClient:
    defaults = {"command_gap": 0, "reply_timeout": 0.2}
    return MowerClient(mower.host, mower.port, **(defaults | options))


@pytest.fixture
async def client(mower: SimulatedMower) -> AsyncIterator[MowerClient]:
    async with make_client(mower) as connected:
        yield connected


async def wait_until(condition: Callable[[], bool]) -> None:
    async with asyncio.timeout(3):
        while not condition():  # noqa: ASYNC110
            await asyncio.sleep(0.005)


async def test_update(client: MowerClient) -> None:
    data = await client.update()
    assert data.state is StateCode.STANDBY
    assert data.battery_level == 77


async def test_update_with_split_replies(
    mower: SimulatedMower, client: MowerClient
) -> None:
    mower.split_replies = True
    assert (await client.update()).battery_level == 77


async def test_mac_is_learned_from_replies(
    mower: SimulatedMower, client: MowerClient
) -> None:
    mac, mower.mac = mower.mac, bytes(6)
    await client.update()
    assert client.mac is None
    mower.mac = mac
    await client.update()
    assert client.mac == mac


async def test_update_sends_only_reads(
    mower: SimulatedMower, client: MowerClient
) -> None:
    await client.update()
    assert mower.commands == [0x30, 0x4E, 0x83]


async def test_start_stop_dock(mower: SimulatedMower, client: MowerClient) -> None:
    mower.enforces_hours = False
    for action, activity in (
        (client.start, Activity.MOWING),
        (client.stop, Activity.PAUSED),
        (client.dock, Activity.RETURNING),
    ):
        await action()
        await wait_until(lambda want=activity: client.data.activity is want)
    assert mower.commands == [0x05, 0x29, 0x06]


async def test_settings(mower: SimulatedMower, client: MowerClient) -> None:
    await client.set_cut_days([0, 6])
    await client.set_schedule_interval(1, TimeInterval(time(13), time(14, 5)))
    await client.set_rain_sensor(False)
    await client.set_rain_delay(300)
    await client.set_ultrasonic(True)
    await client.set_clock(datetime(2026, 12, 26, 20, 26))
    sent = [(raw[4], raw[11:-1].hex()) for raw in mower.received if raw[3] == 0]
    assert sent == [
        (0x12, "03"),
        (0x14, "010d000e05"),
        (0x21, "02"),
        (0x33, "012c"),
        (0x55, "01"),
        (0x1A, "07ea0c1a"),
        (0x1C, "141a"),
    ]
    await client.request(Command.GET_SCHEDULE)
    assert client.data.schedule
    assert client.data.schedule[1] == TimeInterval(time(13), time(14, 5))


async def test_wiped_schedule_can_be_restored(
    mower: SimulatedMower, client: MowerClient
) -> None:
    await client.update_settings()
    days, schedule = client.data.cut_days, client.data.schedule
    assert days and schedule
    assert schedule[2] == EMPTY_INTERVAL

    mower.values[0x11] = bytes(1)
    mower.values[0x13] = bytes(12)
    await client.update_settings()
    assert client.data.cut_days == set()
    assert client.data.schedule == (EMPTY_INTERVAL,) * 3

    await client.set_cut_days(days)
    for index, interval in enumerate(schedule):
        await client.set_schedule_interval(index, interval)
    await client.update_settings()
    assert (client.data.cut_days, client.data.schedule) == (days, schedule)


async def test_sensor_settings(client: MowerClient) -> None:
    await client.set_ultrasonic(True)
    await client.set_ultrasonic_distance(40)
    await client.set_edge_cut(False)
    await client.set_cut_width(20)
    await client.set_boundary_signal(2)
    data = await client.update_settings()
    assert data.ultrasonic is True
    assert data.ultrasonic_distance_cm == 40
    assert data.edge_cut is False
    assert data.cut_width_cm == 20
    assert data.boundary_signal == 2
    for invalid in (
        client.set_ultrasonic_distance(61),
        client.set_cut_width(15),
        client.set_boundary_signal(3),
        client.set_rain_delay(60001),
    ):
        with pytest.raises(ValueError):
            await invalid


async def test_unsupported_settings_are_skipped(mower: SimulatedMower) -> None:
    async with make_client(mower, reply_timeout=0.05) as client:
        mower.silent_commands = {0x54, 0x56}
        data = await client.update_settings()
        assert data.boundary_signal == 1
        assert data.ultrasonic is None
        mower.silent_commands = set(range(256))
        with pytest.raises(MowerTimeoutError):
            await client.update_settings()


async def test_push_notifies_listener(
    mower: SimulatedMower, client: MowerClient
) -> None:
    await client.update()
    calls: list[StateCode | None] = []
    remove = client.add_listener(lambda: calls.append(client.data.state))
    mower.set_state(4)
    await wait_until(lambda: calls == [StateCode.LIFTED])
    remove()
    mower.set_state(12)
    await wait_until(lambda: client.data.state is StateCode.CUTTING)
    assert calls == [StateCode.LIFTED]


async def test_failing_listener_does_not_break_the_connection(
    mower: SimulatedMower, client: MowerClient
) -> None:
    def fail() -> None:
        raise RuntimeError

    client.add_listener(fail)
    await client.update()
    assert client.connected


async def test_missing_reply_is_not_repeated(
    mower: SimulatedMower, client: MowerClient
) -> None:
    mower.silent_commands = {0x05}
    with pytest.raises(MowerTimeoutError):
        await client.start()
    assert mower.commands == [0x05]
    await client.update()  # the connection survives


async def test_concurrent_requests(client: MowerClient) -> None:
    frames = await asyncio.gather(
        client.request(Command.GET_STATE),
        client.request(Command.GET_BATTERY),
        client.request(Command.GET_STATE),
    )
    assert [frame.command for frame in frames] == [0x30, 0x83, 0x30]


async def test_notifications_cannot_be_requested(client: MowerClient) -> None:
    with pytest.raises(ValueError):
        await client.request(Command.NOTIFY_STATE)


async def test_disconnect_fails_request_and_allows_reconnect(
    mower: SimulatedMower,
) -> None:
    mower.silent_commands = {0x30}
    client = make_client(mower, reply_timeout=2)
    await client.connect()
    calls: list[bool] = []
    client.add_listener(lambda: calls.append(client.connected))
    request = asyncio.create_task(client.request(Command.GET_STATE))
    await wait_until(lambda: 0x30 in mower.commands)
    mower.disconnect()
    with pytest.raises(MowerConnectionError):
        await request
    assert calls == [False]
    with pytest.raises(MowerConnectionError):
        await client.start()

    mower.silent_commands = set()
    await client.connect()
    assert (await client.update()).battery_level == 77
    await client.close()
    assert not client.connected


async def test_close_right_after_connect(mower: SimulatedMower) -> None:
    client = make_client(mower)
    await client.connect()
    await client.close()
    assert not client.connected


async def test_connection_refused(mower: SimulatedMower) -> None:
    port = mower.port
    await mower.__aexit__()
    with pytest.raises(MowerConnectionError):
        await MowerClient(mower.host, port).connect()


async def test_heartbeat_adopts_the_interval_of_the_mower(
    mower: SimulatedMower,
) -> None:
    mower.heartbeat_reply = 1
    async with make_client(mower, heartbeat_interval=60):
        await wait_until(lambda: mower.heartbeats >= 2)


async def test_silent_mower_is_dropped(mower: SimulatedMower) -> None:
    mower.heartbeat_reply = None
    client = make_client(mower, heartbeat_interval=0.05, first_reply_timeout=0.2)
    async with client:
        await wait_until(lambda: not client.connected)
    assert mower.heartbeats >= 3
