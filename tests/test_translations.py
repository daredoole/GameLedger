"""Every translation carries the same keys, placeholders and code spans as strings.json."""

from __future__ import annotations

import json
from pathlib import Path
import re

import pytest

ROOT = Path(__file__).parent.parent / "custom_components" / "game_ledger"
STRINGS = json.loads((ROOT / "strings.json").read_text(encoding="utf-8"))
LANGUAGES = sorted(p.stem for p in (ROOT / "translations").glob("*.json"))


def flat(tree: dict, prefix: str = "") -> dict[str, str]:
    out: dict[str, str] = {}
    for key, value in tree.items():
        path = f"{prefix}.{key}" if prefix else key
        if isinstance(value, dict):
            out.update(flat(value, path))
        else:
            out[path] = value
    return out


def test_english_matches_strings():
    assert json.loads((ROOT / "translations" / "en.json").read_text(encoding="utf-8")) == STRINGS


def test_languages_present():
    assert {"de", "en", "es", "fr"} <= set(LANGUAGES)


@pytest.mark.parametrize("lang", LANGUAGES)
def test_translation_parity(lang):
    source = flat(STRINGS)
    target = flat(json.loads((ROOT / "translations" / f"{lang}.json").read_text(encoding="utf-8")))
    assert set(target) == set(source)
    for key, text in source.items():
        assert target[key].strip(), key
        for pattern in (r"\{[a-z_]+\}", r"`[^`]+`"):
            assert sorted(re.findall(pattern, target[key])) == sorted(re.findall(pattern, text)), (lang, key)
