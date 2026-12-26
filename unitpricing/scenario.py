"""Load a scenario file, check its inputs and apply overrides.

A scenario has a price book (the seller's tiers, discount bands and price-check
threshold), a deal (what is being quoted) and buyer inputs (what the buyer
enters about its own work). Errors name the field and say what was wrong, so a
buyer or seller editing a file can fix it without reading the code.
"""
from __future__ import annotations

import copy
import json
import math
from dataclasses import MISSING, dataclass, fields
from pathlib import Path
from typing import Any, get_type_hints

from .agent import SupportTeam
from .quote import DiscountBand, Quote, Tier, build_quote
from .value import AI_EFFECTS, AI_SCOPES, BuyerInputs, DocumentBuyer, ValueResult, check_value, with_ai_in_house

ROOT = Path(__file__).resolve().parents[1]
SCENARIO_DIR = ROOT / "scenarios"

KINDS = {"sdk": BuyerInputs, "document": DocumentBuyer}

# Fields that must lie between 0 and 1. Every other number must be at least 0.
SHARES = {
    "rate", "max_price_share", "user_growth_per_month", "extra_user_growth_per_month",
    "discount_rate_per_month", "page_growth_per_month", "straight_through_rate", "assumed_share",
}
# Fields that must be at least 1.
AT_LEAST_ONE = {"min_units", "document_types",
                "conversations_per_month", "conversations_per_agent_per_month"}
# Fields that must be above 0: with no cost per hour there are no savings to check a price against.
POSITIVE = {"cost_per_hour"}
# The value check needs at least a full first year, since the first-year basis is the default.
AT_LEAST_TWELVE = {"months"}


class ScenarioError(ValueError):
    """An input in a scenario is missing, unknown or out of range."""


@dataclass(frozen=True)
class Units:
    primary: str
    primary_plural: str
    secondary: str
    secondary_plural: str
    pooled: bool = False


@dataclass(frozen=True)
class Deal:
    """What is being quoted. The number of units always comes from the buyer's inputs
    (SDKs it needs, document types it processes), so the quote and the value check
    describe the same buyer. Pages for a document buyer also come from its inputs.
    Endpoints for an SDK buyer are set here."""
    tier: str
    secondary: float | None = None
    add_ons: tuple[str, ...] = ()


@dataclass(frozen=True)
class PriceBook:
    tiers: tuple[Tier, ...]
    discount_bands: tuple[DiscountBand, ...]
    max_price_share: float = 0.5

    def tier(self, name: str) -> Tier:
        for t in self.tiers:
            if t.name == name:
                return t
        raise ScenarioError(f"deal.tier: no tier named {name!r}. Tiers: {', '.join(t.name for t in self.tiers)}")


@dataclass(frozen=True)
class Scenario:
    name: str
    kind: str
    description: str
    units: Units | None = None
    price_book: PriceBook | None = None
    deal: Deal | None = None
    buyer: BuyerInputs | DocumentBuyer | None = None
    team: SupportTeam | None = None
    rates: tuple[float, ...] = ()
    ai_coding: tuple[str, str] | None = None  # (study, applies_to) when the buyer's engineers use AI tools

    @property
    def units_needed(self) -> int:
        """Primary units the buyer needs, from its own inputs."""
        if self.kind == "document":
            return self.buyer.document_types
        return self.buyer.new_units + self.buyer.existing_units

    @property
    def secondary_used(self) -> float:
        """Secondary units: endpoints from the deal or this month's pages (in thousands) from the buyer."""
        if self.kind == "document":
            return self.buyer.pages_per_month / 1000
        return self.deal.secondary

    def quote(self, tier: str | None = None, units: int | None = None, secondary: float | None = None,
              add_ons: tuple[str, ...] | None = None) -> Quote:
        """The deal's quote or a variant of it."""
        d = self.deal
        t = self.price_book.tier(tier or d.tier)
        return build_quote(t, units or self.units_needed, self.secondary_used if secondary is None else secondary,
                           list(self.price_book.discount_bands),
                           d.add_ons if add_ons is None else add_ons, pooled=self.units.pooled)

    @property
    def effective_buyer(self):
        """The buyer's inputs with the AI coding assumption applied, if the scenario sets one."""
        if self.ai_coding:
            study, scope = self.ai_coding
            return with_ai_in_house(self.buyer, AI_EFFECTS[study], scope)
        return self.buyer

    def value(self) -> ValueResult:
        return check_value(self.effective_buyer)

    def fence(self, tier: str | None = None) -> str:
        """Why the buyer cannot use the deal's tier (or the named one), or an empty string."""
        t = self.price_book.tier(tier or self.deal.tier)
        return t.fence(self.units_needed, self.secondary_used, self.units.primary_plural,
                       self.units.secondary_plural)

    def allowed_tiers(self) -> list[str]:
        return [t.name for t in self.price_book.tiers if not self.fence(t.name)]


