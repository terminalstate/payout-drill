"""The payment company: requests, approvals, payouts by hand, and three guards that can be switched off.

Every method is one step that nothing can interrupt, the way one database transaction is. What can come
between two steps is decided by `orders.py`.
"""

from .money import Books, Provider

GUARDS = ("unique-order", "claim", "lookalike")
WINDOW = 600  # seconds in which two equal payouts look like one paid twice

WAITING, REVIEW, SENDING, BY_HAND, PAID, REJECTED = "waiting", "review", "sending", "by hand", "paid", "rejected"


class Payout:
    def __init__(self, number, order_id, destination, amount, state, at, by_hand=False):
        self.number, self.order_id = number, order_id
        self.destination, self.amount = destination, amount
        self.state, self.at = state, at
        self.by_hand = by_hand
        self.transfer = None

    def looks_like(self, destination, amount, now):
        return (self.destination, self.amount) == (destination, amount) and now - self.at <= WINDOW


class Company:
    def __init__(self, guards=(), opening=1000000):
        unknown = set(guards) - set(GUARDS)
        if unknown:
            raise ValueError("unknown guard: %s" % ", ".join(sorted(unknown)))
        self.guards = frozenset(guards)
        self.provider = Provider()
        self.books = Books(opening)
        self.payouts = []
        self.signals = []
        self.log = []
        self.clock = 0

    # what everyone uses

    def note(self, who, what):
        self.clock += 1
        self.log.append((who, what))

    def signal(self, what):
        self.signals.append(what)
        self.log.append(("SIGNAL", what))

    def by_order(self, order_id):
        for payout in self.payouts:
            if payout.order_id == order_id:
                return payout
        return None

    def _lookalike(self, destination, amount, but=None):
        for payout in self.payouts:
            if payout is not but and payout.state != REJECTED:
                if payout.looks_like(destination, amount, self.clock):
                    return payout
        return None

    def _add(self, order_id, destination, amount, state, **kind):
        payout = Payout(len(self.payouts) + 1, order_id, destination, amount, state, self.clock, **kind)
        self.payouts.append(payout)
        return payout

    # a request through the API

    def create(self, order_id, destination, amount, state=SENDING):
        """Freeze the money and store the request. Holding the balance locks it, so the guards look under that lock."""
        if "unique-order" in self.guards:
            known = self.by_order(order_id)
            if known:
                return known, False
        twin = self._lookalike(destination, amount) if "lookalike" in self.guards else None
        payout = self._add(order_id, destination, amount, REVIEW if twin else state)
        self.books.post("available", "held", amount, "payout %d" % payout.number)
        if twin:
            self.signal("payout %d looks like payout %d, a person has to decide" % (payout.number, twin.number))
        return payout, True

    def send(self, payout):
        payout.transfer = self.provider.send(payout.destination, payout.amount)

    def finish(self, payout):
        payout.state = PAID
        self.books.post("held", "paid", payout.amount, "payout %d" % payout.number)

    # people

    def approve_waiting(self, payout):
        """The usual button: only a request that still waits goes out."""
        return payout.state == WAITING and self._release(payout)

    def approve_reviewed(self, payout):
        """The other button: a person looked at the lookalike and says both are wanted."""
        return payout.state == REVIEW and self._release(payout)

    def _release(self, payout):
        payout.state = SENDING
        self.send(payout)
        self.finish(payout)
        return True

    def claim(self, payout):
        if payout.state != WAITING:
            return False
        payout.state = BY_HAND
        return True

    def record_by_hand(self, transfer, destination, amount, request=None, separate=False):
        """Write down a payout made in the provider's dashboard, and close the request it was made for, if named."""
        if request is not None:
            request.transfer = transfer
            self.finish(request)
            return request
        twin = None
        if "lookalike" in self.guards and not separate:
            twin = self._lookalike(destination, amount)
        payout = self._add(None, destination, amount, PAID, by_hand=True)
        payout.transfer = transfer
        self.books.post("available", "paid", amount, "payout %d by hand" % payout.number)
        if twin and twin.state == WAITING:
            twin.state = REVIEW
            self.signal("payout %d by hand looks like waiting payout %d, now on hold" % (payout.number, twin.number))
        elif twin:
            self.signal("payout %d by hand looks like payout %d, already %s" % (payout.number, twin.number, twin.state))
        return payout

    # the end of the day

    def reconcile(self):
        """The company's paid list against the provider's report, both ways."""
        ours = {p.transfer: (p.destination, p.amount) for p in self.payouts if p.state == PAID}
        theirs = self.provider.report()
        return sorted(
            "%s: books %s, provider %s" % (key, ours.get(key), theirs.get(key))
            for key in set(ours) | set(theirs)
            if ours.get(key) != theirs.get(key)
        )

    def check_books(self):
        """Raise when the model itself is broken; no bad day is allowed to do that."""
        if sum(self.books.balance.values()) != 0:
            raise AssertionError("the books do not add up to zero")
        if self.books.replayed() != self.books.balance:
            raise AssertionError("the balances do not follow from the postings")
        held = sum(p.amount for p in self.payouts if p.state in (WAITING, REVIEW, SENDING, BY_HAND))
        if held != self.books.balance["held"]:
            raise AssertionError("frozen money does not match the open payouts")
