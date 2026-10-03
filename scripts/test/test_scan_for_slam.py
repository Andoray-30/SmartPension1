"""Regression tests for M10 variable sweep lengths and invalid returns."""
import importlib.util
import math
from pathlib import Path
import unittest

SOURCE = (Path(__file__).resolve().parents[2] / "robot_modules" /
          "omniWheelCareRobot/rosCode/src/carebot_navigation/nodes/scan_for_slam.py")
SPEC = importlib.util.spec_from_file_location("scan_for_slam", SOURCE)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class ScanGeometryTests(unittest.TestCase):
    def test_variable_sweeps_share_one_angular_grid(self):
        for count in range(976, 985):
            ranges, intensities, increment = MODULE.resample_scan(
                [2.0] * count, [], 0.0, 2 * math.pi / (count - 1),
                1008, 0.2, 8.0)
            self.assertEqual(len(ranges), 1008)
            self.assertEqual(intensities, [])
            self.assertAlmostEqual(increment, 2 * math.pi / 1007)
            self.assertTrue(all(value == 2.0 for value in ranges))

    def test_invalid_or_out_of_range_beams_are_not_obstacles(self):
        values = [float("nan"), float("inf"), 0.1, 9.0, 2.0]
        result, intensity, _ = MODULE.resample_scan(values, [1, 2, 3, 4, 5],
                                                   0, 0.1, 5, 0.2, 8)
        self.assertTrue(all(math.isinf(value) for value in result[:4]))
        self.assertEqual(result[-1], 2.0)
        self.assertEqual(intensity, [1, 2, 3, 4, 5])

    def test_range_endpoints_and_clockwise_direction_are_preserved(self):
        result, _, increment = MODULE.resample_scan([1, 2, 3], [],
                                                    1, -0.2, 5, 0.2, 8)
        self.assertEqual(result[0], 1)
        self.assertEqual(result[-1], 3)
        self.assertAlmostEqual(increment * 4, -0.4)

    def test_invalid_geometry_is_rejected(self):
        with self.assertRaises(ValueError):
            MODULE.resample_scan([1], [], 0, 0.1, 1008, 0.2, 8)


if __name__ == "__main__":
    unittest.main()
