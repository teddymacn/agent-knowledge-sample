"""A tiny, dependency-free parser for the YAML subset used in this sample.

The sample must run on the Python standard library alone, so this module
parses the small, predictable subset of YAML that OKF frontmatter and the
runtime config use:

* block mappings (``key: value`` and nested blocks)
* block sequences (``- item``, including ``- key: value`` mappings)
* flow mappings (``{a: 1, b: two}``) and flow sequences (``[a, b]``)
* quoted strings, integers, floats, booleans, null, and plain strings
* ``#`` comments

It deliberately does not implement anchors, aliases, multi-document streams,
block scalars, or custom tags. Unsupported input raises ``YamlError`` rather
than being guessed at.
"""

from __future__ import annotations

import re
from typing import Any, List, Optional, Tuple

__all__ = ["YamlError", "parse_yaml"]


class YamlError(ValueError):
    """Raised when text is outside the supported YAML subset or malformed."""


_INT_RE = re.compile(r"^[+-]?[0-9]+$")
_FLOAT_RE = re.compile(r"^[+-]?(?:[0-9]+\.[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?$")
_KEY_VALUE_RE = re.compile(r"^[^:#\[\]{},]+$")


def _strip_comment(line: str) -> str:
    """Remove a trailing ``#`` comment that is outside quotes."""
    quote: Optional[str] = None
    i = 0
    while i < len(line):
        ch = line[i]
        if quote == '"':
            if ch == "\\":
                i += 2
                continue
            if ch == '"':
                quote = None
        elif quote == "'":
            if ch == "'":
                if i + 1 < len(line) and line[i + 1] == "'":
                    i += 2
                    continue
                quote = None
        else:
            if ch in ('"', "'"):
                quote = ch
            elif ch == "#" and (i == 0 or line[i - 1] in " \t"):
                return line[:i]
        i += 1
    return line


def _unescape_double(text: str) -> str:
    out: List[str] = []
    i = 0
    escapes = {"n": "\n", "t": "\t", '"': '"', "\\": "\\", "/": "/", "r": "\r"}
    while i < len(text):
        ch = text[i]
        if ch == "\\" and i + 1 < len(text):
            nxt = text[i + 1]
            if nxt not in escapes:
                raise YamlError("unsupported escape sequence: \\%s" % nxt)
            out.append(escapes[nxt])
            i += 2
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def _parse_scalar(text: str) -> Any:
    text = text.strip()
    if text == "":
        return None
    if len(text) >= 2 and text[0] == '"' and text[-1] == '"':
        return _unescape_double(text[1:-1])
    if len(text) >= 2 and text[0] == "'" and text[-1] == "'":
        return text[1:-1].replace("''", "'")
    lowered = text.lower()
    if lowered in ("null", "~"):
        return None
    if lowered == "true":
        return True
    if lowered == "false":
        return False
    if _INT_RE.match(text):
        return int(text)
    if _FLOAT_RE.match(text):
        return float(text)
    if text[0] in ("&", "*", "!", "|", ">"):
        raise YamlError("unsupported YAML construct: %r" % text)
    return text


