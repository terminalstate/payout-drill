"""The model says two servers can both pass the check, and that a guard has to look under the lock.
Here two threads do it to a real SQLite file. A barrier holds them at the worst moment, so nothing is left to luck."""

import os
import sqlite3
import tempfile
import threading
import unittest


class RealDatabase(unittest.TestCase):
    def two_requests(self, order_ids, unique=False, look="before the lock"):
        folder = tempfile.mkdtemp()
        path = os.path.join(folder, "payouts.db")
        setup = sqlite3.connect(path)
        setup.execute("create table payout (order_id text, destination text, amount integer, state text)")
        if unique:
            setup.execute("create unique index one_order on payout (order_id)")
        setup.commit()
        setup.close()
        both_checked = threading.Barrier(2, timeout=10)
        errors = []

        def request(order_id):
            db = sqlite3.connect(path, timeout=10, isolation_level=None)
            try:
                find = "select count(*) from payout where destination = 'w' and amount = 5"
                if look == "before the lock":
                    seen = db.execute(find).fetchone()[0]
                    both_checked.wait()
                    db.execute("begin immediate")
                else:
                    both_checked.wait()
                    db.execute("begin immediate")
                    seen = db.execute(find).fetchone()[0]
                db.execute("insert into payout values (?, 'w', 5, ?)", (order_id, "review" if seen else "sent"))
                db.execute("commit")
            except sqlite3.IntegrityError:
                db.execute("rollback")
            except Exception as problem:  # a thread must not fail in silence
                errors.append(problem)
            finally:
                db.close()

        threads = [threading.Thread(target=request, args=(order_id,)) for order_id in order_ids]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(20)
        self.assertEqual(errors, [])
        db = sqlite3.connect(path)
        states = sorted(row[0] for row in db.execute("select state from payout"))
        db.close()
        os.remove(path)
        os.rmdir(folder)
        return states

    def test_check_then_store_lets_the_same_order_in_twice(self):
        self.assertEqual(self.two_requests(("order-1", "order-1")), ["sent", "sent"])

    def test_a_unique_order_number_keeps_the_second_out(self):
        self.assertEqual(self.two_requests(("order-1", "order-1"), unique=True), ["sent"])

    def test_a_lookalike_check_before_the_lock_misses(self):
        self.assertEqual(self.two_requests(("ref-1", "ref-2")), ["sent", "sent"])

    def test_the_same_check_under_the_lock_catches(self):
        self.assertEqual(self.two_requests(("ref-1", "ref-2"), look="under the lock"), ["review", "sent"])


if __name__ == "__main__":
    unittest.main()
