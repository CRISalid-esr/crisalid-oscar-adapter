"""`open_document` stays under the document root, read-only (AD-26, E02-REQ-04, INV-2)."""

import os
from pathlib import Path

import pytest

from coa.oscar import DocumentPathError, OscarSettings, open_document


@pytest.fixture
def root(tmp_path: Path) -> Path:
    root = tmp_path / "documents"
    (root / "2026").mkdir(parents=True)
    (root / "2026" / "a.pdf").write_bytes(b"%PDF-synthetic")
    (tmp_path / "outside.txt").write_bytes(b"secret")
    return root


def _settings(root: Path) -> OscarSettings:
    return OscarSettings(oscar_database_url="postgresql+psycopg://unused", oscar_document_root=root)


def test_opens_a_file_under_the_root_in_rb(root: Path) -> None:
    with open_document("2026/a.pdf", _settings(root)) as handle:
        assert handle.mode == "rb"
        assert handle.read() == b"%PDF-synthetic"


def test_symlink_inside_the_root_is_followed(root: Path) -> None:
    (root / "link.pdf").symlink_to(root / "2026" / "a.pdf")
    with open_document("link.pdf", _settings(root)) as handle:
        assert handle.read() == b"%PDF-synthetic"


@pytest.fixture
def no_open(monkeypatch: pytest.MonkeyPatch) -> list[object]:
    opened: list[object] = []

    def refuse(*args: object, **kwargs: object) -> None:
        opened.append(args)
        raise AssertionError("a file was opened")

    monkeypatch.setattr(Path, "open", refuse)
    return opened


@pytest.mark.parametrize("source_path", ["../outside.txt", "2026/../../outside.txt", ".", ""])
def test_relative_escape_raises_and_opens_nothing(
    root: Path, no_open: list[object], source_path: str
) -> None:
    with pytest.raises(DocumentPathError):
        open_document(source_path, _settings(root))
    assert no_open == []


def test_absolute_path_raises_and_opens_nothing(root: Path, no_open: list[object]) -> None:
    with pytest.raises(DocumentPathError):
        open_document(str(root / "2026" / "a.pdf"), _settings(root))
    assert no_open == []


def test_symlink_leaving_the_root_raises_and_opens_nothing(
    root: Path, no_open: list[object]
) -> None:
    os.symlink(root.parent / "outside.txt", root / "escape.txt")
    (root / "dir-link").symlink_to(root.parent, target_is_directory=True)
    for source_path in ("escape.txt", "dir-link/outside.txt"):
        with pytest.raises(DocumentPathError):
            open_document(source_path, _settings(root))
    assert no_open == []


def test_unset_root_raises(no_open: list[object]) -> None:
    settings = OscarSettings(
        oscar_database_url="postgresql+psycopg://unused", oscar_document_root=None
    )
    with pytest.raises(DocumentPathError, match="COA_OSCAR_DOCUMENT_ROOT"):
        open_document("a.pdf", settings)
    assert no_open == []


def test_reads_only_the_document_root_from_the_environment(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("COA_OSCAR_DATABASE_URL", raising=False)
    monkeypatch.setenv("COA_OSCAR_DOCUMENT_ROOT", str(root))
    with open_document("2026/a.pdf") as handle:
        assert handle.read() == b"%PDF-synthetic"
