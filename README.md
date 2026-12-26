# Yard Force X50i for Home Assistant

Work in progress towards a Home Assistant custom integration for the Yard Force X50i
robotic mower, which uses the MOWAP app.

**Version 0.1.0 contains only the protocol library. Home Assistant cannot load it yet.**
The protocol comes from static analysis of MOWAP 1.5.2 and has not been tested on a real
mower.

## Library

`custom_components/yardforce_x50i/mowap` talks to the mower over TCP in direct mode
(`11.11.11.254:8088` on the mower's hotspot). It has no dependencies.

```python
async with MowerClient() as client:
    data = await client.update()
    print(data.activity, data.battery_level)
```

- `client.start()`, `stop()` and `dock()` correspond to the start, pause and dock actions
  of Home Assistant's `lawn_mower` entity. `data.activity` uses the same values as
  `LawnMowerActivity`.
- `start()` spins up the blades. Only use it when you can see the mower.
- The library never reconnects or repeats a command by itself.
- It refuses to send a factory reset or a firmware update.

## Checking a real mower

This only reads values and prints all traffic:

```sh
python -m tools.probe               # connected to the mower's hotspot
python -m tools.probe 192.168.1.50  # mower's address on the home network
```

## Development

Requires Python 3.13.

```sh
uv run pytest
uv run ruff check .
```

The tests run against a simulated mower, so they check the library against the analysis,
not against real hardware.

Parts are adapted from [cloudhawk-mower](https://github.com/nathanmarlor/cloudhawk-mower)
(MIT), see
[THIRD_PARTY_NOTICES.md](custom_components/yardforce_x50i/THIRD_PARTY_NOTICES.md).
