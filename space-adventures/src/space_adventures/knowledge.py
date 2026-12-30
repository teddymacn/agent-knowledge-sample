"""Load and validate the shared space-adventures knowledge bundle.

The bundle lives in ``space-knowledge/`` and follows OKF v0.3 conventions:
Markdown concepts with YAML frontmatter. This module turns the booking policy,
safety policy, and destination concepts into values the backend can enforce.

The loader is deliberately stricter than OKF itself. OKF says trust tiers and
status are advisory and that missing optional fields never make a concept
non-conformant. A booking backend cannot be that relaxed, so this loader
rejects a concept that is missing, malformed, not explicitly ``stable``, not
currently verified by a ``human:`` actor, past its ``stale_after`` instant, or
missing valid ``x-space-*`` extension keys. See ``space-knowledge/README.md``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Tuple, Union

from .yamlish import YamlError, parse_yaml

__all__ = [
    "BookingPolicy",
    "ConceptDocument",
    "Destination",
    "DestinationError",
    "KnowledgeBundle",
    "KnowledgeError",
    "PolicyError",
    "SafetyPolicy",
    "load_booking_policy",
    "load_bundle",
    "load_destination",
    "load_safety_policy",
    "parse_timestamp",
    "split_frontmatter",
    "trust_tier",
]

_DATE_ONLY_RE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
_DATETIME_RE = re.compile(
    r"^[0-9]{4}-[0-9]{2}-[0-9]{2}[Tt ][0-9]{2}:[0-9]{2}:[0-9]{2}"
    r"(?:\.[0-9]+)?(?:[Zz]|[+-][0-9]{2}:[0-9]{2})$"
)
_VERSION_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")

AsOf = Union[date, datetime, str, None]


class KnowledgeError(Exception):
    """Raised when a knowledge concept cannot be loaded or must not be used.

    ``code`` is one of ``missing``, ``invalid``, ``stale`` or ``unverified``.
    """

    def __init__(self, code: str, message: str) -> None:
        super().__init__("%s: %s" % (code, message))
        self.code = code
        self.message = message


class PolicyError(KnowledgeError):
    """A policy concept failed loading or validation."""


class DestinationError(KnowledgeError):
    """A destination concept failed loading or validation."""


@dataclass(frozen=True)
class ConceptDocument:
    """Validated common metadata of an OKF-style concept."""

    source: str
    concept_type: str
    title: str
    description: str
    tags: Tuple[str, ...]
    status: str
    trust_tier: str
    generated_by: str
    generated_at: datetime
    verified_by: Tuple[str, ...]
    stale_after: datetime
    sources: Tuple[Mapping[str, Any], ...]
    raw: Mapping[str, Any]
    body: str


@dataclass(frozen=True)
class BookingPolicy:
    document: ConceptDocument
    version: str
    booking_lead_days: int
    change_window_days: int
    supervisor_threshold_credits: int
    max_party_size: int

    @property
    def source(self) -> str:
        return self.document.source

    def summary(self) -> Dict[str, Any]:
        return {
            "source": self.source,
            "type": self.document.concept_type,
            "title": self.document.title,
            "version": self.version,
            "status": self.document.status,
            "trust_tier": self.document.trust_tier,
            "stale_after": _iso(self.document.stale_after),
            "booking_lead_days": self.booking_lead_days,
            "change_window_days": self.change_window_days,
            "supervisor_threshold_credits": self.supervisor_threshold_credits,
            "max_party_size": self.max_party_size,
        }


@dataclass(frozen=True)
class SafetyPolicy:
    document: ConceptDocument
    version: str
    global_min_age: int
    medical_clearance_required_for_flagged: bool
    confirmation_required: bool

    @property
    def source(self) -> str:
        return self.document.source

    def summary(self) -> Dict[str, Any]:
        return {
            "source": self.source,
            "type": self.document.concept_type,
            "title": self.document.title,
            "version": self.version,
            "status": self.document.status,
            "trust_tier": self.document.trust_tier,
            "stale_after": _iso(self.document.stale_after),
            "global_min_age": self.global_min_age,
            "medical_clearance_required_for_flagged": self.medical_clearance_required_for_flagged,
            "confirmation_required": self.confirmation_required,
        }


@dataclass(frozen=True)
class Destination:
    document: ConceptDocument
    destination_id: str
    operational_status: str
    base_price_credits: int
    min_age: int
    medical_clearance_required: bool

    @property
    def source(self) -> str:
        return self.document.source

    @property
    def title(self) -> str:
        return self.document.title

    @property
    def description(self) -> str:
        return self.document.description

    @property
    def is_open(self) -> bool:
        return self.operational_status == "open" and self.document.status == "stable"

    def summary(self) -> Dict[str, Any]:
        return {
            "destination_id": self.destination_id,
            "title": self.title,
            "description": self.description,
            "status": self.operational_status,
            "base_price_credits": self.base_price_credits,
            "min_age": self.min_age,
            "medical_clearance_required": self.medical_clearance_required,
            "source": self.source,
        }


@dataclass(frozen=True)
class KnowledgeBundle:
    booking_policy: BookingPolicy
    safety_policy: SafetyPolicy
    destinations: Mapping[str, Destination]

    def policy_summary(self) -> Dict[str, Any]:
        return {
            "booking": self.booking_policy.summary(),
            "safety": self.safety_policy.summary(),
        }


def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def parse_timestamp(
    value: Any,
    *,
    field_name: str,
    error_cls: type = KnowledgeError,
    require_offset: bool = True,
) -> datetime:
    """Parse an OKF timestamp (RFC 3339 date or date-time) into UTC.

    Date-only values mean the start of that day in UTC (OKF v0.3 section 5).
    Date-time values must carry a UTC offset when ``require_offset`` is true.
    """
    date_only = False
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, date):
        parsed = datetime(value.year, value.month, value.day)
        date_only = True
    elif isinstance(value, str):
        text = value.strip()
        if _DATE_ONLY_RE.match(text):
            try:
                day = date.fromisoformat(text)
            except ValueError:
                raise error_cls("invalid", "%s is not a valid date: %r" % (field_name, value))
            parsed = datetime(day.year, day.month, day.day)
            date_only = True
        elif _DATETIME_RE.match(text):
            iso = text
            if iso[-1] in "Zz":
                iso = iso[:-1] + "+00:00"
            iso = iso[:10] + "T" + iso[11:]
            try:
                parsed = datetime.fromisoformat(iso)
            except ValueError:
                raise error_cls(
                    "invalid", "%s is not a valid timestamp: %r" % (field_name, value)
                )
        else:
            raise error_cls(
                "invalid",
                "%s must be an RFC 3339 date or date-time, got %r" % (field_name, value),
            )
    else:
        raise error_cls("invalid", "%s must be a timestamp string, got %r" % (field_name, value))
    if parsed.tzinfo is None:
        if require_offset and not date_only:
            raise error_cls("invalid", "%s must include a UTC offset" % field_name)
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def normalize_as_of(as_of: AsOf) -> datetime:
    """Normalize a caller's clock to an aware UTC datetime."""
    if as_of is None:
        return datetime.now(timezone.utc)
    if isinstance(as_of, datetime):
        if as_of.tzinfo is None:
            return as_of.replace(tzinfo=timezone.utc)
        return as_of.astimezone(timezone.utc)
    if isinstance(as_of, date):
        return datetime(as_of.year, as_of.month, as_of.day, tzinfo=timezone.utc)
    if isinstance(as_of, str):
        return parse_timestamp(as_of, field_name="as_of", require_offset=False)
    raise PolicyError("invalid", "as_of must be a date, datetime, ISO string, or None")


