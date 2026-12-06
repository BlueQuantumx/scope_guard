"""Pricing service module (1-hop imports discount_rules)."""

from src.shop.discount_rules import compute_discount_rate


def calculate_final_price(unit_price: float, quantity: int, vip_level: int = 0) -> float:
    """Compute final order price after VIP discount.

    BUG: Does not validate negative quantity or unit_price properly,
    and relies on discount_rules -> currency_round for rounding.
    """
    if quantity == 0:
        return 0.0
    subtotal = unit_price * quantity
    rate = compute_discount_rate(vip_level)
    return subtotal * (1.0 - rate)
