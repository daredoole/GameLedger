"""The dashboard cards' text: every English key has German, Spanish and French, with the same values."""

from __future__ import annotations

import json
from pathlib import Path
import re

CARDS = Path(__file__).parents[1] / "custom_components/game_ledger/frontend/game-ledger-cards.js"
SOURCE = CARDS.read_text(encoding="utf-8")
TEXT = json.loads(SOURCE.split("/* translations */", 1)[1].split("/* end translations */", 1)[0])
LANGUAGES = ("de", "es", "fr")


def used_keys() -> set[str]:
    """Every English text the cards pass through t(), directly or from their tables."""
    keys = set(re.findall(r'\bt\("((?:[^"\\]|\\.)*)"', SOURCE))
    labels = re.search(r"const LABELS = \{(.*?)\};", SOURCE).group(1)  # type: ignore[union-attr]
    keys |= set(re.findall(r':\s*"([^"]+)"', labels))
    cards = re.search(r"const CARDS = \[(.*?)\n\];", SOURCE, re.S).group(1)  # type: ignore[union-attr]
    for name, description in re.findall(r'Card, "([^"]+)", "([^"]+)"\]', cards):
        keys |= {name, description}
    return {k.replace('\\"', '"') for k in keys}


def test_every_text_is_translated_with_the_same_values():
    keys = used_keys()
    assert len(keys) > 30
    assert set(TEXT) == set(LANGUAGES)
    for lang in LANGUAGES:
        assert set(TEXT[lang]) == keys, lang
        for english, text in TEXT[lang].items():
            assert (text.strip() and text != english) or english == "GameLedger", (lang, english)
            assert sorted(re.findall(r"\{\w+\}", text)) == sorted(re.findall(r"\{\w+\}", english)), (lang, english)
