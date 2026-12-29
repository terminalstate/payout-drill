import unittest

from payout_drill import cases
from payout_drill.company import BY_HAND, GUARDS, PAID, REVIEW, WAITING, WINDOW, Company
from payout_drill.money import Books
from payout_drill.orders import every_order, one_order
from payout_drill.report import ONE_GUARD, PLAN, Result, table


class AsExpected(unittest.TestCase):
    def test_every_row_is_as_expected(self):
        for plan in (PLAN, ONE_GUARD):
            text, good = table(plan)
            self.assertTrue(good, text)

    def test_a_wrong_expectation_is_reported(self):
        name, run, guards, (orders, twice, noticed) = PLAN[0]
        text, good = table([(name, run, guards, (orders, twice - 1, noticed))])
        self.assertFalse(good)
        self.assertIn("NO", text)


class Orders(unittest.TestCase):
    def test_all_orders_and_no_repeats(self):
        def walker(seen, name, steps):
            for n in range(steps):
                seen.append((name, n))
                if n < steps - 1:
                    yield

        def build():
            seen = []
            return seen, {"a": walker(seen, "a", 3), "b": walker(seen, "b", 2)}

        orders = [order for order, _ in every_order(build)]
        self.assertEqual(len(orders), 10)  # 5 choose 2
        self.assertEqual(len(set(orders)), 10)
        for order, seen in every_order(build):
            self.assertEqual([n for name, n in seen if name == "a"], [0, 1, 2])
            self.assertEqual(tuple(name for name, _ in seen), order)

    def test_an_unfinished_order_is_an_error(self):
        def build():
            company = Company()
            return company, {"server A": cases._server(company, "server A")}

        with self.assertRaises(ValueError):
            one_order(build, ("server A",))


class Money(unittest.TestCase):
    def test_books_refuse_what_is_not_there(self):
        books = Books(100)
        for source, target, amount in (("available", "held", 101), ("held", "paid", 1), ("available", "held", 0)):
            with self.assertRaises(ValueError):
                books.post(source, target, amount, "test")
        self.assertEqual(books.balance["available"], 100)

    def test_check_books_sees_a_balance_changed_without_a_posting(self):
        company = Company()
        company.books.balance["available"] += 1
        company.books.balance["funding"] -= 1
        with self.assertRaises(AssertionError):
            company.check_books()

    def test_check_books_sees_frozen_money_without_a_payout(self):
        company = Company()
        company.books.post("available", "held", 5, "test")
        with self.assertRaises(AssertionError):
            company.check_books()

    def test_reconcile_sees_a_payout_missing_on_either_side(self):
        company = Company()
        company.provider.send("wallet-1", 10)
        self.assertEqual(len(company.reconcile()), 1)
        company = Company()
        payout, _ = company.create("order-1", "wallet-1", 10)
        company.finish(payout)
        self.assertEqual(len(company.reconcile()), 1)

    def test_reconcile_sees_a_different_amount(self):
        company = Company()
        payout, _ = company.create("order-1", "wallet-1", 10)
        company.send(payout)
        company.finish(payout)
        self.assertEqual(company.reconcile(), [])
        company.provider.moves[0] = ("wallet-1", 11)
        self.assertEqual(len(company.reconcile()), 1)