# --------------------------------------------------------------------------- building and checking


def _check_number(path: str, name: str, value: Any, kind: type) -> float | int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ScenarioError(f"{path}: must be a number, got {value!r}")
    if not math.isfinite(value):
        raise ScenarioError(f"{path}: must be a finite number, got {value!r}")
    if kind is int:
        if float(value) != int(value):
            raise ScenarioError(f"{path}: must be a whole number, got {value!r}")
        value = int(value)
    else:
        value = float(value)
    if name in SHARES and not 0 <= value <= 1:
        raise ScenarioError(f"{path}: must be between 0 and 1 (a share, so 0.25 means 25%), got {value!r}")
    if name in AT_LEAST_ONE and value < 1:
        raise ScenarioError(f"{path}: must be at least 1, got {value!r}")
    if name in AT_LEAST_TWELVE and (value < 12 or value % 12):
        raise ScenarioError(f"{path}: must be whole years of at least 12 months (12, 24, 36), got {value!r}")
    if name in POSITIVE and value <= 0:
        raise ScenarioError(f"{path}: must be above 0, got {value!r}")
    if value < 0:
        raise ScenarioError(f"{path}: must be at least 0, got {value!r}")
    return value


def _build(cls: type, data: Any, path: str) -> Any:
    """Build a dataclass from a dict, checking every field."""
    if not isinstance(data, dict):
        raise ScenarioError(f"{path}: expected an object with fields, got {type(data).__name__}")
    hints = get_type_hints(cls)
    known = {f.name: f for f in fields(cls)}
    unknown = sorted(set(data) - set(known))
    if unknown:
        raise ScenarioError(f"{path}: unknown field {unknown[0]!r}. Fields: {', '.join(known)}")
    kwargs = {}
    for name, f in known.items():
        p = f"{path}.{name}"
        if name not in data:
            if f.default is MISSING and f.default_factory is MISSING:
                raise ScenarioError(f"{p}: missing")
            continue
        value, hint = data[name], hints[name]
        if hint in (int, float):
            kwargs[name] = _check_number(p, name, value, hint)
        elif hint is bool:
            if not isinstance(value, bool):
                raise ScenarioError(f"{p}: must be true or false, got {value!r}")
            kwargs[name] = value
        elif hint is str:
            if not isinstance(value, str) or not value.strip():
                raise ScenarioError(f"{p}: must be text, got {value!r}")
            kwargs[name] = value
        elif name == "add_ons" and cls is Tier:
            if not isinstance(value, dict):
                raise ScenarioError(f"{p}: must map add-on names to annual prices per unit")
            kwargs[name] = {k: _check_number(f"{p}.{k}", k, v, float) for k, v in value.items()}
        elif name == "add_ons":
            if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
                raise ScenarioError(f"{p}: must be a list of add-on names")
            if len(set(value)) != len(value):
                raise ScenarioError(f"{p}: lists an add-on more than once")
            kwargs[name] = tuple(value)
        elif name == "secondary":
            kwargs[name] = None if value is None else _check_number(p, name, value, float)
        else:
            raise ScenarioError(f"{p}: unsupported field")  # pragma: no cover
    return cls(**kwargs)


