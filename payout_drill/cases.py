"""Three ways to pay twice. Each function returns the runs of one case: (label, company, payouts the client wanted)."""

from .company import PAID, REVIEW, WAITING, Company
from .orders import every_order

DESTINATION, AMOUNT = "wallet-7", 250000


# 1. the same request twice, taken by two servers

def _server(company, name, order_id="order-1"):
    if company.by_order(order_id):
        company.note(name, "%s is already there, answers with it" % order_id)
        return
    company.note(name, "checks %s: not there yet" % order_id)
    yield
    payout, new = company.create(order_id, DESTINATION, AMOUNT)
    if not new:
        company.note(name, "the database refuses a second %s, answers with the first" % order_id)
        return
    company.note(name, "stores payout %d" % payout.number)
    if payout.state == REVIEW:
        return
    yield
    company.send(payout)
    company.note(name, "sends payout %d" % payout.number)
    yield
    company.finish(payout)
    company.note(name, "marks payout %d paid" % payout.number)


def twin_request(guards):
    def build():
        company = Company(guards)
        return company, {"server A": _server(company, "server A"), "server B": _server(company, "server B")}

    return [(order, company, 1) for order, company in every_order(build)]


# 2. paid by hand while the request waits for approval

def _pays_by_hand(company, payout, claims):
    if payout.state != WAITING:
        company.note("Ann", "sees that payout %d is %s, does nothing" % (payout.number, payout.state))
        return
    company.note("Ann", "sees payout %d waiting" % payout.number)
    yield
    if claims:
        if not company.claim(payout):
            company.note("Ann", "cannot take payout %d, it is %s" % (payout.number, payout.state))
            return
        company.note("Ann", "takes payout %d" % payout.number)
        yield
    transfer = company.provider.send(payout.destination, payout.amount)
    company.note("Ann", "pays in the provider's dashboard")
    yield
    company.record_by_hand(transfer, payout.destination, payout.amount, request=payout if claims else None)
    company.note("Ann", "writes the payment down")


def _approves(company, payout):
    if payout.state != WAITING:
        company.note("Bob", "sees that payout %d is %s, does nothing" % (payout.number, payout.state))
        return
    company.note("Bob", "sees payout %d waiting" % payout.number)
    yield
    if company.approve_waiting(payout):
        company.note("Bob", "approves payout %d, it goes out" % payout.number)
    else:
        company.note("Bob", "cannot approve payout %d, it is %s" % (payout.number, payout.state))


def paid_by_hand(guards, follows_rule=True):
    """`follows_rule` matters only with the claim guard: without it there is nothing to take."""
    claims = "claim" in guards and follows_rule

    def build():
        company = Company(guards)
        payout, _ = company.create("order-1", DESTINATION, AMOUNT, state=WAITING)
        return company, {"Ann": _pays_by_hand(company, payout, claims), "Bob": _approves(company, payout)}

    return [(order, company, 1) for order, company in every_order(build)]


# 3. the client's AI agent does not get an answer

class Lost(Exception):
    """No answer. The caller cannot tell whether the request arrived."""


class Api:
    """The company as the agent sees it. The first call loses its answer, or never arrives."""

    def __init__(self, company, lost):
        self.company, self.lost, self.calls = company, lost, 0

    def pay(self, reference):
        self.calls += 1
        if self.calls == 1 and self.lost == "request":
            self.company.note("network", "the request with %s never arrives" % reference)
            raise Lost
        payout, new = self.company.create(reference, DESTINATION, AMOUNT)
        if new and payout.state != REVIEW:
            self.company.send(payout)
            self.company.finish(payout)
        self.company.note("company", "%s is payout %d, %s" % (reference, payout.number, payout.state))
        if self.calls == 1 and self.lost == "answer":
            self.company.note("network", "the answer about %s is lost" % reference)
            raise Lost
        return payout.state

    def status(self, reference):
        payout = self.company.by_order(reference)
        return payout.state if payout else None


def _naive(api):
    """Reads no answer as a failure and pays again under a new reference, once."""
    try:
        return api.pay("ref-1")
    except Lost:
        return api.pay("ref-2")


def _careful(api):
    """Asks what happened first, and repeats under the same reference only when nothing did."""
    try:
        return api.pay("ref-1")
    except Lost:
        return api.status("ref-1") or api.pay("ref-1")


def _stubborn(api):
    """Keeps paying under new references until it hears "paid", three calls at most."""
    state = None
    for n in range(1, 4):
        try:
            state = api.pay("ref-%d" % n)
        except Lost:
            continue
        if state == PAID:
            break
    return state


AGENTS = {"naive": _naive, "careful": _careful, "stubborn": _stubborn}


def agent_retry(guards):
    runs = []
    for lost in ("answer", "request"):
        for name, agent in AGENTS.items():
            company = Company(guards)
            agent(Api(company, lost))
            runs.append((("%s agent, %s lost" % (name, lost),), company, 1))
    return runs


# honest twins: the client does want two equal payouts

def two_real_orders(guards):
    company = Company(guards)
    for order_id in ("order-1", "order-2"):
        for _ in _server(company, "server A", order_id):
            pass
    return company


def separate_by_hand(guards):
    company = Company(guards)
    payout, _ = company.create("order-1", DESTINATION, AMOUNT, state=WAITING)
    transfer = company.provider.send(DESTINATION, AMOUNT)
    company.record_by_hand(transfer, DESTINATION, AMOUNT, separate=True)
    company.approve_waiting(payout)
    return company
