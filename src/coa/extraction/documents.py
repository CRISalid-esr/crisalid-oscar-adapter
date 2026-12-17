"""Text of a project's documents and the `$documents` budget (AD-44).

Every file is opened through `open_document()`, under the Oscar document root, in mode `rb`
(INV-2); nothing is written under it. The type comes from the content, not from Oscar's
`mime_type` or the file name. A top-level zip archive that is neither DOCX nor XLSX is
unpacked into one `tempfile.TemporaryDirectory(prefix="coa-extract-")` per project, which the
context manager deletes on success and on failure (E04-REQ-05, -06). Unpacking counts the
bytes written, not the sizes the archive declares, and refuses unsafe entry paths before
writing anything (E04-REQ-07).
"""

import io
import lzma
import re
import tempfile
import zipfile
import zlib
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import BinaryIO, Final, Literal, Protocol

import kreuzberg

from coa.oscar.documents import DocumentPathError, open_document

type DocumentType = Literal["pdf", "docx", "xlsx"]
type DocumentKind = Literal["pdf", "docx", "xlsx", "archive"]
type DocumentStatus = Literal[
    "read", "unsupported", "unreadable", "empty", "rejected_archive", "rejected_file"
]

MIME_TYPES: Final[dict[DocumentType, str]] = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}

BLOCK_SEPARATOR: Final = "\n\n"
TEMP_PREFIX: Final = "coa-extract-"
CHUNK_BYTES: Final = 64 * 1024

_DRIVE = re.compile(r"^[A-Za-z]:")
_ENTRY_ERRORS: Final = (
    zipfile.BadZipFile,
    RuntimeError,
    OSError,
    EOFError,
    zlib.error,
    lzma.LZMAError,
)
"""Errors reading one archive entry: bad CRC or header, encryption, unsupported or corrupt
compression. Caught only around reads from the archive, never around writes to the temporary
directory, whose errors fail the run."""


def detect_kind(data: bytes) -> DocumentKind | None:
    """PDF, DOCX, XLSX or another zip (`archive`) from the bytes; `None` for anything else."""
    if data.startswith(b"%PDF"):
        return "pdf"
    if not data.startswith(b"PK"):
        return None
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            names = archive.namelist()
    except zipfile.BadZipFile, OSError, ValueError:
        return None
    if "[Content_Types].xml" in names:
        if any(name.startswith("word/") for name in names):
            return "docx"
        if any(name.startswith("xl/") for name in names):
            return "xlsx"
    return "archive"


class TextExtractionError(Exception):
    """A document the extractor cannot turn into text."""


class TextExtractor(Protocol):
    def extract(self, data: bytes, mime_type: str) -> str:
        """The document's text. IF it cannot be read, THEN raise `TextExtractionError`."""
        ...


class KreuzbergExtractor:
    """The default `TextExtractor`: Kreuzberg, OCR off, no cache."""

    def __init__(self) -> None:
        # Kreuzberg 4.10.4 accepts `disable_ocr` at run time; its type stub omits it.
        self._config = kreuzberg.ExtractionConfig(  # type: ignore[call-arg]
            disable_ocr=True, use_cache=False
        )

    def extract(self, data: bytes, mime_type: str) -> str:
        try:
            return kreuzberg.extract_bytes_sync(data, mime_type, self._config).content
        except kreuzberg.KreuzbergError as error:
            raise TextExtractionError(type(error).__name__) from None


@dataclass(frozen=True)
class FileVersion:
    """One in-scope `file_version` row of a project."""

    source_key: str
    file_name: str | None
    source_path: str
    type_label: str | None
    uploaded_at: datetime | None


