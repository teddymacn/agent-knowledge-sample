"""Backend enforcement for Teddy's Space Adventures.

This module is the authoritative enforcement layer. Agent instructions, skills,
and wiki pages describe what should happen; only this code decides whether a
booking or reschedule is allowed, and only the approval store can record a
supervisor decision.

Every operation reloads and validates the knowledge bundle, so changing a
value in ``space-knowledge/`` changes backend behaviour on the next call
without editing code, instructions, or skills.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple, Union

from .data import (
    Booking,
    Departure,
    Traveller,
    synthetic_bookings,
    synthetic_departures,
    synthetic_travellers,
)
from .knowledge import (
    AsOf,
    BookingPolicy,
    Destination,
    KnowledgeBundle,
    PolicyError,
    SafetyPolicy,
    load_bundle,
    parse_timestamp,
)

__all__ = ["ApprovalStore", "SpaceAdventuresService"]


@dataclass
class ApprovalRequest:
    request_id: str
    kind: str
    customer_id: str
    amount_credits: int
    details: Dict[str, Any]
    summary: Dict[str, Any]
    status: str = "pending"
    approval_id: Optional[str] = None
    supervisor_id: Optional[str] = None
    decision_note: str = ""


@dataclass
class Approval:
    approval_id: str
    request_id: str
    kind: str
    customer_id: str
    approved_amount_credits: int
    details: Dict[str, Any]
    supervisor_id: str
    supervisor_role: str = "supervisor"
    status: str = "approved"
    consumed_by: Optional[str] = None
    consumed_on: Optional[str] = None


class ApprovalStore:
    """Backend approval system.

    The concierge can create a *request* through the service tool
    ``request_supervisor_approval``. Only ``decide`` records a supervisor
    decision, and that method is deliberately absent from the agent tool
    allowlist in the runtime configuration.
    """

    def __init__(self) -> None:
        self._requests: Dict[str, ApprovalRequest] = {}
        self._approvals: Dict[str, Approval] = {}
        self._request_counter = 0
        self._approval_counter = 0

    def request(
        self,
        *,
        kind: str,
        customer_id: str,
        amount_credits: int,
        details: Mapping[str, Any],
        summary: Mapping[str, Any],
    ) -> ApprovalRequest:
        self._request_counter += 1
        request_id = "REQ-%04d" % self._request_counter
        request = ApprovalRequest(
            request_id=request_id,
            kind=kind,
            customer_id=customer_id,
            amount_credits=amount_credits,
            details=dict(details),
            summary=dict(summary),
        )
        self._requests[request_id] = request
        return request

    def decide(
        self,
        request_id: str,
        *,
        supervisor_id: str,
        decision: str,
        note: str = "",
    ) -> Dict[str, Any]:
        """Record a supervisor decision. This is a supervisor-only operation."""
        request = self._requests.get(request_id)
        if request is None:
            raise KeyError("unknown approval request: %s" % request_id)
        if request.status != "pending":
            raise ValueError("approval request %s is already %s" % (request_id, request.status))
        if not isinstance(supervisor_id, str) or not supervisor_id.strip():
            raise ValueError("supervisor_id is required")
        if decision not in ("approved", "rejected"):
            raise ValueError("decision must be 'approved' or 'rejected'")
        request.supervisor_id = supervisor_id.strip()
        request.decision_note = note
        if decision == "rejected":
            request.status = "rejected"
            return {
                "request_id": request.request_id,
                "status": "rejected",
                "supervisor_id": request.supervisor_id,
                "supervisor_role": "supervisor",
                "approval_id": None,
            }
        self._approval_counter += 1
        approval_id = "APR-%04d" % self._approval_counter
        approval = Approval(
            approval_id=approval_id,
            request_id=request.request_id,
            kind=request.kind,
            customer_id=request.customer_id,
            approved_amount_credits=request.amount_credits,
            details=dict(request.details),
            supervisor_id=request.supervisor_id,
        )
        self._approvals[approval_id] = approval
        request.status = "approved"
        request.approval_id = approval_id
        return {
            "request_id": request.request_id,
            "status": "approved",
            "approval_id": approval_id,
            "supervisor_id": approval.supervisor_id,
            "supervisor_role": approval.supervisor_role,
            "approved_amount_credits": approval.approved_amount_credits,
            "details": dict(approval.details),
        }

    def consume(self, approval_id: str, *, consumed_by: str, consumed_on: str) -> Approval:
        """Mark an approval as used by one successful action.

        Approvals are single-use: the backend calls this only after a booking
        or reschedule has actually succeeded.
        """
        approval = self._approvals.get(approval_id)
        if approval is None:
            raise KeyError("unknown approval: %s" % approval_id)
        if approval.consumed_by is not None:
            raise ValueError("approval %s was already consumed by %s" % (approval_id, approval.consumed_by))
        approval.consumed_by = consumed_by
        approval.consumed_on = consumed_on
        return approval

    def get_request(self, request_id: str) -> Optional[ApprovalRequest]:
        return self._requests.get(request_id)

    def get_approval(self, approval_id: Optional[str]) -> Optional[Approval]:
        if approval_id is None:
            return None
        return self._approvals.get(approval_id)

    def pending_requests(self) -> List[ApprovalRequest]:
        return [r for r in self._requests.values() if r.status == "pending"]


class SpaceAdventuresService:
    """Synthetic booking backend with deterministic policy enforcement."""

    def __init__(
        self,
        knowledge_dir: Union[str, Path],
        *,
        today: Optional[Union[date, datetime]] = None,
        travellers: Optional[Mapping[str, Traveller]] = None,
        departures: Optional[Sequence[Departure]] = None,
        bookings: Optional[Mapping[str, Booking]] = None,
        approvals: Optional[ApprovalStore] = None,
    ) -> None:
        self.knowledge_dir = Path(knowledge_dir)
        self._today = today
        self.travellers: Dict[str, Traveller] = (
            dict(travellers) if travellers is not None else synthetic_travellers()
        )
        self.departures: List[Departure] = (
            list(departures) if departures is not None else synthetic_departures()
        )
        self.bookings: Dict[str, Booking] = (
            dict(bookings) if bookings is not None else synthetic_bookings()
        )
        self.approvals = approvals if approvals is not None else ApprovalStore()
        self.audit_log: List[Dict[str, Any]] = []
        self._booking_counter = max(
            [1000] + [self._numeric_suffix(b.booking_id) for b in self.bookings.values()]
        )

    # ------------------------------------------------------------------ clock
    @staticmethod
    def _numeric_suffix(identifier: str) -> int:
        tail = identifier.rsplit("-", 1)[-1]
        return int(tail) if tail.isdigit() else 0

    def _clock_value(self, as_of: AsOf) -> Union[date, datetime, str]:
        if as_of is not None:
            return as_of
        if self._today is not None:
            return self._today
        return date.today()

    def _today_date(self, as_of: AsOf = None) -> date:
        value = self._clock_value(as_of)
        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, date):
            return value
        return parse_timestamp(
            value, field_name="as_of", error_cls=PolicyError, require_offset=False
        ).date()

    def _load(self, as_of: AsOf = None) -> KnowledgeBundle:
        return load_bundle(self.knowledge_dir, as_of=self._clock_value(as_of))

    def _audit(self, action: str, status: str, **fields: Any) -> None:
        entry: Dict[str, Any] = {"action": action, "status": status}
        entry.update(fields)
        self.audit_log.append(entry)

    # ------------------------------------------------------------- read tools
    def get_current_policies(self, as_of: AsOf = None) -> Dict[str, Any]:
        """Return validated booking and safety policy summaries."""
        bundle = self._load(as_of)
        today = self._today_date(as_of)
        return {
            "ok": True,
            "policies": bundle.policy_summary(),
            "as_of": today.isoformat(),
        }

    def list_destinations(self, as_of: AsOf = None) -> Dict[str, Any]:
        bundle = self._load(as_of)
        today = self._today_date(as_of)
        items: List[Dict[str, Any]] = []
        for destination in sorted(bundle.destinations.values(), key=lambda d: d.destination_id):
            item = destination.summary()
            item["upcoming_departures"] = [
                dep.summary() for dep in self._upcoming_departures(destination.destination_id, today)
            ]
            items.append(item)
        return {
            "ok": True,
            "destinations": items,
            "as_of": today.isoformat(),
            "policy_version": bundle.booking_policy.version,
        }

    def get_destination(self, destination_id: str, as_of: AsOf = None) -> Dict[str, Any]:
        bundle = self._load(as_of)
        today = self._today_date(as_of)
        destination = bundle.destinations.get(destination_id)
        if destination is None:
            return {
                "ok": False,
                "reason_code": "unknown_destination",
                "message": "No destination named %r exists in the knowledge bundle." % destination_id,
            }
        item = destination.summary()
        item["upcoming_departures"] = [
            dep.summary() for dep in self._upcoming_departures(destination.destination_id, today)
        ]
        return {
            "ok": True,
            "destination": item,
            "as_of": today.isoformat(),
            "policy_version": bundle.booking_policy.version,
        }

    def check_availability(
        self,
        destination_id: str,
        departure_date: Optional[Union[date, str]] = None,
        party_size: int = 1,
        *,
        as_of: AsOf = None,
    ) -> Dict[str, Any]:
        bundle = self._load(as_of)
        today = self._today_date(as_of)
        if isinstance(party_size, bool) or not isinstance(party_size, int) or party_size < 1:
            return {
                "ok": False,
                "reason_code": "invalid_party",
                "message": "party_size must be a positive integer.",
            }
        destination = bundle.destinations.get(destination_id)
        if destination is None:
            return {
                "ok": False,
                "reason_code": "unknown_destination",
                "message": "No destination named %r exists in the knowledge bundle." % destination_id,
            }
        target_date: Optional[date] = None
        if departure_date is not None:
            parsed = self._parse_date(departure_date)
            if parsed is None:
                return {
                    "ok": False,
                    "reason_code": "invalid_departure_date",
                    "message": "departure_date must be an ISO date such as 2027-01-22.",
                }
            target_date = parsed
        departures: List[Dict[str, Any]] = []
        for dep in self._upcoming_departures(destination_id, today):
            if target_date is not None and dep.date != target_date:
                continue
            row = dep.summary()
            row["meets_lead_time"] = (
                (dep.date - today).days >= bundle.booking_policy.booking_lead_days
            )
            row["can_fit_party"] = dep.seats_available >= party_size
            row["bookable"] = bool(
                destination.is_open and row["meets_lead_time"] and row["can_fit_party"]
            )
            departures.append(row)
        return {
            "ok": True,
            "destination_id": destination_id,
            "destination_status": destination.operational_status,
            "party_size": party_size,
            "departures": departures,
            "as_of": today.isoformat(),
            "policy_version": bundle.booking_policy.version,
        }

    def get_booking(self, customer_id: str, booking_id: str) -> Dict[str, Any]:
        booking = self.bookings.get(booking_id)
        if booking is None or booking.customer_id != customer_id:
            return {
                "ok": False,
                "reason_code": "booking_not_found",
                "message": "Booking not found for this customer.",
            }
        return {"ok": True, "booking": booking.summary()}

    # -------------------------------------------------------------- book trip
    def book_trip(
        self,
        customer_id: str,
        destination_id: str,
        departure_date: Union[date, str],
        traveller_ids: Sequence[str],
        *,
        customer_confirmed: bool = False,
        approval_id: Optional[str] = None,
        as_of: AsOf = None,
    ) -> Dict[str, Any]:
        bundle = self._load(as_of)
        today = self._today_date(as_of)
        evaluation = self._evaluate_booking(
            bundle,
            today,
            customer_id=customer_id,
            destination_id=destination_id,
            departure_date=departure_date,
            traveller_ids=traveller_ids,
            customer_confirmed=customer_confirmed,
            check_confirmation=True,
        )
        checks = evaluation["checks"]
        policy = bundle.booking_policy
        safety = bundle.safety_policy
        if evaluation["denied"] is not None:
            denied = evaluation["denied"]
            result = self._result(
                "denied",
                denied["reason_code"],
                denied["message"],
                checks=checks,
                policy=policy,
                safety=safety,
                today=today,
                extra=denied.get("extra"),
            )
            self._audit(
                "book_trip",
                "denied",
                customer_id=customer_id,
                destination_id=destination_id,
                reason_code=denied["reason_code"],
                policy_version=policy.version,
            )
            return result

        info = evaluation["info"]
        total: int = info["total_credits"]
        details: Dict[str, Any] = info["approval_details"]
        used_approval: Optional[str] = None
        if total > policy.supervisor_threshold_credits:
            problem = self._check_approval(
                approval_id,
                kind="booking",
                customer_id=customer_id,
                amount_credits=total,
                details=details,
            )
            if problem is not None:
                result = self._result(
                    "pending_supervisor_approval",
                    problem[0],
                    problem[1],
                    checks=checks,
                    policy=policy,
                    safety=safety,
                    today=today,
                    extra={
                        "total_credits": total,
                        "approval_required": True,
                        "approval_details": details,
                    },
                )
                self._audit(
                    "book_trip",
                    "pending_supervisor_approval",
                    customer_id=customer_id,
                    destination_id=destination_id,
                    reason_code=problem[0],
                    policy_version=policy.version,
                )
                return result
            used_approval = approval_id

        departure: Departure = info["departure"]
        party: List[Traveller] = info["party"]
        destination: Destination = info["destination"]
        departure.seats_booked += len(party)
        self._booking_counter += 1
        booking_id = "BK-%d" % self._booking_counter
        booking = Booking(
            booking_id=booking_id,
            customer_id=customer_id,
            destination_id=destination.destination_id,
            departure_id=departure.departure_id,
            departure_date=departure.date,
            traveller_ids=tuple(t.traveller_id for t in party),
            total_credits=total,
            status="confirmed",
            created_on=today,
        )
        booking.history.append(
            {
                "event": "booked",
                "on": today.isoformat(),
                "departure_date": departure.date.isoformat(),
                "approval_id": used_approval,
                "policy_version": policy.version,
                "safety_policy_version": safety.version,
            }
        )
        self.bookings[booking.booking_id] = booking
        if used_approval is not None:
            self.approvals.consume(
                used_approval, consumed_by=booking.booking_id, consumed_on=today.isoformat()
            )
        self._audit(
            "book_trip",
            "confirmed",
            booking_id=booking.booking_id,
            customer_id=customer_id,
            destination_id=destination.destination_id,
            total_credits=total,
            approval_id=used_approval,
            policy_version=policy.version,
        )
        return self._result(
            "confirmed",
            "booking_confirmed",
            "Booking confirmed for %s." % booking.booking_id,
            checks=checks,
            policy=policy,
            safety=safety,
            today=today,
            extra={
                "booking": booking.summary(),
                "total_credits": total,
                "approval_id": used_approval,
            },
        )

    # --------------------------------------------------------- reschedule trip
    def reschedule_trip(
        self,
        customer_id: str,
        booking_id: str,
        new_departure_date: Union[date, str],
        *,
        approval_id: Optional[str] = None,
        as_of: AsOf = None,
    ) -> Dict[str, Any]:
        bundle = self._load(as_of)
        today = self._today_date(as_of)
        policy = bundle.booking_policy
        safety = bundle.safety_policy
        evaluation = self._evaluate_reschedule(
            bundle,
            today,
            customer_id=customer_id,
            booking_id=booking_id,
            new_departure_date=new_departure_date,
        )
        checks = evaluation["checks"]
        if evaluation["denied"] is not None:
            denied = evaluation["denied"]
            self._audit(
                "reschedule_trip",
                "denied",
                customer_id=customer_id,
                booking_id=booking_id,
                reason_code=denied["reason_code"],
                policy_version=policy.version,
            )
            return self._result(
                "denied",
                denied["reason_code"],
                denied["message"],
                checks=checks,
                policy=policy,
                safety=safety,
                today=today,
                extra=denied.get("extra"),
            )

        info = evaluation["info"]
        booking: Booking = info["booking"]
        new_departure: Departure = info["new_departure"]
        total: int = info["total_credits"]
        details: Dict[str, Any] = info["approval_details"]
        used_approval: Optional[str] = None
        if total > policy.supervisor_threshold_credits:
            problem = self._check_approval(
                approval_id,
                kind="reschedule",
                customer_id=customer_id,
                amount_credits=total,
                details=details,
            )
            if problem is not None:
                self._audit(
                    "reschedule_trip",
                    "pending_supervisor_approval",
                    customer_id=customer_id,
                    booking_id=booking_id,
                    reason_code=problem[0],
                    policy_version=policy.version,
                )
                return self._result(
                    "pending_supervisor_approval",
                    problem[0],
                    problem[1],
                    checks=checks,
                    policy=policy,
                    safety=safety,
                    today=today,
                    extra={
                        "booking_id": booking.booking_id,
                        "total_credits": total,
                        "approval_required": True,
                        "approval_details": details,
                    },
                )
            used_approval = approval_id

        party_size = len(booking.traveller_ids)
        old_departure = self._find_departure(booking.destination_id, booking.departure_date)
        old_date = booking.departure_date
        if old_departure is not None:
            old_departure.seats_booked = max(0, old_departure.seats_booked - party_size)
        new_departure.seats_booked += party_size
        booking.departure_id = new_departure.departure_id
        booking.departure_date = new_departure.date
        booking.history.append(
            {
                "event": "rescheduled",
                "on": today.isoformat(),
                "from": old_date.isoformat(),
                "to": new_departure.date.isoformat(),
                "approval_id": used_approval,
                "policy_version": policy.version,
                "safety_policy_version": safety.version,
            }
        )
        if used_approval is not None:
            self.approvals.consume(
                used_approval, consumed_by=booking.booking_id, consumed_on=today.isoformat()
            )
        self._audit(
            "reschedule_trip",
            "rescheduled",
            booking_id=booking.booking_id,
            customer_id=customer_id,
            from_date=old_date.isoformat(),
            to_date=new_departure.date.isoformat(),
            approval_id=used_approval,
            policy_version=policy.version,
        )
        return self._result(
            "rescheduled",
            "reschedule_confirmed",
            "Booking %s moved to %s." % (booking.booking_id, new_departure.date.isoformat()),
            checks=checks,
            policy=policy,
            safety=safety,
            today=today,
            extra={
                "booking": booking.summary(),
                "previous_departure_date": old_date.isoformat(),
                "total_credits": total,
                "approval_id": used_approval,
            },
        )

    # ------------------------------------------------------ approval requests
    def request_supervisor_approval(
        self,
        customer_id: str,
        kind: str,
        *,
        destination_id: Optional[str] = None,
        departure_date: Optional[Union[date, str]] = None,
        traveller_ids: Optional[Sequence[str]] = None,
        booking_id: Optional[str] = None,
        new_departure_date: Optional[Union[date, str]] = None,
        reason: str = "",
        as_of: AsOf = None,
    ) -> Dict[str, Any]:
        bundle = self._load(as_of)
        today = self._today_date(as_of)
        policy = bundle.booking_policy
        safety = bundle.safety_policy
        if kind == "booking":
            if destination_id is None or departure_date is None or traveller_ids is None:
                return {
                    "status": "denied",
                    "reason_code": "invalid_approval_request",
                    "message": "Booking approval requests need destination_id, departure_date, and traveller_ids.",
                    "policy_version": policy.version,
                }
            evaluation = self._evaluate_booking(
                bundle,
                today,
                customer_id=customer_id,
                destination_id=destination_id,
                departure_date=departure_date,
                traveller_ids=traveller_ids,
                customer_confirmed=True,
                check_confirmation=False,
            )
            checks = evaluation["checks"]
            if evaluation["denied"] is not None:
                denied = evaluation["denied"]
                return self._result(
                    "denied",
                    denied["reason_code"],
                    denied["message"],
                    checks=checks,
                    policy=policy,
                    safety=safety,
                    today=today,
                    extra=denied.get("extra"),
                )
            info = evaluation["info"]
            total = info["total_credits"]
            details = info["approval_details"]
            summary = {
                "kind": "booking",
                "destination_id": destination_id,
                "departure_date": info["departure"].date.isoformat(),
                "traveller_ids": list(info["approval_details"]["traveller_ids"]),
                "total_credits": total,
            }
        elif kind == "reschedule":
            if booking_id is None or new_departure_date is None:
                return {
                    "status": "denied",
                    "reason_code": "invalid_approval_request",
                    "message": "Reschedule approval requests need booking_id and new_departure_date.",
                    "policy_version": policy.version,
                }
            evaluation = self._evaluate_reschedule(
                bundle,
                today,
                customer_id=customer_id,
                booking_id=booking_id,
                new_departure_date=new_departure_date,
            )
            checks = evaluation["checks"]
            if evaluation["denied"] is not None:
                denied = evaluation["denied"]
                return self._result(
                    "denied",
                    denied["reason_code"],
                    denied["message"],
                    checks=checks,
                    policy=policy,
                    safety=safety,
                    today=today,
                    extra=denied.get("extra"),
                )
            info = evaluation["info"]
            total = info["total_credits"]
            details = info["approval_details"]
            summary = {
                "kind": "reschedule",
                "booking_id": booking_id,
                "new_departure_date": info["new_departure"].date.isoformat(),
                "total_credits": total,
            }
        else:
            return {
                "status": "denied",
                "reason_code": "invalid_approval_request",
                "message": "kind must be 'booking' or 'reschedule'.",
                "policy_version": policy.version,
            }

        if total <= policy.supervisor_threshold_credits:
            return self._result(
                "not_required",
                "approval_not_required",
                "This request is within the concierge's authority; no supervisor approval is required.",
                checks=checks,
                policy=policy,
                safety=safety,
                today=today,
                extra={"total_credits": total},
            )
        request = self.approvals.request(
            kind=kind,
            customer_id=customer_id,
            amount_credits=total,
            details=details,
            summary=summary,
        )
        self._audit(
            "request_supervisor_approval",
            "pending_supervisor",
            request_id=request.request_id,
            customer_id=customer_id,
            kind=kind,
            total_credits=total,
            reason=reason,
            policy_version=policy.version,
        )
        return self._result(
            "pending_supervisor",
            "approval_requested",
            "Approval request %s recorded; a supervisor must decide before this can be confirmed."
            % request.request_id,
            checks=checks,
            policy=policy,
            safety=safety,
            today=today,
            extra={
                "request_id": request.request_id,
                "kind": kind,
                "total_credits": total,
                "approval_details": details,
                "summary": summary,
            },
        )

    # ------------------------------------------------------------- evaluation
    def _evaluate_booking(
        self,
        bundle: KnowledgeBundle,
        today: date,
        *,
        customer_id: str,
        destination_id: str,
        departure_date: Union[date, str],
        traveller_ids: Sequence[str],
        customer_confirmed: bool,
        check_confirmation: bool,
    ) -> Dict[str, Any]:
        policy = bundle.booking_policy
        safety = bundle.safety_policy
        checks: List[Dict[str, Any]] = []

        def record(name: str, passed: bool) -> None:
            checks.append({"check": name, "passed": bool(passed)})

        def deny(reason_code: str, message: str, extra: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
            record(reason_code, False)
            return {"checks": checks, "denied": {"reason_code": reason_code, "message": message, "extra": extra}, "info": None}

        customer = self.travellers.get(customer_id)
        if customer is None:
            return deny("unknown_customer", "Authenticated customer is not a known traveller.")
        record("customer_known", True)

        destination = bundle.destinations.get(destination_id)
        if destination is None:
            return deny("unknown_destination", "No destination named %r exists." % destination_id)
        record("destination_exists", True)
        if not destination.is_open:
            return deny(
                "destination_closed",
                "%s is not currently open for bookings." % destination.title,
                {"destination_id": destination.destination_id},
            )
        record("destination_open", True)

        if not isinstance(traveller_ids, (list, tuple)) or not traveller_ids:
            return deny("invalid_party", "traveller_ids must be a non-empty list.")
        if any(not isinstance(tid, str) for tid in traveller_ids):
            return deny("invalid_party", "traveller_ids must contain traveller id strings.")
        if len(set(traveller_ids)) != len(traveller_ids):
            return deny("invalid_party", "A traveller may not appear twice in the same party.")
        if customer_id not in traveller_ids:
            return deny(
                "customer_not_in_party",
                "The authenticated traveller must be part of the party.",
            )
        record("customer_in_party", True)
        party: List[Traveller] = []
        for tid in traveller_ids:
            traveller = self.travellers.get(tid)
            if traveller is None:
                return deny("unknown_traveller", "Unknown traveller id: %s." % tid)
            party.append(traveller)
        record("travellers_known", True)

        if len(party) > policy.max_party_size:
            return deny(
                "party_too_large",
                "Party of %d exceeds the maximum party size of %d."
                % (len(party), policy.max_party_size),
                {"party_size": len(party), "max_party_size": policy.max_party_size},
            )
        record("party_size_within_limit", True)

        parsed_date = self._parse_date(departure_date)
        if parsed_date is None:
            return deny("invalid_departure_date", "departure_date must be an ISO date.")
        departure = self._find_departure(destination_id, parsed_date)
        if departure is None:
            return deny(
                "departure_unavailable",
                "No scheduled %s departure on %s." % (destination.title, parsed_date.isoformat()),
                {"departure_date": parsed_date.isoformat()},
            )
        record("departure_scheduled", True)
        days_until = (departure.date - today).days
        if days_until < policy.booking_lead_days:
            return deny(
                "outside_booking_lead_time",
                "Departure %s is inside the booking lead time (departure is %d day(s) away; policy requires at least %d)."
                % (departure.date.isoformat(), days_until, policy.booking_lead_days),
                {
                    "departure_date": departure.date.isoformat(),
                    "days_until_departure": days_until,
                    "booking_lead_days": policy.booking_lead_days,
                },
            )
        record("booking_lead_time_met", True)
        if departure.seats_available < len(party):
            return deny(
                "insufficient_seats",
                "Only %d seat(s) remain on %s; the party needs %d."
                % (departure.seats_available, departure.departure_id, len(party)),
                {"seats_available": departure.seats_available, "party_size": len(party)},
            )
        record("seats_available", True)

        effective_min_age = max(safety.global_min_age, destination.min_age)
        for traveller in party:
            if traveller.age < effective_min_age:
                return deny(
                    "traveller_under_min_age",
                    "%s is %d; %s requires travellers to be at least %d."
                    % (traveller.name, traveller.age, destination.title, effective_min_age),
                    {
                        "traveller_id": traveller.traveller_id,
                        "age": traveller.age,
                        "minimum_age": effective_min_age,
                    },
                )
        record("minimum_age_met", True)

        medical_required = bool(
            destination.medical_clearance_required
            and safety.medical_clearance_required_for_flagged
        )
        if medical_required:
            for traveller in party:
                if not traveller.medical_clearance:
                    return deny(
                        "medical_clearance_required",
                        "%s does not have medical clearance required for %s."
                        % (traveller.name, destination.title),
                        {
                            "traveller_id": traveller.traveller_id,
                            "medical_clearance": False,
                        },
                    )
        record("medical_clearance_met", True)

        if check_confirmation and safety.confirmation_required and not customer_confirmed:
            return deny(
                "confirmation_required",
                "The traveller must confirm the booking before it is submitted.",
            )
        if check_confirmation:
            record("traveller_confirmed", True)

        total = destination.base_price_credits * len(party)
        approval_details = {
            "destination_id": destination.destination_id,
            "departure_date": departure.date.isoformat(),
            "traveller_ids": sorted(t.traveller_id for t in party),
        }
        return {
            "checks": checks,
            "denied": None,
            "info": {
                "customer": customer,
                "destination": destination,
                "departure": departure,
                "party": party,
                "total_credits": total,
                "approval_details": approval_details,
            },
        }

    def _evaluate_reschedule(
        self,
        bundle: KnowledgeBundle,
        today: date,
        *,
        customer_id: str,
        booking_id: str,
        new_departure_date: Union[date, str],
    ) -> Dict[str, Any]:
        policy = bundle.booking_policy
        checks: List[Dict[str, Any]] = []

        def record(name: str, passed: bool) -> None:
            checks.append({"check": name, "passed": bool(passed)})

        def deny(reason_code: str, message: str, extra: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
            record(reason_code, False)
            return {"checks": checks, "denied": {"reason_code": reason_code, "message": message, "extra": extra}, "info": None}

        booking = self.bookings.get(booking_id)
        if booking is None or booking.customer_id != customer_id:
            return deny("booking_not_found", "Booking not found for this customer.")
        record("booking_owned", True)
        if booking.status != "confirmed":
            return deny(
                "booking_not_confirmed",
                "Booking %s is %s and cannot be rescheduled." % (booking.booking_id, booking.status),
                {"booking_id": booking.booking_id, "booking_status": booking.status},
            )
        record("booking_confirmed", True)

        days_before_original = (booking.departure_date - today).days
        if days_before_original < policy.change_window_days:
            return deny(
                "outside_change_window",
                "Original departure %s is inside the change window (%d day(s) away; policy allows free changes at least %d day(s) before departure)."
                % (
                    booking.departure_date.isoformat(),
                    days_before_original,
                    policy.change_window_days,
                ),
                {
                    "original_departure_date": booking.departure_date.isoformat(),
                    "days_before_departure": days_before_original,
                    "change_window_days": policy.change_window_days,
                },
            )
        record("change_window_met", True)

        parsed_date = self._parse_date(new_departure_date)
        if parsed_date is None:
            return deny("invalid_departure_date", "new_departure_date must be an ISO date.")
        new_departure = self._find_departure(booking.destination_id, parsed_date)
        if new_departure is None:
            return deny(
                "departure_unavailable",
                "No scheduled departure on %s for this destination." % parsed_date.isoformat(),
                {"new_departure_date": parsed_date.isoformat()},
            )
        record("new_departure_scheduled", True)
        if new_departure.departure_id == booking.departure_id:
            return deny(
                "same_departure",
                "Booking %s is already on departure %s." % (booking.booking_id, new_departure.departure_id),
            )
        days_until_new = (new_departure.date - today).days
        if days_until_new < policy.booking_lead_days:
            return deny(
                "outside_booking_lead_time",
                "New departure %s is inside the booking lead time." % new_departure.date.isoformat(),
                {
                    "new_departure_date": new_departure.date.isoformat(),
                    "days_until_departure": days_until_new,
                    "booking_lead_days": policy.booking_lead_days,
                },
            )
        record("new_departure_lead_time_met", True)
        party_size = len(booking.traveller_ids)
        if new_departure.seats_available < party_size:
            return deny(
                "insufficient_seats",
                "Only %d seat(s) remain on %s; the party needs %d."
                % (new_departure.seats_available, new_departure.departure_id, party_size),
                {"seats_available": new_departure.seats_available, "party_size": party_size},
            )
        record("new_departure_seats_available", True)

        total = booking.total_credits
        return {
            "checks": checks,
            "denied": None,
            "info": {
                "booking": booking,
                "new_departure": new_departure,
                "total_credits": total,
                "approval_details": {
                    "booking_id": booking.booking_id,
                    "new_departure_date": new_departure.date.isoformat(),
                },
            },
        }

    # ---------------------------------------------------------------- helpers
    def _check_approval(
        self,
        approval_id: Optional[str],
        *,
        kind: str,
        customer_id: str,
        amount_credits: int,
        details: Mapping[str, Any],
    ) -> Optional[Tuple[str, str]]:
        if approval_id is None:
            return (
                "supervisor_approval_required",
                "This request exceeds the concierge's authority and needs recorded supervisor approval.",
            )
        approval = self.approvals.get_approval(approval_id)
        if approval is None:
            return ("invalid_approval", "Approval id %r is not recorded." % approval_id)
        if approval.status != "approved":
            return ("invalid_approval", "Approval %s is not approved." % approval_id)
        if approval.consumed_by is not None:
            return (
                "approval_already_used",
                "Approval %s was already used by %s on %s; each approval is single-use."
                % (approval_id, approval.consumed_by, approval.consumed_on),
            )
        if approval.kind != kind:
            return ("invalid_approval", "Approval %s is for a different action." % approval_id)
        if approval.customer_id != customer_id:
            return ("invalid_approval", "Approval %s belongs to a different customer." % approval_id)
        if approval.approved_amount_credits < amount_credits:
            return (
                "invalid_approval",
                "Approval %s covers %d credits, less than the requested %d."
                % (approval_id, approval.approved_amount_credits, amount_credits),
            )
        for key, expected in details.items():
            if approval.details.get(key) != expected:
                return (
                    "invalid_approval",
                    "Approval %s does not match the requested %s." % (approval_id, key),
                )
        return None

    def _find_departure(self, destination_id: str, departure_date: date) -> Optional[Departure]:
        for dep in self.departures:
            if dep.destination_id == destination_id and dep.date == departure_date:
                return dep
        return None

    def _upcoming_departures(self, destination_id: str, today: date) -> List[Departure]:
        rows = [
            dep
            for dep in self.departures
            if dep.destination_id == destination_id and dep.date >= today
        ]
        return sorted(rows, key=lambda d: (d.date, d.departure_id))

    @staticmethod
    def _parse_date(value: Union[date, str, None]) -> Optional[date]:
        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, date):
            return value
        if isinstance(value, str):
            text = value.strip()
            if len(text) == 10 and text[4] == "-" and text[7] == "-":
                try:
                    return date.fromisoformat(text)
                except ValueError:
                    return None
        return None

    @staticmethod
    def _result(
        status: str,
        reason_code: str,
        message: str,
        *,
        checks: List[Dict[str, Any]],
        policy: BookingPolicy,
        safety: SafetyPolicy,
        today: date,
        extra: Optional[Mapping[str, Any]] = None,
    ) -> Dict[str, Any]:
        result: Dict[str, Any] = {
            "status": status,
            "reason_code": reason_code,
            "message": message,
            "checks": list(checks),
            "policy_version": policy.version,
            "policy_source": policy.source,
            "safety_policy_version": safety.version,
            "safety_policy_source": safety.source,
            "as_of": today.isoformat(),
        }
        if extra:
            result.update(extra)
        return result
