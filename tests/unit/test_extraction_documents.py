"""Type detection, per-document status, zip unpacking and the `$documents` budget (AD-44)."""

import io
import lzma
import tempfile
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import BinaryIO

import pytest

from coa.extraction.documents import (
    Document,
    FileVersion,
    KreuzbergExtractor,
    Limits,
    TextExtractionError,
    build_documents,
    detect_kind,
    header,
    read_project_documents,
)
from coa.oscar.documents import DocumentPathError
from tests import documents as fixtures

LIMITS = Limits(max_file_bytes=10_000_000, max_unzipped_bytes=20_000_000)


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


def _opener(data: bytes) -> Callable[[str], BinaryIO]:
    def open_(path: str) -> BinaryIO:
        return io.BytesIO(data)

    return open_


def read_document(
    file: FileVersion,
    extractor: RecordingExtractor | KreuzbergExtractor,
    opener: Callable[[str], BinaryIO],
    limits: Limits = LIMITS,
) -> Document:
    """The single document of one file version."""
    (document,) = read_project_documents([file], extractor, limits, opener)
    return document


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        (fixtures.pdf("Hello"), "pdf"),
        (fixtures.docx("Hello"), "docx"),
        (fixtures.xlsx("Hello"), "xlsx"),
        (fixtures.plain_zip("Hello"), "archive"),
        (fixtures.png(), None),
        (b"PK\x03\x04 not really a zip", None),
        (b"", None),
    ],
)
def test_detect_kind_from_content(data: bytes, expected: str | None) -> None:
    assert detect_kind(data) == expected


@pytest.mark.parametrize("data", [fixtures.png(), b"PK\x03\x04 not really a zip"])
def test_unknown_content_is_unsupported_and_not_extracted(data: bytes) -> None:
    extractor = RecordingExtractor()
    document = read_document(_file(), extractor, _opener(data))
    assert document.status == "unsupported"
    assert document.text == ""
    assert extractor.calls == []
    value, sent = build_documents([document], 10_000)
    assert value == ""
    assert sent[0].chars_sent == 0


def test_type_comes_from_content_not_name() -> None:
    extractor = RecordingExtractor()
    file = _file(path="docs/scan.png", name="scan.png")
    document = read_document(file, extractor, _opener(fixtures.docx("x")))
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
    assert read_document(_file(), broken, opener).status == "unreadable"


def test_blank_text_is_empty() -> None:
    opener = _opener(fixtures.pdf("x"))
    document = read_document(_file(), RecordingExtractor("  \n "), opener)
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
    document = read_document(_file(), KreuzbergExtractor(), _opener(data))
    assert document.status == "read"
    assert text in document.text


def test_kreuzberg_failure_is_unreadable() -> None:
    opener = _opener(b"%PDF-1.4 broken")
    document = read_document(_file(), KreuzbergExtractor(), opener)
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


# Zip archives (E04-REQ-05 to -07, AD-44)


def _files(**paths: bytes) -> tuple[list[FileVersion], Callable[[str], BinaryIO]]:
    """One file version per keyword (its path and name), opened from memory."""
    files = [
        FileVersion(f"oscar:contractdocument:{n}", name, name, "Dossier", None)
        for n, name in enumerate(paths, start=1)
    ]

    def open_(path: str) -> BinaryIO:
        return io.BytesIO(paths[path])

    return files, open_


