"""Command line for the scenarios.

    python -m unitpricing list
    python -m unitpricing quote --scenario sdk_generator --tier Premium --add-on docs_site
    python -m unitpricing value --set 'ai_coding={"study":"metr_2025","applies_to":"all"}'
    python -m unitpricing value --scenario document_api --set buyer.straight_through_rate=0.8
    python -m unitpricing check --scenario sdk_generator
    python -m unitpricing sensitivity --scenario sdk_generator
    python -m unitpricing ai --scenario sdk_generator
    python -m unitpricing support --set team.price_per_resolution=0.99
    python -m unitpricing compare --link 0.6 --probes
    python -m unitpricing summary --scenario document_api

--scenario takes a name from scenarios/ or a path to your own file. --set
changes one input for this run without editing the file. It can be repeated.
"""
from __future__ import annotations

import argparse
import sys

from .agent import path as support_path
from .analysis import sensitivity
from .compare import LINKS, compare, crossover, probes, seed_ranges, sweep, traffic_per_sdk_link
from .scenario import ScenarioError, load_all, load_scenario
from .summary import check_numbers, summary
from .value import AI_EFFECTS, AI_STUDY_LABELS, BASES, BASIS_PHRASES, LABELS, price_test, value_check, with_ai_in_house


def money(x: float) -> str:
    return f"${x:,.0f}"


def need(s, kind: str | None = None) -> None:
    if kind == "support" and s.kind != "support":
        raise ScenarioError(f"{s.name} is not a support scenario. Try --scenario support_agent")
    if kind != "support" and s.kind == "support":
        raise ScenarioError(f"{s.name} has no price book or buyer. Try --scenario sdk_generator")
    if kind == "sdk" and s.kind != "sdk":
        raise ScenarioError("this command needs an SDK scenario. Try --scenario sdk_generator")


def cmd_list(args) -> None:
    for key, s in load_all().items():
        print(f"{key:<16} {s.name} ({s.kind})")


def cmd_quote(args) -> None:
    s = load_scenario(args.scenario, args.set)
    need(s)
    add_ons = tuple(args.add_on) if args.add_on else None
    if add_ons and len(set(add_ons)) != len(add_ons):
        raise ScenarioError("--add-on: each add-on can be listed only once")
    if args.endpoints is not None and s.kind != "sdk":
        raise ScenarioError("--endpoints applies to an SDK scenario. Pages come from buyer.pages_per_month")
    q = s.quote(args.tier, None, args.endpoints, add_ons)
    u = s.units
    print(f"{s.name}: {q.units} {u.primary_plural}, {q.secondary:,.4g} {u.secondary_plural}, {q.tier} tier")
    print(f"  {'':<55} {'change':>12} {'running total':>14}")
    prev = 0.0
    for line in q.lines:
        change = line.amount - prev if line.step not in (2, 5) else None
        sign = "+" if change is not None and change >= 0 else "-"
        change_txt = "" if change is None else (money(change) if line.step == 1 else f"{sign}{money(abs(change))}")
        if line.step == 2:
            change_txt = f"x {q.units}"
        if line.step == 5:
            change_txt = "x 12"
        print(f"  {line.step}. {line.label:<52} {change_txt:>12} {money(line.amount):>14}")
        prev = line.amount
    fence = s.fence(q.tier)
    if fence:
        print(f"\n  Not allowed for this buyer: {fence}.")
    print("\nAll tiers, no add-ons:")
    for t in s.price_book.tiers:
        why = s.fence(t.name)
        note = f"  not allowed: {why}" if why else ""
        print(f"  {t.name:<12} {money(s.quote(t.name, None, args.endpoints, ()).annual):>12}{note}")
    field = "document_types" if s.kind == "document" else "new_units"
    print(f"\nThe number of {u.primary_plural} comes from the buyer's inputs. Change it with --set, "
          f"for example --set buyer.{field}=5.")


def print_value(s, v) -> None:
    print(f"Value check over {s.buyer.months} months")
    for cat, h in v.hours.items():
        share = f"  {v.share(cat):>5.1%}" if not v.offsets else ""
        print(f"  {LABELS[cat]:<34} {h:>10,.0f} hours{share}")
    for cat, h in v.offsets.items():
        print(f"  less {LABELS[cat].lower():<29} {h:>10,.0f} hours")
    print(f"  {'Net hours saved':<34} {v.net_hours:>10,.0f} hours")
    print(f"  Modeled savings, present value  {money(v.modeled_npv):>12}")
    print(f"  Average a year, undiscounted       {money(v.annual_modeled):>12}")
    print(f"  Assumed value, present value       {money(v.assumed_revenue_npv):>12}  (kept apart)")


def cmd_value(args) -> None:
    s = load_scenario(args.scenario, args.set)
    need(s)
    print_value(s, s.value())


