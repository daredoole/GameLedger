"""Compare a HACS download and a deployed demo against the same Git tag, without extracting the ZIP."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
from zipfile import BadZipFile, ZipFile

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = "custom_components/game_ledger/"
PANEL = "frontend/game-ledger-panel.js"


def tagged_files(tag: str) -> dict[str, bytes]:
    if not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", tag):
        raise ValueError("Expected a release tag like v0.16.0")

    def git(*args: str) -> bytes:
        return subprocess.check_output(["git", *args], cwd=ROOT)

    ref = git("rev-parse", "--verify", f"refs/tags/{tag}^{{commit}}").decode().strip()
    names = git("ls-tree", "-r", "--name-only", "-z", ref, "--", COMPONENT, "tools/site")
    return {name: git("show", f"{ref}:{name}") for name in names.decode().split("\0") if name}


def verify(tag: str, files: dict[str, bytes], archive: Path, site: Path) -> None:
    expected = {name.removeprefix(COMPONENT): data for name, data in files.items() if name.startswith(COMPONENT)}
    if "v" + json.loads(expected["manifest.json"])["version"] != tag:
        raise ValueError("Manifest version differs from the tag")
    with ZipFile(archive) as package:
        seen = set()
        for entry in package.infolist():
            name = entry.filename
            if name.startswith("/") or ".." in name.split("/") or "\\" in name or ":" in name or name in seen:
                raise ValueError(f"Unsafe or duplicate ZIP entry {name!r}")
            seen.add(name)
            if entry.is_dir():
                continue
            if name not in expected:
                raise ValueError(f"Unexpected ZIP file {name!r}")
            data = expected.pop(name)
            if entry.file_size != len(data) or package.read(entry) != data:
                raise ValueError(f"ZIP content differs for {name!r}")
        if expected:
            raise ValueError(f"Missing ZIP files {sorted(expected)}")
    for path, source in {
        "index.html": "tools/site/index.html",
        "demo/index.html": "tools/site/demo/index.html",
        "demo/game-ledger-panel.js": COMPONENT + PANEL,
    }.items():
        if (site / path).read_bytes() != files[source]:
            raise ValueError(f"Published {path} differs from {tag}")
    demo = json.loads((site / "demo/demo.json").read_bytes())
    if (
        not isinstance(demo, dict)
        or not all(isinstance(demo.get(key), list) for key in ("games", "history", "recent"))
        or not demo["games"]
        or len(demo["history"]) <= 60
        or demo["recent"] != demo["history"][:60]
    ):
        raise ValueError("Demo needs games, 60 recent unlocks and a longer achievement history")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tag")
    parser.add_argument("archive", type=Path)
    parser.add_argument("site", type=Path, help="Local copy of the published landing page and demo")
    args = parser.parse_args()
    try:
        verify(args.tag, tagged_files(args.tag), args.archive, args.site)
    except (OSError, KeyError, TypeError, ValueError, BadZipFile, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))
    print(f"HACS ZIP and Pages match {args.tag}. ZIP SHA-256 {sha256(args.archive.read_bytes()).hexdigest()}")


if __name__ == "__main__":
    main()
