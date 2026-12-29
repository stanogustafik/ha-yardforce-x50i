"""Read state, work mode and battery from a mower. Changes nothing on it.

Run from the repository root, connected to the mower's hotspot:
    python tools/probe.py
On the home network, pass the mower's IP address:
    python tools/probe.py 192.168.1.50
"""

from __future__ import annotations

import argparse
import asyncio
import logging
from pathlib import Path
import sys

# Import the library on its own, because the integration around it needs Home Assistant.
sys.path.append(
    str(Path(__file__).parent.parent / "custom_components" / "zapny_yardforce")
)

from mowap import (  # noqa: E402
    DIRECT_HOST,
    DIRECT_PORT,
    Command,
    MowerClient,
    MowerConnectionError,
    MowerTimeoutError,
)

READS = (
    Command.GET_STATE,
    Command.GET_WORK_MODE,
    Command.GET_BATTERY,
    Command.GET_FIRMWARE,
)


async def probe(host: str, port: int) -> None:
    async with MowerClient(host, port) as client:
        print(f"Connected to {host}:{port}")
        for command in READS:
            try:
                await client.request(command)
            except MowerTimeoutError as err:
                print(err)
        print(client.data)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("host", nargs="?", default=DIRECT_HOST)
    parser.add_argument("port", nargs="?", type=int, default=DIRECT_PORT)
    args = parser.parse_args()
    logging.basicConfig(level=logging.DEBUG, format="%(asctime)s %(message)s")
    try:
        asyncio.run(probe(args.host, args.port))
    except MowerConnectionError as err:
        raise SystemExit(str(err)) from err


if __name__ == "__main__":
    main()