def split_frontmatter(text: str, *, error_cls: type = KnowledgeError) -> Tuple[Dict[str, Any], str]:
    """Return ``(frontmatter_dict, body)`` for an OKF-style Markdown file."""
    if not isinstance(text, str) or not text.startswith("---"):
        raise error_cls("invalid", "file must start with a YAML frontmatter block")
    lines = text.splitlines()
    if lines[0].strip() != "---":
        raise error_cls("invalid", "frontmatter must start on a line containing only '---'")
    end = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end = i
            break
    if end is None:
        raise error_cls("invalid", "frontmatter is not closed with a '---' line")
    try:
        data = parse_yaml("\n".join(lines[1:end]))
    except YamlError as exc:
        raise error_cls("invalid", "frontmatter is not valid YAML: %s" % exc)
    if not isinstance(data, dict):
        raise error_cls("invalid", "frontmatter must be a YAML mapping")
    return data, "\n".join(lines[end + 1 :])


def _as_list(value: Any) -> List[Any]:
    """OKF consumer rule: a single item counts as a list of one item."""
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def trust_tier(frontmatter: Mapping[str, Any], *, error_cls: type = KnowledgeError) -> str:
    """Compute the OKF v0.3 trust tier from *current* verification events."""
    generated = frontmatter.get("generated")
    generated_at: Optional[datetime] = None
    if isinstance(generated, Mapping) and generated.get("at") is not None:
        try:
            generated_at = parse_timestamp(
                generated.get("at"),
                field_name="generated.at",
                error_cls=error_cls,
                require_offset=False,
            )
        except KnowledgeError:
            generated_at = None
    actors: List[str] = []
    for event in _as_list(frontmatter.get("verified")):
        if not isinstance(event, Mapping):
            continue
        actor = event.get("by")
        at = event.get("at")
        if not isinstance(actor, str) or not actor.strip() or at is None:
            continue
        try:
            when = parse_timestamp(
                at, field_name="verified[].at", error_cls=error_cls, require_offset=False
            )
        except KnowledgeError:
            continue
        if generated_at is not None and when < generated_at:
            continue  # history: predates the last meaningful change
        actors.append(actor.strip())
    if any(actor.startswith("human:") for actor in actors):
        return "human-reviewed"
    if actors:
        return "machine-confirmed"
    return "unverified"


