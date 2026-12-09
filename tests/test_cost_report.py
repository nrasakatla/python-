from __future__ import annotations

from datetime import date

from devops_toolkit import cost_report


class FakeCe:
    def __init__(self, groups):
        self._groups = groups
        self.last_kwargs = None

    def get_cost_and_usage(self, **kwargs):
        self.last_kwargs = kwargs
        return {"ResultsByTime": [{"Groups": self._groups}]}


def test_service_costs_sorted_and_rounded():
    ce = FakeCe(
        [
            {
                "Keys": ["Amazon EKS"],
                "Metrics": {"UnblendedCost": {"Amount": "12.345", "Unit": "USD"}},
            },
            {
                "Keys": ["Amazon S3"],
                "Metrics": {"UnblendedCost": {"Amount": "3.10", "Unit": "USD"}},
            },
        ]
    )
    rows = cost_report.service_costs(ce, days=7, end=date(2026, 1, 31))
    assert [r.service for r in rows] == ["Amazon EKS", "Amazon S3"]
    assert rows[0].amount == 12.35
    assert ce.last_kwargs["TimePeriod"] == {"Start": "2026-01-24", "End": "2026-01-31"}


def test_totals_sum_services():
    ce = FakeCe(
        [
            {"Keys": ["A"], "Metrics": {"UnblendedCost": {"Amount": "5", "Unit": "USD"}}},
            {"Keys": ["B"], "Metrics": {"UnblendedCost": {"Amount": "2.5", "Unit": "USD"}}},
        ]
    )
    rows = cost_report.service_costs(ce, days=30)
    assert cost_report.total(rows) == 7.5
