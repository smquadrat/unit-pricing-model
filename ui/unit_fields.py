"""Field registry for the unit pricing app: every input once, with its bounds, group and place.

The registry builds the workbench panel, the All assumptions dialog, product defaults, URL
parameters and tests. ``build_data`` turns field values into a scenario dict, so every input still
passes the model's own checks in unitpricing.scenario.
"""

from __future__ import annotations

import copy
from typing import Any

from ui.state import Field
from unitpricing.scenario import read_json
from unitpricing.value import AI_EFFECTS, AI_STUDY_LABELS, BASES, BASIS_LABELS

PRODUCTS: dict[str, str] = {"sdk": "sdk_generator", "doc": "document_api"}
PRODUCT_LABELS: dict[str, str] = {"sdk": "SDK generator", "doc": "Document extraction API"}
LABEL_TO_PRODUCT: dict[str, str] = {v: k for k, v in PRODUCT_LABELS.items()}
BASIS_LABEL_TO_KEY: dict[str, str] = {v: k for k, v in BASIS_LABELS.items()}
TIERS = ("Basic", "Standard", "Premium")
SDK = ("sdk",)
DOC = ("doc",)
AI_OPTIONS = ("none", *AI_EFFECTS)
AI_LABELS = {"none": "No change", **AI_STUDY_LABELS}
SCOPE_LABELS = {"build": "Building only", "all": "Building, support and API updates"}
MONTHS = (12, 24, 36, 48, 60)

# (field key, scenario path, scale): value in the scenario = field value / scale
SDK_MAP: dict[str, tuple[str, float]] = {
    "tier": ("deal.tier", 1),
    "endpoints": ("deal.secondary", 1),
    "new": ("buyer.new_units", 1),
    "calls": ("buyer.api_calls_per_month", 1e-6),
    "issues": ("buyer.issues_per_million_calls", 1),
    "hpi": ("buyer.hours_per_issue", 1),
    "users": ("buyer.users", 1),
    "cost": ("buyer.cost_per_hour", 1),
    "existing": ("buyer.existing_units", 1),
    "build": ("buyer.hours_to_build_unit", 1),
    "growth": ("buyer.user_growth_per_month", 100),
    "onb": ("buyer.onboarding_hours_per_new_user", 1),
    "changes": ("buyer.spec_changes_per_year", 1),
    "hpc": ("buyer.hours_per_spec_change_per_unit", 1),
    "months": ("buyer.months", 1),
    "disc": ("buyer.discount_rate_per_month", 100),
    "xgrowth": ("buyer.extra_user_growth_per_month", 100),
    "rpc": ("buyer.revenue_per_call", 1),
    "cpu": ("buyer.calls_per_user_per_month", 1),
    "rule": ("price_book.max_price_share", 100),
}
DOC_MAP: dict[str, tuple[str, float]] = {
    "tier": ("deal.tier", 1),
    "types": ("buyer.document_types", 1),
    "pages": ("buyer.pages_per_month", 1),
    "mpp": ("buyer.minutes_per_page_manual", 1),
    "stp": ("buyer.straight_through_rate", 100),
    "review": ("buyer.review_minutes_per_exception", 1),
    "cost": ("buyer.cost_per_hour", 1),
    "setup": ("buyer.setup_hours_per_document_type", 1),
    "pgrowth": ("buyer.page_growth_per_month", 100),
    "months": ("buyer.months", 1),
    "disc": ("buyer.discount_rate_per_month", 100),
    "apv": ("buyer.assumed_value_per_page", 1),
    "rule": ("price_book.max_price_share", 100),
}
MAPS = {"sdk": SDK_MAP, "doc": DOC_MAP}

