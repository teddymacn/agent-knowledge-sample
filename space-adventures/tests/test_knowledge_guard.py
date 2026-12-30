"""Guard rails: procedures must not hard-code policy values, and skills/config must be well formed."""

import re
import sys
import unittest
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

from support import (  # noqa: E402
    AGENT_DIR,
    APP_ROOT,
    BUSINESS_SKILLS_DIR,
    CODING_SKILLS_DIR,
    CONFIG_PATH,
    INSTRUCTIONS_PATH,
    KNOWLEDGE_DIR,
)

from space_adventures.knowledge import split_frontmatter  # noqa: E402
from space_adventures.yamlish import parse_yaml  # noqa: E402

# Policy values and destination facts must never appear in agent-facing
# procedures, instructions, AGENTS.md, or runtime config. Patterns are
# intentionally flexible so paraphrases and formatting variants are caught.
FORBIDDEN_PATTERNS = [
    ("booking lead days value", r"\b7\b"),
    ("change window value", r"\b14\b"),
    ("supervisor threshold value", r"\b5[,.]?000\b"),
    ("supervisor threshold words", r"\bfive[-\s]+thousand\b"),
    ("lunar/europa base price", r"\b1[,.]?200\b"),
    ("titan/europa base price", r"\b2[,.]?400\b"),
    ("comma-grouped number", r"\b\d{1,3}(?:,\d{3})+\b"),
    ("four-or-more-digit number", r"\b[1-9]\d{3,}\b"),
    ("lead time in days", r"\b(?:7|seven)\s*(?:business\s+)?days?\b"),
    ("change window in days", r"\b(?:14|fourteen)\s*(?:business\s+)?days?\b"),
    ("7-day form", r"\b7[- ]day\b"),
    ("14-day form", r"\b14[- ]day\b"),
    (
        "max party of four",
        r"\b(?:max(?:imum)?\s+(?:party(?:\s+size)?\s+)?(?:of\s+|is\s+|:\s*)?4|"
        r"4\s+travell?ers?|four\s+travell?ers?|"
        r"party\s+(?:size\s+)?(?:of\s+|limit\s+of\s+|:\s*)?4)\b",
    ),
    ("hard-coded minimum age", r"\bmin(?:imum)?\s+age\s*(?:of|is|:)?\s*\d+"),
    ("hard-coded age in years", r"\b(?:8|12|16)[- ]year[- ]olds?\b"),
]


def guard_files():
    files = [INSTRUCTIONS_PATH, APP_ROOT / "AGENTS.md", CONFIG_PATH]
    files.extend(sorted(BUSINESS_SKILLS_DIR.rglob("*.md")))
    files.extend(sorted(CODING_SKILLS_DIR.rglob("*.md")))
    return files