@dataclass(frozen=True)
class Document:
    """One document read from a file version, or a zip entry of it (`entry`).

    `text` never leaves the process.
    """

    file_version_key: str
    file_name: str | None
    type_label: str | None
    status: DocumentStatus
    text: str = ""
    chars_sent: int = 0
    entry: str | None = None
    """The entry path inside a zip file version; `None` for the file version itself."""

    @property
    def chars(self) -> int:
        return len(self.text)

    def trace(self) -> dict[str, object]:
        """The record file entry: no text."""
        return {
            "file_version_key": self.file_version_key,
            "file_name": self.file_name,
            "entry": self.entry,
            "type_label": self.type_label,
            "status": self.status,
            "chars": self.chars,
            "chars_sent": self.chars_sent,
        }


@dataclass(frozen=True)
class Limits:
    """Byte caps of reading (AD-44)."""

    max_file_bytes: int
    """One document, zip entries included."""
    max_unzipped_bytes: int
    """Bytes written while unpacking one archive."""


type Opener = Callable[[str], BinaryIO]


def _safe_entry_name(name: str) -> str | None:
    """The entry path with `/` separators; `None` when absolute or holding `..`."""
    normalised = name.replace("\\", "/")
    if normalised.startswith("/") or _DRIVE.match(normalised):
        return None
    if ".." in normalised.split("/"):
        return None
    return normalised


def _text_document(
    base: Document, data: bytes, extractor: TextExtractor, entry: str | None
) -> Document:
    """Detect the type of `data` and extract its text. A zip here is never unpacked."""
    kind = detect_kind(data)
    if kind is None or kind == "archive":
        return replace(base, status="unsupported", entry=entry)
    try:
        text = extractor.extract(data, MIME_TYPES[kind]).strip()
    except TextExtractionError:
        return replace(base, status="unreadable", entry=entry)
    if not text:
        return replace(base, status="empty", entry=entry)
    return replace(base, status="read", text=text, entry=entry)


def _unpack(
    archive: zipfile.ZipFile,
    entries: Sequence[tuple[zipfile.ZipInfo, str]],
    limits: Limits,
    directory: Path,
) -> list[tuple[str, Path | None, DocumentStatus | None]] | None:
    """Copy each entry in chunks to `directory/<index>`, counting the bytes written.

    Returns per entry its name, its written path, or a status when it was not written whole.
    Returns `None` when the archive's written bytes exceed `max_unzipped_bytes`.
    """
    directory.mkdir()
    written = 0
    unpacked: list[tuple[str, Path | None, DocumentStatus | None]] = []
    for index, (info, name) in enumerate(entries):
        path = directory / str(index)
        size = 0
        status: DocumentStatus | None = None
        with path.open("wb") as sink:
            try:
                source = archive.open(info)
            except _ENTRY_ERRORS:
                status = "unreadable"
            else:
                with source:
                    while True:
                        try:
                            chunk = source.read(CHUNK_BYTES)
                        except _ENTRY_ERRORS:
                            status = "unreadable"
                            break
                        if not chunk:
                            break
                        if size + len(chunk) > limits.max_file_bytes:
                            status = "rejected_file"
                            break
                        if written + len(chunk) > limits.max_unzipped_bytes:
                            return None
                        sink.write(chunk)
                        size += len(chunk)
                        written += len(chunk)
        unpacked.append((name, None if status else path, status))
    return unpacked


def _read_archive(
    base: Document, data: bytes, extractor: TextExtractor, limits: Limits, directory: Path
) -> list[Document]:
    """One document per file entry of a top-level archive, in entry path order."""
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile, OSError, ValueError:
        return [replace(base, status="unreadable")]
    with archive:
        try:
            infos = sorted(archive.infolist(), key=lambda info: info.filename)
        except zipfile.BadZipFile, OSError, ValueError:
            return [replace(base, status="unreadable")]
        entries: list[tuple[zipfile.ZipInfo, str]] = []
        for info in infos:
            name = _safe_entry_name(info.filename)
            if name is None:
                return [replace(base, status="rejected_archive")]
            if not info.is_dir():
                entries.append((info, name))
        if not entries:
            return [replace(base, status="empty")]
        unpacked = _unpack(archive, entries, limits, directory)
    if unpacked is None:
        return [replace(base, status="rejected_archive")]
    documents: list[Document] = []
    for name, path, status in unpacked:
        if path is None:
            documents.append(replace(base, status=status or "unreadable", entry=name))
            continue
        documents.append(_text_document(base, path.read_bytes(), extractor, name))
    return documents


