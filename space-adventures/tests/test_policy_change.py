"""Policy and destination changes must change behaviour without code/skill edits."""

import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

from support import (  # noqa: E402
    TODAY,
    copy_knowledge,
    make_runtime,
    make_service,
    replace_once,
)

from space_adventures.knowledge import KnowledgeError, load_bundle, parse_timestamp  # noqa: E402

BOOKING_POLICY = Path("policies") / "booking-policy.md"
SAFETY_POLICY = Path("policies") / "safety-policy.md"
LUNAR = Path("destinations") / "lunar-lagoon.md"
TITAN = Path("destinations") / "titan-ice-caves.md"

GENERATED_AT = "2026-12-29T10:00:00Z"
VERIFIED_AT = "2026-12-29T16:00:00Z"
LOG_DATE = "2026-12-29"


def apply_reviewed_threshold_publish(root: Path) -> None:
    """Apply the same reviewed publish the demo performs on its temp copy."""
    policy = root / BOOKING_POLICY
    replace_once(
        policy,
        "x-space-supervisor-threshold-credits: 5000",
        "x-space-supervisor-threshold-credits: 10000",
    )
    replace_once(
        policy,
        'x-space-policy-version: "2026.11"',
        'x-space-policy-version: "2026.12"',
    )
    replace_once(
        policy,
        'at: "2026-11-20T09:00:00Z"',
        'at: "%s"' % GENERATED_AT,
    )
    replace_once(
        policy,
        'verified:\n  - by: human:priya-natarajan\n    at: "2026-11-21T15:30:00Z"',
        'verified:\n  - by: human:priya-natarajan\n    at: "2026-11-21T15:30:00Z"'
        '\n  - by: human:priya-natarajan\n    at: "%s"' % VERIFIED_AT,
    )
    replace_once(
        policy,
        "A booking above **5,000 credits** requires recorded supervisor approval",
        "A booking above **10,000 credits** requires recorded supervisor approval",
    )
    replace_once(
        policy,
        "A booking of exactly 5,000 credits does not.",
        "A booking of exactly 10,000 credits does not.",
    )
    replace_once(
        root / "log.md",
        "# Space Knowledge Update Log\n\n## 2026-11-23",
        "# Space Knowledge Update Log\n\n## %s\n\n"
        "* **Update**: Raised the supervisor approval threshold in the"
        " [Booking Policy](policies/booking-policy.md) and published version"
        " 2026.12 after human verification.\n\n## 2026-11-23" % LOG_DATE,
    )


