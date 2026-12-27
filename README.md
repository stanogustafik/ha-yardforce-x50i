# Yard Force X50i for Home Assistant

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="custom_components/yardforce_x50i/brand/dark_logo.png">
  <img alt="Yard Force X50i" src="custom_components/yardforce_x50i/brand/logo.png" height="128">
</picture>

Custom integration for the Yard Force X50i robotic mower, which uses the MOWAP app. It
talks to the mower directly over WiFi, without the manufacturer's cloud.

**The integration has not been tested on a real mower yet.** The protocol comes from static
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

Requires Home Assistant 2026.2 or newer. The integration icon is shown from 2026.3.

## Entities

| Entity | Content |
| --- | --- |
| Lawn mower | Activity, with start, pause and dock. Works with the standard mower cards and actions. |
| Battery | Charge in percent |
| Charging | Whether the mower is charging |
| State | Detailed state, such as lifted, trapped or outside mowing hours |
| Mowing schedule | Switch that turns the schedule in Home Assistant on and off, for example from a weather automation |
| Next scheduled mowing | When the schedule starts the mower next |
| Last fault | The last fault the mower announced. It stays after the fault is gone. |

## Mowing schedule

Administrators find **Mowing** (**Kosenie** in Slovak) in the sidebar. Set the times for
each day there and turn the schedule on. It is off after installation.

- Home Assistant starts the mower at the beginning of each time and sends it back at the
  end. Runs you start yourself outside these times are left alone.
- A start is skipped when the mower reports a problem or cannot be started within
  5 minutes, so it does not set off when somebody switches it on later.
- Nothing is started while Home Assistant is not running, and a missed start is not made up
  for. A due return is, for up to an hour.
- The mower can store a schedule of its own, which may start it at other times. The panel
  shows it. Turn off all mowing days in the MOWAP app to avoid this.

Two things are still to be confirmed on a real mower: that it starts on command while its
own schedule is off, and whether it goes on mowing after recharging within a scheduled
time.

## Safety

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

The images in `custom_components/yardforce_x50i/brand` are rendered from the SVG files in
`assets`. They are original drawings, not official Yard Force artwork.

Parts are adapted from [cloudhawk-mower](https://github.com/nathanmarlor/cloudhawk-mower)
(MIT), see
[THIRD_PARTY_NOTICES.md](custom_components/yardforce_x50i/THIRD_PARTY_NOTICES.md).
