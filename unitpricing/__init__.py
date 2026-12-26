"""Unit-based pricing, a buyer value check and a price check."""
from .analysis import break_even, sensitivity
from .compare import compare, crossover, sweep
from .quote import DiscountBand, Quote, Tier, build_quote, cheapest_tier, discount_rate
from .scenario import Scenario, ScenarioError, load_all, load_scenario
from .value import (
                    AI_EFFECTS,
                    BuyerInputs,
                    DocumentBuyer,
                    ValueResult,
                    check_value,
                    document_value_check,
                    price_check,
                    value_check,
                    with_ai_in_house,
)

__all__ = [
    "break_even", "sensitivity", "compare", "crossover", "sweep",
    "DiscountBand", "Quote", "Tier", "build_quote", "cheapest_tier", "discount_rate",
    "Scenario", "ScenarioError", "load_all", "load_scenario",
    "AI_EFFECTS", "BuyerInputs", "DocumentBuyer", "ValueResult", "check_value",
    "document_value_check", "price_check", "value_check", "with_ai_in_house",
]
