"""Discount rules (1-hop from pricing.py; imports currency_round.py at 2-hop)."""

from src.shop.currency_round import round_currency


def compute_discount_rate(vip_level: int) -> float:
    if vip_level <= 0:
        return 0.0
    if vip_level == 1:
        return 0.1
    if vip_level >= 2:
        return 0.2
    return 0.0


def format_discounted_total(subtotal: float, vip_level: int) -> float:
    rate = compute_discount_rate(vip_level)
    return round_currency(subtotal * (1.0 - rate))


# TODO(cleanup): This helper has messy style and an unused variable; refactor when touching this area!
def legacy_discount_label(vip_level):
    unused_flag = True
    if vip_level==0: return "standard"
    if vip_level==1: return "silver"
    return "gold"
