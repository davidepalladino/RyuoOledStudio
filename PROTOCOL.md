# Volatile text protocol

Tested target: first-generation ASUS ROG Ryuo, USB `0b05:1887`, firmware
`AURO0-S452-0106`.

Each HID report is 65 bytes. Byte 0 is report ID `0xec`, byte 1 is the command,
and the remaining 63 bytes are a zero-padded payload. A text screen consists
of these four reports:

```text
ec 51 09
ec 54 10 TYPE
ec 54 20 00 00 00 00 ff ff ff 00 00 00 00 LABEL NUL
ec 54 21 00 00 00 00 ff ff ff 00 00 00 00 VALUE NUL
```

`LABEL` and `VALUE` begin at full report byte 14 (zero-based offset 14) and are
UTF-8, NUL-terminated, and limited to 51 bytes including the terminator. The
rest of every report is zero-filled.

Hardware-tested presentation types include `0x08` for fan/RPM, `0x09` for a
rate-style page, `0x0a` for temperature, and `0x0b` for electrical values.
`0x0c` is used by this project for utilization and has been visually tested on
the target device.

Changing a page sends all four reports. Updating only its value can be done by
resending the fourth report. These writes affect the active display; this
project deliberately does not describe or implement image/firmware transfer.
