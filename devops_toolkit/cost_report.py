"""Very rough AWS spend report by service.

This is *not* a replacement for Cost Explorer. It is a fast, offline-ish
"where is my money going" view built from the Cost Explorer API so it can be
dropped into a cron job or a CI check. Amounts are approximations rounded to
cents and grouped by service for the requested window.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta


@dataclass(frozen=True)
class ServiceCost:
    service: str
    amount: float
    unit: str


def _window(days: int, end: date | None = None) -> tuple[str, str]:
    end = end or date.today()
    start = end - timedelta(days=days)
    return start.isoformat(), end.isoformat()


def service_costs(ce, *, days: int = 30, end: date | None = None) -> list[ServiceCost]:
    """Return per-service cost totals for the last ``days`` days."""
    start, stop = _window(days, end)
    response = ce.get_cost_and_usage(
        TimePeriod={"Start": start, "End": stop},
        Granularity="MONTHLY",
        Metrics=["UnblendedCost"],
        GroupBy=[{"Type": "DIMENSION", "Key": "SERVICE"}],
    )
    totals: dict[str, tuple[float, str]] = {}
    for result in response.get("ResultsByTime", []):
        for group in result.get("Groups", []):
            service = group["Keys"][0]
            amount = group["Metrics"]["UnblendedCost"]
            value = float(amount.get("Amount", 0.0))
            unit = amount.get("Unit", "USD")
            prev, _ = totals.get(service, (0.0, unit))
            totals[service] = (prev + value, unit)
    rows = [ServiceCost(s, round(v, 2), u) for s, (v, u) in totals.items()]
    rows.sort(key=lambda r: r.amount, reverse=True)
    return rows


def total(rows: list[ServiceCost]) -> float:
    return round(sum(r.amount for r in rows), 2)