def _list(data: Any, path: str) -> list:
    if not isinstance(data, list) or not data:
        raise ScenarioError(f"{path}: must be a non-empty list")
    return data


def from_dict(data: dict) -> Scenario:
    """Build and check a scenario from parsed JSON."""
    if not isinstance(data, dict):
        raise ScenarioError("scenario: expected an object")
    for key in ("name", "kind", "description"):
        if not isinstance(data.get(key), str) or not data[key].strip():
            raise ScenarioError(f"{key}: missing")
    kind = data["kind"]
    if kind == "support":
        allowed = {"name", "kind", "description", "team", "rates"}
        extra = sorted(set(data) - allowed)
        if extra:
            raise ScenarioError(f"unknown field {extra[0]!r} for a support scenario")
        team = _build(SupportTeam, data.get("team"), "team")
        rates = tuple(_check_number(f"rates[{i}]", "rate", r, float)
                      for i, r in enumerate(_list(data.get("rates"), "rates")))
        return Scenario(data["name"], kind, data["description"], team=team, rates=rates)
    if kind not in KINDS:
        raise ScenarioError(f"kind: must be one of sdk, document or support, got {kind!r}")

    allowed = {"name", "kind", "description", "units", "price_book", "deal", "buyer", "ai_coding"}
    extra = sorted(set(data) - allowed)
    if extra:
        raise ScenarioError(f"unknown field {extra[0]!r}")
    units = _build(Units, data.get("units"), "units")
    pb = data.get("price_book")
    if not isinstance(pb, dict):
        raise ScenarioError("price_book: missing")
    extra = sorted(set(pb) - {"tiers", "discount_bands", "max_price_share"})
    if extra:
        raise ScenarioError(f"price_book: unknown field {extra[0]!r}")
    tiers = tuple(_build(Tier, t, f"price_book.tiers[{i}]")
                  for i, t in enumerate(_list(pb.get("tiers"), "price_book.tiers")))
    names = [t.name for t in tiers]
    if len(set(names)) != len(names):
        raise ScenarioError("price_book.tiers: tier names must be different")
    if tiers[-1].max_units or tiers[-1].max_secondary:
        raise ScenarioError(f"price_book.tiers: the last tier ({tiers[-1].name}) must have no fences, "
                            "so every buyer has a tier")
    bands = tuple(_build(DiscountBand, b, f"price_book.discount_bands[{i}]")
                  for i, b in enumerate(pb.get("discount_bands", [])))
    share = _check_number("price_book.max_price_share", "max_price_share", pb.get("max_price_share", 0.5), float)
    if share == 0:
        raise ScenarioError("price_book.max_price_share: must be above 0")
    book = PriceBook(tiers, bands, share)
    deal = _build(Deal, data.get("deal"), "deal")
    tier = book.tier(deal.tier)
    missing = [a for a in deal.add_ons if a not in tier.add_ons]
    if missing:
        offered = ", ".join(tier.add_ons) or "none"
        raise ScenarioError(f"deal.add_ons: {tier.name} does not offer {missing[0]!r}. Offered: {offered}")
    buyer = _build(KINDS[kind], data.get("buyer"), "buyer")
    if kind == "sdk" and deal.secondary is None:
        raise ScenarioError("deal.secondary: missing (the number of endpoints to quote)")
    if kind == "document" and deal.secondary is not None:
        raise ScenarioError("deal.secondary: pages come from buyer.pages_per_month, so leave this out")
    if units.pooled:
        top = max((b.rate for b in bands), default=0.0)
        for i, t in enumerate(tiers):
            if t.included_secondary * t.overage_per_secondary > t.base_per_unit * (1 - top) + 1e-9:
                raise ScenarioError(
                    f"price_book.tiers[{i}]: the allowance each {units.primary} brings is worth more at the "
                    f"overage rate than the {units.primary} costs after discount, so adding one could lower the price")
    bands_seen = [b.min_units for b in bands]
    if len(set(bands_seen)) != len(bands_seen):
        raise ScenarioError("price_book.discount_bands: two bands start at the same number of units")
    if kind == "sdk":
        if buyer.new_units + buyer.existing_units < 1:
            raise ScenarioError("buyer: new_units plus existing_units must be at least 1")
        if buyer.api_calls_per_month > 0 and buyer.users <= 0:
            raise ScenarioError("buyer.users: must be above 0 when the API has calls")
    ai = None
    if data.get("ai_coding") is not None:
        a = data["ai_coding"]
        if kind != "sdk":
            raise ScenarioError("ai_coding: only applies to an SDK buyer")
        if not isinstance(a, dict) or set(a) != {"study", "applies_to"}:
            raise ScenarioError("ai_coding: expected {\"study\": ..., \"applies_to\": ...}")
        if a["study"] not in AI_EFFECTS:
            raise ScenarioError(f"ai_coding.study: one of {', '.join(AI_EFFECTS)}, got {a['study']!r}")
        if a["applies_to"] not in AI_SCOPES:
            raise ScenarioError(f"ai_coding.applies_to: build or all, got {a['applies_to']!r}")
        ai = (a["study"], a["applies_to"])
    return Scenario(data["name"], kind, data["description"], units, book, deal, buyer, ai_coding=ai)


