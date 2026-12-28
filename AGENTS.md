# ryuo-oled-studio

Shows sensor values on the OLED of a first-generation ASUS ROG Ryuo (`0b05:1887`).
Based on https://github.com/Eurobertics/ryuo-oled-linux (no remote configured for it); our
work is on branch `main`.

## Commands

```sh
PYTHONPATH=. python3 -m unittest discover -s tests   # no hardware or display needed
python3 daemon.py --dry-run --once         # one rotation, never opens the display
python3 gui.py                             # editor
sudo ./install.sh                          # install or update /opt, restart the service
DESTDIR=/some/empty/dir ./install.sh       # try the installer without root
journalctl --user -u ryuo-oled-user -f
```

## Layout

- `ryuo_oled.py`: display protocol, unchanged from the original project. Its dashboard and root
  service were removed here.
- `sensors.py`: discovers sensors. To add one, add a `Sensor` in `discover()`.
- `config.py`: pages in `~/.config/ryuo-oled/config.json`; validation and atomic save.
- `daemon.py`: user service; the only program that writes to the display. Reloads the
  configuration when the file changes.
- `gui.py`: GTK 4 editor. It never writes to the display: it saves the file and controls the service.

## Rules

- **Display safety:** send only the four volatile reports in `PROTOCOL.md`, built by
  `ryuo_oled.packets()`. Never try unknown commands, image or firmware transfers on the hardware,
  and never bypass `verify_device()`.
- Read `LEGAL.md` before adding protocol details. No ASUS binaries or assets.
- One writer at a time: the original project's root `ryuo-oled.service`, if installed, must not
  run together with `ryuo-oled-user.service`. The daemon waits while the root one is active.
- No root at runtime; only `install.sh` and `uninstall.sh` need it. Device access
  comes from the `uaccess` rule in `udev/`.
- Python standard library plus PyGObject/GTK 4 only; no libadwaita.
- Sensor ids are saved in users' files: keep them stable, never use `hwmonN` or `nvmeN` numbers.
- `nvidia-smi` is slow: never read sensors on the GTK thread.
- Everything is in English: interface, messages, code, comments and docs.
- The installed copy is `/opt/ryuo-oled-studio`: changes here have no effect until `install.sh`
  runs again.
- Add new program files to both `install.sh` and `packaging/stage.sh`. Packages use `/usr` paths,
  never `/opt`, `/usr/local` or `/etc`.
- New runtime dependencies go in `packaging/build-deb.sh`, `packaging/arch/PKGBUILD` and README.
- Releases come from tags `vX.Y.Z` through `.github/workflows/build.yml`. Do not tag or push
  unless asked.
