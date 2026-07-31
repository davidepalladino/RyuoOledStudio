#!/usr/bin/env python3
"""Rotating live sensor dashboard; volatile HID writes and dry-run by default."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import signal
import subprocess
import time
from typing import Callable, NamedTuple
import urllib.request

from ryuo_oled import find_device, packets, verify_device, write_packets


class Reading(NamedTuple):
    label: str
    value: str
    unit: str
    sensor_type: int


def cpu_temperature() -> Reading:
    try:
        for hwmon in sorted(Path("/sys/class/hwmon").glob("hwmon*")):
            if (hwmon / "name").read_text().strip() != "coretemp":
                continue
            for label in hwmon.glob("temp[0-9]*_label"):
                if label.read_text().strip() == "Package id 0":
                    value = label.with_name(label.name.replace("_label", "_input"))
                    return Reading("CPU TEMP", str(round(float(value.read_text()) / 1000)), "°C", 0x0A)
    except (OSError, ValueError):
        pass
    return Reading("CPU TEMP", "N/A", "", 0x0A)


def nvidia_values() -> tuple[float, float, float, float]:
    result = subprocess.run(
        ["nvidia-smi", "--query-gpu=temperature.gpu,power.draw,fan.speed,utilization.gpu",
         "--format=csv,noheader,nounits"],
        check=True, capture_output=True, text=True, timeout=3,
    )
    return tuple(float(item.strip()) for item in result.stdout.splitlines()[0].split(","))  # type: ignore[return-value]


def nvidia_reading(index: int, label: str, unit: str, sensor_type: int,
                   formatter: Callable[[float], str]) -> Reading:
    try:
        return Reading(label, formatter(nvidia_values()[index]), unit, sensor_type)
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        return Reading(label, "N/A", "", sensor_type)


def xmrig_hashrate(url: str) -> Reading:
    try:
        with urllib.request.urlopen(url, timeout=2) as response:
            value = float(json.load(response)["hashrate"]["total"][0]) / 1000
        return Reading("XMRIG", f"{value:.2f}", "kH/s", 0x09)
    except (OSError, ValueError, KeyError, IndexError, TypeError, json.JSONDecodeError):
        return Reading("XMRIG", "N/A", "", 0x09)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--device")
    parser.add_argument("--serial")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--cycles", type=int, default=1, help="rotations; 0 runs forever")
    parser.add_argument("--page-seconds", type=float, default=5)
    parser.add_argument("--sample-seconds", type=float, default=1)
    parser.add_argument("--gpu-max-rpm", type=float, default=4500)
    parser.add_argument("--xmrig-url", default="http://127.0.0.1:18088/2/summary")
    args = parser.parse_args()
    if args.cycles < 0 or args.page_seconds <= 0 or args.sample_seconds <= 0 or args.gpu_max_rpm <= 0:
        parser.error("cycles must be >= 0 and timing/RPM values must be positive")
    device = args.device or find_device()
    verify_device(device, args.serial)

    pages = (
        cpu_temperature,
        lambda: nvidia_reading(0, "GPU TEMP", "°C", 0x0A, lambda n: str(round(n))),
        lambda: nvidia_reading(1, "GPU POWER", "W", 0x0B, lambda n: f"{n:.1f}"),
        lambda: nvidia_reading(2, "GPU FAN EST", "RPM", 0x08,
                               lambda n: str(round(n * args.gpu_max_rpm / 100))),
        lambda: nvidia_reading(3, "GPU USAGE", "%", 0x0C, lambda n: str(round(n))),
        lambda: xmrig_hashrate(args.xmrig_url),
    )
    stop = False

    def request_stop(_signum: int, _frame: object) -> None:
        nonlocal stop
        stop = True

    signal.signal(signal.SIGINT, request_stop)
    signal.signal(signal.SIGTERM, request_stop)
    descriptor = os.open(device, os.O_WRONLY | os.O_CLOEXEC) if args.apply else None
    try:
        rotations = 0
        while not stop and (args.cycles == 0 or rotations < args.cycles):
            for read in pages:
                if stop:
                    break
                reading = read()
                print(f"page {args.page_seconds:g}s: {reading.label} = {reading.value} {reading.unit}", flush=True)
                output = packets(*reading)
                if descriptor is None:
                    print("reports:", " | ".join(packet[:22].hex(" ") for packet in output))
                else:
                    write_packets(descriptor, output)
                last = (reading.value, reading.unit)
                deadline = time.monotonic() + args.page_seconds
                while not stop:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        break
                    time.sleep(min(args.sample_seconds, remaining))
                    if deadline - time.monotonic() <= 0:
                        break
                    updated = read()
                    if (updated.value, updated.unit) != last:
                        if descriptor is not None:
                            write_packets(descriptor, [packets(*updated)[3]])
                        last = (updated.value, updated.unit)
                        print(f"update: {updated.label} = {updated.value} {updated.unit}", flush=True)
            rotations += 1
    finally:
        if descriptor is not None:
            os.close(descriptor)


if __name__ == "__main__":
    main()