def _read_file_version(
    file_version: FileVersion,
    extractor: TextExtractor,
    limits: Limits,
    opener: Opener,
    directory: Path,
    on_open: Callable[[], None],
) -> list[Document]:
    base = Document(
        file_version.source_key, file_version.file_name, file_version.type_label, "unreadable"
    )
    try:
        with opener(file_version.source_path) as handle:
            on_open()
            data = handle.read(limits.max_file_bytes + 1)
    except DocumentPathError, OSError:
        return [base]
    if len(data) > limits.max_file_bytes:
        return [replace(base, status="rejected_file")]
    if detect_kind(data) == "archive":
        return _read_archive(base, data, extractor, limits, directory)
    return [_text_document(base, data, extractor, None)]


def read_project_documents(
    file_versions: Sequence[FileVersion],
    extractor: TextExtractor,
    limits: Limits,
    opener: Opener = open_document,
    on_open: Callable[[], None] = lambda: None,
) -> list[Document]:
    """The documents of a project's file versions, in their order, zip entries in path order.

    Archives are unpacked under one temporary directory, deleted when this returns or raises.
    `on_open` runs once per file version whose `opener` call succeeded, a zip as one.
    """
    with tempfile.TemporaryDirectory(prefix=TEMP_PREFIX) as temporary:
        root = Path(temporary)
        documents: list[Document] = []
        for index, file_version in enumerate(file_versions):
            documents.extend(
                _read_file_version(
                    file_version, extractor, limits, opener, root / str(index), on_open
                )
            )
        return documents


def header(number: int, document: Document) -> str:
    name = document.file_name or document.file_version_key
    if document.entry is not None:
        name = f"{name} / {document.entry}"
    label = f" ({document.type_label})" if document.type_label else ""
    return f"=== Document {number}: {name}{label} ==="


def _shares(lengths: Sequence[int], budget: int) -> list[int]:
    """Equal shares of `budget`; what a short body leaves unused goes to the longer ones."""
    shares = [0] * len(lengths)
    remaining = budget
    order = sorted(range(len(lengths)), key=lambda i: (lengths[i], i))
    for position, index in enumerate(order):
        share = min(lengths[index], remaining // (len(lengths) - position))
        shares[index] = share
        remaining -= share
    return shares


def build_documents(documents: Sequence[Document], max_chars: int) -> tuple[str, list[Document]]:
    """The `$documents` value, at most `max_chars` long, and the documents with `chars_sent`.

    Only `read` documents enter the value, numbered in order. Each block is its header line,
    a newline and its body; blocks are joined by a blank line. IF the headers alone overflow,
    THEN trailing documents are left out (`chars_sent` 0).
    """
    readable = [i for i, document in enumerate(documents) if document.status == "read"]
    while readable:
        headers = [header(n, documents[i]) for n, i in enumerate(readable, start=1)]
        overhead = sum(len(h) + 1 for h in headers) + len(BLOCK_SEPARATOR) * (len(readable) - 1)
        if overhead <= max_chars:
            break
        readable.pop()
    else:
        return "", list(documents)

    shares = _shares([documents[i].chars for i in readable], max_chars - overhead)
    result = list(documents)
    blocks: list[str] = []
    for head, index, share in zip(headers, readable, shares, strict=True):
        blocks.append(f"{head}\n{documents[index].text[:share]}")
        result[index] = replace(documents[index], chars_sent=share)
    return BLOCK_SEPARATOR.join(blocks), result
