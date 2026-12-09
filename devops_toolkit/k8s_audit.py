"""Audit pod restarts across namespaces to surface chronic "flappers".

A pod that restarts occasionally is normal. A pod that restarts dozens of
times a day is usually CrashLooping, OOMKilled or failing probes. This module
turns raw restart counts into a ranked report with the most likely cause read
from the container status.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RestartFinding:
    namespace: str
    pod: str
    container: str
    restarts: int
    reason: str | None
    last_state: str | None

    @property
    def severity(self) -> str:
        if self.restarts >= 20:
            return "critical"
        if self.restarts >= 5:
            return "warning"
        return "info"


def _as_dict(value):
    """Normalise a Kubernetes object or dict into a plain dict."""
    if value is None:
        return {}
    if isinstance(value, dict):
        return value
    to_dict = getattr(value, "to_dict", None)
    if callable(to_dict):
        return to_dict()
    return vars(value)


def _container_state_reason(status: dict) -> tuple[str | None, str | None]:
    last = _as_dict(status.get("lastState"))
    terminated = _as_dict(last.get("terminated"))
    current = _as_dict(status.get("state"))
    waiting = _as_dict(current.get("waiting"))
    return terminated.get("reason"), waiting.get("reason")


def analyse_pods(pods, *, threshold: int = 3) -> list[RestartFinding]:
    """Inspect a list of V1Pod objects and return restart findings.

    ``pods`` is any iterable of Kubernetes V1Pod objects. We only read
    ``status.containerStatuses``; nothing is changed.
    """
    findings: list[RestartFinding] = []
    for pod in pods:
        meta = pod.metadata
        status = pod.status
        if not status or not status.container_statuses:
            continue
        for cs in status.container_statuses:
            restarts = cs.restart_count or 0
            if restarts < threshold:
                continue
            raw = {
                "lastState": (cs.last_state.to_dict() if cs.last_state else None),
                "state": (cs.state.to_dict() if cs.state else None),
            }
            term_reason, wait_reason = _container_state_reason(raw)
            findings.append(
                RestartFinding(
                    namespace=meta.namespace,
                    pod=meta.name,
                    container=cs.name,
                    restarts=restarts,
                    reason=term_reason,
                    last_state=wait_reason,
                )
            )
    findings.sort(key=lambda f: f.restarts, reverse=True)
    return findings


def by_namespace(findings: list[RestartFinding]) -> dict[str, int]:
    """Total restarts grouped by namespace."""
    totals: dict[str, int] = {}
    for f in findings:
        totals[f.namespace] = totals.get(f.namespace, 0) + f.restarts
    return dict(sorted(totals.items(), key=lambda kv: kv[1], reverse=True))
