"""`open_document()`: read-only access to files under Oscar's document root (AD-26, INV-2)."""

from pathlib import Path, PurePath
from typing import BinaryIO

from pydantic_settings import BaseSettings, SettingsConfigDict

from coa.oscar.settings import OscarSettings


class DocumentPathError(ValueError):
    """A document path that is absolute or resolves outside the document root."""


class _DocumentSettings(BaseSettings):
    """Only `COA_OSCAR_DOCUMENT_ROOT`, so file access needs no Oscar database URL."""

    model_config = SettingsConfigDict(env_prefix="COA_", env_file=".env", extra="ignore")

    oscar_document_root: Path | None = None


def open_document(source_path: str, settings: OscarSettings | None = None) -> BinaryIO:
    """Open `source_path`, relative to `COA_OSCAR_DOCUMENT_ROOT`, in mode `rb`.

    The path is resolved with symbolic links followed. IF it is absolute, or resolves
    outside the resolved root, THEN `DocumentPathError` is raised and no file is opened.
    """
    root_setting = (
        settings.oscar_document_root
        if settings is not None
        else _DocumentSettings().oscar_document_root
    )
    if root_setting is None:
        raise DocumentPathError("COA_OSCAR_DOCUMENT_ROOT is not set")
    if not source_path or PurePath(source_path).is_absolute():
        raise DocumentPathError(f"document path must be relative to the root: {source_path!r}")
    root = root_setting.resolve(strict=True)
    resolved = (root / source_path).resolve()
    if not resolved.is_relative_to(root) or resolved == root:
        raise DocumentPathError(f"document path leaves the document root: {source_path!r}")
    return resolved.open("rb")
