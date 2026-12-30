"""Tests for loading and validating shared knowledge concepts."""

import sys
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

from support import KNOWLEDGE_DIR, TODAY, copy_knowledge, make_service, replace_once  # noqa: E402

from space_adventures.knowledge import (  # noqa: E402
    DestinationError,
    KnowledgeError,
    PolicyError,
    load_booking_policy,
    load_bundle,
    load_destination,
    load_safety_policy,
    parse_timestamp,
    split_frontmatter,
    trust_tier,
)

BOOKING_POLICY = Path("policies") / "booking-policy.md"
SAFETY_POLICY = Path("policies") / "safety-policy.md"
LUNAR = Path("destinations") / "lunar-lagoon.md"
TITAN = Path("destinations") / "titan-ice-caves.md"
EUROPA = Path("destinations") / "europa-thermal-spa.md"


class KnowledgeBundleLoadTests(unittest.TestCase):
    def test_loads_bundle_with_expected_values(self):
        bundle = load_bundle(KNOWLEDGE_DIR, as_of=TODAY)
        booking = bundle.booking_policy
        self.assertEqual(booking.source, "policies/booking-policy.md")
        self.assertEqual(booking.version, "2026.11")
        self.assertEqual(booking.booking_lead_days, 7)
        self.assertEqual(booking.change_window_days, 14)
        self.assertEqual(booking.supervisor_threshold_credits, 5000)
        self.assertEqual(booking.max_party_size, 4)
        self.assertEqual(booking.document.concept_type, "Policy")
        self.assertEqual(booking.document.status, "stable")
        self.assertEqual(booking.document.trust_tier, "human-reviewed")
        self.assertIn("human:priya-natarajan", booking.document.verified_by)

        safety = bundle.safety_policy
        self.assertEqual(safety.source, "policies/safety-policy.md")
        self.assertEqual(safety.version, "2026.11")
        self.assertEqual(safety.global_min_age, 6)
        self.assertTrue(safety.medical_clearance_required_for_flagged)
        self.assertTrue(safety.confirmation_required)

        self.assertEqual(
            sorted(bundle.destinations),
            ["europa-thermal-spa", "lunar-lagoon", "titan-ice-caves"],
        )
        lunar = bundle.destinations["lunar-lagoon"]
        self.assertEqual(lunar.source, "destinations/lunar-lagoon.md")
        self.assertEqual(lunar.base_price_credits, 1200)
        self.assertEqual(lunar.min_age, 8)
        self.assertFalse(lunar.medical_clearance_required)
        self.assertEqual(lunar.operational_status, "open")
        self.assertTrue(lunar.is_open)

        titan = bundle.destinations["titan-ice-caves"]
        self.assertEqual(titan.base_price_credits, 2400)
        self.assertEqual(titan.min_age, 16)
        self.assertTrue(titan.medical_clearance_required)

        europa = bundle.destinations["europa-thermal-spa"]
        self.assertEqual(europa.base_price_credits, 2400)
        self.assertEqual(europa.min_age, 12)
        self.assertFalse(europa.medical_clearance_required)

    def test_policy_frontmatter_has_okf_fields(self):
        text = (KNOWLEDGE_DIR / BOOKING_POLICY).read_text(encoding="utf-8")
        frontmatter, body = split_frontmatter(text)
        self.assertEqual(frontmatter["type"], "Policy")
        self.assertTrue(frontmatter["title"])
        self.assertTrue(frontmatter["description"])
        self.assertIsInstance(frontmatter["tags"], list)
        self.assertIn("booking", frontmatter["tags"])
        self.assertIn("by", frontmatter["generated"])
        self.assertIn("at", frontmatter["generated"])
        self.assertIsInstance(frontmatter["verified"], list)
        self.assertTrue(frontmatter["verified"][0]["by"].startswith("human:"))
        self.assertEqual(frontmatter["status"], "stable")
        self.assertIn("stale_after", frontmatter)
        self.assertIsInstance(frontmatter["sources"], list)
        self.assertTrue(all("resource" in s for s in frontmatter["sources"]))
        self.assertEqual(frontmatter["x-space-policy-version"], "2026.11")
        self.assertEqual(frontmatter["x-space-booking-lead-days"], 7)
        self.assertEqual(frontmatter["x-space-change-window-days"], 14)
        self.assertEqual(frontmatter["x-space-supervisor-threshold-credits"], 5000)
        self.assertEqual(frontmatter["x-space-max-party-size"], 4)
        self.assertIn("booking policy", body.lower())

    def test_destination_frontmatter_has_okf_fields(self):
        text = (KNOWLEDGE_DIR / LUNAR).read_text(encoding="utf-8")
        frontmatter, body = split_frontmatter(text)
        self.assertEqual(frontmatter["type"], "Destination")
        self.assertEqual(frontmatter["status"], "stable")
        self.assertEqual(frontmatter["x-space-destination-id"], "lunar-lagoon")
        self.assertEqual(frontmatter["x-space-destination-status"], "open")
        self.assertEqual(frontmatter["x-space-base-price-credits"], 1200)
        self.assertEqual(frontmatter["x-space-min-age"], 8)
        self.assertIs(frontmatter["x-space-medical-clearance-required"], False)
        self.assertIn("/policies/booking-policy.md", body)