def cmd_check(args) -> None:
    s = load_scenario(args.scenario, args.set)
    need(s)
    v, rule, basis = s.value(), s.price_book.max_price_share, args.basis
    first = price_test(s.quote().annual, v, basis, rule)
    if not first["has_savings"]:
        print("No modeled savings with these inputs, so every price fails the rule.")
        return
    print(f"Price rule: a quote may take up to {rule:.0%} of {BASIS_PHRASES[basis]} ({money(first['savings'])})")
    print(f"Highest price the rule allows: {money(first['allowed_price'])} a year\n")
    for t in s.price_book.tiers:
        annual = s.quote(t.name, add_ons=()).annual
        r = price_test(annual, v, basis, rule)
        status = ("passes" if r["passes"] else "FAILS") + ("" if not s.fence(t.name) else "  (fenced off for this buyer)")
        print(f"  {t.name:<12} {money(annual):>12}  {r['share']:>6.1%} of savings"
              f"  headroom {money(r['allowed_price'] - annual):>12}  {status}")


def cmd_sensitivity(args) -> None:
    s = load_scenario(args.scenario, args.set)
    need(s)
    swings = sensitivity(s.buyer, args.step)
    base = swings[0].base_npv if swings else s.value().modeled_npv
    if base == 0:
        print("Modeled savings are zero with these inputs, so there is nothing to compare against.")
        return
    print(f"Modeled savings, present value: {money(base)}. Each input moved down and up by "
          f"{args.step:.0%} (counts by one), widest swing first:")
    print(f"  {'':<36} {'input lower':>12} {'input higher':>13}")
    for w in swings:
        lo = "n/a" if w.low_input == getattr(s.buyer, w.field) else f"{w.low_change:+.1%}"
        print(f"  {w.label:<36} {lo:>12} {w.high_change:>+13.1%}")


def cmd_ai(args) -> None:
    s = load_scenario(args.scenario, args.set)
    need(s, "sdk")
    base = value_check(s.buyer).modeled_npv
    print(f"If the buyer's engineers use AI coding tools (modeled savings now {money(base)})")
    print(f"  {'Study':<34} {'effect':>8}  {'kept, build only':>17}  {'kept, wider case':>17}")
    for key, eff in AI_EFFECTS.items():
        b = value_check(with_ai_in_house(s.buyer, eff, "build")).modeled_npv
        a = value_check(with_ai_in_house(s.buyer, eff, "all")).modeled_npv
        print(f"  {AI_STUDY_LABELS[key]:<34} {eff:>+8.1%}  {b / base:>17.0%}  {a / base:>17.0%}")
    print("  The wider case also changes hours per support issue and per API change. Onboarding is left alone.")


def cmd_support(args) -> None:
    s = load_scenario(args.scenario or "support_agent", args.set)
    need(s, "support")
    t = s.team
    print(f"{t.conversations_per_month:,.0f} conversations a month, one person per "
          f"{t.conversations_per_agent_per_month:,.0f}, {money(t.seat_price_per_month)} a seat, "
          f"${t.price_per_resolution:.2f} per resolution")
    print(f"  {'rate':>5} {'seats':>6} {'seat pricing':>13} {'seats + resolutions':>20} {'billed':>8} {'confirmed':>10}")
    for r in support_path(t, list(s.rates)):
        print(f"  {r['resolution_rate']:>5.0%} {r['seats']:>6.2f} {money(r['seat_pricing']):>13}"
              f" {money(r['seats_plus_resolutions']):>20} {r['billed_resolutions']:>8,.0f}"
              f" {r['confirmed_resolutions']:>10,.0f}")


