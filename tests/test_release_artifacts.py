import json
from pathlib import Path
from zipfile import ZipFile

import pytest

from tools.verify_release import COMPONENT, PANEL, tagged_files, verify

TAG = "v1.2.3"


@pytest.fixture
def download(tmp_path: Path) -> tuple[dict[str, bytes], Path, Path]:
    files = {
        COMPONENT + "manifest.json": b'{"version":"1.2.3"}',
        COMPONENT + PANEL: b"panel",
        "tools/site/index.html": b"home",
        "tools/site/demo/index.html": b"demo",
    }
    (tmp_path / "demo").mkdir()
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


@pytest.mark.parametrize("name", ["index.html", "demo/index.html", "demo/game-ledger-panel.js"])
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