class TrustTierTests(unittest.TestCase):
    def test_current_human_verification_is_human_reviewed(self):
        frontmatter = {
            "generated": {"by": "human:a", "at": "2026-11-20T09:00:00Z"},
            "verified": [{"by": "human:b", "at": "2026-11-21T09:00:00Z"}],
        }
        self.assertEqual(trust_tier(frontmatter), "human-reviewed")

    def test_verification_before_last_change_is_history(self):
        frontmatter = {
            "generated": {"by": "human:a", "at": "2026-11-22T09:00:00Z"},
            "verified": [{"by": "human:b", "at": "2026-11-21T09:00:00Z"}],
        }
        self.assertEqual(trust_tier(frontmatter), "unverified")

    def test_process_only_verification_is_machine_confirmed(self):
        frontmatter = {
            "generated": {"by": "human:a", "at": "2026-11-20T09:00:00Z"},
            "verified": [{"by": "process:nightly", "at": "2026-11-21T09:00:00Z"}],
        }
        self.assertEqual(trust_tier(frontmatter), "machine-confirmed")

    def test_bare_verified_mapping_counts_as_one_event(self):
        frontmatter = {
            "generated": {"by": "human:a", "at": "2026-11-20T09:00:00Z"},
            "verified": {"by": "human:b", "at": "2026-11-21T09:00:00Z"},
        }
        self.assertEqual(trust_tier(frontmatter), "human-reviewed")

    def test_no_verified_events_is_unverified(self):
        frontmatter = {"generated": {"by": "human:a", "at": "2026-11-20T09:00:00Z"}}
        self.assertEqual(trust_tier(frontmatter), "unverified")


class TimestampTests(unittest.TestCase):
    def test_date_only_means_midnight_utc(self):
        parsed = parse_timestamp("2026-12-30", field_name="x")
        self.assertEqual(parsed, datetime(2026, 12, 30, tzinfo=timezone.utc))

    def test_z_suffix_and_offset(self):
        self.assertEqual(
            parse_timestamp("2026-11-20T09:00:00Z", field_name="x"),
            datetime(2026, 11, 20, 9, 0, tzinfo=timezone.utc),
        )
        self.assertEqual(
            parse_timestamp("2026-11-20T10:00:00+01:00", field_name="x"),
            datetime(2026, 11, 20, 9, 0, tzinfo=timezone.utc),
        )

    def test_datetime_without_offset_is_rejected(self):
        with self.assertRaises(KnowledgeError) as ctx:
            parse_timestamp("2026-11-20T09:00:00", field_name="x")
        self.assertEqual(ctx.exception.code, "invalid")

    def test_garbage_is_rejected(self):
        with self.assertRaises(KnowledgeError) as ctx:
            parse_timestamp("next Tuesday", field_name="x")
        self.assertEqual(ctx.exception.code, "invalid")