def cmd_compare(args) -> None:
    s = load_scenario(args.scenario, args.set)
    need(s, "sdk")
    if args.link is not None:
        runs = [compare(s, n=args.n, seed=args.seed, headcount_link=args.link)]
    else:
        runs = sweep(s, n=args.n, seed=args.seed)
    r0 = next((r for r in runs if r["headcount_link"] == 0.6), runs[0])
    print(f"{args.n:,} synthetic buyers (seed {args.seed}). Every scheme raises the same total revenue.")
    print("Out of line: price takes more than double the median buyer's share of savings or less than half of it.")
    print("The buyers are built on the premise that savings come from the work done for them. The comparison\n"
          "shows how pricing behaves under that premise and cannot test the premise itself.\n")
    print(f"  {'headcount link':>14}  {'seats':>7}  {'per SDK':>8}  {'per SDK + traffic':>18}")
    for r in runs:
        sc = r["schemes"]
        print(f"  {r['headcount_link']:>14.1f}  {sc['seat'].out_of_line:>7.1%}  {sc['per_sdk'].out_of_line:>8.1%}"
              f"  {sc['layered'].out_of_line:>18.1%}")
    if len(runs) > 1:
        c = crossover(runs)
        print(f"\nSeats match per-SDK pricing once headcount follows API scale at a correlation of {c}."
              if c is not None else "\nSeats never match per-SDK pricing in this range.")
    print(f"\nAt headcount link {r0['headcount_link']}:")
    print(f"  {'':<38} {'out of line':>11} {'median share':>13} {'Gini':>6} {'rank corr.':>11}")
    for x in r0["schemes"].values():
        print(f"  {x.scheme:<38} {x.out_of_line:>11.1%} {x.median_price_share:>13.1%} {x.gini:>6.3f}"
              f" {x.rank_correlation:>11.2f}")
    print(f"\nTraffic per SDK against per-SDK price as a share of savings (rank correlation): "
          f"{traffic_per_sdk_link(s, seed=args.seed, n=args.n, headcount_link=r0['headcount_link']):.2f}")
    if args.probes:
        print(f"\nEach tilting assumption changed in turn (headcount link {r0['headcount_link']}):")
        print(f"  {'':<46} {'seats':>7} {'per SDK':>8} {'+ traffic':>10} {'seats catch up at':>18}")
        for row in probes(s, link=r0["headcount_link"], seed=args.seed, n=args.n):
            c = "never" if row["crossover"] is None else f"{row['crossover']}"
            print(f"  {row['probe']:<46} {row['seat']:>7.1%} {row['per_sdk']:>8.1%} {row['layered']:>10.1%} {c:>18}")
    if args.seeds:
        sr = seed_ranges(s, seeds=range(1, args.seeds + 1), n=args.n)
        rng = sr["out_of_line"]
        found = sorted(set(c for c in sr["crossovers"] if c is not None))
        counts = ", ".join(f"{c} ({sr['crossovers'].count(c)} seeds)" for c in found)
        print(f"\nAcross {args.seeds} seeds at link 0.6: seats {rng['seat'][0]:.1%} to {rng['seat'][1]:.1%}, "
              f"per SDK {rng['per_sdk'][0]:.1%} to {rng['per_sdk'][1]:.1%}, "
              f"per SDK + traffic {rng['layered'][0]:.1%} to {rng['layered'][1]:.1%}. "
              f"Seats catch up at: {counts}.")


def cmd_summary(args) -> None:
    s = load_scenario(args.scenario, args.set)
    need(s)
    q, v = s.quote(), s.value()
    text = summary(q, v, s)
    print(text)
    bad = check_numbers(text, q, v, s)
    print(f"\nNumbers matching no model output: {', '.join(bad) if bad else 'none'}")


COMMANDS = {
    "list": (cmd_list, "list the scenarios"),
    "quote": (cmd_quote, "build the deal's quote step by step"),
    "value": (cmd_value, "run the buyer's value check"),
    "check": (cmd_check, "price check and the highest passing price per tier"),
    "sensitivity": (cmd_sensitivity, "which buyer inputs move savings most"),
    "ai": (cmd_ai, "rerun the value check as if the buyer used AI coding tools"),
    "support": (cmd_support, "seat pricing against seats plus resolutions"),
    "compare": (cmd_compare, "seats against per-SDK pricing on synthetic buyers"),
    "summary": (cmd_summary, "buyer summary with the number check"),
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m unitpricing", description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    for name, (fn, help_text) in COMMANDS.items():
        p = sub.add_parser(name, help=help_text)
        p.set_defaults(fn=fn)
        if name == "list":
            continue
        default = None if name == "support" else "sdk_generator"
        p.add_argument("--scenario", default=default, help="scenario name or path to a JSON file")
        p.add_argument("--set", action="append", default=[], metavar="KEY=VALUE",
                       help="change one input, for example buyer.cost_per_hour=180")
        if name == "quote":
            p.add_argument("--tier")
            p.add_argument("--endpoints", type=float, help="endpoints to quote (SDK scenarios)")
            p.add_argument("--add-on", action="append")
        if name == "check":
            p.add_argument("--basis", choices=BASES, default="first_year",
                           help="savings basis for the price rule (default first_year, as in the app)")
        if name == "sensitivity":
            p.add_argument("--step", type=float, default=0.25)
        if name == "compare":
            p.add_argument("--link", type=float, help=f"one headcount link instead of the sweep {LINKS}")
            p.add_argument("--n", type=int, default=1000)
            p.add_argument("--seed", type=int, default=42)
            p.add_argument("--probes", action="store_true", help="rerun with each tilting assumption changed")
            p.add_argument("--seeds", type=int, default=0, metavar="N", help="also report ranges across N seeds")
    args = parser.parse_args(argv)
    try:
        args.fn(args)
    except (ScenarioError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
