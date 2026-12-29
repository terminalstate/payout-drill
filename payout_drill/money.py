"""The provider that moves the money and the books that say it moved."""


class Provider:
    """What really left. The company only sees this through `report`."""

    def __init__(self):
        self.moves = []

    def send(self, destination, amount):
        self.moves.append((destination, amount))
        return "tr_%d" % len(self.moves)

    def report(self):
        return {"tr_%d" % (n + 1): move for n, move in enumerate(self.moves)}


class Books:
    """Double entry: each posting takes from one account what it adds to another."""

    def __init__(self, opening):
        self.opening = opening
        self.balance = self._start()
        self.postings = []

    def _start(self):
        return {"available": self.opening, "held": 0, "paid": 0, "funding": -self.opening}

    def post(self, source, target, amount, why):
        if amount <= 0:
            raise ValueError("a posting needs a positive amount")
        if source in ("available", "held") and self.balance[source] < amount:
            raise ValueError("not enough money in %s" % source)
        self.balance[source] -= amount
        self.balance[target] += amount
        self.postings.append((source, target, amount, why))

    def replayed(self):
        """The balances again, from the postings alone."""
        out = self._start()
        for source, target, amount, _ in self.postings:
            out[source] -= amount
            out[target] += amount
        return out
