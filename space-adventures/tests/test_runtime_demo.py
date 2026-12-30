"""Tests for the scripted runtime, tool gateway, and end-to-end demo."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

from support import (  # noqa: E402
    APP_ROOT,
    REPO_ROOT,
    approved_simulator,
    copy_knowledge,
    make_runtime,
    rejected_simulator,
    replace_once,
)

from space_adventures.runtime import ToolNotAllowed  # noqa: E402


class RuntimeLayerTests(unittest.TestCase):
    def test_startup_loads_only_config_and_instructions(self):
        runtime = make_runtime()
        runtime.start()
        layers = [entry["layer"] for entry in runtime.trace]
        self.assertEqual(layers, ["config", "instructions"])
        self.assertTrue(runtime.trace[0]["file"].endswith("space-adventures/agents/travel-concierge/config.yaml"))
        self.assertTrue(runtime.trace[1]["file"].endswith("space-adventures/agents/travel-concierge/instructions.md"))
        self.assertEqual(runtime._loaded_skills, [])

    def test_skill_loads_on_demand_once(self):
        runtime = make_runtime()
        runtime.start()
        first = runtime.handle_request(
            {"intent": "choose-destination", "customer_id": "TRV-001", "party_size": 2}
        )
        self.assertEqual(first["status"], "recommendation")
        self.assertEqual(len(first["destinations"]), 3)
        skill_events = [e for e in first["trace"] if e["layer"] == "skill"]
        self.assertEqual(len(skill_events), 1)
        self.assertIn("skills/choose-destination/SKILL.md", skill_events[0]["file"])
        self.assertFalse(any(e["layer"] == "instructions" for e in first["trace"]))

        second = runtime.handle_request(
            {"intent": "choose-destination", "customer_id": "TRV-001", "destination_id": "lunar-lagoon"}
        )
        self.assertEqual(second["status"], "recommendation")
        self.assertEqual(second["destination"]["destination_id"], "lunar-lagoon")
        self.assertEqual([e for e in second["trace"] if e["layer"] == "skill"], [])
        self.assertEqual(runtime._loaded_skills, ["choose-destination"])

    def test_tool_gateway_blocks_supervisor_and_edit_tools(self):
        runtime = make_runtime()
        for tool in ("decide_approval", "record_supervisor_decision", "edit_policy", "edit_destination"):
            with self.assertRaises(ToolNotAllowed):
                runtime._call_tool(tool)
        self.assertFalse(hasattr(runtime.service, "decide_approval"))
        self.assertFalse(hasattr(runtime.service, "record_supervisor_decision"))

    def test_session_customer_id_cannot_be_spoofed(self):
        runtime = make_runtime()
        result = runtime.handle_request(
            {
                "intent": "reschedule-trip",
                "customer_id": "TRV-002",
                "booking_id": "BK-1001",
                "new_departure_date": "2027-02-05",
            }
        )
        self.assertEqual(result["status"], "denied")
        self.assertEqual(result["reason_code"], "booking_not_found")

    def test_unsupported_intent_and_missing_customer(self):
        runtime = make_runtime()
        bad_intent = runtime.handle_request({"intent": "launch-rocket", "customer_id": "TRV-001"})
        self.assertEqual(bad_intent["status"], "denied")
        self.assertEqual(bad_intent["reason_code"], "unsupported_intent")
        no_customer = runtime.handle_request({"intent": "choose-destination"})
        self.assertEqual(no_customer["status"], "denied")
        self.assertEqual(no_customer["reason_code"], "unauthenticated")


class RuntimeFlowTests(unittest.TestCase):
    def test_eligible_booking_trace_shows_all_layers(self):
        runtime = make_runtime()
        result = runtime.handle_request(
            {
                "intent": "book-trip",
                "customer_id": "TRV-001",
                "destination_id": "lunar-lagoon",
                "departure_date": "2027-01-22",
                "traveller_ids": ["TRV-001", "TRV-004"],
                "customer_confirmed": True,
            }
        )
        self.assertEqual(result["status"], "confirmed")
        self.assertEqual(result["total_credits"], 2400)
        layers = [entry["layer"] for entry in result["trace"]]
        for layer in ("skill", "backend", "policy", "destination"):
            self.assertIn(layer, layers)
        files = [entry["file"] for entry in result["trace"]]
        self.assertTrue(any("policies/booking-policy.md" in f for f in files))
        self.assertTrue(any("policies/safety-policy.md" in f for f in files))
        self.assertTrue(any("destinations/lunar-lagoon.md" in f for f in files))
        self.assertTrue(any("src/space_adventures/service.py" in f for f in files))

    def test_approval_flow_with_simulated_supervisor(self):
        runtime = make_runtime(simulator=approved_simulator)
        result = runtime.handle_request(
            {
                "intent": "book-trip",
                "customer_id": "TRV-003",
                "destination_id": "europa-thermal-spa",
                "departure_date": "2027-01-26",
                "traveller_ids": ["TRV-003", "TRV-001", "TRV-005"],
                "customer_confirmed": True,
            }
        )
        self.assertEqual(result["status"], "confirmed")
        self.assertEqual(result["total_credits"], 7200)
        self.assertEqual(result["approval_id"], "APR-0001")
        self.assertTrue(
            any(
                "book_trip" in entry["file"] and "pending_supervisor_approval" in entry["event"]
                for entry in result["trace"]
            )
        )
        self.assertTrue(any(entry["layer"] == "approval" for entry in result["trace"]))
        self.assertTrue(any("request_supervisor_approval" in entry["file"] for entry in result["trace"]))

    def test_without_supervisor_booking_stays_pending(self):
        runtime = make_runtime()
        result = runtime.handle_request(
            {
                "intent": "book-trip",
                "customer_id": "TRV-003",
                "destination_id": "europa-thermal-spa",
                "departure_date": "2027-01-26",
                "traveller_ids": ["TRV-003", "TRV-001", "TRV-005"],
                "customer_confirmed": True,
            }
        )
        self.assertEqual(result["status"], "pending_supervisor_approval")
        self.assertIn("request_id", result)
        self.assertNotIn("BK-1008", runtime.service.bookings)

    def test_rejected_supervisor_decision_leaves_booking_unconfirmed(self):
        runtime = make_runtime(simulator=rejected_simulator)
        result = runtime.handle_request(
            {
                "intent": "book-trip",
                "customer_id": "TRV-003",
                "destination_id": "europa-thermal-spa",
                "departure_date": "2027-01-26",
                "traveller_ids": ["TRV-003", "TRV-001", "TRV-005"],
                "customer_confirmed": True,
            }
        )
        self.assertEqual(result["status"], "denied")
        self.assertEqual(result["reason_code"], "supervisor_rejected")
        self.assertNotIn("BK-1008", runtime.service.bookings)

    def test_unconfirmed_booking_is_not_submitted(self):
        runtime = make_runtime()
        result = runtime.handle_request(
            {
                "intent": "book-trip",
                "customer_id": "TRV-001",
                "destination_id": "lunar-lagoon",
                "departure_date": "2027-01-22",
                "traveller_ids": ["TRV-001"],
                "customer_confirmed": False,
            }
        )
        self.assertEqual(result["status"], "needs_confirmation")
        self.assertNotIn("BK-1008", runtime.service.bookings)

    def test_policy_rejected_through_runtime(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = copy_knowledge(Path(tmp))
            replace_once(
                root / "policies" / "booking-policy.md",
                'stale_after: "2027-05-31T00:00:00Z"',
                'stale_after: "2026-12-01T00:00:00Z"',
            )
            runtime = make_runtime(knowledge_dir=root, knowledge_label="<temp copy>")
            result = runtime.handle_request(
                {
                    "intent": "book-trip",
                    "customer_id": "TRV-001",
                    "destination_id": "lunar-lagoon",
                    "departure_date": "2027-01-22",
                    "traveller_ids": ["TRV-001"],
                    "customer_confirmed": True,
                }
            )
            self.assertEqual(result["status"], "policy_rejected")
            self.assertEqual(result["reason_code"], "stale")
            self.assertTrue(any(e["layer"] == "knowledge" for e in result["trace"]))
            self.assertNotIn("BK-1008", runtime.service.bookings)

    def test_reschedule_through_runtime(self):
        runtime = make_runtime()
        allowed = runtime.handle_request(
            {
                "intent": "reschedule-trip",
                "customer_id": "TRV-001",
                "booking_id": "BK-1001",
                "new_departure_date": "2027-02-05",
            }
        )
        self.assertEqual(allowed["status"], "rescheduled")
        self.assertEqual(allowed["booking"]["departure_date"], "2027-02-05")
        denied = runtime.handle_request(
            {
                "intent": "reschedule-trip",
                "customer_id": "TRV-002",
                "booking_id": "BK-1006",
                "new_departure_date": "2027-02-05",
            }
        )
        self.assertEqual(denied["status"], "denied")
        self.assertEqual(denied["reason_code"], "outside_change_window")


class DemoEndToEndTests(unittest.TestCase):
    def test_demo_runs_offline_and_shows_required_scenarios(self):
        completed = subprocess.run(
            [sys.executable, str(APP_ROOT / "demo.py")],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(completed.returncode, 0, msg=completed.stderr)
        output = completed.stdout
        self.assertNotIn("Traceback", output)
        for marker in (
            "Deterministic simulation: no LLM, no network",
            "Simulated today: 2026-12-30",
            "[config",
            "[instructions",
            "[skill",
            "[policy",
            "[destination",
            "[backend",
            "[approval",
            "status=confirmed, reason=booking_confirmed",
            "reason=traveller_under_min_age",
            "reason=medical_clearance_required",
            "reason=outside_booking_lead_time",
            "pending_supervisor_approval",
            "status=policy_rejected, reason=stale",
            "status=policy_rejected, reason=invalid",
            "Reviewed publish in a temp copy of space-knowledge/policies/booking-policy.md",
            "x-space-supervisor-threshold-credits: 5000 -> 10000",
            'x-space-policy-version: "2026.11" -> "2026.12"',
            "added current human verification: human:priya-natarajan at 2026-12-29T16:00:00Z",
            "log.md entry added for 2026-12-29",
            "version=2026.12",
            "policy_version=2026.12",
            "status=rescheduled, reason=reschedule_confirmed",
            "reason=outside_change_window",
            "approval=APR-",
        ):
            self.assertIn(marker, output, msg="demo output missing marker: %r" % marker)
        self.assertNotIn("/" + "Users/", output)
        self.assertNotIn("/" + "private/", output)


if __name__ == "__main__":
    unittest.main()
