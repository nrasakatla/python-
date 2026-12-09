from __future__ import annotations

from datetime import datetime, timedelta, timezone

from devops_toolkit import ecr_audit


class FakePaginator:
    def __init__(self, pages):
        self._pages = pages

    def paginate(self, **kwargs):
        repo = kwargs.get("repositoryName")
        for page in self._pages:
            if repo is None or page.get("__repo") in (None, repo):
                yield {k: v for k, v in page.items() if k != "__repo"}


class FakeEcr:
    def __init__(self, repos, image_counts):
        self._repos = repos
        self._image_counts = image_counts

    def get_paginator(self, name):
        assert name in {"list_images", "describe_repositories"}
        if name == "describe_repositories":
            page = {"repositories": [{"repositoryName": r} for r in self._repos]}
            return FakePaginator([page])
        pages = [
            {
                "__repo": repo,
                "imageIds": [{"imageTag": f"{repo}-{i}"} for i in range(self._image_counts[repo])],
            }
            for repo in self._repos
        ]
        return FakePaginator(pages)


class FakeCloudWatch:
    def __init__(self, pulls):
        self._pulls = pulls

    def get_metric_statistics(self, **kwargs):
        repo = kwargs["Dimensions"][0]["Value"]
        if repo not in self._pulls:
            return {"Datapoints": []}
        return {"Datapoints": [{"Timestamp": self._pulls[repo], "Sum": 3.0}]}


def test_stale_when_never_pulled():
    ecr = FakeEcr(["a"], {"a": 4})
    reports = ecr_audit.scan_repositories(ecr, FakeCloudWatch({}), lookback_days=30)
    assert len(reports) == 1
    assert reports[0].repository == "a"
    assert reports[0].image_count == 4
    assert reports[0].last_pull is None
    assert reports[0].age_days is None
    assert reports[0].stale is True


def test_fresh_when_recent_pull():
    now = datetime.now(timezone.utc)
    ecr = FakeEcr(["fresh"], {"fresh": 2})
    cw = FakeCloudWatch({"fresh": now - timedelta(days=1)})
    reports = ecr_audit.scan_repositories(ecr, cw, lookback_days=30)
    assert reports[0].stale is False
    assert reports[0].age_days == 1


def test_old_pull_is_stale():
    now = datetime.now(timezone.utc)
    ecr = FakeEcr(["old"], {"old": 9})
    cw = FakeCloudWatch({"old": now - timedelta(days=120)})
    reports = ecr_audit.scan_repositories(ecr, cw, lookback_days=30)
    assert reports[0].stale is True
    assert reports[0].age_days == 120


def test_min_images_filters_small_repos():
    ecr = FakeEcr(["tiny", "big"], {"tiny": 1, "big": 10})
    reports = ecr_audit.scan_repositories(ecr, FakeCloudWatch({}), lookback_days=30, min_images=5)
    assert [r.repository for r in reports] == ["big"]


def test_summarise_totals():
    now = datetime.now(timezone.utc)
    ecr = FakeEcr(["stale", "fresh"], {"stale": 6, "fresh": 3})
    cw = FakeCloudWatch({"fresh": now - timedelta(days=1)})
    reports = ecr_audit.scan_repositories(ecr, cw, lookback_days=30)
    assert ecr_audit.summarise(reports) == {
        "repositories": 2,
        "stale": 1,
        "images": 9,
        "images_in_stale": 6,
    }