FIELDS: list[Field] = [
    # Workbench, SDK generator
    Field("tier", "Tier", "select", "Deal", "bench", options=TIERS),
    Field("new", "New SDKs", "int", "Deal", "bench", 0, 30, 1, presets=SDK,
          help="SDKs the buyer would otherwise build. Each is one programming language."),
    Field("endpoints", "Endpoints", "int", "Deal", "bench", 0, 5000, 10, presets=SDK,
          help="Endpoints in the buyer's API. Each SDK covers all of them."),
    Field("calls", "API calls a month, millions", "float", "Buyer's work", "bench", 0, 10_000, 1, "%.1f",
          presets=SDK),
    Field("issues", "Support issues per million calls", "float", "Buyer's work", "bench", 0, 100, 0.5, "%.2f",
          presets=SDK, help="Issues that need an engineer. Typed SDKs prevent many of them."),
    Field("hpi", "Hours per support issue", "float", "Buyer's work", "bench", 0, 40, 0.25, "%.2f", presets=SDK),
    Field("users", "Developer users today", "int", "Buyer's work", "bench", 1, 10_000_000, 1000, presets=SDK),
    # Workbench, document extraction
    Field("types", "Document types", "int", "Deal", "bench", 1, 50, 1, presets=DOC,
          help="Invoices, receipts, purchase orders and so on."),
    Field("pages", "Pages a month", "float", "Buyer's work", "bench", 0, 50_000_000, 5000, "%.0f", presets=DOC),
    Field("mpp", "Minutes to key a page by hand", "float", "Buyer's work", "bench", 0, 60, 0.25, "%.2f",
          presets=DOC),
    Field("stp", "Pages passing without review, %", "float", "Buyer's work", "bench", 0, 100, 5, "%.0f",
          presets=DOC, help="From the buyer's own pilot. The rest need a person to check them."),
    Field("review", "Minutes to review a flagged page", "float", "Buyer's work", "bench", 0, 60, 0.25, "%.2f",
          presets=DOC),
    # Workbench, both
    Field("cost", "Staff cost an hour, $", "float", "Buyer's work", "bench", 1, 1000, 5, "%.0f"),
    # Dialog, SDK generator
    Field("existing", "SDKs already maintained", "int", "Buyer's work", "dialog", 0, 30, 1, presets=SDK),
    Field("build", "Hours to build one SDK", "float", "Buyer's work", "dialog", 0, 5000, 10, "%.0f", presets=SDK),
    Field("growth", "User growth a month, %", "float", "Buyer's work", "dialog", 0, 50, 0.5, "%.1f", presets=SDK),
    Field("onb", "Onboarding hours per new user", "float", "Buyer's work", "dialog", 0, 10, 0.01, "%.2f",
          presets=SDK),
    Field("changes", "API changes a year", "float", "Buyer's work", "dialog", 0, 365, 1, "%.0f", presets=SDK),
    Field("hpc", "Hours per API change, per SDK", "float", "Buyer's work", "dialog", 0, 500, 1, "%.0f", presets=SDK),
    Field("ai", "If the buyer's engineers use AI coding tools", "select", "AI coding", "dialog",
          options=AI_OPTIONS, option_label=lambda k: AI_LABELS[k], presets=SDK),
    Field("scope", "Apply the effect to", "select", "AI coding", "dialog", options=tuple(SCOPE_LABELS),
          option_label=lambda k: SCOPE_LABELS[k], presets=SDK),
    Field("xgrowth", "Extra user growth a month, % (assumed)", "float", "Assumed value, kept apart", "dialog",
          0, 50, 0.5, "%.1f", presets=SDK),
    Field("rpc", "Revenue per API call, $ (assumed)", "float", "Assumed value, kept apart", "dialog",
          0, 10, 0.005, "%.3f", presets=SDK),
    Field("cpu", "Calls per user a month (assumed)", "float", "Assumed value, kept apart", "dialog",
          0, 1_000_000, 25, "%.0f", presets=SDK),
    # Dialog, document extraction
    Field("setup", "Setup hours per document type", "float", "Buyer's work", "dialog", 0, 2000, 5, "%.0f",
          presets=DOC),
    Field("pgrowth", "Page growth a month, %", "float", "Buyer's work", "dialog", 0, 50, 0.5, "%.1f", presets=DOC),
    Field("apv", "Value per page from faster processing, $ (assumed)", "float", "Assumed value, kept apart",
          "dialog", 0, 100, 0.01, "%.2f", presets=DOC),
    # Dialog, both
    Field("months", "Months in the value check", "select", "Horizon and rule", "dialog", options=MONTHS),
    Field("disc", "Discount rate a month, %", "float", "Horizon and rule", "dialog", 0, 10, 0.1, "%.1f"),
    Field("rule", "Price rule: most of savings a quote may take, %", "float", "Horizon and rule", "dialog",
          1, 100, 5, "%.0f"),
]
BY_KEY = {f.key: f for f in FIELDS}


def base_data(product: str) -> dict[str, Any]:
    return read_json(PRODUCTS[product])


def _get(data: dict[str, Any], path: str) -> Any:
    node: Any = data
    for part in path.split("."):
        node = node[part]
    return node


def _set(data: dict[str, Any], path: str, value: Any) -> None:
    *head, last = path.split(".")
    node: Any = data
    for part in head:
        node = node[part]
    node[last] = value


def defaults_for(product: str) -> dict[str, Any]:
    """Field values for a product's scenario file. Fields of the other product get placeholders."""
    data = base_data(product)
    out: dict[str, Any] = {}
    for f in FIELDS:
        if f.key in MAPS[product]:
            path, scale = MAPS[product][f.key]
            v = _get(data, path)
            if f.kind == "int":
                out[f.key] = int(round(v * scale))
            elif f.kind == "select":
                out[f.key] = v
            else:
                out[f.key] = round(float(v) * scale, 6)
        elif f.key == "ai":
            out[f.key] = "none"
        elif f.key == "scope":
            out[f.key] = "build"
        elif f.kind == "select":
            out[f.key] = f.options[0]
        else:
            out[f.key] = f.lo if f.lo is not None else 0
    return out


def build_data(product: str, values: dict[str, Any]) -> dict[str, Any]:
    """A scenario dict from field values. unitpricing.scenario.from_dict checks it."""
    data = copy.deepcopy(base_data(product))
    for key, (path, scale) in MAPS[product].items():
        v = values[key]
        if BY_KEY[key].kind == "int":
            _set(data, path, int(v))
        elif BY_KEY[key].kind == "select":
            _set(data, path, v)
        else:
            _set(data, path, float(v) / scale)
    if product == "sdk" and values.get("ai", "none") != "none":
        data["ai_coding"] = {"study": values["ai"], "applies_to": values.get("scope", "build")}
    return data


def basis_key(label: str | None) -> str:
    return BASIS_LABEL_TO_KEY.get(str(label), BASES[0])
