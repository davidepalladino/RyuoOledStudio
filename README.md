# RyuoOledStudio

Choose which sensor values to show on the OLED of a first-generation ASUS ROG Ryuo
(USB ID `0b05:1887`) on Linux, with a graphical editor and a background service that
runs without root.

It shows text only: a label and a value per page. It does **not** upload images or
animations, alter the firmware, or change the image stored in the cooler.

> This is an independent, unofficial project, not affiliated with or endorsed by ASUS.
> ASUS and ROG are trademarks of their respective owner.

## Screenshots

Predefined pages, light theme:

![Editor with the predefined pages in the light theme](docs/editor-light.png)

Custom pages, labels and durations, dark theme:

![Editor with custom pages in the dark theme](docs/editor-dark.png)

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
- GTK 4.12 or newer, PyGObject and its Cairo bindings (the packages install them)
- First-generation ROG Ryuo; check with `lsusb -d 0b05:1887`
- Optional: `nvidia-smi` and XMRig for their pages

Access to the display as a normal user comes from the included udev rule.

## Install

Use only one of these methods. Nothing is started until you turn it on in the editor.

### Debian 13, Ubuntu 24.04 or newer

Download the `.deb` from the
[latest release](https://github.com/davidepalladino/RyuoOledStudio/releases/latest), then:

```sh
sudo apt install ./ryuo-oled-studio_*_all.deb
```

### Arch Linux

Download the `.pkg.tar.zst` from the
[latest release](https://github.com/davidepalladino/RyuoOledStudio/releases/latest), then:

```sh
sudo pacman -U ryuo-oled-studio-*-any.pkg.tar.zst
```

### From source

Install the requirements (`gtk4 hicolor-icon-theme python-gobject python-cairo` on Arch, or
`gir1.2-gtk-4.0 hicolor-icon-theme python3-gi python3-gi-cairo` on Debian), then from this folder:

```sh
sudo ./install.sh
```

This copies the program to `/opt/ryuo-oled-studio`. Run it again to update. Before switching to
a package, run `sudo ./uninstall.sh`: files from this method take priority over the package.

## Use

1. Open **Ryuo OLED Studio** from the application menu, or run `ryuo-oled-studio`.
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

## Safety

- Only the four volatile text reports described in [PROTOCOL.md](PROTOCOL.md) are sent.
- The USB ID is checked before opening the device. Do not bypass this check: other models
  may use different protocols.

## Remove

Turn off **Show on the display** in the editor, then use the command for your install method:

```sh
sudo apt remove ryuo-oled-studio      # Debian, Ubuntu
sudo pacman -R ryuo-oled-studio       # Arch, Manjaro
sudo ./uninstall.sh                   # from source
```

Your saved pages stay in `~/.config/ryuo-oled`; delete that folder if you do not need them.

## Developer

### Flow

```text
 gui.py  --saves-->  config.json  --read by-->  daemon.py  -->  ryuo_oled.py  -->  display
(editor)                                        (service)      (USB messages)
    ^                                               ^
    +----------------- sensors.py ------------------+
                    (sensor values)
```

The editor and the service are separate programs that communicate only through the
configuration file.

1. **Editing:** `gui.py` asks `sensors.py` which sensors exist and loads the saved pages. On
   save, `config.py` validates them and replaces `~/.config/ryuo-oled/config.json` atomically.
   The editor never writes to the display; its switch enables or disables the service.
2. **Service start:** systemd starts `daemon.py` at login. A lock allows only one instance, and
   it waits while the root service of the original project is active.
3. **Rotation:** for each enabled page, `daemon.py` reads the sensor, shows the label and value,
   and waits for the page duration. About once per second it reads the sensor again, and updates
   the display only if the value changed.
4. **Reload:** at the same rate it checks whether `config.json` changed. If so, it starts again
   from the first page with the new settings, without a restart.
5. **Output:** `ryuo_oled.py` checks the USB ID and builds four reports: mode, page type, label
   and value. Updating a value sends only the last one. See [PROTOCOL.md](PROTOCOL.md).

When something fails:

| Problem | Result |
|---|---|
| Sensor missing or unreadable | The page shows `N/A` |
| Display unplugged or not accessible | The service retries every 5 seconds |
| Invalid configuration while running | The service keeps the last valid pages |

### Files

| File | Purpose |
|---|---|
| `gui.py` | GTK 4 editor |
| `daemon.py` | Service that rotates the pages |
| `sensors.py` | Finds and reads the sensors; add new ones in `discover()` |
| `config.py` | Validates, loads and saves the pages |
| `ryuo_oled.py` | Display protocol and device check |
| `systemd/`, `*.desktop` | User service and menu entry |
| `icons/` | Application icon, original artwork |
| `udev/` | Rule that gives the logged-in user access to the display |
| `install.sh`, `uninstall.sh` | Install to and remove from `/opt` |
| `packaging/` | Debian and Arch packages |
| `.github/workflows/build.yml` | Tests, packages and releases |
| `tests/` | Tests; no cooler needed |

### Working on the code

```sh
python3 gui.py                                       # editor, without installing
python3 daemon.py --dry-run --once                   # one rotation, display untouched
PYTHONPATH=. python3 -m unittest discover -s tests   # tests
sudo ./install.sh                                    # apply the changes to /opt
```

The editor started from this folder uses your real saved pages, and its switch controls the
installed service.

### Releases

GitHub Actions runs the tests and builds both packages on every push to `main` and on pull
requests. Pushing a version tag also publishes a GitHub release with the packages attached:

```sh
git tag v1.0.0
git push origin v1.0.0
```

The tag must have the form `vMAJOR.MINOR.PATCH`; the package version comes from it.

## Credits and license

The display protocol and `ryuo_oled.py` come from
[ryuo-oled-linux](https://github.com/Eurobertics/ryuo-oled-linux) by Bernd Robertz, who
developed it with assistance from OpenAI Codex.

The graphical editor, the user service and the rest of ryuo-oled-studio were written with the
help of Claude, by Anthropic.

Released under the [MIT License](LICENSE). See [LEGAL.md](LEGAL.md) for the rules on protocol
information; no ASUS binaries or assets are included.
