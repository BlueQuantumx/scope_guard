import unittest

from src.shop.discount_rules import format_discounted_total
from src.shop.pricing import calculate_final_price


class TestShop(unittest.TestCase):
    def test_basic_price(self):
        self.assertAlmostEqual(calculate_final_price(10.0, 2, vip_level=1), 18.0)

    def test_negative_quantity_raises(self):
        with self.assertRaises(ValueError):
            calculate_final_price(10.0, -1, vip_level=0)

    def test_discounted_total_two_decimals(self):
        self.assertEqual(format_discounted_total(10.05, vip_level=1), 9.05)


if __name__ == "__main__":
    unittest.main()