@pytest.fixture
def temp_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The system temporary directory, redirected so leftovers can be seen."""
    root = tmp_path / "system-tmp"
    root.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(root))
    return root


def test_zip_entries_are_read_as_documents_and_temp_dir_is_deleted(temp_root: Path) -> None:
    archive = fixtures.zip_of(
        {
            "dossier/": b"",
            "dossier/z-annexe.docx": fixtures.docx("Zip DOCX text"),
            "dossier/a-resume.pdf": fixtures.pdf("Zip PDF text"),
        }
    )
    files, opener = _files(**{"dossier.zip": archive})
    documents = read_project_documents(files, KreuzbergExtractor(), LIMITS, opener)

    assert [(d.entry, d.status) for d in documents] == [
        ("dossier/a-resume.pdf", "read"),
        ("dossier/z-annexe.docx", "read"),
    ]
    assert "Zip PDF text" in documents[0].text
    assert "Zip DOCX text" in documents[1].text
    assert all(d.file_version_key == "oscar:contractdocument:1" for d in documents)
    assert (
        header(1, documents[0])
        == "=== Document 1: dossier.zip / dossier/a-resume.pdf (Dossier) ==="
    )
    assert documents[1].trace()["entry"] == "dossier/z-annexe.docx"
    value, _ = build_documents(documents, 10_000)
    assert "dossier.zip / dossier/z-annexe.docx" in value
    assert list(temp_root.iterdir()) == []


def test_unpacking_happens_under_a_coa_temp_dir(temp_root: Path) -> None:
    seen: list[list[Path]] = []

    class Spy(RecordingExtractor):
        def extract(self, data: bytes, mime_type: str) -> str:
            seen.append(sorted(temp_root.rglob("*")))
            return super().extract(data, mime_type)

    files, opener = _files(**{"a.zip": fixtures.plain_zip("x")})
    read_project_documents(files, Spy(), LIMITS, opener)
    (listing,) = seen
    assert listing[0].name.startswith("coa-extract-")
    assert all(path.is_relative_to(listing[0]) for path in listing)
    assert list(temp_root.iterdir()) == []


# E04-REQ-06: the temporary directory goes even when extraction raises
def test_temp_dir_deleted_when_extractor_raises(temp_root: Path) -> None:
    class Boom(RecordingExtractor):
        def extract(self, data: bytes, mime_type: str) -> str:
            assert any(temp_root.iterdir())
            raise KeyError("unexpected")

    files, opener = _files(**{"a.zip": fixtures.plain_zip("x")})
    with pytest.raises(KeyError):
        read_project_documents(files, Boom(), LIMITS, opener)
    assert list(temp_root.iterdir()) == []


# E04-REQ-07, AD-44: a rejected archive leaves the project's other file versions read
@pytest.mark.parametrize(
    "archive",
    [
        pytest.param(fixtures.zip_bomb(6_000, entries=2), id="bomb"),
        pytest.param(
            fixtures.zip_of({"ok.pdf": fixtures.pdf("x"), "../x.pdf": b"%PDF"}), id="dotdot"
        ),
        pytest.param(fixtures.zip_of({"a/../../x.pdf": b"%PDF"}), id="inner-dotdot"),
        pytest.param(fixtures.zip_of({"..\\x.pdf": b"%PDF"}), id="backslash-dotdot"),
        pytest.param(fixtures.zip_of({"/abs.pdf": b"%PDF"}), id="absolute"),
        pytest.param(fixtures.zip_of({"C:/abs.pdf": b"%PDF"}), id="drive"),
    ],
)
def test_unsafe_or_oversized_archive_is_rejected(temp_root: Path, archive: bytes) -> None:
    limits = Limits(max_file_bytes=10_000, max_unzipped_bytes=10_000)
    files, opener = _files(**{"a.pdf": fixtures.pdf("Beside text"), "b.zip": archive})
    documents = read_project_documents(files, RecordingExtractor(), limits, opener)
    assert [(d.file_name, d.entry, d.status) for d in documents] == [
        ("a.pdf", None, "read"),
        ("b.zip", None, "rejected_archive"),
    ]
    assert list(temp_root.iterdir()) == []


def test_bomb_counts_written_bytes_not_declared_sizes(temp_root: Path) -> None:
    within = Limits(max_file_bytes=10_000, max_unzipped_bytes=12_000)
    files, opener = _files(**{"b.zip": fixtures.zip_bomb(6_000, entries=2)})
    documents = read_project_documents(files, RecordingExtractor(), within, opener)
    assert [d.status for d in documents] == ["unsupported", "unsupported"]


# AD-44: nested archive, file size caps
def test_nested_archive_is_unsupported() -> None:
    inner = fixtures.plain_zip("Inner text")
    files, opener = _files(**{"outer.zip": fixtures.zip_of({"inner.zip": inner})})
    extractor = RecordingExtractor()
    (document,) = read_project_documents(files, extractor, LIMITS, opener)
    assert (document.entry, document.status) == ("inner.zip", "unsupported")
    assert extractor.calls == []


def test_oversized_entry_is_rejected_file_and_others_read() -> None:
    limits = Limits(max_file_bytes=5_000, max_unzipped_bytes=1_000_000)
    archive = fixtures.zip_of(
        {"big.pdf": b"%PDF" + b"x" * 6_000, "small.pdf": fixtures.pdf("s")},
        compression=zipfile.ZIP_DEFLATED,
    )
    files, opener = _files(**{"a.zip": archive})
    documents = read_project_documents(files, RecordingExtractor(), limits, opener)
    assert [(d.entry, d.status) for d in documents] == [
        ("big.pdf", "rejected_file"),
        ("small.pdf", "read"),
    ]


@pytest.mark.parametrize(
    "data", [b"%PDF" + b"x" * 2_000, fixtures.zip_of({"a.pdf": b"%PDF" + b"x" * 2_000})]
)
def test_oversized_document_is_rejected_file(data: bytes) -> None:
    limits = Limits(max_file_bytes=len(data) - 1, max_unzipped_bytes=1_000_000)
    extractor = RecordingExtractor()
    files, opener = _files(**{"a.pdf": fixtures.pdf("Beside"), "big": data})
    documents = read_project_documents(files, extractor, limits, opener)
    assert [d.status for d in documents] == ["read", "rejected_file"]
    assert len(extractor.calls) == 1


def test_document_at_the_cap_is_read() -> None:
    data = fixtures.pdf("x")
    limits = Limits(max_file_bytes=len(data), max_unzipped_bytes=len(data))
    assert read_document(_file(), RecordingExtractor(), _opener(data), limits).status == "read"


def test_archive_without_file_entry_is_empty() -> None:
    files, opener = _files(**{"a.zip": fixtures.zip_of({"folder/": b""})})
    (document,) = read_project_documents(files, RecordingExtractor(), LIMITS, opener)
    assert (document.entry, document.status) == (None, "empty")


def test_corrupt_entry_is_unreadable_and_others_read() -> None:
    archive = bytearray(fixtures.zip_of({"a.pdf": b"%PDF damaged", "b.pdf": fixtures.pdf("b")}))
    position = archive.index(b"%PDF damaged")
    archive[position + 5] ^= 0xFF  # the stored bytes no longer match the CRC
    files, opener = _files(**{"a.zip": bytes(archive)})
    documents = read_project_documents(files, RecordingExtractor(), LIMITS, opener)
    assert [(d.entry, d.status) for d in documents] == [("a.pdf", "unreadable"), ("b.pdf", "read")]


def test_corrupt_lzma_entry_is_unreadable_and_others_read() -> None:
    payload = b"%PDF " + bytes(range(256)) * 40
    clean = fixtures.zip_of({"a.pdf": payload}, compression=zipfile.ZIP_LZMA)
    with zipfile.ZipFile(io.BytesIO(clean)) as archive:
        info = archive.getinfo("a.pdf")
    start = info.header_offset + 30 + len(info.filename) + len(info.extra)
    damaged = bytearray(clean)
    for offset in range(start + 20, start + info.compress_size - 4):
        damaged[offset] ^= 0x5A
    with zipfile.ZipFile(io.BytesIO(bytes(damaged))) as archive, pytest.raises(lzma.LZMAError):
        archive.read("a.pdf")
    # Append a readable second entry to the damaged archive.
    buffer = io.BytesIO(bytes(damaged))
    with zipfile.ZipFile(buffer, "a") as archive:
        archive.writestr("b.pdf", fixtures.pdf("b"))
    files, opener = _files(**{"a.zip": buffer.getvalue()})
    documents = read_project_documents(files, RecordingExtractor(), LIMITS, opener)
    assert [(d.entry, d.status) for d in documents] == [("a.pdf", "unreadable"), ("b.pdf", "read")]


def test_temp_dir_write_error_propagates(temp_root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    original = Path.open

    def full_disk(self: Path, mode: str = "r", *args: object, **kwargs: object) -> object:
        if "w" in mode:
            raise OSError(28, "No space left on device")
        return original(self, mode, *args, **kwargs)  # type: ignore[call-overload]

    monkeypatch.setattr(Path, "open", full_disk)
    files, opener = _files(**{"a.zip": fixtures.plain_zip("x")})
    with pytest.raises(OSError, match="No space left"):
        read_project_documents(files, RecordingExtractor(), LIMITS, opener)
    assert list(temp_root.iterdir()) == []


def test_on_open_counts_only_opened_file_versions() -> None:
    files, opener = _files(
        **{"a.pdf": fixtures.pdf("a"), "b.zip": fixtures.plain_zip("b"), "missing.pdf": b""}
    )

    def open_or_fail(path: str) -> BinaryIO:
        if path == "missing.pdf":
            raise FileNotFoundError(path)
        return opener(path)

    opened: list[None] = []
    documents = read_project_documents(
        files, RecordingExtractor(), LIMITS, open_or_fail, on_open=lambda: opened.append(None)
    )
    assert [d.status for d in documents] == ["read", "read", "unreadable"]
    assert len(opened) == 2
