#!/usr/bin/env python3
"""Offline scripted demo for Teddy's Space Adventures.

Run from the repository root:

    python3 space-adventures/demo.py

This is a deterministic simulation. No LLM is called, no network is used, and
all data is synthetic. The demo prints which layer and file was involved at
each step so the separation between instructions, skills, shared knowledge,
and backend enforcement is visible.
"""

from __future__ import annotations

import shutil
import sys
import tempfile
from datetime import date
from pathlib import Path
from typing import Any, Dict, Iterable, Mapping, Optional

APP_ROOT = Path(__file__).resolve().parent
REPO_ROOT = APP_ROOT.parent
SRC_DIR = APP_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from space_adventures.runtime import TravelConciergeRuntime  # noqa: E402
from space_adventures.service import SpaceAdventuresService  # noqa: E402

TODAY = date(2026, 12, 30)
KNOWLEDGE_DIR = REPO_ROOT / "space-knowledge"


def heading(title: str) -> None:
    print()
    print("=" * 78)
    print(title)
    print("=" * 78)


def print_trace(trace: Iterable[Mapping[str, str]]) -> None:
    for entry in trace:
        print(
            "  [%-12s] %s :: %s"
            % (entry.get("layer", ""), entry.get("file", ""), entry.get("event", ""))
        )


def summarise(result: Mapping[str, Any]) -> str:
    status = result.get("status")
    reason = result.get("reason_code")
    parts = ["status=%s" % status]
    if reason:
        parts.append("reason=%s" % reason)
    if result.get("booking"):
        booking = result["booking"]
        parts.append("booking=%s" % booking.get("booking_id"))
        parts.append("departure=%s" % booking.get("departure_date"))
    if result.get("total_credits") is not None:
        parts.append("total=%s credits" % result.get("total_credits"))
    if result.get("policy_version"):
        parts.append("policy_version=%s" % result.get("policy_version"))
    if result.get("approval_id"):
        parts.append("approval=%s" % result.get("approval_id"))
    if result.get("request_id"):
        parts.append("request=%s" % result.get("request_id"))
    return ", ".join(parts)


def show_result(result: Mapping[str, Any]) -> None:
    print("  TRACE (layers loaded / checks performed):")
    print_trace(result.get("trace", []))
    print("  RESULT: %s" % summarise(result))
    message = result.get("message")
    if message:
        print("  MESSAGE: %s" % message)


def simulated_supervisor(
    service: SpaceAdventuresService, request_id: str, summary: Mapping[str, Any]
) -> Dict[str, Any]:
    """Stand-in for a human supervisor in the offline simulation."""
    decision = service.approvals.decide(
        request_id,
        supervisor_id="SUP-001",
        decision="approved",
        note="Simulated supervisor approval for the offline demo (synthetic).",
    )
    return decision


def copy_knowledge(destination_dir: Path) -> Path:
    target = destination_dir / "space-knowledge"
    shutil.copytree(KNOWLEDGE_DIR, target)
    return target


