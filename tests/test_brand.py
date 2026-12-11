"""The integration's own brand images, which Home Assistant (2026.3+) and the Marketplace show for GameLedger.

They follow the rules of github.com/home-assistant/brands: PNG, the right sizes, and trimmed to the artwork.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image
import pytest

BRAND = Path(__file__).parents[1] / "custom_components" / "game_ledger" / "brand"
ICONS = {"icon.png": 256, "icon@2x.png": 512}
LOGOS = {"logo.png": 128, "logo@2x.png": 256, "dark_logo.png": 128, "dark_logo@2x.png": 256}


def test_only_known_images() -> None:
    assert sorted(path.name for path in BRAND.iterdir()) == sorted({**ICONS, **LOGOS})


@pytest.mark.parametrize(("name", "size"), ICONS.items())
def test_icons_are_square(name: str, size: int) -> None:
    with Image.open(BRAND / name) as image:
        assert image.format == "PNG"
        assert image.size == (size, size)


@pytest.mark.parametrize(("name", "short_side"), LOGOS.items())
def test_logos_are_landscape(name: str, short_side: int) -> None:
    with Image.open(BRAND / name) as image:
        assert image.format == "PNG"
        assert image.height == short_side
        assert image.width > image.height


@pytest.mark.parametrize("name", [*ICONS, *LOGOS])
def test_trimmed(name: str) -> None:
    """The artwork reaches the edges: on both sides of its long axis for a square icon, on all four for a logo."""
    with Image.open(BRAND / name) as image:
        box = image.convert("RGBA").getchannel("A").getbbox()
        assert box is not None
        left, top, right, bottom = box
        width, height = image.size
        assert (left, right) == (0, width) or (top, bottom) == (0, height)
        if name in LOGOS:
            assert box == (0, 0, width, height)