# --------------------------------------------------------------------------- files and overrides


def parse_value(text: str) -> Any:
    """Read an override value as JSON where it parses (numbers, true, lists), else as text."""
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text


def apply_overrides(data: dict, overrides: list[str]) -> dict:
    """Return a copy of data with KEY.PATH=VALUE overrides applied.

    buyer.cost_per_hour=180 sets one input. price_book.tiers.1.base_per_unit=650
    reaches into a list by position, counting from 0.
    """
    out = copy.deepcopy(data)
    for item in overrides:
        if "=" not in item:
            raise ScenarioError(f"override {item!r}: expected KEY=VALUE, for example buyer.cost_per_hour=180")
        key, raw = item.split("=", 1)
        parts = key.strip().split(".")
        node = out
        for i, part in enumerate(parts[:-1]):
            where = ".".join(parts[: i + 1])
            if isinstance(node, list):
                if not part.isdigit() or int(part) >= len(node):
                    raise ScenarioError(f"override {key}: {where} is not a valid position")
                node = node[int(part)]
            elif isinstance(node, dict) and part in node:
                node = node[part]
            else:
                raise ScenarioError(f"override {key}: no field {where}")
        last = parts[-1]
        if isinstance(node, list):
            if not last.isdigit() or int(last) >= len(node):
                raise ScenarioError(f"override {key}: not a valid position")
            node[int(last)] = parse_value(raw)
        elif isinstance(node, dict):
            node[last] = parse_value(raw)
        else:
            raise ScenarioError(f"override {key}: cannot set a field inside a value")
    return out


def read_json(path: str | Path) -> dict:
    p = Path(path)
    if not p.exists() and (SCENARIO_DIR / p).exists():
        p = SCENARIO_DIR / p
    if not p.exists() and (SCENARIO_DIR / f"{p}.json").exists():
        p = SCENARIO_DIR / f"{p}.json"
    try:
        return json.loads(p.read_text())
    except FileNotFoundError:
        raise ScenarioError(f"no scenario file at {path}") from None
    except json.JSONDecodeError as e:
        raise ScenarioError(f"{p.name}: not valid JSON (line {e.lineno}, column {e.colno})") from None


def load_scenario(path: str | Path, overrides: list[str] | None = None) -> Scenario:
    """Load a scenario by path or by name (sdk_generator, document_api, support_agent)."""
    return from_dict(apply_overrides(read_json(path), overrides or []))


def load_all() -> dict[str, Scenario]:
    return {p.stem: load_scenario(p) for p in sorted(SCENARIO_DIR.glob("*.json"))}
