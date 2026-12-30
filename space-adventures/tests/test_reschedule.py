"""Tests for backend reschedule enforcement."""

import sys
import unittest
from datetime import date
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

from support import make_booking, make_service  # noqa: E402

from space_adventures.data import synthetic_bookings  # noqa: E402


class RescheduleTests(unittest.TestCase):
    def test_reschedule_within_window_succeeds(self):
        service = make_service()
        old_departure = service._find_departure("lunar-lagoon", date(2027, 1, 22))
        new_departure = service._find_departure("lunar-lagoon", date(2027, 2, 5))
        self.assertEqual(old_departure.seats_booked, 3)
        self.assertEqual(new_departure.seats_booked, 0)

        result = service.reschedule_trip("TRV-001", "BK-1001", "2027-02-05")
        self.assertEqual(result["status"], "rescheduled")
        self.assertEqual(result["reason_code"], "reschedule_confirmed")
        self.assertEqual(result["previous_departure_date"], "2027-01-22")
        self.assertEqual(result["booking"]["departure_date"], "2027-02-05")
        self.assertEqual(result["booking"]["departure_id"], "LNG-0205")
        self.assertEqual(result["total_credits"], 2400)
        self.assertEqual(result["policy_version"], "2026.11")
        self.assertEqual(result["as_of"], "2026-12-30")

        self.assertEqual(service.bookings["BK-1001"].departure_date, date(2027, 2, 5))
        self.assertEqual(old_departure.seats_booked, 1)  # 3 - party of 2
        self.assertEqual(new_departure.seats_booked, 2)
        history = service.bookings["BK-1001"].history[-1]
        self.assertEqual(history["event"], "rescheduled")
        self.assertEqual(history["from"], "2027-01-22")
        self.assertEqual(history["to"], "2027-02-05")

    def test_reschedule_denied_outside_change_window(self):
        service = make_service()
        result = service.reschedule_trip("TRV-002", "BK-1006", "2027-02-05")
        self.assertEqual(result["status"], "denied")
        self.assertEqual(result["reason_code"], "outside_change_window")
        self.assertEqual(result["days_before_departure"], 9)
        self.assertEqual(result["change_window_days"], 14)
        self.assertEqual(service.bookings["BK-1006"].departure_date, date(2027, 1, 8))

    def test_change_window_boundary(self):
        # 2027-01-13 is exactly 14 days after 2026-12-30; 2027-01-12 is 13.
        bookings = synthetic_bookings()
        bookings["BK-2001"] = make_booking(
            "BK-2001",
            "TRV-001",
            "lunar-lagoon",
            "LNG-0113",
            date(2027, 1, 13),
            ("TRV-001",),
            1200,
        )
        bookings["BK-2002"] = make_booking(
            "BK-2002",
            "TRV-001",
            "lunar-lagoon",
            "LNG-0112",
            date(2027, 1, 12),
            ("TRV-001",),
            1200,
        )
        service = make_service(bookings=bookings)
        at_window = service.reschedule_trip("TRV-001", "BK-2001", "2027-02-05")
        self.assertEqual(at_window["status"], "rescheduled")
        inside_window = service.reschedule_trip("TRV-001", "BK-2002", "2027-02-05")
        self.assertEqual(inside_window["status"], "denied")
        self.assertEqual(inside_window["reason_code"], "outside_change_window")

    def test_reschedule_denied_for_cancelled_booking(self):
        service = make_service()
        result = service.reschedule_trip("TRV-001", "BK-1007", "2027-02-05")
        self.assertEqual(result["status"], "denied")
        self.assertEqual(result["reason_code"], "booking_not_confirmed")
        self.assertEqual(result["booking_status"], "cancelled")

    def test_reschedule_denied_for_other_customers_booking(self):
        service = make_service()
        result = service.reschedule_trip("TRV-002", "BK-1001", "2027-02-05")
        self.assertEqual(result["status"], "denied")
        self.assertEqual(result["reason_code"], "booking_not_found")
        self.assertEqual(service.bookings["BK-1001"].departure_date, date(2027, 1, 22))

    def test_reschedule_unknown_booking(self):
        service = make_service()
        result = service.reschedule_trip("TRV-001", "BK-9999", "2027-02-05")
        self.assertEqual(result["status"], "denied")
        self.assertEqual(result["reason_code"], "booking_not_found")

    def test_reschedule_to_unscheduled_date(self):
        service = make_service()
        result = service.reschedule_trip("TRV-001", "BK-1001", "2027-03-01")
        self.assertEqual(result["status"], "denied")
        self.assertEqual(result["reason_code"], "departure_unavailable")

    def test_reschedule_to_full_departure(self):
        service = make_service()
        result = service.reschedule_trip("TRV-001", "BK-1001", "2027-02-19")
        self.assertEqual(result["status"], "denied")
        self.assertEqual(result["reason_code"], "insufficient_seats")

    def test_reschedule_to_same_departure(self):
        service = make_service()
        result = service.reschedule_trip("TRV-001", "BK-1001", "2027-01-22")
        self.assertEqual(result["status"], "denied")
        self.assertEqual(result["reason_code"], "same_departure")

    def test_reschedule_inside_booking_lead_time(self):
        service = make_service()
        result = service.reschedule_trip("TRV-001", "BK-1001", "2027-01-02")
        self.assertEqual(result["status"], "denied")
        self.assertEqual(result["reason_code"], "outside_booking_lead_time")

    def test_reschedule_invalid_date(self):
        service = make_service()
        result = service.reschedule_trip("TRV-001", "BK-1001", "someday")
        self.assertEqual(result["status"], "denied")
        self.assertEqual(result["reason_code"], "invalid_departure_date")

    def test_high_value_reschedule_requires_recorded_approval(self):
        service = make_service()
        pending = service.reschedule_trip("TRV-003", "BK-1005", "2027-02-09")
        self.assertEqual(pending["status"], "pending_supervisor_approval")
        self.assertEqual(pending["reason_code"], "supervisor_approval_required")
        self.assertEqual(pending["total_credits"], 7200)
        self.assertEqual(service.bookings["BK-1005"].departure_date, date(2027, 1, 26))

        requested = service.request_supervisor_approval(
            "TRV-003",
            "reschedule",
            booking_id="BK-1005",
            new_departure_date="2027-02-09",
            reason="High-value reschedule",
        )
        self.assertEqual(requested["status"], "pending_supervisor")
        self.assertEqual(requested["request_id"], "REQ-0001")
        self.assertEqual(requested["kind"], "reschedule")

        # An approval request for a booking cannot approve a reschedule.
        decision = service.approvals.decide(
            requested["request_id"], supervisor_id="SUP-001", decision="approved"
        )
        approval_id = decision["approval_id"]

        wrong_kind = service.book_trip(
            "TRV-003",
            "europa-thermal-spa",
            "2027-01-26",
            ["TRV-003", "TRV-001", "TRV-005"],
            customer_confirmed=True,
            approval_id=approval_id,
        )
        self.assertEqual(wrong_kind["status"], "pending_supervisor_approval")
        self.assertEqual(wrong_kind["reason_code"], "invalid_approval")

        old_departure = service._find_departure("europa-thermal-spa", date(2027, 1, 26))
        new_departure = service._find_departure("europa-thermal-spa", date(2027, 2, 9))
        self.assertEqual(old_departure.seats_booked, 3)
        self.assertEqual(new_departure.seats_booked, 1)

        result = service.reschedule_trip(
            "TRV-003", "BK-1005", "2027-02-09", approval_id=approval_id
        )
        self.assertEqual(result["status"], "rescheduled")
        self.assertEqual(result["approval_id"], approval_id)
        self.assertEqual(result["booking"]["departure_date"], "2027-02-09")
        self.assertEqual(old_departure.seats_booked, 0)
        self.assertEqual(new_departure.seats_booked, 4)

    def test_reschedule_approval_is_single_use_for_replay(self):
        service = make_service()
        pending = service.reschedule_trip("TRV-003", "BK-1005", "2027-02-09")
        self.assertEqual(pending["status"], "pending_supervisor_approval")
        requested = service.request_supervisor_approval(
            "TRV-003",
            "reschedule",
            booking_id="BK-1005",
            new_departure_date="2027-02-09",
        )
        approval_id = service.approvals.decide(
            requested["request_id"], supervisor_id="SUP-001", decision="approved"
        )["approval_id"]
        old_departure = service._find_departure("europa-thermal-spa", date(2027, 1, 26))
        new_departure = service._find_departure("europa-thermal-spa", date(2027, 2, 9))

        first = service.reschedule_trip(
            "TRV-003", "BK-1005", "2027-02-09", approval_id=approval_id
        )
        self.assertEqual(first["status"], "rescheduled")
        self.assertEqual(first["booking"]["departure_date"], "2027-02-09")
        approval = service.approvals.get_approval(approval_id)
        self.assertEqual(approval.consumed_by, "BK-1005")
        self.assertEqual(approval.consumed_on, "2026-12-30")
        history_length = len(service.bookings["BK-1005"].history)
        self.assertEqual(old_departure.seats_booked, 0)
        self.assertEqual(new_departure.seats_booked, 4)

        # Identical replay is refused and changes nothing.
        replay = service.reschedule_trip(
            "TRV-003", "BK-1005", "2027-02-09", approval_id=approval_id
        )
        self.assertEqual(replay["status"], "denied")
        self.assertEqual(replay["reason_code"], "same_departure")
        self.assertEqual(service.bookings["BK-1005"].departure_date, date(2027, 2, 9))
        self.assertEqual(len(service.bookings["BK-1005"].history), history_length)
        self.assertEqual(old_departure.seats_booked, 0)
        self.assertEqual(new_departure.seats_booked, 4)

        # Reusing the consumed approval for another eligible reschedule is
        # rejected with a clear single-use reason and changes nothing.
        reuse = service.reschedule_trip(
            "TRV-003", "BK-1005", "2027-01-26", approval_id=approval_id
        )
        self.assertEqual(reuse["status"], "pending_supervisor_approval")
        self.assertEqual(reuse["reason_code"], "approval_already_used")
        self.assertIn(approval_id, reuse["message"])
        self.assertEqual(service.bookings["BK-1005"].departure_date, date(2027, 2, 9))
        self.assertEqual(len(service.bookings["BK-1005"].history), history_length)
        self.assertEqual(old_departure.seats_booked, 0)
        self.assertEqual(new_departure.seats_booked, 4)
        self.assertEqual(service.audit_log[-1]["status"], "pending_supervisor_approval")
        self.assertEqual(service.audit_log[-1]["reason_code"], "approval_already_used")

    def test_reschedule_with_invalid_approval_is_rejected(self):
        service = make_service()
        result = service.reschedule_trip(
            "TRV-003", "BK-1005", "2027-02-09", approval_id="APR-9999"
        )
        self.assertEqual(result["status"], "pending_supervisor_approval")
        self.assertEqual(result["reason_code"], "invalid_approval")

    def test_request_approval_for_reschedule_below_threshold(self):
        service = make_service()
        result = service.request_supervisor_approval(
            "TRV-001", "reschedule", booking_id="BK-1001", new_departure_date="2027-02-05"
        )
        self.assertEqual(result["status"], "not_required")
        self.assertEqual(service.approvals.pending_requests(), [])

    def test_reschedule_approval_does_not_bypass_window(self):
        service = make_service()
        result = service.request_supervisor_approval(
            "TRV-002", "reschedule", booking_id="BK-1006", new_departure_date="2027-02-05"
        )
        self.assertEqual(result["status"], "denied")
        self.assertEqual(result["reason_code"], "outside_change_window")
        self.assertEqual(service.approvals.pending_requests(), [])


if __name__ == "__main__":
    unittest.main()
