# payout-drill

A practice payment company with made-up money. It shows three ways one payout leaves twice, what stops each of them, and
what still gets through.

```
git clone https://github.com/terminalstate/payout-drill && cd payout-drill
python3 -m payout_drill
python3 -m payout_drill --story paid-by-hand
```

Python 3.9+, standard library only. No network, no accounts, no real money.

The write-up: [The books matched the provider. The payout left twice.](docs/paid-twice.md)

Or make the payout leave twice yourself, in the browser: https://terminalstate.dev/paid-twice/

## Three ways to pay twice

| Case | What happens |
|---|---|
| `twin-request` | A client's request arrives twice and two servers take it at the same moment |
| `paid-by-hand` | One person pays in the provider's dashboard, the request keeps waiting, another person approves it |
| `agent-retry` | A client's AI agent gets no answer and pays again under a new reference |

The company without guards is not a straw man. It checks whether the order is already there, and at the end of the day it
compares its paid list with the provider's report, both ways.

| Case | Guards | Orders of events | Paid twice | Noticed |
|---|---|---:|---:|---:|
| `twin-request` | none | 46 | 40 | 0 |
| `twin-request` | all | 18 | 0 | |
| `paid-by-hand` | none | 10 | 9 | 0 |
| `paid-by-hand` | all | 12 | 0 | |
| `paid-by-hand`, request not taken first | all | 10 | 5 | 5 |
| `agent-retry` | none | 6 | 2 | 0 |
| `agent-retry` | all | 6 | 0 | |

"Noticed" means a warning was raised or the books disagreed with the provider. Without guards that never happened: both
payouts are written down, so both sides of the comparison agree.

## Three guards

| Guard | What it does |
|---|---|
| `unique-order` | The client's order number is unique in the database, not only looked up before the insert |
| `claim` | A person takes the request before paying it by hand, and nobody else can approve it after that |
| `lookalike` | Same client, destination and amount within ten minutes goes to a person. It looks while holding the lock on the balance |

`python3 -m payout_drill` also runs each case with one guard at a time, which shows how little each covers alone.

## What the guards do not catch

- A payout made by hand without taking the request first. The money has already left from the provider's dashboard, so in
  5 orders of 10 the company can only raise a warning.
- A retry that comes later than ten minutes, or with a slightly different amount. Paid twice, no warning, books agree.
- And they cost something: a client who really wants two equal payouts waits for a person.

These are tests too, in the class `Limits`.

## How it counts

Everyone's actions are cut into steps, one database transaction or one call each, and the program goes through every order
in which those steps can happen. The agent acts alone, so instead of orders it has six runs: three temperaments, and an
answer or a request that gets lost. Payouts are counted at the provider, not in the company's books.

The agents are three short functions, not language models. What real models do after a lost answer is measured in
[double-take](https://github.com/terminalstate/double-take).

## In a real database

The model claims two things about databases, so both are repeated in real ones. `python3 -m unittest` does it with two
threads and SQLite. With Docker, `python3 postgres/check.py` does it with two sessions of PostgreSQL 16:

```
same order: check, then store              sent, sent
same order: unique index                   sent
same order: serializable, no index         sent
two orders: look, then lock the balance    sent, sent
two orders: lock the balance, then look    review, sent
```

## What this is not

A model, not a measurement of any company. One author wrote the rules, the expected numbers and the code, so a green run
says the model is consistent, not that your system behaves this way. There are no fees, currencies, partial payouts or
provider outages in it.

MIT. Questions and corrections: hello@terminalstate.dev