class _FlowParser:
    """Recursive-descent parser for one flow value (mapping or sequence)."""

    def __init__(self, text: str) -> None:
        self.text = text
        self.pos = 0

    def parse(self) -> Any:
        value = self._value()
        self._skip_ws()
        if self.pos != len(self.text):
            raise YamlError("unexpected trailing characters in flow value: %r" % self.text)
        return value

    def _skip_ws(self) -> None:
        while self.pos < len(self.text) and self.text[self.pos] in " \t":
            self.pos += 1

    def _peek(self) -> str:
        return self.text[self.pos] if self.pos < len(self.text) else ""

    def _value(self) -> Any:
        self._skip_ws()
        ch = self._peek()
        if ch == "{":
            return self._mapping()
        if ch == "[":
            return self._sequence()
        if ch in ('"', "'"):
            return self._quoted()
        return self._plain(stop_chars=",}]")

    def _quoted(self) -> str:
        quote = self.text[self.pos]
        start = self.pos
        self.pos += 1
        while self.pos < len(self.text):
            ch = self.text[self.pos]
            if quote == '"':
                if ch == "\\":
                    self.pos += 2
                    continue
                if ch == '"':
                    self.pos += 1
                    raw = self.text[start + 1 : self.pos - 1]
                    return _unescape_double(raw)
            else:
                if ch == "'":
                    if self.pos + 1 < len(self.text) and self.text[self.pos + 1] == "'":
                        self.pos += 2
                        continue
                    self.pos += 1
                    raw = self.text[start + 1 : self.pos - 1]
                    return raw.replace("''", "'")
            self.pos += 1
        raise YamlError("unterminated quoted string in flow value")

    def _plain(self, stop_chars: str) -> Any:
        start = self.pos
        while self.pos < len(self.text) and self.text[self.pos] not in stop_chars:
            self.pos += 1
        raw = self.text[start : self.pos].strip()
        if raw == "":
            raise YamlError("missing value in flow collection: %r" % self.text)
        return _parse_scalar(raw)

    def _mapping(self) -> dict:
        assert self._peek() == "{"
        self.pos += 1
        result: dict = {}
        self._skip_ws()
        if self._peek() == "}":
            self.pos += 1
            return result
        while True:
            self._skip_ws()
            if self._peek() in ('"', "'"):
                key = self._quoted()
            else:
                key = self._plain(stop_chars=":")
            key = str(key)
            self._skip_ws()
            if self._peek() != ":":
                raise YamlError("expected ':' after key %r in flow mapping" % key)
            self.pos += 1
            value = self._value()
            if key in result:
                raise YamlError("duplicate key in flow mapping: %r" % key)
            result[key] = value
            self._skip_ws()
            ch = self._peek()
            if ch == ",":
                self.pos += 1
                self._skip_ws()
                if self._peek() == "}":
                    raise YamlError("trailing comma in flow mapping")
                continue
            if ch == "}":
                self.pos += 1
                return result
            raise YamlError("expected ',' or '}' in flow mapping: %r" % self.text)

    def _sequence(self) -> list:
        assert self._peek() == "["
        self.pos += 1
        result: list = []
        self._skip_ws()
        if self._peek() == "]":
            self.pos += 1
            return result
        while True:
            result.append(self._value())
            self._skip_ws()
            ch = self._peek()
            if ch == ",":
                self.pos += 1
                self._skip_ws()
                if self._peek() == "]":
                    raise YamlError("trailing comma in flow sequence")
                continue
            if ch == "]":
                self.pos += 1
                return result
            raise YamlError("expected ',' or ']' in flow sequence: %r" % self.text)


def _parse_value(text: str) -> Any:
    text = text.strip()
    if text.startswith("{") or text.startswith("[") or text.startswith('"') or text.startswith("'"):
        return _FlowParser(text).parse()
    return _parse_scalar(text)


def _split_key_value(text: str) -> Optional[Tuple[str, str]]:
    """Split ``key: value`` at the first colon outside quotes/brackets."""
    quote: Optional[str] = None
    depth = 0
    i = 0
    while i < len(text):
        ch = text[i]
        if quote == '"':
            if ch == "\\":
                i += 2
                continue
            if ch == '"':
                quote = None
        elif quote == "'":
            if ch == "'":
                if i + 1 < len(text) and text[i + 1] == "'":
                    i += 2
                    continue
                quote = None
        else:
            if ch in ('"', "'"):
                quote = ch
            elif ch in "[{":
                depth += 1
            elif ch in "]}":
                depth -= 1
            elif ch == ":" and depth == 0:
                after = text[i + 1 :]
                if after == "" or after[0] in " \t":
                    key = text[:i].strip()
                    if key == "":
                        raise YamlError("empty mapping key")
                    return key, after.strip()
        i += 1
    return None


def _is_sequence_line(text: str) -> bool:
    return text == "-" or text.startswith("- ")


def _parse_key(key_text: str) -> str:
    if key_text.startswith('"') or key_text.startswith("'"):
        value = _FlowParser(key_text).parse()
        if not isinstance(value, str):
            raise YamlError("mapping key must be a string: %r" % key_text)
        return value
    if not _KEY_VALUE_RE.match(key_text):
        raise YamlError("unsupported mapping key: %r" % key_text)
    return key_text