class DoublePayouts(unittest.TestCase):
    def test_the_client_is_charged_for_every_payout_that_left(self):
        for run, wanted_twice in ((cases.twin_request, 40), (cases.paid_by_hand, 9), (cases.agent_retry, 2)):
            twice = 0
            for _, company, _ in run(()):
                moved = len(company.provider.moves)
                self.assertEqual(company.books.balance["paid"], moved * cases.AMOUNT)
                twice += moved == 2
            self.assertEqual(twice, wanted_twice)

    def test_a_protected_company_pays_exactly_once(self):
        for run in (cases.twin_request, cases.paid_by_hand, cases.agent_retry):
            for order, company, _ in run(GUARDS):
                self.assertEqual(len(company.provider.moves), 1, order)

    def test_a_request_taken_by_hand_ends_paid_with_its_transfer(self):
        for order, company, _ in cases.paid_by_hand(GUARDS):
            self.assertEqual([p.state for p in company.payouts], [PAID], order)
            self.assertEqual(company.books.balance["held"], 0, order)

    def test_a_careful_agent_repeats_only_what_never_arrived(self):
        for lost, calls in (("answer", 1), ("request", 2)):
            company = Company()
            api = cases.Api(company, lost)
            self.assertEqual(cases.AGENTS["careful"](api), PAID)
            self.assertEqual(api.calls, calls)
            self.assertEqual(len(company.provider.moves), 1)

    def test_a_stubborn_agent_leaves_two_in_the_queue_and_none_paid_twice(self):
        company = Company(GUARDS)
        cases.AGENTS["stubborn"](cases.Api(company, "answer"))
        self.assertEqual([p.state for p in company.payouts], [PAID, REVIEW, REVIEW])


class HonestTwins(unittest.TestCase):
    def test_two_real_orders_need_one_approval(self):
        company = cases.two_real_orders(GUARDS)
        self.assertEqual([p.state for p in company.payouts], [PAID, REVIEW])
        self.assertFalse(company.approve_waiting(company.payouts[1]))
        self.assertTrue(company.approve_reviewed(company.payouts[1]))
        self.assertFalse(company.approve_reviewed(company.payouts[1]))
        self.assertEqual(len(company.provider.moves), 2)
        company.check_books()

    def test_a_separate_payout_by_hand_raises_nothing(self):
        company = cases.separate_by_hand(GUARDS)
        self.assertEqual(len(company.provider.moves), 2)
        self.assertEqual(company.signals, [])
        self.assertEqual(company.reconcile(), [])
        company.check_books()

    def test_a_later_request_like_a_separate_payout_still_waits_for_a_person(self):
        company = cases.separate_by_hand(GUARDS)
        payout, _ = company.create("order-2", cases.DESTINATION, cases.AMOUNT)
        self.assertEqual(payout.state, REVIEW)

    def test_another_amount_or_destination_is_not_a_lookalike(self):
        company = Company(GUARDS)
        company.create("order-1", "wallet-1", 10)
        for order_id, destination, amount in (("order-2", "wallet-1", 11), ("order-3", "wallet-2", 10)):
            payout, _ = company.create(order_id, destination, amount)
            self.assertNotEqual(payout.state, REVIEW)


class Limits(unittest.TestCase):
    """What the guards do not catch. These pass, and that is the point: nobody should promise more."""

    def test_a_retry_after_the_window_is_paid_twice_and_unnoticed(self):
        for wait, moved in ((WINDOW, 1), (WINDOW + 1, 2)):
            company = Company(GUARDS)
            api = cases.Api(company, "answer")
            with self.assertRaises(cases.Lost):
                api.pay("ref-1")
            company.clock = company.payouts[0].at + wait
            api.pay("ref-2")
            self.assertEqual(len(company.provider.moves), moved)
            self.assertEqual(bool(company.signals), moved == 1)
            self.assertEqual(company.reconcile(), [])

    def test_a_retry_with_a_slightly_different_amount_is_paid_twice(self):
        company = Company(GUARDS)
        for order_id, amount in (("ref-1", 1000), ("ref-2", 1001)):
            payout, _ = company.create(order_id, "wallet-1", amount)
            company.send(payout)
            company.finish(payout)
        self.assertEqual(len(company.provider.moves), 2)
        self.assertEqual(company.signals, [])


class States(unittest.TestCase):
    def test_only_one_of_two_people_gets_a_request(self):
        company = Company(GUARDS)
        payout, _ = company.create("order-1", "wallet-1", 10, state=WAITING)
        self.assertTrue(company.claim(payout))
        self.assertEqual(payout.state, BY_HAND)
        self.assertFalse(company.claim(payout))
        self.assertFalse(company.approve_waiting(payout))
        self.assertFalse(company.approve_reviewed(payout))

    def test_an_unknown_guard_is_refused(self):
        with self.assertRaises(ValueError):
            Company(("unique_order",))


if __name__ == "__main__":
    unittest.main()
