import pytest

from custom_components.zapny_yardforce.mowap import (
    Command,
    ForbiddenCommandError,
    Frame,
    FrameDecoder,
    encode_command,
    encode_frame,
)
from custom_components.zapny_yardforce.mowap.frame import HEARTBEAT

STATE_REPLY = bytes.fromhex("55AA0900810000000000000C95")


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        (Command.GET_STATE, "55AA08003000000000000037"),
        (Command.GET_BATTERY, "55AA0800830000000000008A"),
        (Command.START, "55AA0800050000000000000C"),
        (Command.STOP, "55AA08002900000000000030"),
        (Command.DOCK, "55AA0800060000000000000D"),
    ],
)
def test_encode_command(command: Command, expected: str) -> None:
    assert encode_command(command) == bytes.fromhex(expected)


def test_heartbeat() -> None:
    assert bytes.fromhex("55AA02030307") == HEARTBEAT


@pytest.mark.parametrize(("group", "command"), [(0x00, 0x0F), (0x03, 0x04)])
def test_dangerous_frames_are_refused(group: int, command: int) -> None:
    with pytest.raises(ForbiddenCommandError):
        encode_frame(group, command)


def test_reset_is_not_a_command() -> None:
    assert 0x0F not in list(Command)


def test_encode_rejects_bad_sizes() -> None:
    with pytest.raises(ValueError):
        encode_frame(0, 0x30, mac=b"\x00")
    with pytest.raises(ValueError):
        encode_frame(0, 0x30, bytes(254))


def test_decode_splits_mac_and_data() -> None:
    raw = encode_command(Command.GET_STATE, b"\x0b", bytes(range(6)))
    assert FrameDecoder().feed(raw) == [Frame(0, 0x30, b"\x0b", bytes(range(6)))]


def test_decode_link_reply_has_no_mac() -> None:
    raw = encode_frame(0x30, 0x03, b"\x1e")
    assert FrameDecoder().feed(raw) == [Frame(0x30, 0x03, b"\x1e")]


def test_decode_byte_by_byte() -> None:
    decoder = FrameDecoder()
    frames = [frame for byte in STATE_REPLY for frame in decoder.feed(bytes([byte]))]
    assert frames == [Frame(0, 0x81, b"\x0c", bytes(6))]


def test_decode_joined_frames_with_garbage() -> None:
    stream = b"\x00\x55" + STATE_REPLY + b"\xaa\x55\xaa\x01" + STATE_REPLY + b"\x55"
    decoder = FrameDecoder()
    assert len(decoder.feed(stream)) == 2
    assert len(decoder.feed(STATE_REPLY[1:])) == 1


def test_decode_skips_bad_checksum() -> None:
    broken = STATE_REPLY[:-1] + b"\x00"
    decoder = FrameDecoder()
    assert len(decoder.feed(broken + STATE_REPLY)) == 1
    assert decoder.checksum_errors == 1
