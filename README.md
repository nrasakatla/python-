# devops-toolkit

A small, focused Python toolkit for the day-to-day chores that don't deserve a
whole platform: auditing ECR repositories for stale images, finding Kubernetes
pods that keep restarting, and getting a rough AWS spend breakdown by service.

Each command is **read-only by default** and prints a human table or JSON you
can pipe into another tool. Nothing here deletes, scales or mutates.

## Commands

| Command | What it does |
|---|---|
| `devops-toolkit ecr` | Lists ECR repos, image counts and last pull (from CloudWatch `RepositoryPullCount`) and flags repos not pulled in N days. Read-only. |
| `devops-toolkit pods` | Ranks pods by restart count across namespaces and reads the container state to guess the reason (`OOMKilled`, `CrashLoopBackOff`, ...). Read-only. |
| `devops-toolkit cost` | Rough AWS spend by service for the last N days via Cost Explorer. |

## Install

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e .
# or, with the dev/test extras:
pip install -e '.[dev]'
```

Requires Python 3.10+.

## Usage

```bash
# ECR: repos not pulled in 90 days
devops-toolkit ecr --region ap-south-1 --lookback-days 90

# Same, as JSON for a dashboard or CI check
devops-toolkit ecr --json-out | jq '.totals'

# Kubernetes: pods that restarted 5+ times
devops-toolkit pods --threshold 5
devops-toolkit pods --namespace prod --context my-cluster

# AWS spend by service, last 30 days
devops-toolkit cost --days 30 --profile prod
```

## Credentials

All three commands use the standard AWS credential chain (env vars, shared
config/`--profile`, SSO, or an instance/task role) and the standard kubeconfig
(`--context` to pick one). No credentials are stored anywhere by the tool.

`ecr` needs `ecr:DescribeRepositories`, `ecr:ListImages` and
`cloudwatch:GetMetricStatistics`. `cost` needs `ce:GetCostAndUsage`.

## Development

```bash
pip install -e '.[dev]'
ruff check .
pytest            # runs with coverage
pre-commit install
```

CI (`.github/workflows/ci.yml`) runs lint and tests on every push and pull
request, then builds the package. It never talks to a real AWS account — the
tests use fakes/`moto`.

## Layout

```
devops_toolkit/
├── aws.py          # session/profile helpers
├── ecr_audit.py    # stale-image report logic
├── k8s_audit.py    # pod restart analysis
├── cost_report.py  # Cost Explorer breakdown
└── cli.py          # click entrypoint (devops-toolkit)
tests/              # pytest, no live AWS/K8s needed
```
