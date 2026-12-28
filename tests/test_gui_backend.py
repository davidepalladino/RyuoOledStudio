import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import config
import daemon
from ryuo_oled import REPORT_SIZE
import sensors


class FakeDisplay:
    def __init__(self):
        self.output = []

    def write(self, output):
        self.output.append(output)

    def close(self):
        pass


class ConfigTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "sub" / "config.json"

    def test_round_trip(self):
        pages = [config.Page("a", "CPU °C", 3, False), config.Page("b", "GPU")]
        self.assertIsNone(config.load(self.path))
        config.save(pages, self.path)
        self.assertEqual(config.load(self.path), pages)
        self.assertEqual([item.name for item in self.path.parent.iterdir()], ["config.json"])

    def test_invalid_page_does_not_replace_file(self):
        config.save([config.Page("a", "OK")], self.path)
        for page in (config.Page("a", ""), config.Page("a", "é" * 26), config.Page("a", "x\0"),
                     config.Page("a", "x", 0), config.Page("a", "x", float("nan"))):
            with self.assertRaises(ValueError):
                config.save([page], self.path)
        self.assertEqual(config.load(self.path)[0].label, "OK")

    def test_rejects_malformed_data(self):
        for data in ([], {}, {"pages": [1]}, {"pages": [{"source": "a"}]}):
            with self.assertRaises(ValueError):
                config.parse(data)


class SensorTests(unittest.TestCase):
    def test_nvidia_unsupported_field(self):
        values = sensors.parse_nvidia("39.41, 16.24, [N/A], 0, 792, 240\n")
        self.assertEqual(values["temperature.gpu"], 39.41)
        self.assertNotIn("fan.speed", values)
        self.assertEqual(sensors.parse_nvidia(""), {})

    def test_hwmon_id_ignores_hwmon_number(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            device = root / "0000:06:00.0" / "nvme" / "nvme1"
            device.mkdir(parents=True)
            chip = root / "hwmon7"
            chip.mkdir()
            (chip / "device").symlink_to(device)
            (chip / "name").write_text("nvme\n")
            (chip / "temp1_input").write_text("38850\n")
            sensor, = sensors.hwmon_sensors(root)
            self.assertEqual(sensor.id, "hwmon|nvme|0000:06:00.0|temp1")
            self.assertEqual(sensor.read(), "39")
            (chip / "temp1_input").unlink()
            self.assertIsNone(sensor.read())

    def test_xmrig_hashrate(self):
        for body, expected in ((b'{"hashrate": {"total": [12345.6]}}', "12.35"),
                               (b'{"hashrate": {"total": [null]}}', None), (b"oops", None)):
            with mock.patch("urllib.request.urlopen", return_value=io.BytesIO(body)):
                self.assertEqual(sensors._xmrig_hashrate(), expected)
        with mock.patch("urllib.request.urlopen", side_effect=OSError):
            self.assertIsNone(sensors._xmrig_hashrate())

    def test_ids_are_unique(self):
        ids = [sensor.id for sensor in sensors.discover()]
        self.assertEqual(len(ids), len(set(ids)))


class RunnerTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "config.json"
        self.display = FakeDisplay()

    def test_enabled_pages_in_order_and_missing_sensor(self):
        config.save([config.Page("ram|usage", "RAM", 1), config.Page("ram|usage", "OFF", 1, False),
                     config.Page("gone", "GONE", 1)], self.path)
        daemon.Runner(self.display, self.path).run(once=True)
        full = [output for output in self.display.output if len(output) == 4]
        self.assertEqual([output[2][14:18] for output in full], [b"RAM\0", b"GONE"])
        self.assertTrue(all(len(item) == REPORT_SIZE for output in full for item in output))
        self.assertEqual(full[1][3][14:18], b"N/A\0")

    def test_broken_file_keeps_previous_pages(self):
        config.save([config.Page("ram|usage", "RAM")], self.path)
        runner = daemon.Runner(self.display, self.path)
        self.assertTrue(runner.reload())
        self.path.write_text("{broken")
        self.assertFalse(runner.reload())
        self.assertEqual(runner.pages[0].label, "RAM")
        self.path.write_text(json.dumps({"pages": []}))
        self.assertTrue(runner.reload())
        self.assertEqual(runner.pages, [])


if __name__ == "__main__":
    unittest.main()
