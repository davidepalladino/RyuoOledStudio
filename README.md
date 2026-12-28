# ryuo-oled-studio

Choose which sensor values to show on the OLED of a first-generation ASUS ROG Ryuo
(USB ID `0b05:1887`) on Linux, with a graphical editor and a background service that
runs without root.

It shows text only: a label and a value per page. It does **not** upload images or
animations, alter the firmware, or change the image stored in the cooler.

> This is an independent, unofficial project, not affiliated with or endorsed by ASUS.
> ASUS and ROG are trademarks of their respective owner.

## Features

- Enable, reorder, add and remove pages
- Set the label and duration (1 to 600 seconds) of each page
- See live values and an approximate preview while editing
- Apply changes without restarting the service

## Available sensors

| Source | Values |
|---|---|
| Kernel (`/sys/class/hwmon`) | every temperature and fan it exposes: CPU, NVMe, motherboard and others |
| NVIDIA GPU (`nvidia-smi`) | temperature, power, fan %, usage, memory used, clock |
| System (`/proc`) | CPU usage, RAM usage |
| XMRig (`http://127.0.0.1:18088/2/summary`) | hashrate |

The predefined CPU temperature page needs an Intel CPU (`coretemp`). On other CPUs, add the
temperature from the sensor list. Unavailable sensors show `N/A`.

## Requirements

- Linux with systemd and Python 3.11 or newer
- GTK 4.12 or newer and PyGObject (`gtk4` and `python-gobject` on Arch and Manjaro)
- First-generation ROG Ryuo; check with `lsusb -d 0b05:1887`
- Access to the device as a normal user, through a udev `uaccess` rule. The OpenRGB package
  includes one for this cooler.
- Optional: `nvidia-smi` and XMRig for their pages

## Install

From this folder:

```sh
sudo ./install.sh
```

It copies the program to `/opt/ryuo-oled-studio` and adds the menu entry, the user service and
the `ryuo-oled-studio` command. Root is needed only to install: the program runs as your
normal user. Nothing is started until you turn it on.

To update, run `sudo ./install.sh` again from the new version.

## Use

1. Open **Ryuo OLED** from the application menu, or run `ryuo-oled-studio`.
2. Choose the pages and press **Save and apply**.
3. Turn on **Show on the display**.

The service then starts at every login and stops at logout. The last page can stay visible
after it stops; a full power cycle restores the cooler's own screen.

If the root service of the original ryuo-oled-linux project is active, the editor shows a
notice with a button to disable it: only one program should write to the display.

## Troubleshooting

```sh
systemctl --user status ryuo-oled-user     # is the service running?
journalctl --user -u ryuo-oled-user -f     # follow its log
python3 daemon.py --dry-run --once         # one rotation, without touching the display
```

If the display is unplugged or not accessible, the service retries every 5 seconds.

## How it works

```text
gui.py --saves--> config.json --read by--> daemon.py --> ryuo_oled.py --> display
```

| File | Purpose |
|---|---|
| `gui.py` | Editor; never writes to the display |
| `daemon.py` | Service that rotates the pages |
| `sensors.py` | Finds and reads the sensors |
| `config.py` | Validates and saves `~/.config/ryuo-oled/config.json` |
| `ryuo_oled.py` | Display protocol and device check |
| `systemd/`, `*.desktop` | User service and menu entry |
| `install.sh`, `uninstall.sh` | Install to and remove from `/opt` |

To try changes without installing, run `python3 gui.py` from this folder. The switch still
controls the installed service.

Run the tests, which need no cooler:

```sh
PYTHONPATH=. python3 -m unittest discover -s tests
```

## Safety

- Only the four volatile text reports described in [PROTOCOL.md](PROTOCOL.md) are sent.
- The USB ID is checked before opening the device. Do not bypass this check: other models
  may use different protocols.

## Remove

```sh
sudo ./uninstall.sh
rm -r ~/.config/ryuo-oled   # optional: your saved pages
```

Other users who turned the service on should turn it off in the editor first.

## Credits and license

The display protocol and `ryuo_oled.py` come from
[ryuo-oled-linux](https://github.com/Eurobertics/ryuo-oled-linux) by Bernd Robertz, who
developed it with assistance from OpenAI Codex.

The graphical editor, the user service and the rest of ryuo-oled-studio were written with the
help of Claude, by Anthropic.

Released under the [MIT License](LICENSE). See [LEGAL.md](LEGAL.md) for the rules on protocol
information; no ASUS binaries or assets are included.