def _require_int(
    frontmatter: Mapping[str, Any],
    key: str,
    *,
    minimum: int,
    maximum: int,
    error_cls: type,
) -> int:
    if key not in frontmatter:
        raise error_cls("invalid", "missing required extension key %s" % key)
    value = frontmatter[key]
    if isinstance(value, bool) or not isinstance(value, int):
        raise error_cls("invalid", "%s must be an integer, got %r" % (key, value))
    if value < minimum or value > maximum:
        raise error_cls(
            "invalid", "%s must be between %d and %d, got %d" % (key, minimum, maximum, value)
        )
    return value


def _require_bool(frontmatter: Mapping[str, Any], key: str, *, error_cls: type) -> bool:
    if key not in frontmatter:
        raise error_cls("invalid", "missing required extension key %s" % key)
    value = frontmatter[key]
    if not isinstance(value, bool):
        raise error_cls("invalid", "%s must be true or false, got %r" % (key, value))
    return value


def _require_str(
    frontmatter: Mapping[str, Any],
    key: str,
    *,
    error_cls: type,
    pattern: Optional[re.Pattern] = None,
) -> str:
    if key not in frontmatter:
        raise error_cls("invalid", "missing required extension key %s" % key)
    value = frontmatter[key]
    if not isinstance(value, str) or not value.strip():
        raise error_cls("invalid", "%s must be a non-empty string, got %r" % (key, value))
    value = value.strip()
    if pattern is not None and not pattern.match(value):
        raise error_cls(
            "invalid", "%s must match %s, got %r" % (key, pattern.pattern, value)
        )
    return value