class _LineParser:
    def __init__(self, lines: List[Tuple[int, str]]) -> None:
        self.lines = lines

    def parse_block(self, index: int, indent: int) -> Tuple[Any, int]:
        if index >= len(self.lines):
            return None, index
        line_indent, text = self.lines[index]
        if line_indent != indent:
            raise YamlError("unexpected indentation at line %r" % text)
        if _is_sequence_line(text):
            return self._parse_sequence(index, indent)
        return self._parse_mapping(index, indent)

    def _parse_mapping(self, index: int, indent: int) -> Tuple[dict, int]:
        result: dict = {}
        while index < len(self.lines):
            line_indent, text = self.lines[index]
            if line_indent < indent:
                break
            if line_indent > indent:
                raise YamlError("unexpected indentation near %r" % text)
            if _is_sequence_line(text):
                break
            pair = _split_key_value(text)
            if pair is None:
                raise YamlError("expected 'key: value' near %r" % text)
            key_text, rest = pair
            key = _parse_key(key_text)
            if key in result:
                raise YamlError("duplicate key: %r" % key)
            index += 1
            if rest == "":
                if index < len(self.lines) and self.lines[index][0] > indent:
                    value, index = self.parse_block(index, self.lines[index][0])
                else:
                    value = None
            else:
                value = _parse_value(rest)
                if index < len(self.lines) and self.lines[index][0] > indent:
                    raise YamlError("unexpected indented block after value for %r" % key)
            result[key] = value
        return result, index

    def _parse_sequence(self, index: int, indent: int) -> Tuple[list, int]:
        result: list = []
        while index < len(self.lines):
            line_indent, text = self.lines[index]
            if line_indent < indent:
                break
            if line_indent > indent:
                raise YamlError("unexpected indentation near %r" % text)
            if not _is_sequence_line(text):
                break
            rest = text[1:].strip()
            index += 1
            if rest == "":
                if index < len(self.lines) and self.lines[index][0] > indent:
                    value, index = self.parse_block(index, self.lines[index][0])
                else:
                    value = None
                result.append(value)
                continue
            # Collect lines that belong to this sequence item.
            end = index
            while end < len(self.lines) and self.lines[end][0] > indent:
                end += 1
            if _is_sequence_line(rest) or _split_key_value(rest) is None:
                if end != index:
                    raise YamlError("unexpected indented block after sequence item %r" % rest)
                result.append(_parse_value(rest))
                continue
            # Mapping item: the first key sits on the dash line, so it is
            # treated as if it were indented two spaces past the dash.
            item_indent = indent + 2
            normalized: List[Tuple[int, str]] = [(item_indent, rest)]
            for sub_indent, sub_text in self.lines[index:end]:
                if sub_indent < item_indent:
                    raise YamlError("mis-indented sequence item near %r" % sub_text)
                normalized.append((sub_indent, sub_text))
            sub_parser = _LineParser(normalized)
            value, consumed = sub_parser.parse_block(0, item_indent)
            if consumed != len(normalized):
                raise YamlError("could not parse full sequence item near %r" % rest)
            result.append(value)
            index = end
        return result, index


def parse_yaml(text: str) -> Any:
    """Parse a YAML document in the supported subset.

    Returns plain Python objects (dict, list, str, int, float, bool, None).
    """
    if not isinstance(text, str):
        raise YamlError("YAML input must be text")
    lines: List[Tuple[int, str]] = []
    for raw in text.splitlines():
        leading = raw[: len(raw) - len(raw.lstrip(" \t"))]
        if "\t" in leading:
            raise YamlError("tabs are not supported for indentation")
        cleaned = _strip_comment(raw).rstrip()
        if cleaned.strip() == "":
            continue
        if cleaned.strip() in ("---", "..."):
            raise YamlError("document markers are not supported inside a YAML block")
        indent = len(cleaned) - len(cleaned.lstrip(" "))
        lines.append((indent, cleaned.strip()))
    if not lines:
        return {}
    if lines[0][0] != 0:
        raise YamlError("top-level YAML must start at column zero")
    parser = _LineParser(lines)
    value, index = parser.parse_block(0, 0)
    if index != len(lines):
        raise YamlError("unexpected content near %r" % lines[index][1])
    return value
