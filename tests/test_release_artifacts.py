import json
from pathlib import Path
from zipfile import ZipFile

import pytest

from tools.verify_release import COMPONENT, PANEL, git, tagged_files, verify

TAG = "v1.2.3"


@pytest.fixture
def download(tmp_path: Path) -> tuple[dict[str, bytes], Path, Path]:
    files = {
        COMPONENT + "manifest.json": b'{"version":"1.2.3"}',
        COMPONENT + PANEL: b"panel",
        "tools/site/index.html": b"home",
        "tools/site/demo/index.html": b"demo",
        "tools/site/wrapped/index.html": b"recap",
        "tools/site/wrapped/card.js": b"art",
    }
    (tmp_path / "demo").mkdir()
    (tmp_path / "wrapped").mkdir()
    (tmp_path / "demo/demo.json").write_text(
        json.dumps({"games": [1], "recent": list(range(60)), "history": list(range(61))})
    )
    (tmp_path / "demo/game-ledger-panel.js").write_bytes(files[COMPONENT + PANEL])
    archive = tmp_path / "game_ledger.zip"
    with ZipFile(archive, "w") as package:
        package.mkdir("frontend/")
        for name, data in files.items():
            if name.startswith(COMPONENT):
                package.writestr(name.removeprefix(COMPONENT), data)
            else:
                (tmp_path / name.removeprefix("tools/site/")).write_bytes(data)
    return files, archive, tmp_path


def test_release_files(download):
    verify(TAG, *download)


def test_release_before_wrapped_viewer(download):
    files, archive, site = download
    earlier = {path: body for path, body in files.items() if not path.startswith("tools/site/wrapped/")}
    verify(TAG, earlier, archive, site)


def test_tag_validation(download):
    with pytest.raises(ValueError, match="release tag"):
        tagged_files("--help")
    with pytest.raises(ValueError, match="Manifest version"):
        verify("v1.2.4", *download)


@pytest.mark.parametrize("name", ["../escape", "/absolute/file", "C:/file", "..\\file", "extra.py", PANEL])
def test_extra_zip_entry(download, name):
    with ZipFile(download[1], "a") as package:
        if name == PANEL:
            with pytest.warns(UserWarning, match="Duplicate"):
                package.writestr(name, b"panel")
        else:
            package.writestr(name, b"extra")
    with pytest.raises(ValueError, match="ZIP"):
        verify(TAG, *download)


def test_incomplete_zip(download):
    download[0][COMPONENT + "new.py"] = b"code"
    with pytest.raises(ValueError, match="Missing ZIP"):
        verify(TAG, *download)


def test_wrong_bundle(download):
    download[0][COMPONENT + PANEL] = b"other"
    with pytest.raises(ValueError, match="ZIP content"):
        verify(TAG, *download)


@pytest.mark.parametrize(
    "name", ["index.html", "demo/index.html", "demo/game-ledger-panel.js", "wrapped/index.html", "wrapped/card.js"]
)
def test_stale_pages(download, name):
    (download[2] / name).write_bytes(b"stale")
    with pytest.raises(ValueError, match="Published"):
        verify(TAG, *download)


def test_old_demo(download):
    (download[2] / "demo/demo.json").write_text('{"games": [1], "recent": []}')
    with pytest.raises(ValueError, match="Demo needs"):
        verify(TAG, *download)


def test_mismatched_history(download):
    path = download[2] / "demo/demo.json"
    data = json.loads(path.read_bytes())
    data["recent"].reverse()
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="Demo needs"):
        verify(TAG, *download)


@pytest.fixture
def repository(download, monkeypatch):
    files, _, site = download
    root = site / "repo"
    root.mkdir()
    monkeypatch.setattr("tools.verify_release.ROOT", root)
    git("init", "-q")
    git("config", "tag.gpgSign", "false")
    for path, data in files.items():
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    def commit(path, data):
        (root / path).write_bytes(data)
        git("add", ".")
        git("-c", "user.name=Test", "-c", "user.email=test@example.org", "commit", "--no-gpg-sign", "-qm", "test")
        return git("rev-parse", "HEAD").decode().strip()

    image = root / "docs/images/demo/cover-00.webp"
    image.parent.mkdir(parents=True)
    image.write_bytes(b"cover")
    before = commit("README.md", b"before")
    commit("README.md", b"release")
    git("tag", TAG)
    return before, commit


def test_deployed_landing_page(download, repository):
    _, archive, site = download
    before, commit = repository
    deployed = commit("tools/site/index.html", b"Marketplace")
    (site / "index.html").write_bytes(b"Marketplace")
    with pytest.raises(ValueError, match=r"Published index\.html"):
        verify(TAG, tagged_files(TAG), archive, site)
    with pytest.raises(ValueError, match="full commit SHA"):
        tagged_files(TAG, "--help")
    with pytest.raises(ValueError, match="descend"):
        tagged_files(TAG, before)
    files = tagged_files(TAG, deployed)
    verify(TAG, files, archive, site)
    (site / "index.html").write_bytes(b"stale")
    with pytest.raises(ValueError, match=r"Published index\.html"):
        verify(TAG, files, archive, site)


@pytest.mark.parametrize(
    "path", [COMPONENT + PANEL, COMPONENT + "new.py", "tools/site/demo/index.html", "tools/demo.py"]
)
def test_landing_commit_cannot_replace_release_or_demo(repository, path):
    _, commit = repository
    deployed = commit(path, b"unreleased")
    with pytest.raises(ValueError, match="integration or demo sources changed"):
        tagged_files(TAG, deployed)


def test_landing_commit_cannot_drop_a_demo_cover(repository):
    _, commit = repository
    git("rm", "docs/images/demo/cover-00.webp")
    deployed = commit("tools/site/index.html", b"Marketplace")
    with pytest.raises(ValueError, match="integration or demo sources changed"):
        tagged_files(TAG, deployed)
