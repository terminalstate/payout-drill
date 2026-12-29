"""Runs the cases and answers three questions: did the money leave once, do the records agree, would anyone notice."""

from . import cases
from .company import GUARDS, REVIEW

ALL = GUARDS


def _by_hand_forgetful(guards):
    return cases.paid_by_hand(guards, follows_rule=False)


# name, what runs, guards, then what it should give: orders, paid twice, noticed. Worked out before the first run.
PLAN = (
    ("twin-request", cases.twin_request, (), (46, 40, 0)),
    ("twin-request", cases.twin_request, ALL, (18, 0, 0)),
    ("paid-by-hand", cases.paid_by_hand, (), (10, 9, 0)),
    ("paid-by-hand", cases.paid_by_hand, ALL, (12, 0, 0)),
    ("paid-by-hand, not taken", _by_hand_forgetful, ALL, (10, 5, 5)),
    ("agent-retry", cases.agent_retry, (), (6, 2, 0)),
    ("agent-retry", cases.agent_retry, ALL, (6, 0, 0)),
)

ONE_GUARD = (
    ("twin-request", cases.twin_request, ("unique-order",), (18, 0, 0)),
    ("paid-by-hand", cases.paid_by_hand, ("unique-order",), (10, 9, 0)),
    ("agent-retry", cases.agent_retry, ("unique-order",), (6, 2, 0)),
    ("twin-request", cases.twin_request, ("claim",), (46, 40, 0)),
    ("paid-by-hand", cases.paid_by_hand, ("claim",), (12, 0, 0)),
    ("paid-by-hand, not taken", _by_hand_forgetful, ("claim",), (10, 9, 0)),
    ("agent-retry", cases.agent_retry, ("claim",), (6, 2, 0)),
    ("twin-request", cases.twin_request, ("lookalike",), (18, 0, 0)),
    ("paid-by-hand", cases.paid_by_hand, ("lookalike",), (10, 5, 5)),
    ("agent-retry", cases.agent_retry, ("lookalike",), (6, 0, 0)),
)


class Result:
    """What the runs of one case add up to. Movements are counted at the provider, not in the company's books."""

    def __init__(self, runs):
        self.runs = len(runs)
        self.twice = self.short = self.noticed = self.disagree = self.queued = 0
        self.example = None
        for order, company, wanted in runs:
            company.check_books()
            moved = len(company.provider.moves)
            differences = company.reconcile()
            self.disagree += bool(differences)
            self.queued += any(p.state == REVIEW for p in company.payouts)
            self.short += moved < wanted
            if moved > wanted:
                self.twice += 1
                self.noticed += bool(company.signals or differences)
                self.example = self.example or (order, company)

    @property
    def counted(self):
        return self.runs, self.twice, self.noticed


def _names(guards):
    return "all" if tuple(guards) == ALL else ", ".join(guards) or "none"


def table(plan):
    lines = ["%-24s %-13s %6s %10s %8s %8s %8s  %s" % (
        "case", "guards", "orders", "paid twice", "noticed", "records", "waiting", "as expected")]
    good = True
    for name, run, guards, expected in plan:
        result = Result(run(guards))
        same = result.counted == expected and not result.short
        good &= same
        lines.append("%-24s %-13s %6d %10d %8s %8s %8d  %s" % (
            name, _names(guards), result.runs, result.twice,
            result.noticed if result.twice else "-",
            "%d off" % result.disagree if result.disagree else "agree",
            result.queued, "yes" if same else "NO, expected %d/%d/%d" % expected))
    return "\n".join(lines), good


def story(name):
    """The first order in which an unprotected company pays twice, step by step."""
    for case, run, guards, _ in PLAN:
        if case == name and not guards:
            order, company = Result(run(guards)).example
            lines = ["%s, no guards" % name]
            lines += ["  %-9s %s" % line for line in company.log]
            lines.append("  provider: %d payouts left, %d wanted" % (len(company.provider.moves), 1))
            lines.append("  records: %s" % ("; ".join(company.reconcile()) or "agree with the provider"))
            lines.append("  signals: %s" % ("; ".join(company.signals) or "none"))
            return "\n".join(lines)
    raise KeyError(name)
