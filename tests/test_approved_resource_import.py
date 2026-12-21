"""Offline contract for the exact-approval resource intake; no Gmail or site writes."""
import copy
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import approved_resource_import as imp

NOW = datetime(2026, 12, 21, 18, 0, tzinfo=timezone.utc)


def candidate():
    return {
        "schema": "kidney-resource-candidate-v1",
        "organization": {
            "organization_id": "example-kidney", "name": "Example Kidney Support",
            "official_url": "https://www.example.org/",
        },
        "placement": {
            "placement_id": "example-peer-support", "organization_id": "example-kidney",
            "need": "peer_support", "destination_url": "https://example.org/support/",
            "destination_language": "en", "geography": "US online",
            "verified_at": "2026-12-20", "source_url": "https://example.org/support/",
            "status": "verified",
        },
    }


def approval(c):
    return {
        "schema": "kidney-resource-approval-v1", "scope": "resource_listing",
        "decision": "approve", "payload_sha256": imp.payload_digest(c),
        "approved_at": "2026-12-21T17:00:00Z", "approval_id": "synthetic-card-1",
    }


def inventory():
    return {"schema": "kidney-resource-placements-v1", "organizations": [], "placements": []}


class ApprovedImportTests(unittest.TestCase):
    def test_exact_approval_adds_only_public_fields(self):
        c = candidate()
        old = inventory()
        new, outcome = imp.stage(old, c, approval(c), now=NOW)
        self.assertEqual(outcome, "added")
        self.assertEqual(old, inventory())
        self.assertEqual(new["organizations"], [c["organization"]])
        self.assertEqual(new["placements"], [c["placement"]])
        self.assertNotIn("approval_id", str(new))

    def test_retry_is_idempotent(self):
        c = candidate()
        new, _ = imp.stage(inventory(), c, approval(c), now=NOW)
        again, outcome = imp.stage(new, c, approval(c), now=NOW)
        self.assertEqual(outcome, "already_present")
        self.assertEqual(new, again)

    def test_changed_url_requires_new_approval(self):
        c = candidate()
        a = approval(c)
        c["placement"]["destination_url"] = "https://example.org/new"
        with self.assertRaisesRegex(ValueError, "payload"):
            imp.stage(inventory(), c, a, now=NOW)

    def test_email_approval_or_hold_is_not_permission(self):
        c = candidate()
        for field, value in (("scope", "reply_send"), ("decision", "hold"),
                             ("decision", "Looks right"), ("approved_at", "2027-01-01T00:00:00Z")):
            with self.subTest(field=field, value=value):
                a = approval(c)
                a[field] = value
                with self.assertRaises(ValueError):
                    imp.stage(inventory(), c, a, now=NOW)

    def test_no_private_fields_or_unsupported_claims(self):
        for key, value in (("contact_email", "private@example.org"), ("name", "Official partner of Example")):
            c = candidate()
            c["organization"][key] = value
            with self.assertRaises(ValueError):
                imp.stage(inventory(), c, approval(c), now=NOW)

    def test_unverified_or_stale_source_is_refused(self):
        for field, value in (("status", "excluded"), ("verified_at", "2026-01-01"),
                             ("verified_at", "2026-12-22"), ("source_url", "https://other.org/")):
            with self.subTest(field=field, value=value):
                c = candidate()
                c["placement"][field] = value
                with self.assertRaises(ValueError):
                    imp.stage(inventory(), c, approval(c), now=NOW)

    def test_private_hosts_tracking_and_non_https_are_refused(self):
        for url in ("http://example.org/", "https://127.0.0.1/", "https://localhost/",
                    "https://example.org/?utm_source=x", "https://user:secret@example.org/"):
            c = candidate()
            c["placement"]["destination_url"] = url
            with self.subTest(url=url), self.assertRaises(ValueError):
                imp.stage(inventory(), c, approval(c), now=NOW)

    def test_no_duplicate_organization_by_domain(self):
        c = candidate()
        old, _ = imp.stage(inventory(), c, approval(c), now=NOW)
        c["organization"]["organization_id"] = "example-duplicate"
        c["placement"]["organization_id"] = "example-duplicate"
        c["placement"]["placement_id"] = "example-duplicate-support"
        with self.assertRaisesRegex(ValueError, "domain"):
            imp.stage(old, c, approval(c), now=NOW)

    def test_existing_excluded_or_conflicting_id_stays_unchanged(self):
        c = candidate()
        old, _ = imp.stage(inventory(), c, approval(c), now=NOW)
        old["placements"][0]["status"] = "excluded"
        snapshot = copy.deepcopy(old)
        with self.assertRaisesRegex(ValueError, "conflict"):
            imp.stage(old, c, approval(c), now=NOW)
        self.assertEqual(old, snapshot)

    def test_duplicate_url_with_different_id_is_refused(self):
        c = candidate()
        old, _ = imp.stage(inventory(), c, approval(c), now=NOW)
        c["placement"]["placement_id"] = "other-support"
        c["placement"]["destination_url"] = "https://www.example.org/support"
        with self.assertRaisesRegex(ValueError, "destination"):
            imp.stage(old, c, approval(c), now=NOW)

    def test_staged_file_never_overwrites(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "staged.json"
            imp.write_stage(target, inventory())
            first = target.read_text()
            with self.assertRaises(FileExistsError):
                imp.write_stage(target, {"different": True})
            self.assertEqual(target.read_text(), first)


if __name__ == "__main__":
    unittest.main()
