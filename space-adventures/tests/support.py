"""Shared helpers for the offline test suite."""

from __future__ import annotations

import shutil
import sys
from datetime import date
from pathlib import Path
from typing import Any, Dict, Mapping, Optional

TESTS_DIR = Path(__file__).resolve().parent
APP_ROOT = TESTS_DIR.parent
REPO_ROOT = APP_ROOT.parent
SRC_DIR = APP_ROOT / "src"
for _path in (str(SRC_DIR), str(TESTS_DIR)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from space_adventures.data import Booking  # noqa: E402
from space_adventures.runtime import TravelConciergeRuntime  # noqa: E402
from space_adventures.service import SpaceAdventuresService  # noqa: E402

TODAY = date(2026, 12, 30)
KNOWLEDGE_DIR = REPO_ROOT / "space-knowledge"
AGENT_DIR = APP_ROOT / "agents" / "travel-concierge"
CONFIG_PATH = AGENT_DIR / "config.yaml"
INSTRUCTIONS_PATH = AGENT_DIR / "instructions.md"
BUSINESS_SKILLS_DIR = AGENT_DIR / "skills"
CODING_SKILLS_DIR = APP_ROOT / ".agents" / "skills"


def make_service(knowledge_dir: Optional[Path] = None, **kwargs: Any) -> SpaceAdventuresService:
    return SpaceAdventuresService(
        knowledge_dir if knowledge_dir is not None else KNOWLEDGE_DIR, today=TODAY, **kwargs
    )


def copy_knowledge(tmp_path: Path, name: str = "space-knowledge") -> Path:
    target = tmp_path / name
    shutil.copytree(KNOWLEDGE_DIR, target)
    return target


def replace_once(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    count = text.count(old)
    if count != 1:
        raise AssertionError(
            "expected exactly one occurrence of %r in %s, found %d" % (old, path.name, count)
        )
    path.write_text(text.replace(old, new), encoding="utf-8")


def approved_simulator(
    service: SpaceAdventuresService, request_id: str, summary: Mapping[str, Any]
) -> Dict[str, Any]:
    return service.approvals.decide(
        request_id,
        supervisor_id="SUP-001",
        decision="approved",
        note="Simulated supervisor approval for tests (synthetic).",
    )


def rejected_simulator(
    service: SpaceAdventuresService, request_id: str, summary: Mapping[str, Any]
) -> Dict[str, Any]:
    return service.approvals.decide(
        request_id,
        supervisor_id="SUP-001",
        decision="rejected",
        note="Simulated supervisor rejection for tests (synthetic).",
    )


def make_runtime(
    knowledge_dir: Optional[Path] = None,
    knowledge_label: Optional[str] = None,
    simulator: Any = None,
) -> TravelConciergeRuntime:
    return TravelConciergeRuntime(
        knowledge_dir=knowledge_dir,
        today=TODAY,
        knowledge_label=knowledge_label,
        supervisor_simulator=simulator,
    )


def make_booking(
    booking_id: str,
    customer_id: str,
    destination_id: str,
    departure_id: str,
    departure_date: date,
    traveller_ids: tuple,
    total_credits: int,
    status: str = "confirmed",
) -> Booking:
    return Booking(
        booking_id=booking_id,
        customer_id=customer_id,
        destination_id=destination_id,
        departure_id=departure_id,
        departure_date=departure_date,
        traveller_ids=traveller_ids,
        total_credits=total_credits,
        status=status,
        created_on=date(2026, 12, 1),
    )
