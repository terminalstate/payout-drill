"""The two races of payout-drill in a real PostgreSQL, two sessions at a time.

Needs Docker. Starts a throwaway container without a network, runs five small experiments, removes it.

    python3 postgres/check.py
"""

import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

IMAGE, NAME = "postgres:16-alpine", "payout-drill-check"

SETUP = """
drop table if exists payout, client;
create table client (id int primary key, available bigint);
insert into client values (1, 100);
create table payout (order_id text, client int, destination text, amount bigint, state text);
"""

# Both sessions say "I have looked" with an advisory lock and wait for each other. When one of them is held up by a row
# lock the other gives up waiting after two seconds, which is the point of that experiment.
MEET = """
select pg_advisory_lock_shared(1) \\g /dev/null
do $$ begin
  for n in 1..20 loop
    exit when (select count(*) from pg_locks where locktype = 'advisory' and granted) = 2;
    perform pg_sleep(0.1);
  end loop;
end $$;
"""
LOCK = "select available from client where id = 1 for update \\g /dev/null\n"
SAME_ORDER = "select count(*) as seen from payout where order_id = '%s' \\gset\n"
LOOKALIKE = "select count(*) as seen from payout where client = 1 and destination = 'w' and amount = 5 \\gset\n"
STORE = """
update client set available = available - 5 where id = 1;
insert into payout select '%s', 1, 'w', 5, case when :seen > 0 then 'review' else 'sent' end;
commit;
"""

UNIQUE = "create unique index one_order on payout (order_id);"

# name, extra setup, isolation level, what each session does before it stores, the two order ids, what should be left
EXPERIMENTS = (
    ("same order: check, then store", "", "read committed", SAME_ORDER + MEET, ("a", "a"), ["sent", "sent"]),
    ("same order: unique index", UNIQUE, "read committed", SAME_ORDER + MEET, ("a", "a"), ["sent"]),
    ("same order: serializable, no index", "", "serializable", SAME_ORDER + MEET, ("a", "a"), ["sent"]),
    ("two orders: look, then lock the balance", "", "read committed", LOOKALIKE + MEET + LOCK, ("a", "b"),
     ["sent", "sent"]),
    ("two orders: lock the balance, then look", "", "read committed", LOCK + LOOKALIKE + MEET, ("a", "b"),
     ["review", "sent"]),
)


def docker(*args, **more):
    return subprocess.run(("docker",) + args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, **more)


def psql(sql):
    return docker("exec", "-i", NAME, "psql", "-U", "postgres", "-X", "-q", "-t", "-A", input=sql)


def session(level, before, order_id):
    sql = "begin isolation level %s;\n%s%s" % (level, before, STORE % order_id)
    return psql(sql.replace("'%s'", "'%s'" % order_id)).stdout


def main():
    docker("rm", "-f", NAME)
    started = docker("run", "-d", "--name", NAME, "--network", "none", "-e", "POSTGRES_PASSWORD=x", IMAGE)
    if started.returncode:
        print(started.stdout, file=sys.stderr)
        return 2
    try:
        for _ in range(60):
            # the image starts a temporary server first; only the final one listens on TCP
            if not docker("exec", NAME, "pg_isready", "-h", "127.0.0.1", "-U", "postgres").returncode:
                break
            time.sleep(0.5)
        print(psql("show server_version").stdout.strip())
        good = True
        for name, extra, level, before, orders, expected in EXPERIMENTS:
            psql(SETUP + extra)
            with ThreadPoolExecutor(2) as pool:
                said = list(pool.map(lambda order_id: session(level, before, order_id), orders))
            left = psql("select state from payout order by state").stdout.split()
            errors = [line.split("ERROR:")[1].strip() for text in said for line in text.splitlines() if "ERROR:" in line]
            same = left == expected
            good &= same
            print("%-42s %-16s %s%s" % (name, ", ".join(left), "ok" if same else "NOT %s" % expected,
                                        "   (%s)" % errors[0] if errors else ""))
        return 0 if good else 1
    finally:
        docker("rm", "-f", NAME)


if __name__ == "__main__":
    sys.exit(main())
