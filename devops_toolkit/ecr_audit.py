"""Identify ECR repositories whose images have not been pulled recently.

This is the read-only half of an ECR cleanup: it lists images per repository
and asks CloudWatch for the last successful pull. It never deletes anything.
Deletion is a separate, explicit step by design.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone


@dataclass(frozen=True)
class RepoReport:
    repository: str
    image_count: int
    last_pull: datetime | None
    stale: bool

    @property
    def age_days(self) -> int | None:
        if self.last_pull is None:
            return None
        delta = datetime.now(timezone.utc) - self.last_pull
        return delta.days


def _repo_images(ecr, repo_name: str) -> int:
    count = 0
    paginator = ecr.get_paginator("list_images")
    for page in paginator.paginate(repositoryName=repo_name):
        count += len(page.get("imageIds", []))
    return count


def _last_pull(cloudwatch, repo_name: str, lookback_days: int) -> datetime | None:
    """Return the most recent RepositoryPullCount datapoint timestamp, if any."""
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=lookback_days)
    response = cloudwatch.get_metric_statistics(
        Namespace="AWS/ECR",
        MetricName="RepositoryPullCount",
        Dimensions=[{"Name": "RepositoryName", "Value": repo_name}],
        StartTime=start,
        EndTime=end,
        Period=86400,
        Statistics=["Sum"],
    )
    points = [p for p in response.get("Datapoints", []) if p.get("Sum", 0) > 0]
    if not points:
        return None
    return max(p["Timestamp"] for p in points)


def scan_repositories(
    ecr,
    cloudwatch,
    *,
    lookback_days: int = 90,
    min_images: int = 0,
) -> list[RepoReport]:
    """Build a stale-image report for every repository in the account."""
    reports: list[RepoReport] = []
    paginator = ecr.get_paginator("describe_repositories")
    for page in paginator.paginate():
        for repo in page.get("repositories", []):
            name = repo["repositoryName"]
            images = _repo_images(ecr, name)
            if images < min_images:
                continue
            last = _last_pull(cloudwatch, name, lookback_days)
            stale = last is None or (datetime.now(timezone.utc) - last).days >= lookback_days
            reports.append(RepoReport(name, images, last, stale))
    reports.sort(key=lambda r: (r.age_days is None, r.age_days or 0), reverse=True)
    return reports


def summarise(reports: list[RepoReport]) -> dict[str, int]:
    """Aggregate totals for reporting."""
    return {
        "repositories": len(reports),
        "stale": sum(1 for r in reports if r.stale),
        "images": sum(r.image_count for r in reports),
        "images_in_stale": sum(r.image_count for r in reports if r.stale),
    }
