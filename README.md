# Yard Force X50i for Home Assistant

Custom integration for the Yard Force X50i robotic mower, which uses the MOWAP app. It
talks to the mower directly over WiFi, without the manufacturer's cloud.

**Version 0.1.0 has not been tested on a real mower yet.** The protocol comes from static
analysis of MOWAP 1.5.2.

## Before you install

Home Assistant must be able to reach the mower on TCP port 8088. MOWAP uses this port only
on the mower's own hotspot (direct mode, address `11.11.11.254`). Whether the mower also
answers on the home network is not known yet. You can check it from a computer with
Python 3.13, using a copy of this repository:

```sh
python tools/probe.py 192.168.1.50  # mower's address on the home network
python tools/probe.py               # connected to the mower's hotspot
```

This only reads values and prints all traffic.

## Installation

1. In HACS, open the menu, choose **Custom repositories** and add
   `https://github.com/stanogustafik/ha-yardforce-x50i` as an **Integration**.
2. Download **Yard Force X50i** and restart Home Assistant.
3. Go to **Settings > Devices & services > Add integration**, choose **Yard Force X50i**
   and enter the mower's address.

Requires Home Assistant 2026.2 or newer.

## Entities

| Entity | Content |
| --- | --- |
| Lawn mower | Activity, with start, pause and dock. Works with the standard mower cards and actions. |
| Battery | Charge in percent |
| Charging | Whether the mower is charging |
| State | Detailed state, such as lifted, trapped or outside mowing hours |
| Last fault | The last fault the mower announced. It stays after the fault is gone. |

Starting the mower spins up the blades. Guard automations with conditions, and try it for
the first time with the mower in sight.

The integration never sends a factory reset or a firmware update.

## Troubleshooting

Enable debug logging on the integration page to record all traffic with the mower.

## Development

```sh
uv run pytest
uv run ruff check .
```

The tests run the integration in Home Assistant against a simulated mower. They check it
against the analysis, not against real hardware. The protocol library in
`custom_components/yardforce_x50i/mowap` does not depend on Home Assistant.

Parts are adapted from [cloudhawk-mower](https://github.com/nathanmarlor/cloudhawk-mower)
(MIT), see
[THIRD_PARTY_NOTICES.md](custom_components/yardforce_x50i/THIRD_PARTY_NOTICES.md).
