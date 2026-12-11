"""The Games page's text: every English key has German, Spanish and French, with the same values."""

from __future__ import annotations

import json
from pathlib import Path
import re

ROOT = Path(__file__).parents[1]
PAGE = (ROOT / "tools" / "panel.html").read_text(encoding="utf-8")
TEXT = json.loads((ROOT / "tools" / "panel-text.json").read_text(encoding="utf-8"))
LANGUAGES = ("de", "es", "fr")
LIT = r"'((?:[^'\\]|\\.)*)'|\"((?:[^\"\\]|\\.)*)\""
# Names and symbols that read the same in every language.
SAME = {
    "GameLedger", "Steam", "Xbox", "PlayStation", "Epic", "Switch", "GOG", "Retro", "PC", "Ctrl K", "Buy Me a Coffee",
    "GitHub Sponsors", "Wrapped", "GameLedger Wrapped", "Auto", "Slate", "Synthwave", "OLED black", "Ember", "Midnight",
}  # fmt: skip


def unescape(s: str) -> str:
    return s.replace("\\'", "'").replace('\\"', '"').replace("\\\\", "\\")


def markup_keys() -> set[str]:
    """Text and labels in the page's fixed markup, which applyLanguage translates when the page starts."""
    body = PAGE.split("<body>", 1)[1].split("<script>", 1)[0]
    body = re.sub(r"<(svg|kbd)\b.*?</\1>", "", body, flags=re.S)
    keys = {t.strip() for t in re.findall(r">([^<>]+)<", body)}
    keys |= set(re.findall(r'(?:aria-label|title|placeholder)="([^"]+)"', body))
    return {k for k in keys if re.search(r"[A-Za-z]{2}", k)}


def script_keys() -> set[str]:
    """Every literal the script passes to tx() or tn(), or marks with N() for translating where it is shown."""
    script = PAGE.split("<script>", 1)[1]
    keys = set()
    for m in re.finditer(r"\b(?:tx|N)\((?:" + LIT + ")", script):
        keys.add(m.group(1) if m.group(1) is not None else m.group(2))
    for m in re.finditer(r"\btx\([^()?]*?\?(?:" + LIT + "):(?:" + LIT + ")", script):
        keys |= {g for g in m.groups() if g is not None}
    for m in re.finditer(r"\btn\([^'\"]*?,(?:" + LIT + "),(?:" + LIT + ")", script):
        keys |= {g for g in m.groups() if g is not None}
    return {unescape(k) for k in keys}


def all_keys() -> set[str]:
    return {k for k in markup_keys() | script_keys() if re.search(r"[A-Za-z]", k)}


def test_every_text_is_translated_with_the_same_values():
    keys = all_keys()
    assert len(keys) > 400
    assert set(TEXT) == set(LANGUAGES)
    for lang in LANGUAGES:
        missing = sorted(keys - SAME - set(TEXT[lang]))
        assert not missing, (lang, missing[:20])
        for english, text in TEXT[lang].items():
            assert text.strip(), (lang, english)
            assert sorted(re.findall(r"\{\w+\}", text)) == sorted(re.findall(r"\{\w+\}", english)), (lang, english)


def test_no_text_is_left_over():
    keys = all_keys()
    for lang in LANGUAGES:
        assert sorted(set(TEXT[lang]) - keys) == [], lang
