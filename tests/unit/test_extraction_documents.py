"""Type detection, per-document status and the `$documents` budget (AD-44)."""

import io
from typing import BinaryIO

import pytest

from coa.extraction.documents import (
    Document,
    FileVersion,
    KreuzbergExtractor,
    TextExtractionError,
    build_documents,
    detect_type,
    header,
    read_document,
)
from coa.oscar.documents import DocumentPathError
from tests import documents as fixtures


class RecordingExtractor:
    def __init__(self, text: str = "some text", error: bool = False) -> None:
        self.text = text
        self.error = error
        self.calls: list[str] = []

    def extract(self, data: bytes, mime_type: str) -> str:
        self.calls.append(mime_type)
        if self.error:
            raise TextExtractionError("broken")
        return self.text


def _file(path: str = "docs/a.bin", name: str | None = "a.bin") -> FileVersion:
    return FileVersion("oscar:contractdocument:1", name, path, "Dossier déposé", None)


def _opener(data: bytes) -> object:
    def open_(path: str) -> BinaryIO:
        return io.BytesIO(data)

    return open_


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        (fixtures.pdf("Hello"), "pdf"),
        (fixtures.docx("Hello"), "docx"),
        (fixtures.xlsx("Hello"), "xlsx"),
        (fixtures.plain_zip("Hello"), None),
        (fixtures.png(), None),
        (b"PK\x03\x04 not really a zip", None),
        (b"", None),
    ],
)
def test_detect_type_from_content(data: bytes, expected: str | None) -> None:
    assert detect_type(data) == expected


@pytest.mark.parametrize("data", [fixtures.plain_zip("Hello"), fixtures.png()])
def test_plain_zip_and_png_are_unsupported_and_not_extracted(data: bytes) -> None:
    extractor = RecordingExtractor()
    document = read_document(_file(), extractor, _opener(data))  # type: ignore[arg-type]
    assert document.status == "unsupported"
    assert document.text == ""
    assert extractor.calls == []
    value, sent = build_documents([document], 10_000)
    assert value == ""
    assert sent[0].chars_sent == 0


def test_type_comes_from_content_not_name() -> None:
    extractor = RecordingExtractor()
    file = _file(path="docs/scan.png", name="scan.png")
    document = read_document(file, extractor, _opener(fixtures.docx("x")))  # type: ignore[arg-type]
    assert document.status == "read"
    assert extractor.calls == [
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    ]


def test_unreadable_when_open_or_extraction_fails() -> None:
    def refuse(path: str) -> BinaryIO:
        raise DocumentPathError("outside")

    def missing(path: str) -> BinaryIO:
        raise FileNotFoundError(path)

    assert read_document(_file(), RecordingExtractor(), refuse).status == "unreadable"
    assert read_document(_file(), RecordingExtractor(), missing).status == "unreadable"
    broken = RecordingExtractor(error=True)
    opener = _opener(fixtures.pdf("x"))
    assert read_document(_file(), broken, opener).status == "unreadable"  # type: ignore[arg-type]


def test_blank_text_is_empty() -> None:
    opener = _opener(fixtures.pdf("x"))
    document = read_document(_file(), RecordingExtractor("  \n "), opener)  # type: ignore[arg-type]
    assert document.status == "empty"


@pytest.mark.parametrize(
    ("data", "text"),
    [
        (fixtures.pdf("Hello PDF text"), "Hello PDF text"),
        (fixtures.docx("Hello DOCX text"), "Hello DOCX text"),
        (fixtures.xlsx("Hello XLSX text"), "Hello XLSX text"),
    ],
)
def test_kreuzberg_reads_pdf_docx_xlsx(data: bytes, text: str) -> None:
    document = read_document(_file(), KreuzbergExtractor(), _opener(data))  # type: ignore[arg-type]
    assert document.status == "read"
    assert text in document.text


def test_kreuzberg_failure_is_unreadable() -> None:
    opener = _opener(b"%PDF-1.4 broken")
    document = read_document(_file(), KreuzbergExtractor(), opener)  # type: ignore[arg-type]
    assert document.status == "unreadable"


def _doc(n: int, text: str, status: str = "read") -> Document:
    return Document(f"oscar:contractdocument:{n}", f"file{n}.pdf", "Dossier", status, text)  # type: ignore[arg-type]


def test_budget_keeps_short_document_whole_and_cuts_long_ones() -> None:
    docs = [_doc(1, "a" * 5000), _doc(2, "b" * 100), _doc(3, "c" * 5000)]
    value, sent = build_documents(docs, 2000)
    assert len(value) <= 2000
    overhead = sum(len(header(n, d)) + 1 for n, d in enumerate(docs, 1)) + 2 * 2
    body = 2000 - overhead
    assert [d.chars_sent for d in sent] == [(body - 100) // 2, 100, body - 100 - (body - 100) // 2]
    blocks = value.split("\n\n")
    assert blocks[1] == f"{header(2, docs[1])}\n{'b' * 100}"
    assert blocks[0] == f"{header(1, docs[0])}\n{'a' * sent[0].chars_sent}"
    assert len(value) == 2000


def test_only_read_documents_are_numbered_and_sent() -> None:
    docs = [_doc(1, "", "unsupported"), _doc(2, "two"), _doc(3, "", "empty"), _doc(4, "four")]
    value, sent = build_documents(docs, 10_000)
    assert value == (
        "=== Document 1: file2.pdf (Dossier) ===\ntwo\n\n"
        "=== Document 2: file4.pdf (Dossier) ===\nfour"
    )
    assert [d.chars_sent for d in sent] == [0, 3, 0, 4]
    assert [d.chars for d in sent] == [0, 3, 0, 4]


def test_headers_that_overflow_drop_trailing_documents() -> None:
    long_name = "n" * 600
    docs = [
        Document(f"k{n}", long_name, None, "read", "text")  # header about 620 characters
        for n in range(3)
    ]
    value, sent = build_documents(docs, 1300)
    assert len(value) <= 1300
    assert value.count("=== Document") == 2
    assert sent[2].chars_sent == 0


def test_header_without_name_or_label() -> None:
    document = Document("oscar:contractdocument:9", None, None, "read", "x")
    assert header(3, document) == "=== Document 3: oscar:contractdocument:9 ==="
