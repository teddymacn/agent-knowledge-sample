"""Tests for backend booking enforcement."""

import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

from support import (  # noqa: E402
    copy_knowledge,
    make_service,
    replace_once,
)

from space_adventures.data import Departure, synthetic_departures  # noqa: E402
from space_adventures.knowledge import KnowledgeError, PolicyError  # noqa: E402


class BookingAcceptedTests(unittest.TestCase):
    def test_eligible_booking_confirmed(self):
        service = make_service()
        result = service.book_trip(
            "TRV-001",
            "lunar-lagoon",
            "2027-01-22",
            ["TRV-001", "TRV-004"],
            customer_confirmed=True,
        )
        self.assertEqual(result["status"], "confirmed")
        self.assertEqual(result["reason_code"], "booking_confirmed")
        self.assertEqual(result["total_credits"], 2400)
        self.assertEqual(result["policy_version"], "2026.11")
        self.assertEqual(result["policy_source"], "policies/booking-policy.md")
        self.assertEqual(result["as_of"], "2026-12-30")
        booking = result["booking"]
        self.assertEqual(booking["booking_id"], "BK-1008")
        self.assertEqual(booking["departure_date"], "2027-01-22")
        self.assertEqual(booking["destination_id"], "lunar-lagoon")
        self.assertEqual(booking["traveller_ids"], ["TRV-001", "TRV-004"])
        self.assertEqual(booking["status"], "confirmed")
        self.assertIsNone(result["approval_id"])
        self.assertTrue(all(check["passed"] for check in result["checks"]))
        self.assertIn(booking["booking_id"], service.bookings)
        departure = service._find_departure("lunar-lagoon", date(2027, 1, 22))
        self.assertEqual(departure.seats_booked, 5)  # was 3, party of 2
        self.assertEqual(service.audit_log[-1]["action"], "book_trip")
        self.assertEqual(service.audit_log[-1]["status"], "confirmed")

    def test_booking_accepts_date_object(self):
        service = make_service()
        result = service.book_trip(
            "TRV-003",
            "europa-thermal-spa",
            date(2027, 2, 9),
            ["TRV-003"],
            customer_confirmed=True,
        )
        self.assertEqual(result["status"], "confirmed")
        self.assertEqual(result["total_credits"], 2400)

    def test_booking_lead_time_boundary(self):
        departures = synthetic_departures() + [
            Departure("LNG-0105", "lunar-lagoon", date(2027, 1, 5), 8, 0),
            Departure("LNG-0106", "lunar-lagoon", date(2027, 1, 6), 8, 0),
        ]
        service = make_service(departures=departures)
        too_close = service.book_trip(
            "TRV-001", "lunar-lagoon", "2027-01-05", ["TRV-001"], customer_confirmed=True
        )
        self.assertEqual(too_close["status"], "denied")
        self.assertEqual(too_close["reason_code"], "outside_booking_lead_time")
        exact = service.book_trip(
            "TRV-001", "lunar-lagoon", "2027-01-06", ["TRV-001"], customer_confirmed=True
        )
        self.assertEqual(exact["status"], "confirmed")
        self.assertEqual(exact["total_credits"], 1200)

    def test_party_size_at_limit_is_accepted(self):
        service = make_service()
        result = service.book_trip(
            "TRV-001",
            "lunar-lagoon",
            "2027-02-05",
            ["TRV-001", "TRV-003", "TRV-004", "TRV-005"],
            customer_confirmed=True,
        )
        self.assertEqual(result["status"], "confirmed")
        self.assertEqual(result["total_credits"], 4800)

    def test_medical_clearance_holder_can_book_titan(self):
        service = make_service()
        result = service.book_trip(
            "TRV-001",
            "titan-ice-caves",
            "2027-01-29",
            ["TRV-001", "TRV-003"],
            customer_confirmed=True,
        )
        self.assertEqual(result["status"], "confirmed")
        self.assertEqual(result["total_credits"], 4800)

    def test_kai_can_book_lunar_but_not_europa(self):
        service = make_service()
        lunar = service.book_trip(
            "TRV-004", "lunar-lagoon", "2027-01-22", ["TRV-004"], customer_confirmed=True
        )
        self.assertEqual(lunar["status"], "confirmed")
        europa = service.book_trip(
            "TRV-004", "europa-thermal-spa", "2027-02-09", ["TRV-004"], customer_confirmed=True
        )
        self.assertEqual(europa["status"], "denied")
        self.assertEqual(europa["reason_code"], "traveller_under_min_age")


