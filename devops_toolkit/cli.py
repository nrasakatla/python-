"""Click-based command line interface for the DevOps toolkit."""

from __future__ import annotations

import json

import click
from rich.console import Console
from rich.table import Table

from . import __version__
from .aws import AwsContext

console = Console()


@click.group(context_settings={"help_option_names": ["-h", "--help"]})
@click.version_option(__version__, prog_name="devops-toolkit")
def main() -> None:
    """Small, safe DevOps utilities for AWS and Kubernetes."""


@main.command()
@click.option("--region", default="ap-south-1", show_default=True, help="AWS region.")
@click.option("--profile", default=None, help="AWS named profile.")
@click.option(
    "--lookback-days",
    default=90,
    show_default=True,
    type=click.IntRange(min=1, max=365),
    help="Consider a repo stale if not pulled in this many days.",
)
@click.option(
    "--min-images",
    default=0,
    show_default=True,
    help="Skip repos below this image count.",
)
@click.option("--json-out", is_flag=True, help="Emit JSON instead of a table.")
def ecr(
    region: str,
    profile: str | None,
    lookback_days: int,
    min_images: int,
    json_out: bool,
) -> None:
    """Report ECR repositories with stale images (read-only)."""
    from . import ecr_audit

    ctx = AwsContext(region=region, profile=profile)
    reports = ecr_audit.scan_repositories(
        ctx.client("ecr"),
        ctx.client("cloudwatch"),
        lookback_days=lookback_days,
        min_images=min_images,
    )
    totals = ecr_audit.summarise(reports)
    if json_out:
        payload = {"totals": totals, "repositories": [r.__dict__ for r in reports]}
        click.echo(json.dumps(payload, default=str))
        return
    console.print(f"[dim]AWS identity:[/dim] {ctx.whoami()}")
    table = Table(title=f"ECR audit ({lookback_days}d lookback)")
    table.add_column("Repository")
    table.add_column("Images", justify="right")
    table.add_column("Last pull")
    table.add_column("Age (d)", justify="right")
    table.add_column("Stale", justify="center")
    for r in reports:
        last = r.last_pull.strftime("%Y-%m-%d") if r.last_pull else "never"
        age = str(r.age_days) if r.age_days is not None else "-"
        table.add_row(
            r.repository,
            str(r.image_count),
            last,
            age,
            "[red]yes[/red]" if r.stale else "no",
        )
    console.print(table)
    console.print(
        f"[bold]{totals['repositories']}[/bold] repos, "
        f"[bold red]{totals['stale']}[/bold red] stale, "
        f"[bold]{totals['images_in_stale']}[/bold] images in stale repos"
    )


@main.command()
@click.option("--namespace", default=None, help="Limit to a single namespace.")
@click.option("--context", "kube_context", default=None, help="kubeconfig context to use.")
@click.option(
    "--threshold",
    default=3,
    show_default=True,
    help="Report pods at or above this restart count.",
)
@click.option("--json-out", is_flag=True, help="Emit JSON instead of a table.")
def pods(namespace: str | None, kube_context: str | None, threshold: int, json_out: bool) -> None:
    """Audit pod restart counts (read-only)."""
    from kubernetes import client, config
    from kubernetes.config.config_exception import ConfigException

    from . import k8s_audit

    try:
        if kube_context:
            config.load_kube_config(context=kube_context)
        else:
            config.load_kube_config()
    except ConfigException:
        config.load_incluster_config()

    core = client.CoreV1Api()
    raw = core.list_namespaced_pod(namespace) if namespace else core.list_pod_for_all_namespaces()
    findings = k8s_audit.analyse_pods(raw.items, threshold=threshold)

    if json_out:
        click.echo(json.dumps([f.__dict__ for f in findings], default=str))
        return
    if not findings:
        console.print("[green]No pods at or above the restart threshold.[/green]")
        return
    table = Table(title=f"Pod restart audit (threshold {threshold})")
    table.add_column("Namespace")
    table.add_column("Pod")
    table.add_column("Container")
    table.add_column("Restarts", justify="right")
    table.add_column("Reason")
    table.add_column("Severity")
    colour = {"critical": "red", "warning": "yellow", "info": "dim"}
    for f in findings:
        sev = f.severity
        table.add_row(
            f.namespace,
            f.pod,
            f.container,
            str(f.restarts),
            f.reason or f.last_state or "-",
            f"[{colour[sev]}]{sev}[/{colour[sev]}]",
        )
    console.print(table)
    totals = k8s_audit.by_namespace(findings)
    summary = ", ".join(f"{k}={v}" for k, v in totals.items())
    console.print(f"[bold]Restarts by namespace:[/bold] {summary}")


@main.command("cost")
@click.option(
    "--region",
    default="us-east-1",
    show_default=True,
    help="Cost Explorer region (usually us-east-1).",
)
@click.option("--profile", default=None, help="AWS named profile.")
@click.option("--days", default=30, show_default=True, type=click.IntRange(min=1, max=365))
@click.option("--json-out", is_flag=True, help="Emit JSON instead of a table.")
def cost(region: str, profile: str | None, days: int, json_out: bool) -> None:
    """Rough AWS spend by service for the last N days."""
    from . import cost_report

    ctx = AwsContext(region=region, profile=profile)
    rows = cost_report.service_costs(ctx.client("ce"), days=days)
    if json_out:
        payload = [r.__dict__ for r in rows]
        click.echo(json.dumps(payload, default=str))
        return
    if not rows:
        console.print("[yellow]No cost data returned.[/yellow]")
        return
    table = Table(title=f"AWS spend by service ({days}d)")
    table.add_column("Service")
    table.add_column("Amount", justify="right")
    for r in rows:
        table.add_row(r.service, f"{r.amount:,.2f} {r.unit}")
    console.print(table)
    console.print(f"[bold]Total:[/bold] {cost_report.total(rows):,.2f}")


if __name__ == "__main__":  # pragma: no cover
    main()
