#!/usr/bin/env python3
"""Show the configured pages on the OLED, as the logged-in user (no root)."""

from __future__ import annotations

import argparse
import fcntl
import os
from pathlib import Path
import signal
import subprocess
import sys
import threading

import config
from ryuo_oled import find_device, packets, verify_device, write_packets
import sensors

RETRY_SECONDS = 5
SAMPLE_SECONDS = 1
SYSTEM_SERVICE = "ryuo-oled.service"


def log(message: str) -> None:
    print(message, flush=True)


def system_service_active() -> bool:
    """True while the original root service is also writing to the display."""
    try:
        return subprocess.run(["systemctl", "is-active", "--quiet", SYSTEM_SERVICE],
                              timeout=5).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


class Display:
    def __init__(self, dry_run: bool) -> None:
        self.dry_run = dry_run
        self.descriptor: int | None = None

    def write(self, output: list[bytes]) -> None:
        if self.dry_run:
            return
        if self.descriptor is None:
            device = find_device()
            verify_device(device)
            self.descriptor = os.open(device, os.O_WRONLY | os.O_CLOEXEC)
            log(f"display opened: {device}")
        write_packets(self.descriptor, output)

    def close(self) -> None:
        if self.descriptor is not None:
            os.close(self.descriptor)
            self.descriptor = None


class Runner:
    def __init__(self, display: Display, path: Path | None = None) -> None:
        self.display = display
        self.path = path or config.config_path()
        self.stop = threading.Event()
        self.sensors = {sensor.id: sensor for sensor in sensors.discover()}
        self.pages = config.default_pages(self.sensors.values())
        self.stamp: tuple[int, int] | None = None

    def reload(self) -> bool:
        """Load the configuration if the file changed; keep the old one if it is broken."""
        try:
            info = self.path.stat()
        except OSError:
            return False
        stamp = info.st_mtime_ns, info.st_ino
        if stamp == self.stamp:
            return False
        self.stamp = stamp
        try:
            self.pages = config.load(self.path) or []
        except (OSError, ValueError) as error:
            log(f"configuration ignored: {error}")
            return False
        # Hardware may have appeared since the start.
        self.sensors = {sensor.id: sensor for sensor in sensors.discover()}
        log(f"configuration loaded: {len(self.pages)} pages")
        return True

    def render(self, page: config.Page) -> list[bytes]:
        sensor = self.sensors.get(page.source)
        value = sensor.read() if sensor else None
        if value is None:
            return packets(page.label, "N/A", "", sensor.sensor_type if sensor else sensors.RATE)
        return packets(page.label, value, sensor.unit, sensor.sensor_type)

    def show(self, page: config.Page) -> bool:
        """Show one page for its duration; True when the configuration changed."""
        last = self.render(page)
        self.display.write(last)
        log(f"{page.label}: {last[3][14:].split(bytes(1))[0].decode()}")
        elapsed = 0.0
        while elapsed < page.seconds:
            step = min(SAMPLE_SECONDS, page.seconds - elapsed)
            if self.stop.wait(step):
                return False
            elapsed += step
            if self.reload():
                return True
            if elapsed < page.seconds:
                current = self.render(page)
                if current != last:
                    self.display.write([current[3]])
                    last = current
        return False

    def run(self, once: bool = False) -> None:
        self.reload()
        failure = None
        while not self.stop.is_set():
            active = [page for page in self.pages if page.enabled]
            if not active and not once:
                self.stop.wait(SAMPLE_SECONDS)
                self.reload()
                continue
            try:
                for page in active:
                    if self.stop.is_set() or self.show(page):
                        break
                failure = None
            except (OSError, RuntimeError) as error:
                # Unplugged, suspended, or permission not granted yet: try again.
                self.display.close()
                if once:
                    raise
                if str(error) != failure:
                    failure = str(error)
                    log(f"display unavailable, retrying: {error}")
                self.stop.wait(RETRY_SECONDS)
            if once:
                return


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="print pages, never open the display")
    parser.add_argument("--once", action="store_true", help="one rotation, then exit")
    args = parser.parse_args()

    runner = Runner(Display(args.dry_run))
    for number in (signal.SIGINT, signal.SIGTERM):
        signal.signal(number, lambda *_: runner.stop.set())

    lock = None
    if not args.dry_run:
        runtime = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
        lock = open(Path(runtime) / "ryuo-oled.lock", "w")
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("another instance is already using the display", file=sys.stderr)
            return 1
        if system_service_active():
            log(f"{SYSTEM_SERVICE} (root) is active: waiting for it to stop")
            while system_service_active():
                if runner.stop.wait(RETRY_SECONDS):
                    return 0
    try:
        runner.run(args.once)
    finally:
        runner.display.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
