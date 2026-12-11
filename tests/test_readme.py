"""The README keeps up with the code: every action, event, entity, option, blueprint, image and language."""

from __future__ import annotations

import json
from pathlib import Path
import re
import tomllib

import pytest
import yaml

from custom_components.game_ledger.const import SOURCE_NAMES, VERSION

ROOT = Path(__file__).parents[1]
COMPONENT = ROOT / "custom_components" / "game_ledger"
README = (ROOT / "README.md").read_text(encoding="utf-8")
STRINGS = json.loads((COMPONENT / "strings.json").read_text(encoding="utf-8"))
SERVICES = yaml.safe_load((COMPONENT / "services.yaml").read_text(encoding="utf-8"))
BLUEPRINTS = sorted((ROOT / "blueprints" / "automation" / "game_ledger").glob("*.yaml"))
FILES = {"db", "yaml", "zip", "json"}  # game_ledger.db and the like are file names, not actions


def section(title: str) -> str:
    """The text of one `## title` section, up to the next one at the same level."""
    match = re.search(rf"^## {re.escape(title)}\n(.*?)(?=^## |\Z)", README, re.M | re.S)
    assert match, f"no ## {title} section"
    return match.group(1)


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


@pytest.mark.parametrize("service", sorted(SERVICES))
def test_every_action_is_in_the_actions_table(service):
    assert re.search(rf"^\| `game_ledger\.{service}` \|", README, re.M), f"add game_ledger.{service} to Actions"


def test_no_action_is_named_that_does_not_exist():
    named = set(re.findall(r"`game_ledger\.([a-z_]+)`", README)) - FILES
    assert named <= set(SERVICES), f"the README names actions that do not exist: {sorted(named - set(SERVICES))}"


EVENTS = sorted({*STRINGS["device_automation"]["trigger_type"], "household_report"})


@pytest.mark.parametrize("event", EVENTS)
def test_every_event_is_in_the_events_table(event):
    table = section("Events and automation triggers")
    assert re.search(rf"^\| `game_ledger_{event}` \|", table, re.M), f"add game_ledger_{event} to the events table"


def test_no_event_is_named_that_does_not_exist():
    named = set(re.findall(r"\bgame_ledger_([a-z_]+)\b", README))
    assert named <= set(EVENTS), f"the README names events that do not exist: {sorted(named - set(EVENTS))}"


ENTITIES = sorted(
    (platform, value["name"])
    for platform, keys in STRINGS["entity"].items()
    for value in keys.values()
    if "name" in value
)


@pytest.mark.parametrize(("platform", "name"), ENTITIES)
def test_every_entity_is_in_the_entities_table(platform, name):
    table = section("Entities")
    assert re.search(rf"`{platform}\.\w*{slug(name)}`", table), f"add {platform} “{name}” to Entities"


OPTIONS = sorted(STRINGS["options"]["step"]["init"]["data"].values())


@pytest.mark.parametrize("option", OPTIONS)
def test_every_option_is_explained(option):
    assert f"**{option}**" in section("Options"), f"explain **{option}** under Options"


@pytest.mark.parametrize("blueprint", BLUEPRINTS, ids=lambda p: p.stem)
def test_every_blueprint_has_an_import_button_and_a_description(blueprint):
    name = yaml.safe_load(
        re.sub(r"!input \S+", "x", blueprint.read_text(encoding="utf-8"))  # plain YAML: no custom tags
    )["blueprint"]["name"]
    assert f"%2Fblueprints%2Fautomation%2Fgame_ledger%2F{blueprint.name})" in README, f"add an import button for {name}"
    assert f"**{name}**" in README, f"describe **{name}**"


def test_every_image_exists():
    for path in re.findall(r"(?:src=\"|srcset=\"|\]\()((?:docs|tools)/[^\")\s]+)", README):
        assert (ROOT / path).is_file(), f"{path} is missing"


def test_every_screenshot_is_shown():
    shown = set(re.findall(r"docs/images/[\w.-]+", README))
    for image in (ROOT / "docs" / "images").glob("*.webp"):
        assert f"docs/images/{image.name}" in shown, f"{image.name} is not in the README; remove it or show it"


def test_every_yaml_example_is_valid():
    blocks = re.findall(r"```yaml\n(.*?)```", README, re.S)
    assert blocks
    for block in blocks:
        assert isinstance(yaml.safe_load(block), (dict, list))


@pytest.mark.parametrize("source", sorted(SOURCE_NAMES.values()))
def test_every_source_is_described(source):
    assert source in section("What you get") or source in README, f"describe {source}"


LANGUAGES = {"de": "German", "en": "English", "es": "Spanish", "fr": "French"}


def test_every_language_is_listed():
    text = section("Languages")
    for file in (COMPONENT / "translations").glob("*.json"):
        language = LANGUAGES[file.stem]  # a new translation needs its name here, and in the README
        assert language in text, f"list {language} under Languages"


def test_the_versions_agree():
    manifest = json.loads((COMPONENT / "manifest.json").read_text(encoding="utf-8"))["version"]
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    assert manifest == project == VERSION


def test_the_changelog_has_the_version():
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert re.search(rf"^## \[{re.escape(VERSION)}\] - \d{{4}}-\d{{2}}-\d{{2}}$", changelog, re.M)
    assert changelog.index("## [Unreleased]") < changelog.index(f"## [{VERSION}]")
