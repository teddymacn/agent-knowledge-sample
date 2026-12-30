"""Conformance checks for the OKF-style shared knowledge bundle and repo hygiene."""

import ast
import re
import sys
import unittest
from datetime import date
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

from support import APP_ROOT, KNOWLEDGE_DIR, REPO_ROOT, TODAY  # noqa: E402

from space_adventures.knowledge import (  # noqa: E402
    parse_timestamp,
    split_frontmatter,
    trust_tier,
)

RESERVED = {"index.md", "log.md", "README.md"}
LINK_RE = re.compile(r"\[[^\]]+\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
DATE_HEADING_RE = re.compile(r"^## (\d{4}-\d{2}-\d{2})$")
EXPECTED_CONCEPTS = {
    "destinations/lunar-lagoon.md",
    "destinations/titan-ice-caves.md",
    "destinations/europa-thermal-spa.md",
    "policies/booking-policy.md",
    "policies/safety-policy.md",
    "metrics/occupancy-rate.md",
    "runbooks/launch-delay.md",
}


def read_concept(path: Path):
    text = path.read_text(encoding="utf-8")
    frontmatter, body = split_frontmatter(text)
    return frontmatter, body


def iter_concepts():
    for path in sorted(KNOWLEDGE_DIR.rglob("*.md")):
        if path.name in RESERVED:
            continue
        text = path.read_text(encoding="utf-8")
        if not text.startswith("---"):
            continue
        frontmatter, body = split_frontmatter(text)
        if frontmatter.get("type"):
            yield path, frontmatter, body


def resolve_link(source: Path, target: str) -> Path:
    target = target.split("#", 1)[0]
    if target.startswith("/"):
        return (KNOWLEDGE_DIR / target.lstrip("/")).resolve()
    return (source.parent / target).resolve()


class KnowledgeConceptConformanceTests(unittest.TestCase):
    def test_concept_inventory(self):
        found = {str(path.relative_to(KNOWLEDGE_DIR)) for path, _fm, _body in iter_concepts()}
        self.assertEqual(found, EXPECTED_CONCEPTS)

    def test_every_concept_has_okf_metadata(self):
        for path, fm, body in iter_concepts():
            label = str(path.relative_to(KNOWLEDGE_DIR))
            with self.subTest(concept=label):
                self.assertTrue(fm.get("type"))
                self.assertTrue(str(fm.get("title", "")).strip())
                self.assertTrue(str(fm.get("description", "")).strip())
                self.assertIsInstance(fm.get("tags"), list)
                self.assertTrue(fm["tags"])
                generated = fm.get("generated")
                self.assertIsInstance(generated, dict)
                self.assertTrue(str(generated.get("by", "")).strip())
                generated_at = parse_timestamp(generated.get("at"), field_name="generated.at")
                verified = fm.get("verified")
                events = verified if isinstance(verified, list) else [verified]
                self.assertTrue(events)
                self.assertTrue(all(isinstance(e, dict) and e.get("by") and e.get("at") for e in events))
                self.assertEqual(trust_tier(fm), "human-reviewed")
                self.assertIn(fm.get("status"), ("draft", "stable", "deprecated"))
                self.assertEqual(fm["status"], "stable")
                stale_after = parse_timestamp(fm.get("stale_after"), field_name="stale_after")
                self.assertGreater(stale_after, generated_at)
                self.assertGreater(stale_after, parse_timestamp(TODAY, field_name="today"))
                sources = fm.get("sources")
                self.assertIsInstance(sources, list)
                self.assertTrue(sources)
                for source in sources:
                    self.assertIsInstance(source, dict)
                    self.assertTrue(str(source.get("resource", "")).strip())
                self.assertGreater(len(body.strip()), 100)

    def test_concept_types(self):
        types = {}
        for path, fm, _body in iter_concepts():
            types[str(path.relative_to(KNOWLEDGE_DIR))] = fm["type"]
        self.assertEqual(types["destinations/lunar-lagoon.md"], "Destination")
        self.assertEqual(types["destinations/titan-ice-caves.md"], "Destination")
        self.assertEqual(types["destinations/europa-thermal-spa.md"], "Destination")
        self.assertEqual(types["policies/booking-policy.md"], "Policy")
        self.assertEqual(types["policies/safety-policy.md"], "Policy")
        self.assertEqual(types["metrics/occupancy-rate.md"], "Metric")
        self.assertEqual(types["runbooks/launch-delay.md"], "Runbook")

    def test_policy_and_destination_extension_keys(self):
        booking, _ = read_concept(KNOWLEDGE_DIR / "policies" / "booking-policy.md")
        self.assertEqual(booking["x-space-booking-lead-days"], 7)
        self.assertEqual(booking["x-space-change-window-days"], 14)
        self.assertEqual(booking["x-space-supervisor-threshold-credits"], 5000)
        self.assertEqual(booking["x-space-max-party-size"], 4)
        self.assertEqual(booking["x-space-policy-version"], "2026.11")

        safety, _ = read_concept(KNOWLEDGE_DIR / "policies" / "safety-policy.md")
        self.assertEqual(safety["x-space-global-min-age"], 6)
        self.assertIs(safety["x-space-medical-clearance-required-for-flagged"], True)
        self.assertIs(safety["x-space-confirmation-required"], True)

        expected = {
            "lunar-lagoon.md": ("lunar-lagoon", 1200, 8, False),
            "titan-ice-caves.md": ("titan-ice-caves", 2400, 16, True),
            "europa-thermal-spa.md": ("europa-thermal-spa", 2400, 12, False),
        }
        for filename, (dest_id, price, min_age, medical) in expected.items():
            fm, _ = read_concept(KNOWLEDGE_DIR / "destinations" / filename)
            self.assertEqual(fm["x-space-destination-id"], dest_id)
            self.assertEqual(fm["x-space-destination-status"], "open")
            self.assertEqual(fm["x-space-base-price-credits"], price)
            self.assertEqual(fm["x-space-min-age"], min_age)
            self.assertIs(fm["x-space-medical-clearance-required"], medical)

    def test_all_internal_links_resolve(self):
        for path in sorted(KNOWLEDGE_DIR.rglob("*.md")):
            if path.name == "README.md":
                continue  # bundle README may link out to repository docs
            text = path.read_text(encoding="utf-8")
            for match in LINK_RE.finditer(text):
                target = match.group(1)
                if target.startswith(("http://", "https://", "mailto:", "#")):
                    continue
                resolved = resolve_link(path, target)
                self.assertTrue(
                    resolved.is_file(),
                    msg="broken link %r in %s" % (target, path.relative_to(KNOWLEDGE_DIR)),
                )
                self.assertTrue(str(resolved).startswith(str(KNOWLEDGE_DIR.resolve())))

    def test_source_paths_resolve(self):
        for path, fm, _body in iter_concepts():
            for source in fm["sources"]:
                resource = source["resource"]
                if resource.startswith(("http://", "https://")):
                    continue
                resolved = resolve_link(path, resource)
                self.assertTrue(
                    resolved.is_file(),
                    msg="missing source resource %r in %s" % (resource, path.name),
                )


class BundleFilesTests(unittest.TestCase):
    def test_index_metadata_and_coverage(self):
        text = (KNOWLEDGE_DIR / "index.md").read_text(encoding="utf-8")
        fm, body = split_frontmatter(text)
        self.assertEqual(fm["okf_version"], "0.3")
        self.assertTrue(str(fm.get("title", "")).strip())
        self.assertTrue(str(fm.get("description", "")).strip())
        self.assertTrue(fm.get("license"))
        listed = set()
        for match in LINK_RE.finditer(body):
            resolved = resolve_link(KNOWLEDGE_DIR / "index.md", match.group(1))
            self.assertTrue(resolved.is_file(), msg="index link is broken: %r" % match.group(1))
            listed.add(str(resolved.relative_to(KNOWLEDGE_DIR.resolve())))
        for concept in EXPECTED_CONCEPTS:
            self.assertIn(concept, listed, msg="%s is not listed in index.md" % concept)
        self.assertIn("README.md", listed)
        self.assertIn("log.md", listed)

    def test_log_has_no_frontmatter_and_descending_dates(self):
        text = (KNOWLEDGE_DIR / "log.md").read_text(encoding="utf-8")
        self.assertFalse(text.startswith("---"))
        dates = []
        for line in text.splitlines():
            match = DATE_HEADING_RE.match(line)
            if match:
                dates.append(date.fromisoformat(match.group(1)))
        self.assertGreaterEqual(len(dates), 2)
        self.assertEqual(dates, sorted(dates, reverse=True))

    def test_readme_documents_extension_keys_as_local_extension(self):
        readme = (KNOWLEDGE_DIR / "README.md").read_text(encoding="utf-8")
        self.assertIn("not part of OKF core", readme)
        self.assertIn("OKF", readme)
        keys = set()
        for _path, fm, _body in iter_concepts():
            for key in fm:
                if key.startswith("x-"):
                    keys.add(key)
        self.assertTrue(keys)
        for key in sorted(keys):
            self.assertIn(key, readme, msg="README does not document %s" % key)
        for required in ("Publishing lifecycle", "Owner", "stale_after", "generated", "verified"):
            self.assertIn(required, readme)


class RepositoryHygieneTests(unittest.TestCase):
    TEXT_SUFFIXES = {".md", ".py", ".yaml", ".yml", ".html", ".txt", ".json", ".toml", ".cfg", ".ini"}
    SKIP_DIRS = {".git", "__pycache__", ".venv", "node_modules"}

    def _text_files(self):
        for path in sorted(REPO_ROOT.rglob("*")):
            if not path.is_file():
                continue
            if any(part in self.SKIP_DIRS for part in path.parts):
                continue
            if path.suffix.lower() not in self.TEXT_SUFFIXES and path.name != ".gitignore":
                continue
            yield path

    def test_no_machine_paths_or_secret_like_strings(self):
        # Build the patterns from pieces so this test file does not itself
        # contain the literal strings it is guarding against.
        forbidden = [
            "/" + "Users/",
            "/" + "private/",
            "/" + "home/",
            "C:" + "\\",
            "gh" + "p_",
            "gh" + "o_",
            "sk" + "-",
            "AKIA" + "IOSFODNN7EXAMPLE",
            "BEGIN " + "PRIVATE KEY",
            "refund" + "-service",
            "refund" + "-knowledge",
            "refund" + "_service",
        ]
        for path in self._text_files():
            text = path.read_text(encoding="utf-8", errors="replace")
            for needle in forbidden:
                self.assertNotIn(
                    needle,
                    text,
                    msg="%s contains forbidden string %r" % (path.relative_to(REPO_ROOT), needle),
                )

    def test_source_package_uses_stdlib_only_and_no_network_modules(self):
        package_dir = APP_ROOT / "src" / "space_adventures"
        allowed = {
            "__future__",
            "dataclasses",
            "datetime",
            "pathlib",
            "re",
            "typing",
        }
        forbidden_modules = {"urllib", "socket", "http", "requests", "httpx", "openai", "anthropic"}
        for path in sorted(package_dir.glob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        root = alias.name.split(".")[0]
                        self.assertNotIn(root, forbidden_modules, msg="%s imports %s" % (path.name, alias.name))
                        self.assertIn(root, allowed, msg="%s imports unexpected module %s" % (path.name, alias.name))
                elif isinstance(node, ast.ImportFrom):
                    if node.level and node.level > 0:
                        continue  # relative import inside the package
                    root = (node.module or "").split(".")[0]
                    self.assertNotIn(root, forbidden_modules, msg="%s imports %s" % (path.name, node.module))
                    self.assertIn(root, allowed, msg="%s imports unexpected module %s" % (path.name, node.module))

    def test_required_docs_and_assets_exist(self):
        for relative in (
            "README.md",
            "LICENSE",
            ".gitignore",
            "docs/agent-knowledge-map.png",
            "docs/agent-knowledge-map.html",
            "docs/layers.md",
            "docs/okf.md",
            "docs/rag-vs-wiki.md",
            "space-adventures/AGENTS.md",
            "space-adventures/docs/architecture.md",
            "space-adventures/demo.py",
            "space-knowledge/README.md",
            "space-knowledge/index.md",
            "space-knowledge/log.md",
        ):
            self.assertTrue((REPO_ROOT / relative).is_file(), msg="missing required file: %s" % relative)


if __name__ == "__main__":
    unittest.main()
