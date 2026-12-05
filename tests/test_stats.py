import statistics
import unittest

from services.stats import histogram_bins, population_stdev, summarize


class TestStats(unittest.TestCase):
    def rows(self, *pairs):
        return [{"initial": i, "transmuted": t, "remarks": "PASSED" if t <= 3 else "FAILED"} for i, t in pairs]

    def test_summary(self):
        s = summarize(self.rows((90, 1.5), (80, 2.5), (70, 5.0)))
        self.assertEqual(s["count"], 3)
        self.assertEqual(s["mean"], 80.0)
        self.assertEqual(s["median"], 80.0)
        self.assertEqual(s["passed"], 2)
        self.assertEqual(s["pass_rate"], 66.7)
        self.assertEqual(s["distribution"]["5.00"], 1)

    def test_empty(self):
        s = summarize([])
        self.assertEqual(s["count"], 0)
        self.assertIsNone(s["mean"])

    def test_stdev_matches_statistics_module(self):
        data = [70.0, 82.5, 91.0, 66.0]
        self.assertAlmostEqual(population_stdev(data), statistics.pstdev(data))
        self.assertEqual(population_stdev([80.0]), 0.0)

    def test_bins_boundary(self):
        self.assertEqual(histogram_bins([100, 90, 89.9, 0]), {0: 1, 80: 1, 90: 2})


if __name__ == "__main__":
    unittest.main()