def _load_concept(
    path: Path,
    *,
    source: str,
    expected_type: str,
    as_of: AsOf,
    error_cls: type,
) -> ConceptDocument:
    if not path.exists() or not path.is_file():
        raise error_cls("missing", "%s concept not found: %s" % (expected_type, source))
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise error_cls("invalid", "%s is not valid UTF-8: %s" % (source, exc))
    except OSError as exc:
        raise error_cls("missing", "%s could not be read: %s" % (source, exc))

    frontmatter, body = split_frontmatter(text, error_cls=error_cls)

    concept_type = frontmatter.get("type")
    if concept_type != expected_type:
        raise error_cls(
            "invalid", "%s: type must be %r, got %r" % (source, expected_type, concept_type)
        )

    status = frontmatter.get("status")
    if status is None:
        raise error_cls("invalid", "%s: status must be explicitly 'stable'" % source)
    if status != "stable":
        raise error_cls("invalid", "%s: status must be 'stable', got %r" % (source, status))

    generated = frontmatter.get("generated")
    if not isinstance(generated, Mapping):
        raise error_cls("invalid", "%s: generated must be a mapping with 'by' and 'at'" % source)
    generated_by = generated.get("by")
    if not isinstance(generated_by, str) or not generated_by.strip():
        raise error_cls("invalid", "%s: generated.by must be a non-empty actor string" % source)
    generated_at = parse_timestamp(
        generated.get("at"), field_name="%s generated.at" % source, error_cls=error_cls
    )

    verified_raw = _as_list(frontmatter.get("verified"))
    if not verified_raw:
        raise error_cls(
            "unverified", "%s: verified must contain at least one verification event" % source
        )
    verified_by: List[str] = []
    current_human: List[str] = []
    for i, event in enumerate(verified_raw):
        if not isinstance(event, Mapping):
            raise error_cls(
                "invalid", "%s: verified[%d] must be a mapping with 'by' and 'at'" % (source, i)
            )
        actor = event.get("by")
        if not isinstance(actor, str) or not actor.strip():
            raise error_cls(
                "invalid", "%s: verified[%d].by must be a non-empty actor string" % (source, i)
            )
        when = parse_timestamp(
            event.get("at"),
            field_name="%s verified[%d].at" % (source, i),
            error_cls=error_cls,
        )
        actor = actor.strip()
        verified_by.append(actor)
        if when >= generated_at and actor.startswith("human:"):
            current_human.append(actor)
    tier = trust_tier(frontmatter, error_cls=error_cls)
    if not current_human or tier != "human-reviewed":
        raise error_cls(
            "unverified",
            "%s: needs a current human: verification at or after generated.at "
            "(trust tier is %s)" % (source, tier),
        )

    if "stale_after" not in frontmatter or frontmatter.get("stale_after") in (None, ""):
        raise error_cls("invalid", "%s: stale_after is required" % source)
    stale_after = parse_timestamp(
        frontmatter.get("stale_after"), field_name="%s stale_after" % source, error_cls=error_cls
    )
    if stale_after < generated_at:
        raise error_cls(
            "invalid", "%s: stale_after must not be earlier than generated.at" % source
        )
    now = normalize_as_of(as_of)
    if now >= stale_after:
        raise error_cls(
            "stale",
            "%s is stale as of %s (stale_after is %s)"
            % (source, now.date().isoformat(), _iso(stale_after)),
        )

    sources_raw = _as_list(frontmatter.get("sources"))
    if not sources_raw:
        raise error_cls("invalid", "%s: sources must list at least one source" % source)
    sources: List[Mapping[str, Any]] = []
    for i, item in enumerate(sources_raw):
        if not isinstance(item, Mapping):
            raise error_cls("invalid", "%s: sources[%d] must be a mapping" % (source, i))
        resource = item.get("resource")
        if not isinstance(resource, str) or not resource.strip():
            raise error_cls("invalid", "%s: sources[%d].resource is required" % (source, i))
        sources.append(item)

    title = frontmatter.get("title")
    description = frontmatter.get("description")
    tags_raw = _as_list(frontmatter.get("tags"))
    tags = tuple(str(tag) for tag in tags_raw if isinstance(tag, (str, int)))

    return ConceptDocument(
        source=source,
        concept_type=concept_type,
        title=str(title) if title else path.stem,
        description=str(description) if description else "",
        tags=tags,
        status=status,
        trust_tier=tier,
        generated_by=generated_by.strip(),
        generated_at=generated_at,
        verified_by=tuple(verified_by),
        stale_after=stale_after,
        sources=tuple(sources),
        raw=frontmatter,
        body=body,
    )


def load_booking_policy(path: Union[str, Path], *, as_of: AsOf = None, source: str = "policies/booking-policy.md") -> BookingPolicy:
    policy_path = Path(path)
    doc = _load_concept(
        policy_path,
        source=source,
        expected_type="Policy",
        as_of=as_of,
        error_cls=PolicyError,
    )
    raw = doc.raw
    version = _require_str(
        raw, "x-space-policy-version", error_cls=PolicyError, pattern=_VERSION_RE
    )
    return BookingPolicy(
        document=doc,
        version=version,
        booking_lead_days=_require_int(
            raw, "x-space-booking-lead-days", minimum=1, maximum=3650, error_cls=PolicyError
        ),
        change_window_days=_require_int(
            raw, "x-space-change-window-days", minimum=1, maximum=3650, error_cls=PolicyError
        ),
        supervisor_threshold_credits=_require_int(
            raw,
            "x-space-supervisor-threshold-credits",
            minimum=0,
            maximum=1000000,
            error_cls=PolicyError,
        ),
        max_party_size=_require_int(
            raw, "x-space-max-party-size", minimum=1, maximum=20, error_cls=PolicyError
        ),
    )