class HardCodedPolicyGuardTests(unittest.TestCase):
    def test_guard_files_exist(self):
        files = guard_files()
        self.assertGreaterEqual(len(files), 8)
        for path in files:
            self.assertTrue(path.is_file(), msg="missing guard file: %s" % path)

    def test_procedures_do_not_hard_code_policy_values(self):
        for path in guard_files():
            text = path.read_text(encoding="utf-8")
            for label, pattern in FORBIDDEN_PATTERNS:
                match = re.search(pattern, text, flags=re.IGNORECASE)
                self.assertIsNone(
                    match,
                    msg="%s contains a hard-coded %s (%r) in %s"
                    % (path.name, label, match.group(0) if match else "", path),
                )

    def test_procedures_point_to_policy_and_backend_tools(self):
        instructions = INSTRUCTIONS_PATH.read_text(encoding="utf-8")
        for tool in (
            "get_current_policies",
            "list_destinations",
            "get_destination",
            "check_availability",
            "book_trip",
            "reschedule_trip",
            "request_supervisor_approval",
        ):
            self.assertIn(tool, instructions)
        self.assertIn("from memory", instructions.lower())
        self.assertIn("backend", instructions.lower())

        choose = (BUSINESS_SKILLS_DIR / "choose-destination" / "SKILL.md").read_text(encoding="utf-8")
        for tool in ("get_current_policies", "list_destinations", "get_destination", "check_availability"):
            self.assertIn(tool, choose)

        book = (BUSINESS_SKILLS_DIR / "book-trip" / "SKILL.md").read_text(encoding="utf-8")
        for tool in ("get_current_policies", "book_trip", "request_supervisor_approval"):
            self.assertIn(tool, book)

        reschedule = (BUSINESS_SKILLS_DIR / "reschedule-trip" / "SKILL.md").read_text(encoding="utf-8")
        for tool in ("get_current_policies", "reschedule_trip", "request_supervisor_approval"):
            self.assertIn(tool, reschedule)

        agents_md = (APP_ROOT / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("space-knowledge", agents_md)
        self.assertIn("service.py", agents_md)
        self.assertIn("backend", agents_md.lower())

    def test_business_instructions_do_not_claim_authority(self):
        instructions = INSTRUCTIONS_PATH.read_text(encoding="utf-8").lower()
        self.assertIn("cannot approve", instructions)
        self.assertIn("never claim a booking is confirmed", instructions)
        self.assertIn("pending_supervisor_approval", instructions)

    def test_config_does_not_expose_supervisor_decision_tools(self):
        config = parse_yaml(CONFIG_PATH.read_text(encoding="utf-8"))
        allow = set(config["tools"]["allow"])
        deny = set(config["tools"]["deny"])
        self.assertIn("book_trip", allow)
        self.assertIn("request_supervisor_approval", allow)
        for forbidden in (
            "decide",
            "decide_approval",
            "record_supervisor_decision",
            "edit_policy",
            "edit_destination",
        ):
            self.assertNotIn(forbidden, allow)
        self.assertIn("record_supervisor_decision", deny)
        self.assertIs(config["approvals"]["agent_can_self_approve"], False)
        self.assertEqual(config["session"]["customer_id_source"], "authenticated-session")
        self.assertEqual(config["model"]["provider"], "scripted-offline-simulation")


class SkillFrontmatterTests(unittest.TestCase):
    def _skill_dirs(self):
        dirs = []
        for root in (CODING_SKILLS_DIR, BUSINESS_SKILLS_DIR):
            for skill_md in sorted(root.glob("*/SKILL.md")):
                dirs.append(skill_md.parent)
        return dirs

    def test_skills_have_valid_frontmatter(self):
        skill_dirs = self._skill_dirs()
        self.assertEqual(len(skill_dirs), 5)
        for skill_dir in skill_dirs:
            path = skill_dir / "SKILL.md"
            text = path.read_text(encoding="utf-8")
            frontmatter, body = split_frontmatter(text)
            name = frontmatter.get("name")
            self.assertIsInstance(name, str)
            self.assertEqual(name, skill_dir.name)
            self.assertRegex(name, r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
            self.assertLessEqual(len(name), 64)
            description = frontmatter.get("description")
            self.assertIsInstance(description, str)
            self.assertTrue(description.strip())
            self.assertLessEqual(len(description), 1024)
            self.assertTrue(frontmatter.get("license"))
            metadata = frontmatter.get("metadata")
            self.assertIsInstance(metadata, dict)
            self.assertTrue(metadata.get("owner"))
            self.assertTrue(metadata.get("version"))
            self.assertGreater(len(body.strip()), 100, msg="%s body is too short" % path)

    def test_reference_files_exist_and_are_linked(self):
        for skill_dir in self._skill_dirs():
            refs = skill_dir / "references"
            if not refs.is_dir():
                continue
            skill_text = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
            ref_files = sorted(p for p in refs.rglob("*.md"))
            self.assertTrue(ref_files, msg="empty references dir in %s" % skill_dir)
            for ref in ref_files:
                self.assertIn(ref.name, skill_text, msg="%s is not linked from SKILL.md" % ref)

    def test_enabled_skills_match_directories(self):
        config = parse_yaml(CONFIG_PATH.read_text(encoding="utf-8"))
        enabled = config["skills"]["enabled"]
        for name in enabled:
            self.assertTrue((BUSINESS_SKILLS_DIR / name / "SKILL.md").is_file())
        self.assertEqual(
            sorted(enabled),
            sorted(p.parent.name for p in BUSINESS_SKILLS_DIR.glob("*/SKILL.md")),
        )
        self.assertEqual(config["instructions"]["file"], "instructions.md")
        self.assertTrue((AGENT_DIR / config["instructions"]["file"]).is_file())
        knowledge = (AGENT_DIR / config["knowledge"]["bundle"]).resolve()
        self.assertEqual(knowledge, KNOWLEDGE_DIR.resolve())


if __name__ == "__main__":
    unittest.main()