class PolicyChangeTests(unittest.TestCase):
    def test_threshold_change_removes_approval_requirement(self):
        default_service = make_service()
        args = dict(
            destination_id="europa-thermal-spa",
            departure_date="2027-01-26",
            traveller_ids=["TRV-003", "TRV-001", "TRV-005"],
            customer_confirmed=True,
        )
        before = default_service.book_trip("TRV-003", **args)
        self.assertEqual(before["status"], "pending_supervisor_approval")

        with tempfile.TemporaryDirectory() as tmp:
            root = copy_knowledge(Path(tmp))
            replace_once(
                root / BOOKING_POLICY,
                "x-space-supervisor-threshold-credits: 5000",
                "x-space-supervisor-threshold-credits: 10000",
            )
            changed_service = make_service(root)
            after = changed_service.book_trip("TRV-003", **args)
            self.assertEqual(after["status"], "confirmed")
            self.assertEqual(after["total_credits"], 7200)
            self.assertIsNone(after["approval_id"])
            self.assertEqual(changed_service.approvals.pending_requests(), [])

    def test_same_runtime_and_skills_work_with_changed_knowledge(self):
        def forbid_approval(service, request_id, summary):
            raise AssertionError("supervisor approval must not be requested after the policy change")

        with tempfile.TemporaryDirectory() as tmp:
            root = copy_knowledge(Path(tmp))
            apply_reviewed_threshold_publish(root)
            request = {
                "intent": "book-trip",
                "customer_id": "TRV-003",
                "destination_id": "europa-thermal-spa",
                "departure_date": "2027-01-26",
                "traveller_ids": ["TRV-003", "TRV-001", "TRV-005"],
                "customer_confirmed": True,
            }
            default_runtime = make_runtime()
            before = default_runtime.handle_request(request)
            self.assertEqual(before["status"], "pending_supervisor_approval")
            self.assertTrue(
                any(e["layer"] == "approval" for e in before["trace"]) is False
            )

            changed_runtime = make_runtime(
                knowledge_dir=root,
                knowledge_label="<temp copy>",
                simulator=forbid_approval,
            )
            after = changed_runtime.handle_request(request)
            self.assertEqual(after["status"], "confirmed")
            self.assertEqual(after["total_credits"], 7200)
            self.assertEqual(after["policy_version"], "2026.12")
            self.assertFalse(any(e["layer"] == "approval" for e in after["trace"]))
            policy_events = [e for e in after["trace"] if e["layer"] == "policy"]
            self.assertTrue(any("version=2026.12" in e["event"] for e in policy_events))
            self.assertEqual(default_runtime.config_path, changed_runtime.config_path)
            self.assertEqual(default_runtime.instructions_path, changed_runtime.instructions_path)
            self.assertEqual(default_runtime.skills_dir, changed_runtime.skills_dir)
            skill_events = [e for e in after["trace"] if e["layer"] == "skill"]
            self.assertTrue(skill_events)
            self.assertIn("space-adventures/agents/travel-concierge/skills/book-trip/SKILL.md", skill_events[0]["file"])

    def test_reviewed_policy_publish_metadata_log_and_behaviour(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = copy_knowledge(Path(tmp))
            apply_reviewed_threshold_publish(root)

            bundle = load_bundle(root, as_of=TODAY)
            policy = bundle.booking_policy
            self.assertEqual(policy.version, "2026.12")
            self.assertEqual(policy.supervisor_threshold_credits, 10000)
            self.assertEqual(policy.document.trust_tier, "human-reviewed")
            self.assertEqual(policy.document.generated_at, datetime(2026, 12, 29, 10, 0, tzinfo=timezone.utc))
            self.assertEqual(policy.document.generated_by, "human:zoe-quasar")
            self.assertGreater(policy.document.stale_after, policy.document.generated_at)
            self.assertGreater(policy.document.stale_after, parse_timestamp(TODAY, field_name="today"))
            self.assertIn("human:priya-natarajan", policy.document.verified_by)
            verified = policy.document.raw["verified"]
            current = [
                event
                for event in verified
                if event["by"].startswith("human:")
                and parse_timestamp(event["at"], field_name="verified.at") >= policy.document.generated_at
            ]
            self.assertEqual(len(current), 1)
            self.assertEqual(current[0]["at"], VERIFIED_AT)
            self.assertIn("10,000 credits", policy.document.body)
            self.assertNotIn("5,000 credits", policy.document.body)

            log_text = (root / "log.md").read_text(encoding="utf-8")
            self.assertIn("## 2026-12-29", log_text)
            self.assertIn("2026.12", log_text)
            self.assertIn("Booking Policy", log_text)
            self.assertLess(log_text.index("## 2026-12-29"), log_text.index("## 2026-11-23"))

            service = make_service(root)
            result = service.book_trip(
                "TRV-003",
                "europa-thermal-spa",
                "2027-01-26",
                ["TRV-003", "TRV-001", "TRV-005"],
                customer_confirmed=True,
            )
            self.assertEqual(result["status"], "confirmed")
            self.assertEqual(result["policy_version"], "2026.12")
            self.assertIsNone(result["approval_id"])
            booking = service.bookings[result["booking"]["booking_id"]]
            self.assertEqual(booking.history[-1]["policy_version"], "2026.12")
            self.assertEqual(service.audit_log[-1]["policy_version"], "2026.12")
            self.assertEqual(service.approvals.pending_requests(), [])

    def test_booking_lead_days_change_changes_eligibility(self):
        default_service = make_service()
        before = default_service.book_trip(
            "TRV-001", "lunar-lagoon", "2027-01-22", ["TRV-001"], customer_confirmed=True
        )
        self.assertEqual(before["status"], "confirmed")

        with tempfile.TemporaryDirectory() as tmp:
            root = copy_knowledge(Path(tmp))
            replace_once(
                root / BOOKING_POLICY,
                "x-space-booking-lead-days: 7",
                "x-space-booking-lead-days: 30",
            )
            changed_service = make_service(root)
            after = changed_service.book_trip(
                "TRV-001", "lunar-lagoon", "2027-01-22", ["TRV-001"], customer_confirmed=True
            )
            self.assertEqual(after["status"], "denied")
            self.assertEqual(after["reason_code"], "outside_booking_lead_time")

        with tempfile.TemporaryDirectory() as tmp:
            root = copy_knowledge(Path(tmp))
            replace_once(
                root / BOOKING_POLICY,
                "x-space-booking-lead-days: 7",
                "x-space-booking-lead-days: 1",
            )
            changed_service = make_service(root)
            before_denied = default_service.book_trip(
                "TRV-001", "lunar-lagoon", "2027-01-02", ["TRV-001"], customer_confirmed=True
            )
            self.assertEqual(before_denied["reason_code"], "outside_booking_lead_time")
            now_allowed = changed_service.book_trip(
                "TRV-001", "lunar-lagoon", "2027-01-02", ["TRV-001"], customer_confirmed=True
            )
            self.assertEqual(now_allowed["status"], "confirmed")

    def test_change_window_change_changes_reschedule_eligibility(self):
        default_service = make_service()
        before = default_service.reschedule_trip("TRV-002", "BK-1006", "2027-02-05")
        self.assertEqual(before["status"], "denied")
        self.assertEqual(before["reason_code"], "outside_change_window")

        with tempfile.TemporaryDirectory() as tmp:
            root = copy_knowledge(Path(tmp))
            replace_once(
                root / BOOKING_POLICY,
                "x-space-change-window-days: 14",
                "x-space-change-window-days: 7",
            )
            changed_service = make_service(root)
            after = changed_service.reschedule_trip("TRV-002", "BK-1006", "2027-02-05")
            self.assertEqual(after["status"], "rescheduled")
            self.assertEqual(after["booking"]["departure_date"], "2027-02-05")

    def test_destination_price_change_changes_total_and_approval(self):
        default_service = make_service()
        before = default_service.book_trip(
            "TRV-001",
            "lunar-lagoon",
            "2027-01-22",
            ["TRV-001", "TRV-004"],
            customer_confirmed=True,
        )
        self.assertEqual(before["status"], "confirmed")
        self.assertEqual(before["total_credits"], 2400)

        with tempfile.TemporaryDirectory() as tmp:
            root = copy_knowledge(Path(tmp))
            replace_once(
                root / LUNAR,
                "x-space-base-price-credits: 1200",
                "x-space-base-price-credits: 2600",
            )
            changed_service = make_service(root)
            after = changed_service.book_trip(
                "TRV-001",
                "lunar-lagoon",
                "2027-01-22",
                ["TRV-001", "TRV-004"],
                customer_confirmed=True,
            )
            self.assertEqual(after["status"], "pending_supervisor_approval")
            self.assertEqual(after["reason_code"], "supervisor_approval_required")
            self.assertEqual(after["total_credits"], 5200)

    def test_destination_medical_flag_change_changes_eligibility(self):
        default_service = make_service()
        before = default_service.book_trip(
            "TRV-006", "titan-ice-caves", "2027-01-29", ["TRV-006"], customer_confirmed=True
        )
        self.assertEqual(before["status"], "denied")
        self.assertEqual(before["reason_code"], "medical_clearance_required")

        with tempfile.TemporaryDirectory() as tmp:
            root = copy_knowledge(Path(tmp))
            replace_once(
                root / TITAN,
                "x-space-medical-clearance-required: true",
                "x-space-medical-clearance-required: false",
            )
            changed_service = make_service(root)
            after = changed_service.book_trip(
                "TRV-006", "titan-ice-caves", "2027-01-29", ["TRV-006"], customer_confirmed=True
            )
            self.assertEqual(after["status"], "confirmed")
            self.assertEqual(after["total_credits"], 2400)

    def test_safety_global_min_age_change_changes_eligibility(self):
        default_service = make_service()
        before = default_service.book_trip(
            "TRV-002", "lunar-lagoon", "2027-01-22", ["TRV-002"], customer_confirmed=True
        )
        self.assertEqual(before["status"], "confirmed")

        with tempfile.TemporaryDirectory() as tmp:
            root = copy_knowledge(Path(tmp))
            replace_once(
                root / SAFETY_POLICY,
                "x-space-global-min-age: 6",
                "x-space-global-min-age: 15",
            )
            changed_service = make_service(root)
            after = changed_service.book_trip(
                "TRV-002", "lunar-lagoon", "2027-01-22", ["TRV-002"], customer_confirmed=True
            )
            self.assertEqual(after["status"], "denied")
            self.assertEqual(after["reason_code"], "traveller_under_min_age")

    def test_policy_version_change_is_recorded_in_booking_result(self):
        default_service = make_service()
        before = default_service.book_trip(
            "TRV-001", "lunar-lagoon", "2027-01-22", ["TRV-001"], customer_confirmed=True
        )
        self.assertEqual(before["policy_version"], "2026.11")

        with tempfile.TemporaryDirectory() as tmp:
            root = copy_knowledge(Path(tmp))
            replace_once(
                root / BOOKING_POLICY,
                'x-space-policy-version: "2026.11"',
                'x-space-policy-version: "2026.12"',
            )
            changed_service = make_service(root)
            after = changed_service.book_trip(
                "TRV-001", "lunar-lagoon", "2027-01-22", ["TRV-001"], customer_confirmed=True
            )
            self.assertEqual(after["status"], "confirmed")
            self.assertEqual(after["policy_version"], "2026.12")
            self.assertEqual(changed_service.audit_log[-1]["policy_version"], "2026.12")
            history = changed_service.bookings[after["booking"]["booking_id"]].history[-1]
            self.assertEqual(history["policy_version"], "2026.12")

    def test_meaningful_change_requires_current_human_verification(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = copy_knowledge(Path(tmp))
            policy_path = root / BOOKING_POLICY
            replace_once(
                policy_path,
                'at: "2026-11-20T09:00:00Z"',
                'at: "2026-12-20T09:00:00Z"',
            )
            # The existing verification now predates generated.at and is history.
            with self.assertRaises(KnowledgeError) as ctx:
                load_bundle(root, as_of=TODAY)
            self.assertEqual(ctx.exception.code, "unverified")

            replace_once(
                policy_path,
                'at: "2026-11-21T15:30:00Z"',
                'at: "2026-12-21T15:30:00Z"',
            )
            bundle = load_bundle(root, as_of=TODAY)
            self.assertEqual(bundle.booking_policy.document.trust_tier, "human-reviewed")


if __name__ == "__main__":
    unittest.main()
