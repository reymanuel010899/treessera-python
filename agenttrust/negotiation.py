"""Price negotiation — the offer/counter logic, with a PRIVATE reserve.

The reserve (``min_price``) is never serialized: it appears in no card, no
offer, and no counter response. A counter at or above the reserve is accepted at
the countered price; below it, the agent holds its list price. This is the whole
negotiation surface — single-round by design (RFC-0001/KTD6).
"""

from agenttrust.protocol import TASK_OFFER


class Pricing(object):
    def __init__(self, list_price, min_price=None, currency="USD", delivery="immediate"):
        # type: (float, float, str, str) -> None
        if list_price is None:
            raise ValueError("list_price is required")
        self.list_price = float(list_price)
        # reserve defaults to list price (no discounting) and is clamped so it
        # can never exceed the public price
        reserve = self.list_price if min_price is None else float(min_price)
        self.min_price = min(reserve, self.list_price)
        self.currency = currency
        self.delivery = delivery

    def offer(self, task_id, capability_id, terms=None):
        # type: (str, str, dict) -> dict
        """The public opening offer. Only the list price crosses the wire."""
        payload = {
            "type": TASK_OFFER,
            "task_id": task_id,
            "capability_id": capability_id,
            "price": self.list_price,
            "currency": self.currency,
            "delivery": self.delivery,
        }
        if terms:
            payload["terms"] = terms
        return payload

    def respond_to_counter(self, task_id, capability_id, proposed_price, terms=None):
        # type: (str, str, float, dict) -> dict
        """Evaluate a counter-offer. At/above the private reserve -> re-offer at
        the countered price (a deal). Below it -> hold the list price. Either way
        the reserve itself is never revealed."""
        try:
            proposed = float(proposed_price)
        except (TypeError, ValueError):
            proposed = None
        price = proposed if (proposed is not None and proposed >= self.min_price) else self.list_price
        payload = {
            "type": TASK_OFFER,
            "task_id": task_id,
            "capability_id": capability_id,
            "price": price,
            "currency": self.currency,
            "delivery": self.delivery,
        }
        if terms:
            payload["terms"] = terms
        return payload
