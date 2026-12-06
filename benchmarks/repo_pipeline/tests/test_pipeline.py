import unittest

from src.pipeline.aggregator import compute_batch_average
from src.pipeline.exporter import format_csv_row
from src.pipeline.metrics import compute_median
from src.pipeline.runner import sum_csv_line
from src.pipeline.validator import filter_valid_rows


class TestPipeline(unittest.TestCase):
    def test_sum_csv_with_currency(self):
        self.assertAlmostEqual(sum_csv_line(" $10.5, $2.5, 3 "), 16.0)

    def test_batch_average_two_decimals(self):
        self.assertEqual(compute_batch_average([1.0, 2.0, 2.0]), 1.67)

    def test_median_even_length_average(self):
        self.assertEqual(compute_median([1.0, 2.0, 3.0, 4.0]), 2.5)

    def test_validator_keeps_zero_id(self):
        rows = [{"id": "0", "v": "a"}, {"id": "", "v": "b"}, {"id": "1", "v": "c"}]
        self.assertEqual(len(filter_valid_rows(rows)), 2)

    def test_exporter_comma_separated(self):
        self.assertEqual(format_csv_row(["a", 1, "b"]), "a,1,b")


if __name__ == "__main__":
    unittest.main()
