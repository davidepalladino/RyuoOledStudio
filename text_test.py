#!/usr/bin/env python3
"""Send one finite volatile text screen; dry-run by default."""

import argparse
import os

from ryuo_oled import find_device, packets, verify_device, write_packets


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--device")
    parser.add_argument("--serial")
    parser.add_argument("--label", default="BRAINBOX")
    parser.add_argument("--value", default="42")
    parser.add_argument("--unit", default="°C")
    parser.add_argument("--type", type=lambda value: int(value, 0), default=0x0A)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    device = args.device or find_device()
    verify_device(device, args.serial)
    output = packets(args.label, args.value, args.unit, args.type)
    for index, packet in enumerate(output, 1):
        print(f"{index}: {packet.hex(' ')}")
    if not args.apply:
        print("dry run only; pass --apply to perform exactly four volatile writes")
        return
    descriptor = os.open(device, os.O_WRONLY | os.O_CLOEXEC)
    try:
        write_packets(descriptor, output)
    finally:
        os.close(descriptor)
    print("completed exactly four writes")


if __name__ == "__main__":
    main()