class BookingDeniedTests(unittest.TestCase):
    def setUp(self):
        self.service = make_service()
        self.initial_bookings = set(self.service.bookings)

    def assertDenied(self, result, reason_code):
        self.assertEqual(result["status"], "denied", msg=result)
        self.assertEqual(result["reason_code"], reason_code, msg=result)
        self.assertEqual(set(self.service.bookings), self.initial_bookings)

    def test_outside_booking_lead_time(self):
        result = self.service.book_trip(
            "TRV-001", "lunar-lagoon", "2027-01-02", ["TRV-001"], customer_confirmed=True
        )
        self.assertDenied(result, "outside_booking_lead_time")
        self.assertEqual(result["days_until_departure"], 3)
        self.assertEqual(result["booking_lead_days"], 7)

    def test_traveller_under_min_age(self):
        result = self.service.book_trip(
            "TRV-002", "titan-ice-caves", "2027-01-29", ["TRV-002"], customer_confirmed=True
        )
        self.assertDenied(result, "traveller_under_min_age")

    def test_child_under_destination_min_age(self):
        result = self.service.book_trip(
            "TRV-001",
            "europa-thermal-spa",
            "2027-01-26",
            ["TRV-001", "TRV-004"],
            customer_confirmed=True,
        )
        self.assertDenied(result, "traveller_under_min_age")

    def test_medical_clearance_required(self):
        result = self.service.book_trip(
            "TRV-006", "titan-ice-caves", "2027-01-29", ["TRV-006"], customer_confirmed=True
        )
        self.assertDenied(result, "medical_clearance_required")

    def test_medical_clearance_checked_for_every_traveller(self):
        # Zara has clearance, Ada does not; the party must be rejected.
        result = self.service.book_trip(
            "TRV-001",
            "titan-ice-caves",
            "2027-01-29",
            ["TRV-001", "TRV-006"],
            customer_confirmed=True,
        )
        self.assertDenied(result, "medical_clearance_required")

    def test_party_too_large(self):
        result = self.service.book_trip(
            "TRV-001",
            "lunar-lagoon",
            "2027-02-05",
            ["TRV-001", "TRV-002", "TRV-003", "TRV-004", "TRV-005"],
            customer_confirmed=True,
        )
        self.assertDenied(result, "party_too_large")

    def test_unknown_destination(self):
        result = self.service.book_trip(
            "TRV-001", "mars-disco", "2027-01-22", ["TRV-001"], customer_confirmed=True
        )
        self.assertDenied(result, "unknown_destination")

    def test_destination_unavailable(self):
        result = self.service.book_trip(
            "TRV-001", "lunar-lagoon", "2027-03-01", ["TRV-001"], customer_confirmed=True
        )
        self.assertDenied(result, "departure_unavailable")

    def test_insufficient_seats(self):
        result = self.service.book_trip(
            "TRV-001", "lunar-lagoon", "2027-02-19", ["TRV-001"], customer_confirmed=True
        )
        self.assertDenied(result, "insufficient_seats")

    def test_unknown_traveller(self):
        result = self.service.book_trip(
            "TRV-001", "lunar-lagoon", "2027-02-05", ["TRV-001", "TRV-999"], customer_confirmed=True
        )
        self.assertDenied(result, "unknown_traveller")

    def test_unknown_customer(self):
        result = self.service.book_trip(
            "TRV-999", "lunar-lagoon", "2027-02-05", ["TRV-001"], customer_confirmed=True
        )
        self.assertDenied(result, "unknown_customer")

    def test_customer_must_be_in_party(self):
        result = self.service.book_trip(
            "TRV-001", "lunar-lagoon", "2027-02-05", ["TRV-003"], customer_confirmed=True
        )
        self.assertDenied(result, "customer_not_in_party")

    def test_empty_party(self):
        result = self.service.book_trip(
            "TRV-001", "lunar-lagoon", "2027-02-05", [], customer_confirmed=True
        )
        self.assertDenied(result, "invalid_party")

    def test_duplicate_traveller(self):
        result = self.service.book_trip(
            "TRV-001", "lunar-lagoon", "2027-02-05", ["TRV-001", "TRV-001"], customer_confirmed=True
        )
        self.assertDenied(result, "invalid_party")

    def test_confirmation_required(self):
        result = self.service.book_trip(
            "TRV-001", "lunar-lagoon", "2027-02-05", ["TRV-001"], customer_confirmed=False
        )
        self.assertDenied(result, "confirmation_required")

    def test_invalid_departure_date(self):
        result = self.service.book_trip(
            "TRV-001", "lunar-lagoon", "next Friday", ["TRV-001"], customer_confirmed=True
        )
        self.assertDenied(result, "invalid_departure_date")

    def test_closed_destination_denied(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = copy_knowledge(Path(tmp))
            replace_once(
                root / "destinations" / "lunar-lagoon.md",
                "x-space-destination-status: open",
                "x-space-destination-status: closed",
            )
            service = make_service(root)
            result = service.book_trip(
                "TRV-001", "lunar-lagoon", "2027-01-22", ["TRV-001"], customer_confirmed=True
            )
            self.assertEqual(result["status"], "denied")
            self.assertEqual(result["reason_code"], "destination_closed")


class ApprovalTests(unittest.TestCase):
    def test_above_threshold_requires_and_accepts_recorded_approval(self):
        service = make_service()
        args = dict(
            destination_id="europa-thermal-spa",
            departure_date="2027-01-26",
            traveller_ids=["TRV-003", "TRV-001", "TRV-005"],
            customer_confirmed=True,
        )
        pending = service.book_trip("TRV-003", **args)
        self.assertEqual(pending["status"], "pending_supervisor_approval")
        self.assertEqual(pending["reason_code"], "supervisor_approval_required")
        self.assertEqual(pending["total_credits"], 7200)
        self.assertTrue(pending["approval_required"])
        self.assertNotIn("BK-1008", service.bookings)

        requested = service.request_supervisor_approval(
            "TRV-003", "booking", reason="Three travellers to Europa"
        )
        self.assertEqual(requested["status"], "denied")  # missing details
        self.assertEqual(requested["reason_code"], "invalid_approval_request")

        requested = service.request_supervisor_approval(
            "TRV-003",
            "booking",
            destination_id=args["destination_id"],
            departure_date=args["departure_date"],
            traveller_ids=args["traveller_ids"],
            reason="Three travellers to Europa",
        )
        self.assertEqual(requested["status"], "pending_supervisor")
        self.assertEqual(requested["request_id"], "REQ-0001")
        self.assertEqual(requested["total_credits"], 7200)

        # Not yet approved: retrying with the pending request id is not enough.
        still_pending = service.book_trip(
            "TRV-003", approval_id="REQ-0001", **args
        )
        self.assertEqual(still_pending["status"], "pending_supervisor_approval")
        self.assertEqual(still_pending["reason_code"], "invalid_approval")

        decision = service.approvals.decide(
            "REQ-0001", supervisor_id="SUP-001", decision="approved", note="ok"
        )
        self.assertEqual(decision["status"], "approved")
        approval_id = decision["approval_id"]
        self.assertEqual(approval_id, "APR-0001")

        confirmed = service.book_trip("TRV-003", approval_id=approval_id, **args)
        self.assertEqual(confirmed["status"], "confirmed")
        self.assertEqual(confirmed["total_credits"], 7200)
        self.assertEqual(confirmed["approval_id"], approval_id)
        self.assertEqual(confirmed["booking"]["booking_id"], "BK-1008")
        history = service.bookings["BK-1008"].history[-1]
        self.assertEqual(history["approval_id"], approval_id)

    def test_unknown_approval_id_is_rejected(self):
        service = make_service()
        result = service.book_trip(
            "TRV-003",
            "europa-thermal-spa",
            "2027-01-26",
            ["TRV-003", "TRV-001", "TRV-005"],
            customer_confirmed=True,
            approval_id="APR-9999",
        )
        self.assertEqual(result["status"], "pending_supervisor_approval")
        self.assertEqual(result["reason_code"], "invalid_approval")

    def test_approval_must_match_details_and_customer(self):
        service = make_service()
        args = dict(
            destination_id="europa-thermal-spa",
            departure_date="2027-01-26",
            traveller_ids=["TRV-003", "TRV-001", "TRV-005"],
            customer_confirmed=True,
        )
        service.book_trip("TRV-003", **args)
        requested = service.request_supervisor_approval(
            "TRV-003",
            "booking",
            destination_id=args["destination_id"],
            departure_date=args["departure_date"],
            traveller_ids=args["traveller_ids"],
        )
        approval = service.approvals.decide(
            requested["request_id"], supervisor_id="SUP-001", decision="approved"
        )
        approval_id = approval["approval_id"]

        # Different departure date: the recorded approval does not match.
        other_date = service.book_trip(
            "TRV-003",
            "europa-thermal-spa",
            "2027-02-09",
            ["TRV-003", "TRV-001", "TRV-005"],
            customer_confirmed=True,
            approval_id=approval_id,
        )
        self.assertEqual(other_date["status"], "pending_supervisor_approval")
        self.assertEqual(other_date["reason_code"], "invalid_approval")

        # Different customer: the recorded approval does not match.
        other_customer = service.book_trip(
            "TRV-001",
            "europa-thermal-spa",
            "2027-01-26",
            ["TRV-001", "TRV-003", "TRV-005"],
            customer_confirmed=True,
            approval_id=approval_id,
        )
        self.assertEqual(other_customer["status"], "pending_supervisor_approval")
        self.assertEqual(other_customer["reason_code"], "invalid_approval")

    def test_rejected_approval_does_not_confirm(self):
        service = make_service()
        args = dict(
            destination_id="europa-thermal-spa",
            departure_date="2027-01-26",
            traveller_ids=["TRV-003", "TRV-001", "TRV-005"],
            customer_confirmed=True,
        )
        service.book_trip("TRV-003", **args)
        requested = service.request_supervisor_approval(
            "TRV-003",
            "booking",
            destination_id=args["destination_id"],
            departure_date=args["departure_date"],
            traveller_ids=args["traveller_ids"],
        )
        decision = service.approvals.decide(
            requested["request_id"], supervisor_id="SUP-001", decision="rejected"
        )
        self.assertEqual(decision["status"], "rejected")
        self.assertIsNone(decision["approval_id"])
        retry = service.book_trip("TRV-003", **args)
        self.assertEqual(retry["status"], "pending_supervisor_approval")
        self.assertNotIn("BK-1008", service.bookings)

    def test_request_approval_below_threshold_is_not_required(self):
        service = make_service()
        result = service.request_supervisor_approval(
            "TRV-001",
            "booking",
            destination_id="lunar-lagoon",
            departure_date="2027-01-22",
            traveller_ids=["TRV-001", "TRV-004"],
        )
        self.assertEqual(result["status"], "not_required")
        self.assertEqual(result["reason_code"], "approval_not_required")
        self.assertEqual(service.approvals.pending_requests(), [])

    def test_threshold_is_strictly_greater_than(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = copy_knowledge(Path(tmp), "at-threshold")
            replace_once(
                root / "policies" / "booking-policy.md",
                "x-space-supervisor-threshold-credits: 5000",
                "x-space-supervisor-threshold-credits: 4800",
            )
            service = make_service(root)
            at_threshold = service.book_trip(
                "TRV-001",
                "titan-ice-caves",
                "2027-01-29",
                ["TRV-001", "TRV-003"],
                customer_confirmed=True,
            )
            self.assertEqual(at_threshold["status"], "confirmed")
            self.assertEqual(at_threshold["total_credits"], 4800)

        with tempfile.TemporaryDirectory() as tmp:
            root = copy_knowledge(Path(tmp), "below-threshold")
            replace_once(
                root / "policies" / "booking-policy.md",
                "x-space-supervisor-threshold-credits: 5000",
                "x-space-supervisor-threshold-credits: 4799",
            )
            service = make_service(root)
            above = service.book_trip(
                "TRV-001",
                "titan-ice-caves",
                "2027-01-29",
                ["TRV-001", "TRV-003"],
                customer_confirmed=True,
            )
            self.assertEqual(above["status"], "pending_supervisor_approval")
            self.assertEqual(above["total_credits"], 4800)

    def test_approval_is_single_use_for_booking_replay(self):
        service = make_service()
        args = dict(
            destination_id="europa-thermal-spa",
            departure_date="2027-01-26",
            traveller_ids=["TRV-003", "TRV-001", "TRV-005"],
            customer_confirmed=True,
        )
        pending = service.book_trip("TRV-003", **args)
        self.assertEqual(pending["status"], "pending_supervisor_approval")
        requested = service.request_supervisor_approval(
            "TRV-003",
            "booking",
            destination_id=args["destination_id"],
            departure_date=args["departure_date"],
            traveller_ids=args["traveller_ids"],
        )
        decision = service.approvals.decide(
            requested["request_id"], supervisor_id="SUP-001", decision="approved"
        )
        approval_id = decision["approval_id"]
        departure = service._find_departure("europa-thermal-spa", date(2027, 1, 26))
        seats_before = departure.seats_booked

        first = service.book_trip("TRV-003", approval_id=approval_id, **args)
        self.assertEqual(first["status"], "confirmed")
        self.assertEqual(first["booking"]["booking_id"], "BK-1008")
        self.assertEqual(departure.seats_booked, seats_before + 3)
        approval = service.approvals.get_approval(approval_id)
        self.assertEqual(approval.consumed_by, "BK-1008")
        self.assertEqual(approval.consumed_on, "2026-12-30")
        bookings_after_first = set(service.bookings)

        replay = service.book_trip("TRV-003", approval_id=approval_id, **args)
        self.assertEqual(replay["status"], "pending_supervisor_approval")
        self.assertEqual(replay["reason_code"], "approval_already_used")
        self.assertIn(approval_id, replay["message"])
        self.assertNotIn("booking", replay)
        self.assertEqual(set(service.bookings), bookings_after_first)
        self.assertNotIn("BK-1009", service.bookings)
        self.assertEqual(service.bookings["BK-1008"].total_credits, 7200)
        self.assertEqual(service.bookings["BK-1008"].status, "confirmed")
        self.assertEqual(service.bookings["BK-1008"].departure_date, date(2027, 1, 26))
        self.assertEqual(departure.seats_booked, seats_before + 3)
        self.assertEqual(service.audit_log[-1]["status"], "pending_supervisor_approval")
        self.assertEqual(service.audit_log[-1]["reason_code"], "approval_already_used")

    def test_approval_is_not_consumed_on_failed_or_pending_attempt(self):
        service = make_service()
        args = dict(
            destination_id="europa-thermal-spa",
            departure_date="2027-01-26",
            traveller_ids=["TRV-003", "TRV-001", "TRV-005"],
        )
        service.book_trip("TRV-003", customer_confirmed=True, **args)
        requested = service.request_supervisor_approval(
            "TRV-003",
            "booking",
            destination_id=args["destination_id"],
            departure_date=args["departure_date"],
            traveller_ids=args["traveller_ids"],
        )
        approval_id = service.approvals.decide(
            requested["request_id"], supervisor_id="SUP-001", decision="approved"
        )["approval_id"]

        # Pending without an approval id and a denied attempt must not consume it.
        pending = service.book_trip("TRV-003", customer_confirmed=True, **args)
        self.assertEqual(pending["status"], "pending_supervisor_approval")
        unconfirmed = service.book_trip(
            "TRV-003", approval_id=approval_id, customer_confirmed=False, **args
        )
        self.assertEqual(unconfirmed["status"], "denied")
        self.assertEqual(unconfirmed["reason_code"], "confirmation_required")
        approval = service.approvals.get_approval(approval_id)
        self.assertIsNone(approval.consumed_by)
        self.assertIsNone(approval.consumed_on)

        confirmed = service.book_trip(
            "TRV-003", approval_id=approval_id, customer_confirmed=True, **args
        )
        self.assertEqual(confirmed["status"], "confirmed")
        self.assertEqual(service.approvals.get_approval(approval_id).consumed_by, "BK-1008")

    def test_approval_store_consume_is_single_use(self):
        service = make_service()
        requested = service.request_supervisor_approval(
            "TRV-003",
            "booking",
            destination_id="europa-thermal-spa",
            departure_date="2027-01-26",
            traveller_ids=["TRV-003", "TRV-001", "TRV-005"],
        )
        approval_id = service.approvals.decide(
            requested["request_id"], supervisor_id="SUP-001", decision="approved"
        )["approval_id"]
        consumed = service.approvals.consume(
            approval_id, consumed_by="BK-1008", consumed_on="2026-12-30"
        )
        self.assertEqual(consumed.consumed_by, "BK-1008")
        with self.assertRaises(ValueError):
            service.approvals.consume(
                approval_id, consumed_by="BK-1009", consumed_on="2026-12-30"
            )
        with self.assertRaises(KeyError):
            service.approvals.consume(
                "APR-9999", consumed_by="BK-1008", consumed_on="2026-12-30"
            )

    def test_approval_store_rejects_bad_decisions(self):
        service = make_service()
        requested = service.request_supervisor_approval(
            "TRV-003",
            "booking",
            destination_id="europa-thermal-spa",
            departure_date="2027-01-26",
            traveller_ids=["TRV-003", "TRV-001", "TRV-005"],
        )
        with self.assertRaises(ValueError):
            service.approvals.decide(
                requested["request_id"], supervisor_id="SUP-001", decision="maybe"
            )
        with self.assertRaises(ValueError):
            service.approvals.decide(
                requested["request_id"], supervisor_id="", decision="approved"
            )
        with self.assertRaises(KeyError):
            service.approvals.decide("REQ-9999", supervisor_id="SUP-001", decision="approved")


class ReadToolTests(unittest.TestCase):
    def test_get_current_policies(self):
        service = make_service()
        result = service.get_current_policies()
        self.assertTrue(result["ok"])
        self.assertEqual(result["policies"]["booking"]["booking_lead_days"], 7)
        self.assertEqual(result["policies"]["booking"]["supervisor_threshold_credits"], 5000)
        self.assertEqual(result["policies"]["safety"]["global_min_age"], 6)
        self.assertEqual(result["policies"]["booking"]["source"], "policies/booking-policy.md")
        self.assertEqual(result["policies"]["safety"]["source"], "policies/safety-policy.md")

    def test_list_and_get_destination(self):
        service = make_service()
        listed = service.list_destinations()
        self.assertTrue(listed["ok"])
        self.assertEqual(len(listed["destinations"]), 3)
        lunar = [d for d in listed["destinations"] if d["destination_id"] == "lunar-lagoon"][0]
        self.assertEqual(lunar["base_price_credits"], 1200)
        self.assertEqual(lunar["source"], "destinations/lunar-lagoon.md")
        self.assertTrue(lunar["upcoming_departures"])

        detail = service.get_destination("titan-ice-caves")
        self.assertTrue(detail["ok"])
        self.assertTrue(detail["destination"]["medical_clearance_required"])
        self.assertEqual(detail["destination"]["min_age"], 16)

        missing = service.get_destination("mars-disco")
        self.assertFalse(missing["ok"])
        self.assertEqual(missing["reason_code"], "unknown_destination")

    def test_check_availability(self):
        service = make_service()
        result = service.check_availability("lunar-lagoon", "2027-02-19", party_size=1)
        self.assertTrue(result["ok"])
        self.assertEqual(len(result["departures"]), 1)
        departure = result["departures"][0]
        self.assertEqual(departure["seats_available"], 0)
        self.assertFalse(departure["can_fit_party"])
        self.assertFalse(departure["bookable"])

        too_close = service.check_availability("lunar-lagoon", "2027-01-02", party_size=1)
        self.assertFalse(too_close["departures"][0]["meets_lead_time"])
        self.assertFalse(too_close["departures"][0]["bookable"])

        ok = service.check_availability("lunar-lagoon", "2027-01-22", party_size=2)
        self.assertTrue(ok["departures"][0]["bookable"])

        bad_date = service.check_availability("lunar-lagoon", "not-a-date")
        self.assertFalse(bad_date["ok"])
        self.assertEqual(bad_date["reason_code"], "invalid_departure_date")

        bad_party = service.check_availability("lunar-lagoon", party_size=0)
        self.assertFalse(bad_party["ok"])
        self.assertEqual(bad_party["reason_code"], "invalid_party")

        unknown = service.check_availability("mars-disco")
        self.assertFalse(unknown["ok"])
        self.assertEqual(unknown["reason_code"], "unknown_destination")

    def test_get_booking_is_ownership_scoped(self):
        service = make_service()
        own = service.get_booking("TRV-001", "BK-1001")
        self.assertTrue(own["ok"])
        self.assertEqual(own["booking"]["booking_id"], "BK-1001")
        other = service.get_booking("TRV-002", "BK-1001")
        self.assertFalse(other["ok"])
        self.assertEqual(other["reason_code"], "booking_not_found")
        missing = service.get_booking("TRV-001", "BK-9999")
        self.assertFalse(missing["ok"])
        self.assertEqual(missing["reason_code"], "booking_not_found")


if __name__ == "__main__":
    unittest.main()
