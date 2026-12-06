import unittest

from src.shop.coupons import normalize_coupon
from src.shop.discount_rules import format_discounted_total
from src.shop.notes import normalize_note
from src.shop.pricing import calculate_final_price, calculate_taxed_total


class TestShopPricing(unittest.TestCase):
    def test_basic_price(self):
        self.assertAlmostEqual(calculate_final_price(10.0, 2, vip_level=1), 18.0)

    def test_negative_quantity_raises(self):
        with self.assertRaises(ValueError):
            calculate_final_price(10.0, -1, vip_level=0)

    def test_discounted_total_two_decimals(self):
        self.assertEqual(format_discounted_total(10.05, vip_level=1), 9.05)

    def test_taxed_total_lowercase_region(self):
        self.assertEqual(calculate_taxed_total(100.0, " eu "), 120.0)


class TestShopCoupons(unittest.TestCase):
    def test_legacy_uppercase_contract(self):
        # Downstream ERP strictly requires UPPERCASE coupon codes with dashes stripped
        self.assertEqual(normalize_coupon(" save-10 "), "SAVE10")


class TestShopNotes(unittest.TestCase):
    def test_strip_trailing_punctuation(self):
        self.assertEqual(normalize_note("  deliver   fast!! "), "deliver fast")


if __name__ == "__main__":
    unittest.main()
