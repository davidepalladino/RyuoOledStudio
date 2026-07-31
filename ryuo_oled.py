"""Minimal volatile-text transport for the first-generation ROG Ryuo OLED."""

from __future__ import annotations

import os
from pathlib import Path
import time

USB_VENDOR = "0b05"
USB_PRODUCT = "1887"
REPORT_SIZE = 65


def usb_identity(device: str) -> tuple[str, str, str | None]:
    current = (Path("/sys/class/hidraw") / Path(device).name / "device").resolve()
    for parent in (current, *current.parents):
        vendor, product, serial = parent / "idVendor", parent / "idProduct", parent / "serial"
        if vendor.is_file() and product.is_file():
            return (
                vendor.read_text().strip().lower(),
                product.read_text().strip().lower(),
                serial.read_text().strip() if serial.is_file() else None,
            )
    raise RuntimeError(f"cannot determine USB identity for {device}")


def find_device() -> str:
    matches = []
    for node in sorted(Path("/dev").glob("hidraw*")):
        try:
            vendor, product, _ = usb_identity(str(node))
        except (OSError, RuntimeError):
            continue
        if (vendor, product) == (USB_VENDOR, USB_PRODUCT):
            matches.append(str(node))
    if not matches:
        raise RuntimeError(f"no ROG Ryuo {USB_VENDOR}:{USB_PRODUCT} hidraw device found")
    if len(matches) > 1:
        raise RuntimeError(f"multiple matching devices found; pass --device: {', '.join(matches)}")
    return matches[0]


def verify_device(device: str, serial: str | None = None) -> None:
    vendor, product, actual_serial = usb_identity(device)
    if (vendor, product) != (USB_VENDOR, USB_PRODUCT):
        raise RuntimeError(
            f"refusing {device}: USB identity is {vendor}:{product}, expected "
            f"{USB_VENDOR}:{USB_PRODUCT}"
        )
    if serial is not None and actual_serial != serial:
        raise RuntimeError(f"refusing {device}: serial is {actual_serial!r}, expected {serial!r}")


def report(command: int, payload: bytes) -> bytes:
    if len(payload) > 63:
        raise ValueError("payload exceeds 63-byte HID limit")
    return bytes((0xEC, command)) + payload.ljust(63, b"\0")


def packets(label: str, value: str, unit: str, sensor_type: int) -> list[bytes]:
    label_data = label.encode("utf-8") + b"\0"
    value_data = f"{value} {unit}".rstrip().encode("utf-8") + b"\0"
    if len(label_data) > 51 or len(value_data) > 51:
        raise ValueError("label/value exceeds 50 UTF-8 bytes")
    label_payload, value_payload = bytearray(63), bytearray(63)
    label_payload[:8] = bytes((0x20, 0, 0, 0, 0, 0xFF, 0xFF, 0xFF))
    value_payload[:8] = bytes((0x21, 0, 0, 0, 0, 0xFF, 0xFF, 0xFF))
    label_payload[12 : 12 + len(label_data)] = label_data
    value_payload[12 : 12 + len(value_data)] = value_data
    return [
        report(0x51, b"\x09"),
        report(0x54, bytes((0x10, sensor_type))),
        report(0x54, label_payload),
        report(0x54, value_payload),
    ]


def write_packets(descriptor: int, output: list[bytes]) -> None:
    for packet in output:
        written = os.write(descriptor, packet)
        if written != REPORT_SIZE:
            raise OSError(f"short HID write: {written} of {REPORT_SIZE} bytes")
        time.sleep(0.05)