def load_safety_policy(path: Union[str, Path], *, as_of: AsOf = None, source: str = "policies/safety-policy.md") -> SafetyPolicy:
    policy_path = Path(path)
    doc = _load_concept(
        policy_path,
        source=source,
        expected_type="Policy",
        as_of=as_of,
        error_cls=PolicyError,
    )
    raw = doc.raw
    version = _require_str(
        raw, "x-space-policy-version", error_cls=PolicyError, pattern=_VERSION_RE
    )
    return SafetyPolicy(
        document=doc,
        version=version,
        global_min_age=_require_int(
            raw, "x-space-global-min-age", minimum=0, maximum=120, error_cls=PolicyError
        ),
        medical_clearance_required_for_flagged=_require_bool(
            raw, "x-space-medical-clearance-required-for-flagged", error_cls=PolicyError
        ),
        confirmation_required=_require_bool(
            raw, "x-space-confirmation-required", error_cls=PolicyError
        ),
    )


def load_destination(path: Union[str, Path], *, as_of: AsOf = None, source: Optional[str] = None) -> Destination:
    destination_path = Path(path)
    label = source or ("destinations/%s" % destination_path.name)
    doc = _load_concept(
        destination_path,
        source=label,
        expected_type="Destination",
        as_of=as_of,
        error_cls=DestinationError,
    )
    raw = doc.raw
    destination_id = _require_str(
        raw,
        "x-space-destination-id",
        error_cls=DestinationError,
        pattern=re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$"),
    )
    if destination_id != destination_path.stem:
        raise DestinationError(
            "invalid",
            "%s: x-space-destination-id %r must match the file name %r"
            % (label, destination_id, destination_path.stem),
        )
    operational_status = _require_str(
        raw,
        "x-space-destination-status",
        error_cls=DestinationError,
        pattern=re.compile(r"^(open|closed)$"),
    )
    return Destination(
        document=doc,
        destination_id=destination_id,
        operational_status=operational_status,
        base_price_credits=_require_int(
            raw, "x-space-base-price-credits", minimum=1, maximum=1000000, error_cls=DestinationError
        ),
        min_age=_require_int(
            raw, "x-space-min-age", minimum=0, maximum=120, error_cls=DestinationError
        ),
        medical_clearance_required=_require_bool(
            raw, "x-space-medical-clearance-required", error_cls=DestinationError
        ),
    )


def load_bundle(knowledge_dir: Union[str, Path], *, as_of: AsOf = None) -> KnowledgeBundle:
    """Load and validate both policies and every destination concept."""
    root = Path(knowledge_dir)
    if not root.exists() or not root.is_dir():
        raise PolicyError("missing", "knowledge directory not found: %s" % root.name)
    booking = load_booking_policy(
        root / "policies" / "booking-policy.md", as_of=as_of, source="policies/booking-policy.md"
    )
    safety = load_safety_policy(
        root / "policies" / "safety-policy.md", as_of=as_of, source="policies/safety-policy.md"
    )
    destinations_dir = root / "destinations"
    if not destinations_dir.exists() or not destinations_dir.is_dir():
        raise DestinationError("missing", "destinations directory not found in knowledge bundle")
    destinations: Dict[str, Destination] = {}
    concept_files = sorted(
        p for p in destinations_dir.glob("*.md") if p.name not in ("index.md", "README.md")
    )
    if not concept_files:
        raise DestinationError("missing", "no destination concepts found in knowledge bundle")
    for concept_path in concept_files:
        destination = load_destination(
            concept_path,
            as_of=as_of,
            source="destinations/%s" % concept_path.name,
        )
        if destination.destination_id in destinations:
            raise DestinationError(
                "invalid", "duplicate destination id: %s" % destination.destination_id
            )
        destinations[destination.destination_id] = destination
    return KnowledgeBundle(
        booking_policy=booking, safety_policy=safety, destinations=destinations
    )
