"""Deterministic scripted simulation of the business agent runtime.

This is **not** an LLM and makes no network calls. It exists to make the
knowledge architecture visible and runnable offline:

* it loads the concierge's role instructions from the runtime configuration,
* it loads a skill only when the matching intent is handled,
* it reaches shared knowledge only through backend tools,
* and it enforces the configured tool allowlist while injecting the
  authenticated customer id from the session (never from model text).

A real deployment would replace the scripted decision logic with an LLM and
replace ``supervisor_simulator`` with a real human approval workflow. The
separation of layers and the backend enforcement boundary stay the same.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Union

from .knowledge import KnowledgeError, split_frontmatter
from .service import SpaceAdventuresService
from .yamlish import parse_yaml

__all__ = ["ToolNotAllowed", "TravelConciergeRuntime"]

SupervisorSimulator = Callable[[SpaceAdventuresService, str, Mapping[str, Any]], Dict[str, Any]]


class ToolNotAllowed(Exception):
    """Raised when the scripted agent tries to call a tool outside its allowlist."""


class TravelConciergeRuntime:
    """Offline, deterministic stand-in for the concierge's agent runtime."""

    INTENT_SKILLS = {
        "choose-destination": "choose-destination",
        "book-trip": "book-trip",
        "reschedule-trip": "reschedule-trip",
    }

    def __init__(
        self,
        *,
        knowledge_dir: Optional[Union[str, Path]] = None,
        today: Optional[Union[str, Any]] = None,
        config_path: Optional[Union[str, Path]] = None,
        knowledge_label: Optional[str] = None,
        supervisor_simulator: Optional[SupervisorSimulator] = None,
    ) -> None:
        if config_path is None:
            config_path = (
                Path(__file__).resolve().parents[2]
                / "agents"
                / "travel-concierge"
                / "config.yaml"
            )
        self.config_path = Path(config_path).resolve()
        if not self.config_path.is_file():
            raise FileNotFoundError("runtime config not found: %s" % self.config_path.name)
        config = parse_yaml(self.config_path.read_text(encoding="utf-8"))
        if not isinstance(config, dict):
            raise ValueError("runtime config must be a YAML mapping")
        self.config: Dict[str, Any] = config
        self.agent_dir = self.config_path.parent
        self.app_root = self.agent_dir.parents[1]
        self.repo_root = self.app_root.parent
        self.knowledge_dir = (
            Path(knowledge_dir).resolve()
            if knowledge_dir is not None
            else (self.agent_dir / str(config["knowledge"]["bundle"])).resolve()
        )
        self.knowledge_label = knowledge_label
        self.supervisor_simulator = supervisor_simulator
        self.today = today

        instructions_cfg = config.get("instructions") or {}
        self.instructions_path = (self.agent_dir / str(instructions_cfg.get("file", "instructions.md"))).resolve()
        skills_cfg = config.get("skills") or {}
        self.skills_dir = (self.agent_dir / str(skills_cfg.get("directory", "skills"))).resolve()
        self.enabled_skills = list(skills_cfg.get("enabled") or [])
        tools_cfg = config.get("tools") or {}
        self.allowed_tools = set(tools_cfg.get("allow") or [])
        self.denied_tools = set(tools_cfg.get("deny") or [])

        self.service = SpaceAdventuresService(self.knowledge_dir, today=today)
        self.trace: List[Dict[str, str]] = []
        self._started = False
        self._loaded_skills: List[str] = []

    # --------------------------------------------------------------- display
    def _display(self, path: Union[str, Path]) -> str:
        resolved = Path(path).resolve()
        try:
            return str(resolved.relative_to(self.repo_root))
        except ValueError:
            return "<external>/" + resolved.name

    def _knowledge_display(self, relative: str) -> str:
        if self.knowledge_label:
            return "%s/%s" % (self.knowledge_label, relative) if relative else self.knowledge_label
        try:
            base = self.knowledge_dir.relative_to(self.repo_root)
            prefix = str(base)
        except ValueError:
            prefix = "<external-knowledge>"
        return "%s/%s" % (prefix, relative) if relative else prefix

    def _record(self, layer: str, file: str, event: str) -> None:
        self.trace.append({"layer": layer, "file": file, "event": event})

    # ------------------------------------------------------------ layer loads
    def start(self) -> "TravelConciergeRuntime":
        """Load runtime config and always-on role instructions once."""
        if self._started:
            return self
        if not self.instructions_path.is_file():
            raise FileNotFoundError("instructions not found: %s" % self.instructions_path.name)
        instructions = self.instructions_path.read_text(encoding="utf-8")
        if not instructions.strip():
            raise ValueError("instructions file is empty")
        self._record(
            "config",
            self._display(self.config_path),
            "loaded runtime configuration (tools, skills, knowledge source, approvals)",
        )
        self._record(
            "instructions",
            self._display(self.instructions_path),
            "loaded at startup (always on)",
        )
        self._started = True
        return self

    def _load_skill(self, name: str) -> str:
        if name not in self.enabled_skills:
            raise RuntimeError("skill %r is not enabled in runtime config" % name)
        path = self.skills_dir / name / "SKILL.md"
        if not path.is_file():
            raise FileNotFoundError("skill file not found: %s" % path)
        text = path.read_text(encoding="utf-8")
        frontmatter, _body = split_frontmatter(text)
        if frontmatter.get("name") != name:
            raise ValueError("skill frontmatter name %r does not match directory %r" % (frontmatter.get("name"), name))
        if name not in self._loaded_skills:
            self._loaded_skills.append(name)
            self._record(
                "skill",
                self._display(path),
                "metadata matched; SKILL.md loaded on demand",
            )
        return text

    # ------------------------------------------------------------ tool gateway
    def _call_tool(self, tool: str, *, customer_id: Optional[str] = None, **kwargs: Any) -> Dict[str, Any]:
        if tool in self.denied_tools or tool not in self.allowed_tools:
            self._record("backend", self._display(Path(__file__)), "tool %s blocked by allowlist" % tool)
            raise ToolNotAllowed("tool %r is not on the runtime allowlist" % tool)
        method = getattr(self.service, tool, None)
        if method is None or not callable(method):
            raise ToolNotAllowed("tool %r has no backend implementation" % tool)
        if customer_id is not None:
            # The session principal always wins; a model cannot spoof it.
            kwargs["customer_id"] = customer_id
        try:
            result = method(**kwargs)
        except KnowledgeError as exc:
            self._record(
                "knowledge",
                self._knowledge_display(""),
                "rejected (%s): %s" % (exc.code, exc.message),
            )
            raise
        status = result.get("status")
        if status is None:
            status = "ok" if result.get("ok", True) else str(result.get("reason_code", "error"))
        self._record(
            "backend",
            "%s :: %s" % (self._display(Path(__file__).resolve().parent / "service.py"), tool),
            "tool returned %s" % status,
        )
        if tool == "get_current_policies" and result.get("ok"):
            policies = result.get("policies", {})
            for key in ("booking", "safety"):
                policy = policies.get(key)
                if not isinstance(policy, Mapping):
                    continue
                self._record(
                    "policy",
                    self._knowledge_display(str(policy.get("source", ""))),
                    "validated type=%s status=%s trust=%s version=%s"
                    % (policy.get("type"), policy.get("status"), policy.get("trust_tier"), policy.get("version")),
                )
        if tool == "get_destination" and result.get("ok"):
            destination = result.get("destination", {})
            self._record(
                "destination",
                self._knowledge_display(str(destination.get("source", ""))),
                "validated type=Destination status=%s" % destination.get("status"),
            )
        if tool == "list_destinations" and result.get("ok"):
            for destination in result.get("destinations", []):
                self._record(
                    "destination",
                    self._knowledge_display(str(destination.get("source", ""))),
                    "validated type=Destination status=%s" % destination.get("status"),
                )
        return result

    # --------------------------------------------------------------- requests
    def handle_request(self, request: Mapping[str, Any]) -> Dict[str, Any]:
        """Handle one scripted concierge request and return its result + trace."""
        trace_start = len(self.trace)
        self.start()
        intent = request.get("intent")
        customer_id = request.get("customer_id")
        if not isinstance(intent, str) or intent not in self.INTENT_SKILLS:
            return self._finish(
                {
                    "status": "denied",
                    "reason_code": "unsupported_intent",
                    "message": "Unsupported concierge intent: %r" % (intent,),
                },
                trace_start,
            )
        if not isinstance(customer_id, str) or not customer_id.strip():
            return self._finish(
                {
                    "status": "denied",
                    "reason_code": "unauthenticated",
                    "message": "An authenticated session customer_id is required.",
                },
                trace_start,
            )
        try:
            self._load_skill(self.INTENT_SKILLS[intent])
            if intent == "choose-destination":
                result = self._handle_choose(customer_id, request)
            elif intent == "book-trip":
                result = self._handle_book(customer_id, request)
            else:
                result = self._handle_reschedule(customer_id, request)
        except KnowledgeError as exc:
            result = {
                "status": "policy_rejected",
                "reason_code": exc.code,
                "message": exc.message,
            }
        return self._finish(result, trace_start)

    def _finish(self, result: Dict[str, Any], trace_start: int) -> Dict[str, Any]:
        output = dict(result)
        output["trace"] = list(self.trace[trace_start:])
        return output

    def _handle_choose(self, customer_id: str, request: Mapping[str, Any]) -> Dict[str, Any]:
        listed = self._call_tool("list_destinations")
        destination_id = request.get("destination_id")
        if isinstance(destination_id, str) and destination_id:
            detail = self._call_tool("get_destination", destination_id=destination_id)
            if not detail.get("ok"):
                return {
                    "status": "denied",
                    "reason_code": detail.get("reason_code", "unknown_destination"),
                    "message": detail.get("message", "Unknown destination."),
                }
            availability = self._call_tool(
                "check_availability",
                destination_id=destination_id,
                departure_date=request.get("departure_date"),
                party_size=int(request.get("party_size", 1) or 1),
            )
            return {
                "status": "recommendation",
                "destination": detail["destination"],
                "availability": availability.get("departures", []),
            }
        open_destinations = [d for d in listed.get("destinations", []) if d.get("status") == "open"]
        return {
            "status": "recommendation",
            "destinations": open_destinations,
            "as_of": listed.get("as_of"),
        }

    def _handle_book(self, customer_id: str, request: Mapping[str, Any]) -> Dict[str, Any]:
        destination_id = request.get("destination_id")
        departure_date = request.get("departure_date")
        traveller_ids = request.get("traveller_ids")
        if not isinstance(destination_id, str) or not isinstance(traveller_ids, (list, tuple)):
            return {
                "status": "denied",
                "reason_code": "invalid_request",
                "message": "book-trip needs destination_id, departure_date, and traveller_ids.",
            }
        self._call_tool("get_current_policies")
        detail = self._call_tool("get_destination", destination_id=destination_id)
        if not detail.get("ok"):
            return {
                "status": "denied",
                "reason_code": detail.get("reason_code", "unknown_destination"),
                "message": detail.get("message", "Unknown destination."),
            }
        self._call_tool(
            "check_availability",
            destination_id=destination_id,
            departure_date=departure_date,
            party_size=len(traveller_ids),
        )
        confirmed = bool(request.get("customer_confirmed", False))
        if not confirmed:
            return {
                "status": "needs_confirmation",
                "reason_code": "customer_confirmation_required",
                "message": "Ask the traveller to confirm the party, destination, departure, and total before booking.",
            }
        result = self._call_tool(
            "book_trip",
            customer_id=customer_id,
            destination_id=destination_id,
            departure_date=departure_date,
            traveller_ids=list(traveller_ids),
            customer_confirmed=True,
        )
        return self._maybe_escalate_and_retry(
            result,
            customer_id=customer_id,
            kind="booking",
            request_args={
                "destination_id": destination_id,
                "departure_date": departure_date,
                "traveller_ids": list(traveller_ids),
            },
            retry_tool="book_trip",
            retry_args={
                "destination_id": destination_id,
                "departure_date": departure_date,
                "traveller_ids": list(traveller_ids),
                "customer_confirmed": True,
            },
            reason=str(request.get("reason", "")),
        )

    def _handle_reschedule(self, customer_id: str, request: Mapping[str, Any]) -> Dict[str, Any]:
        booking_id = request.get("booking_id")
        new_departure_date = request.get("new_departure_date")
        if not isinstance(booking_id, str) or not isinstance(new_departure_date, str):
            return {
                "status": "denied",
                "reason_code": "invalid_request",
                "message": "reschedule-trip needs booking_id and new_departure_date.",
            }
        self._call_tool("get_current_policies")
        booking = self._call_tool("get_booking", customer_id=customer_id, booking_id=booking_id)
        if not booking.get("ok"):
            return {
                "status": "denied",
                "reason_code": booking.get("reason_code", "booking_not_found"),
                "message": booking.get("message", "Booking not found for this customer."),
            }
        result = self._call_tool(
            "reschedule_trip",
            customer_id=customer_id,
            booking_id=booking_id,
            new_departure_date=new_departure_date,
        )
        return self._maybe_escalate_and_retry(
            result,
            customer_id=customer_id,
            kind="reschedule",
            request_args={
                "booking_id": booking_id,
                "new_departure_date": new_departure_date,
            },
            retry_tool="reschedule_trip",
            retry_args={
                "booking_id": booking_id,
                "new_departure_date": new_departure_date,
            },
            reason=str(request.get("reason", "")),
        )

    def _maybe_escalate_and_retry(
        self,
        result: Dict[str, Any],
        *,
        customer_id: str,
        kind: str,
        request_args: Mapping[str, Any],
        retry_tool: str,
        retry_args: Mapping[str, Any],
        reason: str,
    ) -> Dict[str, Any]:
        if result.get("status") != "pending_supervisor_approval":
            return result
        if result.get("reason_code") == "invalid_approval":
            return result
        request = self._call_tool(
            "request_supervisor_approval",
            customer_id=customer_id,
            kind=kind,
            reason=reason,
            **dict(request_args),
        )
        if request.get("status") != "pending_supervisor":
            return request
        request_id = str(request["request_id"])
        if self.supervisor_simulator is None:
            pending = dict(result)
            pending["request_id"] = request_id
            pending["message"] = (
                "Awaiting supervisor decision on request %s; nothing is confirmed yet." % request_id
            )
            return pending
        decision = self.supervisor_simulator(self.service, request_id, request.get("summary", {}))
        self._record(
            "approval",
            "backend approval store (simulated supervisor)",
            "request %s -> %s%s"
            % (
                request_id,
                decision.get("status"),
                " (%s)" % decision["approval_id"] if decision.get("approval_id") else "",
            ),
        )
        if decision.get("status") != "approved" or not decision.get("approval_id"):
            return {
                "status": "denied",
                "reason_code": "supervisor_rejected",
                "message": "Supervisor rejected approval request %s." % request_id,
                "request_id": request_id,
            }
        retry = self._call_tool(
            retry_tool,
            customer_id=customer_id,
            approval_id=decision["approval_id"],
            **dict(retry_args),
        )
        retry["approval_id"] = decision["approval_id"]
        retry["request_id"] = request_id
        return retry
