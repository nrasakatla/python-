from __future__ import annotations

from types import SimpleNamespace

from devops_toolkit import k8s_audit


def _pod(namespace, name, containers):
    statuses = []
    for c in containers:
        statuses.append(
            SimpleNamespace(
                name=c["name"],
                restart_count=c["restarts"],
                last_state=c.get("last_state"),
                state=c.get("state"),
            )
        )
    return SimpleNamespace(
        metadata=SimpleNamespace(namespace=namespace, name=name),
        status=SimpleNamespace(container_statuses=statuses),
    )


class _State(SimpleNamespace):
    def to_dict(self):
        return dict(self.__dict__)


def test_ignores_pods_below_threshold():
    pod = _pod("ns", "healthy", [{"name": "app", "restarts": 1}])
    assert k8s_audit.analyse_pods([pod], threshold=3) == []


def test_reports_crashloop_reason():
    pod = _pod(
        "prod",
        "flappy-1",
        [
            {
                "name": "app",
                "restarts": 25,
                "last_state": _State(terminated=_State(reason="OOMKilled")),
                "state": _State(waiting=_State(reason="CrashLoopBackOff")),
            }
        ],
    )
    findings = k8s_audit.analyse_pods([pod], threshold=3)
    assert len(findings) == 1
    f = findings[0]
    assert f.namespace == "prod"
    assert f.pod == "flappy-1"
    assert f.reason == "OOMKilled"
    assert f.last_state == "CrashLoopBackOff"
    assert f.severity == "critical"


def test_missing_status_is_skipped():
    pod = SimpleNamespace(
        metadata=SimpleNamespace(namespace="ns", name="pending"),
        status=SimpleNamespace(container_statuses=None),
    )
    assert k8s_audit.analyse_pods([pod]) == []


def test_sorting_and_severity():
    pods = [
        _pod("a", "p1", [{"name": "c", "restarts": 5}]),
        _pod("b", "p2", [{"name": "c", "restarts": 6}]),
        _pod("b", "p3", [{"name": "c", "restarts": 25}]),
    ]
    findings = k8s_audit.analyse_pods(pods, threshold=3)
    assert [f.restarts for f in findings] == [25, 6, 5]
    assert findings[0].severity == "critical"
    assert findings[1].severity == "warning"


def test_by_namespace_totals():
    pods = [
        _pod("a", "p1", [{"name": "c", "restarts": 4}]),
        _pod("a", "p2", [{"name": "c", "restarts": 6}]),
        _pod("b", "p3", [{"name": "c", "restarts": 9}]),
    ]
    findings = k8s_audit.analyse_pods(pods, threshold=3)
    assert k8s_audit.by_namespace(findings) == {"a": 10, "b": 9}
