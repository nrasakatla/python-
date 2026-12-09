"""AWS session helpers shared by the commands."""

from __future__ import annotations

from dataclasses import dataclass

import boto3


@dataclass(frozen=True)
class AwsContext:
    """Resolved AWS connection settings."""

    region: str
    profile: str | None = None

    def session(self):
        return boto3.Session(profile_name=self.profile, region_name=self.region)

    def client(self, service: str, **kwargs):
        return self.session().client(service, **kwargs)

    def whoami(self) -> str:
        try:
            ident = self.client("sts").get_caller_identity()
            return f"{ident.get('Arn', 'unknown')}"
        except Exception as exc:  # pragma: no cover - network path
            return f"unavailable ({exc.__class__.__name__})"
