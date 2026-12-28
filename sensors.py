"""Discovery and reading of the sensors that can be shown on the OLED."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import re
import subprocess
import threading
import time
from typing import Callable
import urllib.request

# Presentation types documented in PROTOCOL.md.
FAN, RATE, TEMPERATURE, ELECTRICAL, UTILIZATION = 0x08, 0x09, 0x0A, 0x0B, 0x0C

HWMON = Path("/sys/class/hwmon")
XMRIG_URL = "http://127.0.0.1:18088/2/summary"
PCI_ADDRESS = re.compile(r"[0-9a-f]{4}:[0-9a-f]{2}:[0-9a-f]{2}\.[0-9a-f]")
NVIDIA_FIELDS = ("temperature.gpu", "power.draw", "fan.speed", "utilization.gpu",
                 "memory.used", "clocks.gr")


@dataclass(frozen=True)
class Sensor:
    id: str            # stable across reboots; stored in the configuration
    name: str          # shown in the GUI
    default_label: str # shown on the OLED unless overridden
    unit: str
    sensor_type: int
    read: Callable[[], str | None]  # formatted value, None when unavailable


def _read_text(path: Path) -> str:
    try:
        return path.read_text().strip()
    except (OSError, UnicodeDecodeError):
        return ""


class _Nvidia:
    """One nvidia-smi call shared by all GPU sensors for a short time."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._values: dict[str, float] = {}
        self._expires = 0.0

    def get(self, field: str) -> float | None:
        with self._lock:
            if time.monotonic() >= self._expires:
                self._values = self._query()
                self._expires = time.monotonic() + 0.8
            return self._values.get(field)

    @staticmethod
    def _query() -> dict[str, float]:
        try:
            output = subprocess.run(
                ["nvidia-smi", f"--query-gpu={','.join(NVIDIA_FIELDS)}",
                 "--format=csv,noheader,nounits"],
                check=True, capture_output=True, text=True, timeout=3).stdout
        except (OSError, subprocess.SubprocessError):
            return {}
        return parse_nvidia(output)


def parse_nvidia(output: str) -> dict[str, float]:
    values = {}
    lines = output.splitlines()
    for field, text in zip(NVIDIA_FIELDS, lines[0].split(",") if lines else ()):
        try:
            values[field] = float(text)
        except ValueError:  # "[N/A]" for fields the card does not support
            pass
    return values


class _CpuUsage:
    """CPU load between two reads of /proc/stat."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._last = self._sample()
        self._value: float | None = None

    @staticmethod
    def _sample() -> tuple[int, int]:
        fields = [int(item) for item in _read_text(Path("/proc/stat")).splitlines()[0].split()[1:9]]
        return sum(fields), fields[3] + fields[4]

    def read(self) -> str | None:
        with self._lock:
            total, idle = self._sample()
            elapsed = total - self._last[0]
            # Too short an interval gives meaningless numbers: keep the last value.
            if elapsed >= 20:
                self._value = 100 * (1 - (idle - self._last[1]) / elapsed)
                self._last = total, idle
            return None if self._value is None else str(round(self._value))


def _ram_usage() -> str | None:
    try:
        info = dict(line.split(":", 1) for line in Path("/proc/meminfo").read_text().splitlines())
        total, free = (int(info[key].split()[0]) for key in ("MemTotal", "MemAvailable"))
        return str(round(100 * (1 - free / total)))
    except (OSError, KeyError, ValueError):
        return None


def _xmrig_hashrate() -> str | None:
    try:
        with urllib.request.urlopen(XMRIG_URL, timeout=2) as response:
            return f"{float(json.load(response)['hashrate']['total'][0]) / 1000:.2f}"
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return None


def _hwmon_reader(path: Path, divisor: int) -> Callable[[], str | None]:
    def read() -> str | None:
        try:
            return str(round(int(path.read_text()) / divisor))
        except (OSError, ValueError):
            return None
    return read


def _location(directory: Path) -> str:
    """Identify a chip without relying on hwmonN/nvmeN, which change between boots."""
    resolved = (directory / "device").resolve()
    addresses = PCI_ADDRESS.findall(str(resolved))
    if addresses:
        return addresses[-1]
    return "" if "thermal_zone" in resolved.name else resolved.name


def hwmon_sensors(root: Path = HWMON) -> list[Sensor]:
    found = []
    for directory in sorted(root.glob("hwmon*")):
        chip = _read_text(directory / "name")
        if not chip:
            continue
        model = _read_text(directory / "device" / "model") if chip == "nvme" else ""
        location = _location(directory)
        for kind, divisor, unit, sensor_type in (
                ("temp", 1000, "°C", TEMPERATURE), ("fan", 1, "RPM", FAN)):
            for path in sorted(directory.glob(f"{kind}[0-9]*_input")):
                channel = path.name.removesuffix("_input")
                label = _read_text(directory / f"{channel}_label")
                if chip == "coretemp" and label == "Package id 0":
                    name, short = "CPU temperature", "CPU TEMP"
                else:
                    name = f"{model or chip}: {label or channel}"
                    short = f"{'NVME' if chip == 'nvme' else label or chip}".upper()[:16]
                found.append(Sensor(f"hwmon|{chip}|{location}|{channel}", name, short, unit,
                                    sensor_type, _hwmon_reader(path, divisor)))
    return found


def discover() -> list[Sensor]:
    gpu, cpu = _Nvidia(), _CpuUsage()

    def nvidia(field: str, decimals: int = 0) -> Callable[[], str | None]:
        def read() -> str | None:
            value = gpu.get(field)
            return None if value is None else f"{value:.{decimals}f}"
        return read

    main = [
        Sensor("nvidia|temperature.gpu", "GPU temperature", "GPU TEMP", "°C", TEMPERATURE,
               nvidia("temperature.gpu")),
        Sensor("nvidia|power.draw", "GPU power", "GPU POWER", "W", ELECTRICAL,
               nvidia("power.draw", 1)),
        Sensor("nvidia|fan.speed", "GPU fan", "GPU FAN", "%", FAN, nvidia("fan.speed")),
        Sensor("nvidia|utilization.gpu", "GPU usage", "GPU USAGE", "%", UTILIZATION,
               nvidia("utilization.gpu")),
        Sensor("nvidia|memory.used", "GPU memory used", "GPU MEM", "MiB", UTILIZATION,
               nvidia("memory.used")),
        Sensor("nvidia|clocks.gr", "GPU clock", "GPU CLOCK", "MHz", RATE, nvidia("clocks.gr")),
        Sensor("cpu|usage", "CPU usage", "CPU USAGE", "%", UTILIZATION, cpu.read),
        Sensor("ram|usage", "RAM usage", "RAM USAGE", "%", UTILIZATION, _ram_usage),
        Sensor("xmrig|hashrate", "XMRig", "XMRIG", "kH/s", RATE, _xmrig_hashrate),
    ]
    hardware = hwmon_sensors()
    package = [item for item in hardware if item.name == "CPU temperature"]
    return package + main + [item for item in hardware if item not in package]
