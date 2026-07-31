import unittest

from ryuo_oled import REPORT_SIZE, packets, report


class ProtocolTests(unittest.TestCase):
    def test_report_size_and_padding(self):
        output = report(0x51, b"\x09")
        self.assertEqual(len(output), REPORT_SIZE)
        self.assertEqual(output[:3], bytes((0xEC, 0x51, 0x09)))
        self.assertEqual(output[3:], bytes(62))

    def test_text_offsets(self):
        output = packets("BRAINBOX", "42", "°C", 0x0A)
        self.assertEqual(len(output), 4)
        self.assertTrue(all(len(item) == REPORT_SIZE for item in output))
        self.assertEqual(output[1][:4], bytes((0xEC, 0x54, 0x10, 0x0A)))
        self.assertEqual(output[2][14:23], b"BRAINBOX\0")
        self.assertEqual(output[3][14:21], "42 °C\0".encode())

    def test_rejects_oversized_text(self):
        with self.assertRaises(ValueError):
            packets("x" * 51, "1", "", 0x0A)


if __name__ == "__main__":
    unittest.main()
