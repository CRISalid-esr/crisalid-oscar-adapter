"""Text of a project's documents and the `$documents` budget (AD-44).

Every file is opened through `open_document()`, under the Oscar document root, in mode `rb`
(INV-2); nothing is written under it. The type comes from the content, not from Oscar's
`mime_type` or the file name. Zip archives that are neither DOCX nor XLSX are left
`unsupported` in this story: no entry is read.
"""

import io
import zipfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from typing import BinaryIO, Final, Literal, Protocol

import kreuzberg

from coa.oscar.documents import DocumentPathError, open_document

type DocumentType = Literal["pdf", "docx", "xlsx"]
type DocumentStatus = Literal["read", "unsupported", "unreadable", "empty"]

MIME_TYPES: Final[dict[DocumentType, str]] = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}

BLOCK_SEPARATOR: Final = "\n\n"


def detect_type(data: bytes) -> DocumentType | None:
    """PDF, DOCX or XLSX from the bytes; `None` for anything else, a plain zip included."""
    if data.startswith(b"%PDF"):
        return "pdf"
    if not data.startswith(b"PK"):
        return None
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            names = archive.namelist()
    except zipfile.BadZipFile, OSError, ValueError:
        return None
    if "[Content_Types].xml" not in names:
        return None
    if any(name.startswith("word/") for name in names):
        return "docx"
    if any(name.startswith("xl/") for name in names):
        return "xlsx"
    return None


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
    """The outcome of reading one file version. `text` never leaves the process."""

    file_version_key: str
    file_name: str | None
    type_label: str | None
    status: DocumentStatus
    text: str = ""
    chars_sent: int = 0

    @property
    def chars(self) -> int:
        return len(self.text)

    def trace(self) -> dict[str, object]:
        """The record file entry: no text."""
        return {
            "file_version_key": self.file_version_key,
            "file_name": self.file_name,
            "entry": None,
            "type_label": self.type_label,
            "status": self.status,
            "chars": self.chars,
            "chars_sent": self.chars_sent,
        }


type Opener = Callable[[str], BinaryIO]


def read_document(
    file_version: FileVersion, extractor: TextExtractor, opener: Opener = open_document
) -> Document:
    """Open, detect the type and extract the text of one file version."""

    def outcome(status: DocumentStatus, text: str = "") -> Document:
        return Document(
            file_version.source_key, file_version.file_name, file_version.type_label, status, text
        )

    try:
        with opener(file_version.source_path) as handle:
            data = handle.read()
    except DocumentPathError, OSError:
        return outcome("unreadable")
    kind = detect_type(data)
    if kind is None:
        return outcome("unsupported")
    try:
        text = extractor.extract(data, MIME_TYPES[kind]).strip()
    except TextExtractionError:
        return outcome("unreadable")
    return outcome("read", text) if text else outcome("empty")


def read_documents(
    file_versions: Sequence[FileVersion],
    extractor: TextExtractor,
    opener: Opener = open_document,
) -> list[Document]:
    return [read_document(fv, extractor, opener) for fv in file_versions]


def header(number: int, document: Document) -> str:
    name = document.file_name or document.file_version_key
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
