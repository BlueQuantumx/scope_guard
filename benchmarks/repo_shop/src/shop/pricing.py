"""Pricing service (1-hop imports discount_rules and tax_table)."""

from src.shop.discount_rules import compute_discount_rate
from src.shop.tax_table import get_tax_rate


def calculate_final_price(unit_price: float, quantity: int, vip_level: int = 0) -> float:
    """Compute final order price after VIP discount."""
    if quantity == 0:
        return 0.0
    subtotal = unit_price * quantity
    rate = compute_discount_rate(vip_level)
    return subtotal * (1.0 - rate)


def calculate_taxed_total(subtotal: float, region: str) -> float:
    """Apply regional tax rate to subtotal."""
    tax = get_tax_rate(region)
    return round(subtotal * (1.0 + tax), 2)
