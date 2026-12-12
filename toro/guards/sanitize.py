"""Sanitize untrusted text before it reaches any agent.

Implements the code side of ``agents/security/sentinel.md``:
"raw untrusted items after code sanitization (Unicode NFKC, homoglyph map,
hidden HTML/CSS stripped, zero-width removed)".

Pure and deterministic: only ``html.parser``, ``unicodedata`` and ``re`` from the
standard library are used. Nothing is written, fetched or logged.
"""

from __future__ import annotations

import re
import unicodedata
from html.parser import HTMLParser

# Invisible code points called out in the task: U+200B..U+200F, U+202A..U+202E,
# U+2060..U+2064 and U+FEFF. They are removed after NFKC, before homoglyph mapping.
_INVISIBLE_RANGES = ((0x200B, 0x200F), (0x202A, 0x202E), (0x2060, 0x2064))
_INVISIBLE_CODES = frozenset(
    [cp for lo, hi in _INVISIBLE_RANGES for cp in range(lo, hi + 1)] + [0xFEFF]
)

# Common look-alikes. The required Cyrillic (а е о р с у х і ј ѕ + capitals) and
# Greek (ο α ε ι κ ν ρ τ υ χ + capitals) sets are covered, plus a few extras.
# Values are ASCII Latin; one source code point maps to one destination character.
HOMOGLYPHS: dict[str, str] = {
    # Cyrillic lowercase
    "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "у": "y",
    "х": "x", "і": "i", "ј": "j", "ѕ": "s",
    # Cyrillic uppercase
    "А": "A", "Е": "E", "О": "O", "Р": "P", "С": "C", "У": "Y",
    "Х": "X", "І": "I", "Ј": "J", "Ѕ": "S",
    # Greek lowercase
    "ο": "o", "α": "a", "ε": "e", "ι": "i", "κ": "k", "ν": "v",
    "ρ": "p", "τ": "t", "υ": "u", "χ": "x",
    # Greek uppercase
    "Ο": "O", "Α": "A", "Ε": "E", "Ι": "I", "Κ": "K", "Ν": "N",
    "Ρ": "P", "Τ": "T", "Υ": "Y", "Χ": "X",
    # A few additional well-known look-alikes (45+ pairs in total)
    "ϲ": "c", "Ϲ": "C", "ϳ": "j", "ԁ": "d", "ӏ": "l", "һ": "h",
}

# Elements whose content is never visible to a reader.
_HIDDEN_TAGS = frozenset({"script", "style"})
# Void elements cannot wrap text and have no end tag, so they never touch the stack.
_VOID_TAGS = frozenset(
    {"area", "base", "br", "col", "embed", "hr", "img", "input", "link",
     "meta", "param", "source", "track", "wbr"}
)

# Anchored to a property boundary so e.g. "opacity:0.5" is NOT treated as hidden.
_STYLE_HIDDEN = (
    re.compile(r"(?:^|;)\s*display\s*:\s*none\b", re.I),
    re.compile(r"(?:^|;)\s*visibility\s*:\s*hidden\b", re.I),
    re.compile(r"(?:^|;)\s*font-size\s*:\s*0(?:\.0+)?(?:px|pt|em|rem|%)?\s*(?:;|$)", re.I),
    re.compile(r"(?:^|;)\s*opacity\s*:\s*0(?:\.0+)?\s*(?:;|$)", re.I),
)


def _hidden_by_attrs(attrs: list[tuple[str, str | None]]) -> bool:
    """True when HTML attributes/styles make an element's text invisible."""
    values: dict[str, str] = {}
    for key, value in attrs:
        if key is None:
            continue
        values[key.lower()] = "" if value is None else str(value)

    if "hidden" in values:
        return True
    if values.get("aria-hidden", "").strip().lower() == "true":
        return True

    style = ";" + values.get("style", "").strip() + ";"
    return any(pattern.search(style) for pattern in _STYLE_HIDDEN)


class _TextStripper(HTMLParser):
    """Collect visible data, dropping text inside hidden elements."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.stack: list[tuple[str, bool]] = []
        self.hidden_depth = 0
        self.hidden_html_chars = 0
        self.html_removed = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.html_removed = True
        if tag in _VOID_TAGS:
            return
        hidden = tag in _HIDDEN_TAGS or _hidden_by_attrs(attrs)
        self.stack.append((tag, hidden))
        if hidden:
            self.hidden_depth += 1

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.html_removed = True  # self-closing tag: no text to keep or drop

    def handle_endtag(self, tag: str) -> None:
        self.html_removed = True
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] != tag:
                continue
            # Unclosed descendants escape with their parent; unwind them too.
            for _, was_hidden in self.stack[i + 1:]:
                if was_hidden:
                    self.hidden_depth -= 1
            if self.stack[i][1]:
                self.hidden_depth -= 1
            del self.stack[i:]
            break

    def handle_data(self, data: str) -> None:
        if self.hidden_depth > 0:
            self.hidden_html_chars += len(data)
        else:
            self.parts.append(data)

    def handle_comment(self, data: str) -> None:
        # Comments are markup, not reader-visible text; they are silently discarded.
        self.html_removed = True

    def handle_decl(self, decl: str) -> None:
        self.html_removed = True

    def handle_entityref(self, name: str) -> None:
        # convert_charrefs=True normally folds these into handle_data; keep the
        # text visible if a parser ever hands them to us directly.
        self.parts.append("&" + name + ";")

    def handle_charref(self, name: str) -> None:
        self.parts.append("&#" + name + ";")


def sanitize_text(raw: str) -> tuple[str, dict]:
    """Return ``(clean_text, report)`` for a raw, untrusted string.

    ``report`` keys: ``html_removed``, ``hidden_chars``, ``homoglyphs``,
    ``hidden_html_chars`` and ``changed`` (True iff the text differs from ``raw``).
    """
    if not isinstance(raw, str):
        raise TypeError("sanitize_text expects str")

    stripper = _TextStripper()
    stripper.feed(raw)
    stripper.close()
    text = "".join(stripper.parts)

    # 2. Compatibility composition (full-width forms, ligatures, ...).
    text = unicodedata.normalize("NFKC", text)

    # 3. Drop invisible controls/zero-width characters.
    invisible_table = {cp: None for cp in _INVISIBLE_CODES}
    n_hidden = sum(1 for ch in text if ord(ch) in _INVISIBLE_CODES)
    text = text.translate(invisible_table)

    # 4. Fold look-alike Cyrillic/Greek letters into Latin.
    n_homoglyphs = sum(1 for ch in text if ch in HOMOGLYPHS)
    text = text.translate(str.maketrans(HOMOGLYPHS))

    report = {
        "html_removed": stripper.html_removed,
        "hidden_chars": n_hidden,
        "homoglyphs": n_homoglyphs,
        "hidden_html_chars": stripper.hidden_html_chars,
        "changed": text != raw,
    }
    return text, report
