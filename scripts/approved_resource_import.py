#!/usr/bin/env python3
"""Stage one independently verified, exactly Foyer-approved website listing.

Offline and fail-closed. The caller MUST obtain the approval envelope from the
trusted Foyer decision store, not an email, model output or a user-supplied
candidate. This module binds that decision to the public candidate; it does
not authenticate the envelope or fetch/verify a website itself.

By default the CLI reports a dry-run result; --output creates a separate staged
inventory, never overwrites an existing file, commits, deploys or sends mail.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import ipaddress
import json
import os
import re
import tempfile
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from check_resource_data import validate

CANDIDATE_FIELDS = {"schema", "organization", "placement"}
APPROVAL_FIELDS = {
    "schema", "scope", "decision", "payload_sha256", "approved_at", "approval_id",
}
MAX_SOURCE_AGE_DAYS = 30
DNS_NAME = re.compile(r"(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+"
                      r"[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?$")


def payload_digest(candidate: dict) -> str:
    """The card producer hashes this precise JSON, including evidence and language."""
    canonical = json.dumps(candidate, sort_keys=True, separators=(",", ":"),
                           ensure_ascii=False, allow_nan=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _url_key(value: str) -> tuple[str, str]:
    """Normalize a clean public HTTPS URL for duplicate comparisons, not for fetches."""
    if not isinstance(value, str) or not value or any(c.isspace() or ord(c) < 32 for c in value):
        raise ValueError("expected a clean public HTTPS URL")
    u = urlsplit(value)
    host = (u.hostname or "").lower()
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        raise ValueError("IP-address destinations are not accepted")
    if (u.scheme != "https" or u.username or u.password or u.port not in (None, 443)
            or u.query or u.fragment or not DNS_NAME.fullmatch(host)
            or host.endswith((".local", ".internal", ".localhost", ".test", ".invalid"))):
        raise ValueError("expected an official, clean public HTTPS URL without tracking parameters")
    # Do not rewrite the recipient's requested destination. Only compare normalized keys.
    if host.startswith("www."):
        host = host[4:]
    return host, u.path.rstrip("/") or "/"


def _approved_timestamp(approval: dict, candidate: dict, now: datetime) -> datetime:
    if not isinstance(approval, dict) or set(approval) != APPROVAL_FIELDS:
        raise ValueError("exact resource-listing approval envelope required")
    if (approval["schema"] != "kidney-resource-approval-v1"
            or approval["scope"] != "resource_listing" or approval["decision"] != "approve"
            or not isinstance(approval["approval_id"], str) or not approval["approval_id"].strip()):
        raise ValueError("not an exact resource-listing approval")
    if approval["payload_sha256"] != payload_digest(candidate):
        raise ValueError("approved payload differs from candidate; obtain fresh approval")
    try:
        approved_at = datetime.fromisoformat(approval["approved_at"].replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        raise ValueError("invalid approval timestamp") from None
    if approved_at.tzinfo is None or approved_at.utcoffset() is None or approved_at > now:
        raise ValueError("invalid or future approval timestamp")
    return approved_at.astimezone(timezone.utc)


def stage(inventory: dict, candidate: dict, approval: dict, *,
          now: datetime | None = None) -> tuple[dict, str]:
    """Return (validated staged inventory, added/already_present), never modify inputs."""
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("now must be timezone aware")
    now = now.astimezone(timezone.utc)
    errors = validate(inventory)
    if errors:
        raise ValueError("existing inventory failed validation")
    if (not isinstance(candidate, dict) or set(candidate) != CANDIDATE_FIELDS
            or candidate["schema"] != "kidney-resource-candidate-v1"):
        raise ValueError("invalid candidate envelope")
    org, placement = candidate["organization"], candidate["placement"]
    single = {"schema": "kidney-resource-placements-v1",
              "organizations": [org], "placements": [placement]}
    errors = validate(single)
    if errors:
        raise ValueError("candidate failed public inventory validation")
    approved_at = _approved_timestamp(approval, candidate, now)
    verified_on = date.fromisoformat(placement["verified_at"])
    if (placement["status"] != "verified" or verified_on > approved_at.date()
            or (now.date() - verified_on).days > MAX_SOURCE_AGE_DAYS):
        raise ValueError("independent source verification is missing, stale or newer than approval")
    official_host, _ = _url_key(org["official_url"])
    destination_key = _url_key(placement["destination_url"])
    source_key = _url_key(placement["source_url"])
    if any(host != official_host for host in (destination_key[0], source_key[0])):
        raise ValueError("source and destination must belong to the approved official domain")

    result = copy.deepcopy(inventory)
    org_id, placement_id = org["organization_id"], placement["placement_id"]
    existing_org = next((row for row in result["organizations"]
                         if row["organization_id"] == org_id), None)
    if existing_org is not None and existing_org != org:
        raise ValueError("organization ID conflict; review existing entry")
    for row in result["organizations"]:
        if row["organization_id"] != org_id:
            other_host = (urlsplit(row["official_url"]).hostname or "").lower().removeprefix("www.")
            if other_host == official_host:
                raise ValueError("organization domain already exists under another ID")
    for row in result["placements"]:
        if row["placement_id"] == placement_id:
            if row == placement and existing_org == org:
                return result, "already_present"
            raise ValueError("placement ID conflict; never replace or re-enable an existing entry")
        u = urlsplit(row["destination_url"])
        row_key = ((u.hostname or "").lower().removeprefix("www."), u.path.rstrip("/") or "/")
        if row_key == destination_key and row["destination_language"] == placement["destination_language"]:
            raise ValueError("destination already exists for this language; review duplicate")
    if existing_org is None:
        result["organizations"].append(copy.deepcopy(org))
    result["placements"].append(copy.deepcopy(placement))
    if validate(result):
        raise ValueError("staged inventory failed final validation")
    return result, "added"


def write_stage(path: Path, data: dict) -> None:
    """Expose only a complete stage file, never replacing an existing path."""
    fd, temporary = tempfile.mkstemp(prefix=".resource-stage-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(data, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temporary, path)  # atomic no-overwrite publication, same filesystem
    finally:
        os.unlink(temporary)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--approval", type=Path, required=True,
                        help="Private envelope exported by the trusted Foyer decision reader")
    parser.add_argument("--output", type=Path, help="Optional NEW staged inventory; omit for dry run")
    args = parser.parse_args()
    try:
        values = [json.loads(path.read_text(encoding="utf-8")) for path in
                  (args.inventory, args.candidate, args.approval)]
        data, outcome = stage(*values)
        if args.output:
            write_stage(args.output, data)
    except (OSError, ValueError, TypeError) as exc:
        print(json.dumps({"outcome": "refused", "reason": str(exc)[:200]}))
        return 1
    print(json.dumps({"outcome": outcome, "staged": bool(args.output),
                      "published": False, "organizations": len(data["organizations"]),
                      "placements": len(data["placements"])}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