def replace_once(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    count = text.count(old)
    if count != 1:
        raise RuntimeError("expected exactly one occurrence of %r in %s, found %d" % (old, path.name, count))
    path.write_text(text.replace(old, new), encoding="utf-8")


def main() -> int:
    print("Teddy's Space Adventures — offline scripted demo")
    print("Deterministic simulation: no LLM, no network, synthetic data only.")
    print("Simulated today: %s" % TODAY.isoformat())

    runtime = TravelConciergeRuntime(today=TODAY, supervisor_simulator=simulated_supervisor)
    runtime.start()
    print()
    print("Startup — always-on layers:")
    print_trace(runtime.trace)

    # ------------------------------------------------------------------ 1
    heading("1. Eligible booking confirmed: Zara Vega -> Lunar Lagoon, 2 travellers")
    result = runtime.handle_request(
        {
            "intent": "book-trip",
            "customer_id": "TRV-001",
            "destination_id": "lunar-lagoon",
            "departure_date": "2027-01-22",
            "traveller_ids": ["TRV-001", "TRV-004"],
            "customer_confirmed": True,
            "reason": "Family trip to Lunar Lagoon",
        }
    )
    show_result(result)

    # ------------------------------------------------------------------ 2
    heading("2. Backend denials: safety rules and booking lead time")
    print("2a. Milo Orbit (14, no medical clearance) -> Titan Ice Caves (minimum age + clearance):")
    show_result(
        runtime.handle_request(
            {
                "intent": "book-trip",
                "customer_id": "TRV-002",
                "destination_id": "titan-ice-caves",
                "departure_date": "2027-01-29",
                "traveller_ids": ["TRV-002"],
                "customer_confirmed": True,
            }
        )
    )
    print()
    print("2b. Ada Comet (22, no medical clearance) -> Titan Ice Caves (clearance required):")
    show_result(
        runtime.handle_request(
            {
                "intent": "book-trip",
                "customer_id": "TRV-006",
                "destination_id": "titan-ice-caves",
                "departure_date": "2027-01-29",
                "traveller_ids": ["TRV-006"],
                "customer_confirmed": True,
            }
        )
    )
    print()
    print("2c. Zara Vega -> Lunar Lagoon on 2027-01-02 (inside the booking lead time):")
    show_result(
        runtime.handle_request(
            {
                "intent": "book-trip",
                "customer_id": "TRV-001",
                "destination_id": "lunar-lagoon",
                "departure_date": "2027-01-02",
                "traveller_ids": ["TRV-001"],
                "customer_confirmed": True,
            }
        )
    )

    # ------------------------------------------------------------------ 3
    heading("3. Booking above the supervisor threshold: Nova Patel -> Europa Thermal Spa, 3 travellers")
    result = runtime.handle_request(
        {
            "intent": "book-trip",
            "customer_id": "TRV-003",
            "destination_id": "europa-thermal-spa",
            "departure_date": "2027-01-26",
            "traveller_ids": ["TRV-003", "TRV-001", "TRV-005"],
            "customer_confirmed": True,
            "reason": "Three travellers, Europa Thermal Spa",
        }
    )
    show_result(result)
    print(
        "  NOTE: the scripted runtime asked for approval, a simulated supervisor recorded a"
        "\n        decision through the approval store, and only then did the backend confirm."
    )

    # ------------------------------------------------------------------ 4
    heading("4. Stale and invalid policies are rejected by the backend loader")
    with tempfile.TemporaryDirectory(prefix="space-demo-") as tmp:
        tmp_path = Path(tmp)

        stale_dir = copy_knowledge(tmp_path / "stale")
        stale_policy = stale_dir / "policies" / "booking-policy.md"
        replace_once(
            stale_policy,
            'stale_after: "2027-05-31T00:00:00Z"',
            'stale_after: "2026-12-01T00:00:00Z"',
        )
        stale_runtime = TravelConciergeRuntime(
            knowledge_dir=stale_dir,
            today=TODAY,
            knowledge_label="<temp stale copy of space-knowledge>",
        )
        print("4a. Stale booking policy (stale_after moved before the simulated today):")
        show_result(
            stale_runtime.handle_request(
                {
                    "intent": "book-trip",
                    "customer_id": "TRV-001",
                    "destination_id": "lunar-lagoon",
                    "departure_date": "2027-01-22",
                    "traveller_ids": ["TRV-001", "TRV-004"],
                    "customer_confirmed": True,
                }
            )
        )

        print()
        invalid_dir = copy_knowledge(tmp_path / "invalid")
        invalid_policy = invalid_dir / "policies" / "booking-policy.md"
        replace_once(invalid_policy, "type: Policy", "type: Playbook")
        invalid_runtime = TravelConciergeRuntime(
            knowledge_dir=invalid_dir,
            today=TODAY,
            knowledge_label="<temp invalid copy of space-knowledge>",
        )
        print("4b. Invalid booking policy (wrong concept type: Playbook instead of Policy):")
        show_result(
            invalid_runtime.handle_request(
                {
                    "intent": "book-trip",
                    "customer_id": "TRV-001",
                    "destination_id": "lunar-lagoon",
                    "departure_date": "2027-01-22",
                    "traveller_ids": ["TRV-001", "TRV-004"],
                    "customer_confirmed": True,
                }
            )
        )

        # -------------------------------------------------------------- 5
        heading("5. Reviewed policy publish without editing any skill, instruction, or code")
        changed_dir = copy_knowledge(tmp_path / "changed")
        changed_policy = changed_dir / "policies" / "booking-policy.md"
        replace_once(
            changed_policy,
            "x-space-supervisor-threshold-credits: 5000",
            "x-space-supervisor-threshold-credits: 10000",
        )
        replace_once(
            changed_policy,
            'x-space-policy-version: "2026.11"',
            'x-space-policy-version: "2026.12"',
        )
        replace_once(
            changed_policy,
            'at: "2026-11-20T09:00:00Z"',
            'at: "2026-12-29T10:00:00Z"',
        )
        replace_once(
            changed_policy,
            'verified:\n  - by: human:priya-natarajan\n    at: "2026-11-21T15:30:00Z"',
            'verified:\n  - by: human:priya-natarajan\n    at: "2026-11-21T15:30:00Z"'
            '\n  - by: human:priya-natarajan\n    at: "2026-12-29T16:00:00Z"',
        )
        replace_once(
            changed_policy,
            "A booking above **5,000 credits** requires recorded supervisor approval",
            "A booking above **10,000 credits** requires recorded supervisor approval",
        )
        replace_once(
            changed_policy,
            "A booking of exactly 5,000 credits does not.",
            "A booking of exactly 10,000 credits does not.",
        )
        replace_once(
            changed_dir / "log.md",
            "# Space Knowledge Update Log\n\n## 2026-11-23",
            "# Space Knowledge Update Log\n\n## 2026-12-29\n\n"
            "* **Update**: Raised the supervisor approval threshold in the"
            " [Booking Policy](policies/booking-policy.md) and published version"
            " 2026.12 after human verification.\n\n## 2026-11-23",
        )
        print(
            "  Reviewed publish in a temp copy of space-knowledge/policies/booking-policy.md:"
            "\n    x-space-supervisor-threshold-credits: 5000 -> 10000"
            '\n    x-space-policy-version: "2026.11" -> "2026.12"'
            '\n    generated.at: "2026-11-20T09:00:00Z" -> "2026-12-29T10:00:00Z"'
            "\n    added current human verification: human:priya-natarajan at 2026-12-29T16:00:00Z"
            "\n    prose updated to 10,000 credits; log.md entry added for 2026-12-29"
            "\n  Instructions, skills, runtime config, and backend code are unchanged."
        )
        changed_runtime = TravelConciergeRuntime(
            knowledge_dir=changed_dir,
            today=TODAY,
            knowledge_label="<temp changed copy of space-knowledge>",
        )
        changed_result = changed_runtime.handle_request(
            {
                "intent": "book-trip",
                "customer_id": "TRV-003",
                "destination_id": "europa-thermal-spa",
                "departure_date": "2027-01-26",
                "traveller_ids": ["TRV-003", "TRV-001", "TRV-005"],
                "customer_confirmed": True,
                "reason": "Same 7,200-credit booking as section 3, after the policy change",
            }
        )
        show_result(changed_result)
        print(
            "  NOTE: the same 7,200-credit booking is now confirmed directly, with no"
            "\n        supervisor approval step, because the backend loaded reviewed policy"
            "\n        version 2026.12 with the new threshold."
        )

    # ------------------------------------------------------------------ 6
    heading("6. Reschedules: allowed, denied by the change window, and approval above threshold")
    print("6a. Zara Vega reschedules BK-1001 from 2027-01-22 to 2027-02-05 (original departure is beyond the change window):")
    show_result(
        runtime.handle_request(
            {
                "intent": "reschedule-trip",
                "customer_id": "TRV-001",
                "booking_id": "BK-1001",
                "new_departure_date": "2027-02-05",
            }
        )
    )
    print()
    print("6b. Milo Orbit tries to reschedule BK-1006 from 2027-01-08 (inside the change window):")
    show_result(
        runtime.handle_request(
            {
                "intent": "reschedule-trip",
                "customer_id": "TRV-002",
                "booking_id": "BK-1006",
                "new_departure_date": "2027-02-05",
            }
        )
    )
    print()
    print("6c. Nova Patel reschedules BK-1005 (7,200 credits) from 2027-01-26 to 2027-02-09:")
    show_result(
        runtime.handle_request(
            {
                "intent": "reschedule-trip",
                "customer_id": "TRV-003",
                "booking_id": "BK-1005",
                "new_departure_date": "2027-02-09",
                "reason": "High-value booking reschedule",
            }
        )
    )

    heading("What this demo shows")
    print(
        "\n".join(
            [
                "- Instructions (always on, runtime config): agents/travel-concierge/instructions.md",
                "- Skills (loaded on demand): agents/travel-concierge/skills/<intent>/SKILL.md",
                "- Shared knowledge (single source of truth): space-knowledge/policies/*.md and destinations/*.md",
                "- Backend enforcement (authoritative): space-adventures/src/space_adventures/service.py",
                "- Policy is not enforcement: prompts, skills, and wiki pages describe rules; the backend",
                "  checks eligibility, availability, totals, and recorded supervisor approvals.",
                "- OKF is an optional format for the knowledge bundle; the x-space-* keys are a local",
                "  extension for deterministic enforcement, not part of OKF core.",
            ]
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
