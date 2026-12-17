"""Support agent example: a support product as an AI agent takes on more of the work.

Compares vendor revenue under seat pricing with pricing per resolution, as the
agent's resolution rate rises. All figures are synthetic.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SupportTeam:
    conversations_per_month: float
    conversations_per_agent_per_month: float  # what one human agent handles
    seat_price_per_month: float
    price_per_resolution: float
    assumed_share: float = 0.0  # share of billed resolutions where the customer simply left


def seats_needed(team: SupportTeam, resolution_rate: float) -> float:
    human = team.conversations_per_month * (1 - resolution_rate)
    return human / team.conversations_per_agent_per_month


def monthly_revenue(team: SupportTeam, resolution_rate: float) -> dict:
    seats = seats_needed(team, resolution_rate)
    seat_only = seats * team.seat_price_per_month
    resolutions = team.conversations_per_month * resolution_rate
    per_resolution = resolutions * team.price_per_resolution
    return {
        "resolution_rate": resolution_rate,
        "seats": seats,
        "seat_pricing": seat_only,
        "seats_plus_resolutions": seat_only + per_resolution,
        "billed_resolutions": resolutions,
        "confirmed_resolutions": resolutions * (1 - team.assumed_share),
    }


def path(team: SupportTeam, rates: list[float]) -> list[dict]:
    return [monthly_revenue(team, r) for r in rates]
