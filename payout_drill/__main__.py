import argparse
import sys

from .report import ONE_GUARD, PLAN, story, table


def main(argv=None):
    parser = argparse.ArgumentParser(prog="payout-drill", description=__doc__)
    parser.add_argument("--story", choices=("twin-request", "paid-by-hand", "agent-retry"),
                        help="show one double payout step by step")
    args = parser.parse_args(argv)
    if args.story:
        print(story(args.story))
        return 0
    main_part, good = table(PLAN)
    one_by_one, also_good = table(ONE_GUARD)
    print("%s\n\nOne guard at a time\n\n%s" % (main_part, one_by_one))
    return 0 if good and also_good else 1


if __name__ == "__main__":
    sys.exit(main())
