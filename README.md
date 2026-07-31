# ryuo-oled-linux

Experimental Linux text telemetry for the first-generation ASUS ROG Ryuo OLED
(USB ID `0b05:1887`). It writes the cooler's volatile hardware-monitor display
mode directly through `hidraw`; it does **not** upload images, alter firmware,
or persist a new boot image.

The included dashboard rotates through CPU temperature, NVIDIA GPU
temperature, power, estimated fan RPM, GPU utilization, and XMRig hashrate.
Its defaults use five seconds per page and one-second samples, for a 30-second
rotation.

> This is an independent, unofficial community project. ASUS and ROG are
> trademarks of their respective owner. The project is not affiliated with or
> endorsed by ASUS. Hardware support beyond the tested device is unknown.

## Requirements

- Linux with Python 3.11 or newer (standard library only)
- first-generation ROG Ryuo reporting USB ID `0b05:1887`
- read/write permission for its `/dev/hidrawN` node
- `nvidia-smi` for the NVIDIA pages
- Linux `coretemp` hwmon data for CPU temperature
- optional XMRig HTTP API at `http://127.0.0.1:18088/2/summary`

Missing sensor sources display `N/A`; they do not stop the rotation.

## Quick start

Find the device (the script also discovers it automatically):

```sh
lsusb -d 0b05:1887
```

Preview one rotation without touching the display:

```sh
python3 dashboard.py
```

Run one live rotation, then continuous operation:

```sh
sudo python3 dashboard.py --apply
sudo python3 dashboard.py --apply --cycles 0
```

Test a single text screen first if preferred:

```sh
python3 text_test.py --label BRAINBOX --value 42 --unit '°C'
sudo python3 text_test.py --apply --label BRAINBOX --value 42 --unit '°C'
```

The live commands intentionally require `--apply`. Dry-run is always the
default. Use `--device /dev/hidrawN` if automatic discovery is ambiguous, and
optionally pin a known unit with `--serial SERIAL`.

## Run as a system service

The optional installer copies only the three required project files into
`/usr/local/lib/ryuo-oled-linux`, installs a hardened systemd unit, and creates
`/etc/default/ryuo-oled`. It does not enable or start anything automatically:

```sh
sudo ./install-service.sh
sudo systemctl enable --now ryuo-oled.service
systemctl status ryuo-oled.service
journalctl -u ryuo-oled.service
```

Additional dashboard arguments can be placed in `RYUO_OPTIONS` inside
`/etc/default/ryuo-oled`. The service runs as root because access to `hidraw`
is distribution-specific; it uses systemd hardening and writes only volatile
display reports. A dedicated udev rule and unprivileged service account can be
added later.

To remove the service and its deployed copy:

```sh
sudo systemctl disable --now ryuo-oled.service
sudo rm /etc/systemd/system/ryuo-oled.service /etc/default/ryuo-oled
sudo rm -r /usr/local/lib/ryuo-oled-linux
sudo systemctl daemon-reload
```

## Dashboard configuration

Edit the `PAGES` tuple in `dashboard.py` to change order or timing. The fan
page is explicitly an estimate because `nvidia-smi` normally exposes duty
percentage, not tachometer RPM. Change `--gpu-max-rpm` from its default 4500
if the actual maximum of your card is known.

Useful options:

```text
--page-seconds 5
--sample-seconds 1
--xmrig-url http://127.0.0.1:18088/2/summary
--gpu-max-rpm 4500
--cycles 0
```

## Safety and compatibility

- Only the four confirmed volatile text reports are implemented.
- The code checks USB vendor/product identity before opening the device.
- Image-transfer, firmware-update, and persistent-default commands are absent.
- Stop with Ctrl-C. A full power cycle restores the device's stored default
  display if needed.
- This has so far been hardware-tested on one ROG Ryuo I (`0b05:1887`, firmware
  `AURO0-S452-0106`). Other models may use different protocols; do not bypass
  the identity check.

See [PROTOCOL.md](PROTOCOL.md) for the interoperable wire format and
[LEGAL.md](LEGAL.md) for publication boundaries. No ASUS binaries or assets
are included or required.

## Development disclosure

This independent project was developed by Bernd Robertz with assistance from
OpenAI Codex during protocol analysis, implementation, documentation, and
testing. Bernd reviewed the resulting code and documentation and takes
responsibility for publishing and maintaining the project. This disclosure
does not imply endorsement by OpenAI or ASUS.
