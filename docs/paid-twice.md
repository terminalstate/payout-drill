# The books matched the provider. The payout left twice.

A client asks for a payout. Large ones wait for a person to approve them.

```
Ann       sees payout 1 waiting
Ann       pays in the provider's dashboard
Ann       writes the payment down
Bob       sees payout 1 waiting
Bob       approves payout 1, it goes out
```

Ann paid and recorded it. Bob approved a request that was waiting. Each step looks reasonable, and the client got the money
twice.

At the end of the day the company compares its list of payouts with the provider's report. Two payouts here, two payouts
there, same amounts, same destination. Everything matches.

## Reconciliation answers a different question

It asks whether what you wrote down is what left. In a double payout it is: both were sent and both were recorded. The
report is correct and useless, because the comparison that would show the problem is a different one: **what left against
what was asked for.**

I wanted to know how often the daily comparison helps, so I built a small payment company with made-up money, let three
things go wrong in it, and went through every order in which the steps can happen. The code is
[payout-drill](https://github.com/terminalstate/payout-drill), standard library Python, and it takes less than a second.

| What goes wrong | Orders of events | Paid twice | Seen by the daily comparison |
|---|---:|---:|---:|
| The same request, taken by two servers at once | 46 | 40 | 0 |
| Paid by hand while the request waits | 10 | 9 | 0 |
| An AI agent retries after a lost answer | 6 | 2 | 0 |

These are counts of orderings, not odds. In production the bad ones may be rare. What matters is the last column.

## The same request twice

The code asks "do we already have this order?", hears no, and stores it. Two servers can both hear no. This one is well
known, and the answer is too: a unique index on the client's order number, so that the database refuses the second row.
With it the company in the model paid once in all 18 orders.

Of the three, it is the only one that a unique order number settles.

## Paid by hand

There is no duplicate request here. There is one request and one payment that nobody connected to it.

What helps is an order of work: take the request first, then pay. Taking it changes its state, and Bob's button stops
working. In the model that gives one payout in all 12 orders.

If Ann skips that step, nothing on your side can stop it. The money left from the provider's dashboard, outside your system. The
best you can do is look for a waiting or paid twin at the moment she writes the payment down. That still paid twice in 5
orders of 10, but it raised a warning in every one of them. A process on the way in, an alarm for when it is skipped.

## The agent that asks again

A program that gets no answer cannot tell "it failed" from "it worked and I did not hear". A careful one asks first. A naive
one pays again, often under a new reference, because as far as it knows this is a new attempt.

A unique order number does nothing here: the numbers differ. What is left is likeness. Same client, same destination, same
amount, within ten minutes: hold the second one and let a person decide.

There is a detail that decides whether this works. The check has to run while you hold the lock on the client's balance.
In PostgreSQL, two sessions, two different order numbers:

```
look for a twin, then lock the balance    sent, sent
lock the balance, then look for a twin    review, sent
```

Same query, same lock, other order. In the first version both sessions look before either has stored anything. You are
probably taking that lock anyway, to freeze the money. Move the check below it.

## What still gets through

Ten minutes is a guess. A retry after eleven is paid twice, with no warning, and the books agree. So is a retry for 1001
instead of 1000. A wider window catches more and stops more honest payouts, because some clients do ask for the same amount
twice in a day, and each of them now waits for a person. I do not know the right width for your clients. Your own payouts
from last month do.

## The comparison to add

Group what left by destination and amount, and put next to it how many times it was asked for. Count refused and cancelled
requests as well, they are still requests.

```sql
with sent_twice as (
  select destination, amount, currency, min(sent_at) as first_sent, count(*) as sent
  from payouts
  where sent_at >= now() - interval '60 days'
  group by destination, amount, currency, date_trunc('day', sent_at)
  having count(*) > 1
)
select s.*, (
  select count(distinct r.order_number) from requests r
  where r.destination = s.destination and r.amount = s.amount and r.currency = s.currency
    and r.created_at between s.first_sent - interval '3 days' and s.first_sent + interval '1 day'
) as asked
from sent_twice s
order by s.amount desc;
```

Look first at the rows where `sent` is larger than `asked`. They are questions, not verdicts: a payout can bounce and be
sent again, a client can ask in a chat. It splits the day at midnight, so a pair at 23:59 and 00:01 is missed.

It finds Ann's payment and the request that was taken twice. It does not find the agent: a retry under a new number counts
as asked twice, the same as a client who wanted two, and a retry for 1001 is not in the list at all.

`payouts` has to include the ones made by hand. If those live in a spreadsheet, start there.

## How far to trust this

It is a model. I wrote the rules, worked out the expected numbers before the first run, and wrote the code, so agreement
between them shows that the model does what I think it does, not that your company behaves this way. The two claims about
databases do not depend on the model: they are repeated in SQLite and in PostgreSQL 16, and the scripts are in the
repository.

If you run the query and it finds something, or finds only noise, I would like to hear which: hello@terminalstate.dev