class PolicyRejectionTests(unittest.TestCase):
    def _assert_booking_error(self, tmp_path, old, new, code, name="case"):
        root = copy_knowledge(tmp_path, name)
        if old is not None:
            replace_once(root / BOOKING_POLICY, old, new)
        with self.assertRaises(KnowledgeError) as ctx:
            load_bundle(root, as_of=TODAY)
        self.assertEqual(ctx.exception.code, code, msg=str(ctx.exception))
        return root

    def test_missing_booking_policy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = copy_knowledge(Path(tmp))
            (root / BOOKING_POLICY).unlink()
            with self.assertRaises(PolicyError) as ctx:
                load_bundle(root, as_of=TODAY)
            self.assertEqual(ctx.exception.code, "missing")

    def test_missing_safety_policy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = copy_knowledge(Path(tmp))
            (root / SAFETY_POLICY).unlink()
            with self.assertRaises(PolicyError) as ctx:
                load_bundle(root, as_of=TODAY)
            self.assertEqual(ctx.exception.code, "missing")

    def test_missing_knowledge_directory(self):
        with self.assertRaises(PolicyError) as ctx:
            load_bundle(Path("/nonexistent-space-knowledge"), as_of=TODAY)
        self.assertEqual(ctx.exception.code, "missing")

    def test_missing_policy_file_direct(self):
        with self.assertRaises(PolicyError) as ctx:
            load_booking_policy(KNOWLEDGE_DIR / "policies" / "nope.md", as_of=TODAY)
        self.assertEqual(ctx.exception.code, "missing")

    def test_stale_policy_by_stale_after(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._assert_booking_error(
                Path(tmp),
                'stale_after: "2027-05-31T00:00:00Z"',
                'stale_after: "2026-12-01T00:00:00Z"',
                "stale",
            )

    def test_stale_when_as_of_reaches_stale_after(self):
        with self.assertRaises(PolicyError) as ctx:
            load_bundle(KNOWLEDGE_DIR, as_of=date(2027, 5, 31))
        self.assertEqual(ctx.exception.code, "stale")
        with self.assertRaises(PolicyError) as ctx:
            load_bundle(KNOWLEDGE_DIR, as_of=date(2027, 6, 1))
        self.assertEqual(ctx.exception.code, "stale")

    def test_fresh_just_before_stale_after(self):
        bundle = load_bundle(KNOWLEDGE_DIR, as_of=date(2027, 5, 30))
        self.assertEqual(bundle.booking_policy.document.status, "stable")

    def test_invalid_type(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._assert_booking_error(Path(tmp), "type: Policy", "type: Playbook", "invalid")

    def test_invalid_status_draft(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._assert_booking_error(
                Path(tmp), "status: stable", "status: draft", "invalid"
            )

    def test_invalid_status_deprecated(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._assert_booking_error(
                Path(tmp), "status: stable", "status: deprecated", "invalid"
            )

    def test_missing_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._assert_booking_error(
                Path(tmp), "status: stable\n", "", "invalid"
            )

    def test_missing_extension_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._assert_booking_error(
                Path(tmp), "x-space-booking-lead-days: 7\n", "", "invalid"
            )

    def test_invalid_extension_type(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._assert_booking_error(
                Path(tmp),
                "x-space-supervisor-threshold-credits: 5000",
                'x-space-supervisor-threshold-credits: "lots"',
                "invalid",
            )

    def test_negative_threshold(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._assert_booking_error(
                Path(tmp),
                "x-space-supervisor-threshold-credits: 5000",
                "x-space-supervisor-threshold-credits: -1",
                "invalid",
            )

    def test_zero_lead_days(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._assert_booking_error(
                Path(tmp), "x-space-booking-lead-days: 7", "x-space-booking-lead-days: 0", "invalid"
            )

    def test_zero_party_size(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._assert_booking_error(
                Path(tmp), "x-space-max-party-size: 4", "x-space-max-party-size: 0", "invalid"
            )

    def test_missing_stale_after(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._assert_booking_error(
                Path(tmp), 'stale_after: "2027-05-31T00:00:00Z"\n', "", "invalid"
            )

    def test_unparseable_stale_after(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._assert_booking_error(
                Path(tmp), 'stale_after: "2027-05-31T00:00:00Z"', 'stale_after: "soon"', "invalid"
            )

    def test_stale_after_before_generated(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._assert_booking_error(
                Path(tmp),
                'stale_after: "2027-05-31T00:00:00Z"',
                'stale_after: "2026-11-01T00:00:00Z"',
                "invalid",
            )

    def test_no_verified_events(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._assert_booking_error(
                Path(tmp),
                'verified:\n  - by: human:priya-natarajan\n    at: "2026-11-21T15:30:00Z"\n',
                "verified: []\n",
                "unverified",
            )

    def test_process_verification_only_is_unverified(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._assert_booking_error(
                Path(tmp),
                "by: human:priya-natarajan",
                "by: process:nightly-refresh",
                "unverified",
            )

    def test_verification_before_generated_is_unverified(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._assert_booking_error(
                Path(tmp),
                'at: "2026-11-21T15:30:00Z"',
                'at: "2026-11-19T15:30:00Z"',
                "unverified",
            )

    def test_missing_frontmatter(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = copy_knowledge(Path(tmp))
            path = root / BOOKING_POLICY
            text = path.read_text(encoding="utf-8")
            path.write_text(text.split("---", 2)[2], encoding="utf-8")
            with self.assertRaises(PolicyError) as ctx:
                load_booking_policy(path, as_of=TODAY)
            self.assertEqual(ctx.exception.code, "invalid")

    def test_malformed_yaml_duplicate_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._assert_booking_error(
                Path(tmp), "status: stable", "status: stable\nstatus: draft", "invalid"
            )

    def test_empty_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = copy_knowledge(Path(tmp))
            path = root / BOOKING_POLICY
            text = path.read_text(encoding="utf-8")
            start = text.index("sources:\n")
            end = text.index("x-space-policy-version:")
            path.write_text(text[:start] + "sources: []\n" + text[end:], encoding="utf-8")
            with self.assertRaises(PolicyError) as ctx:
                load_booking_policy(path, as_of=TODAY)
            self.assertEqual(ctx.exception.code, "invalid")

    def test_unknown_extension_key_is_tolerated(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = copy_knowledge(Path(tmp))
            path = root / BOOKING_POLICY
            replace_once(
                path,
                'x-space-policy-version: "2026.11"',
                'x-space-policy-version: "2026.11"\nx-space-experimental-note: "ignored by the loader"',
            )
            policy = load_booking_policy(path, as_of=TODAY)
            self.assertEqual(policy.version, "2026.11")
            self.assertEqual(policy.document.raw["x-space-experimental-note"], "ignored by the loader")


class DestinationValidationTests(unittest.TestCase):
    def _assert_destination_error(self, tmp_path, old, new, code):
        root = copy_knowledge(tmp_path)
        replace_once(root / LUNAR, old, new)
        with self.assertRaises(DestinationError) as ctx:
            load_bundle(root, as_of=TODAY)
        self.assertEqual(ctx.exception.code, code, msg=str(ctx.exception))

    def test_closed_destination_loads_but_is_not_open(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = copy_knowledge(Path(tmp))
            replace_once(
                root / LUNAR,
                "x-space-destination-status: open",
                "x-space-destination-status: closed",
            )
            destination = load_destination(root / LUNAR, as_of=TODAY)
            self.assertEqual(destination.operational_status, "closed")
            self.assertFalse(destination.is_open)

    def test_invalid_operational_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._assert_destination_error(
                Path(tmp),
                "x-space-destination-status: open",
                "x-space-destination-status: maybe",
                "invalid",
            )

    def test_invalid_destination_type(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._assert_destination_error(
                Path(tmp), "type: Destination", "type: Policy", "invalid"
            )

    def test_invalid_destination_price(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._assert_destination_error(
                Path(tmp), "x-space-base-price-credits: 1200", "x-space-base-price-credits: 0", "invalid"
            )

    def test_invalid_destination_id_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._assert_destination_error(
                Path(tmp),
                "x-space-destination-id: lunar-lagoon",
                "x-space-destination-id: wrong-id",
                "invalid",
            )

    def test_invalid_medical_flag_type(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._assert_destination_error(
                Path(tmp),
                "x-space-medical-clearance-required: false",
                "x-space-medical-clearance-required: maybe",
                "invalid",
            )

    def test_stale_destination_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._assert_destination_error(
                Path(tmp),
                'stale_after: "2027-06-30T00:00:00Z"',
                'stale_after: "2026-12-01T00:00:00Z"',
                "stale",
            )

    def test_deprecated_destination_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            self._assert_destination_error(
                Path(tmp), "status: stable", "status: deprecated", "invalid"
            )

    def test_missing_destination_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = copy_knowledge(Path(tmp))
            (root / EUROPA).unlink()
            bundle = load_bundle(root, as_of=TODAY)
            self.assertNotIn("europa-thermal-spa", bundle.destinations)

    def test_no_destinations_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = copy_knowledge(Path(tmp))
            for name in ("lunar-lagoon.md", "titan-ice-caves.md", "europa-thermal-spa.md"):
                (root / "destinations" / name).unlink()
            with self.assertRaises(DestinationError) as ctx:
                load_bundle(root, as_of=TODAY)
            self.assertEqual(ctx.exception.code, "missing")

    def test_service_rejects_stale_destination(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = copy_knowledge(Path(tmp))
            replace_once(
                root / LUNAR,
                'stale_after: "2027-06-30T00:00:00Z"',
                'stale_after: "2026-12-01T00:00:00Z"',
            )
            service = make_service(root)
            with self.assertRaises(KnowledgeError) as ctx:
                service.book_trip(
                    "TRV-001",
                    "lunar-lagoon",
                    "2027-01-22",
                    ["TRV-001"],
                    customer_confirmed=True,
                )
            self.assertEqual(ctx.exception.code, "stale")

    def test_service_rejects_missing_and_invalid_policy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = copy_knowledge(Path(tmp))
            (root / BOOKING_POLICY).unlink()
            service = make_service(root)
            with self.assertRaises(PolicyError) as ctx:
                service.get_current_policies()
            self.assertEqual(ctx.exception.code, "missing")

        with tempfile.TemporaryDirectory() as tmp:
            root = copy_knowledge(Path(tmp))
            replace_once(root / SAFETY_POLICY, "type: Policy", "type: Playbook")
            service = make_service(root)
            with self.assertRaises(PolicyError) as ctx:
                service.book_trip(
                    "TRV-001",
                    "lunar-lagoon",
                    "2027-01-22",
                    ["TRV-001"],
                    customer_confirmed=True,
                )
            self.assertEqual(ctx.exception.code, "invalid")


if __name__ == "__main__":
    unittest.main()
