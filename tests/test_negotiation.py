"""Pricing — the offer/counter logic and the private reserve."""

from agenttrust.negotiation import Pricing
from agenttrust.protocol import TASK_OFFER


def test_offer_reveals_only_list_price():
    p = Pricing(list_price=45, min_price=30)
    offer = p.offer("t1", "terraform.generate")
    assert offer["type"] == TASK_OFFER
    assert offer["price"] == 45
    # reserve must never be serialized
    assert "min_price" not in offer and 30 not in offer.values()


def test_counter_at_or_above_reserve_is_accepted_at_countered_price():
    p = Pricing(list_price=45, min_price=30)
    resp = p.respond_to_counter("t1", "cap", proposed_price=35)
    assert resp["price"] == 35


def test_counter_below_reserve_holds_list_price():
    p = Pricing(list_price=45, min_price=30)
    resp = p.respond_to_counter("t1", "cap", proposed_price=20)
    assert resp["price"] == 45


def test_counter_exactly_at_reserve_is_accepted():
    p = Pricing(list_price=45, min_price=30)
    assert p.respond_to_counter("t1", "cap", 30)["price"] == 30


def test_reserve_clamped_to_list_price():
    p = Pricing(list_price=40, min_price=100)
    assert p.min_price == 40


def test_reserve_defaults_to_list_price():
    p = Pricing(list_price=50)
    assert p.min_price == 50


def test_non_numeric_counter_holds_list():
    p = Pricing(list_price=45, min_price=30)
    assert p.respond_to_counter("t1", "cap", "banana")["price"] == 45
