from __future__ import annotations

import io
import json
import re
import shutil
import subprocess
import tempfile
import zlib
from importlib.util import find_spec
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from .models import Chunk, DocumentRecord


_WHITESPACE_RE = re.compile(r"[ \t]+")
_MULTI_NEWLINE_RE = re.compile(r"\n{3,}")
_DATE_RE = re.compile(r"\b(?:\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{4}[/-]\d{1,2}[/-]\d{1,2})\b")
_CASE_RE = re.compile(r"\b(?:case|file|ref(?:erence)?)[:#\s-]*([A-Z0-9][A-Z0-9/\-_.]*)\b", re.I)
_FIELD_RE = re.compile(r"^\s*([A-Za-z][A-Za-z0-9 /_-]{1,40})\s*:\s*(.+?)\s*$")


def load_document(path: Path) -> DocumentRecord:
    file_type = path.suffix.lower().lstrip(".") or "txt"
    raw_text = extract_text(path)
    return build_document_record(
        document_id=path.stem,
        source_path=str(path),
        file_type=file_type,
        raw_text=raw_text,
    )


def load_document_from_bytes(
    document_id: str,
    raw_bytes: bytes,
    source_path: str = "<memory>",
    file_type: str = "txt",
) -> DocumentRecord:
    raw_text = extract_text_from_bytes(raw_bytes, file_type=file_type)
    return build_document_record(
        document_id=document_id,
        source_path=source_path,
        file_type=file_type,
        raw_text=raw_text,
    )


def load_document_from_text(document_id: str, raw_text: str, source_path: str = "<memory>", file_type: str = "txt") -> DocumentRecord:
    return build_document_record(
        document_id=document_id,
        source_path=source_path,
        file_type=file_type,
        raw_text=raw_text,
    )


def build_document_record(document_id: str, source_path: str, file_type: str, raw_text: str) -> DocumentRecord:
    normalized = normalize_text(raw_text)
    source_name = Path(source_path).name
    structured = extract_structured_fields(normalized, source_name)
    chunks = chunk_text(normalized, document_id=document_id)
    warnings = list(structured.get("warnings", []))
    if file_type.lower() in {"pdf", "png", "jpg", "jpeg", "tif", "tiff", "bmp", "webp"} and not normalized.strip():
        warnings.append(
            "No text was extracted from this file. Scanned or handwritten PDFs/images need a local OCR backend to be installed."
        )
    return DocumentRecord(
        document_id=document_id,
        source_path=source_path,
        file_type=file_type,
        raw_text=raw_text,
        normalized_text=normalized,
        structured=structured,
        chunks=chunks,
        warnings=warnings,
    )


def extract_text(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix in {".txt", ".md", ".rst", ".json", ".yaml", ".yml"}:
        return extract_text_from_text_file(path)
    if suffix == ".pdf":
        return extract_pdf_text(path)
    if suffix in {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}:
        return extract_image_text(path.read_bytes(), source_name=path.name)
    return path.read_text(encoding="utf-8", errors="ignore")


def extract_text_from_text_file(path: Path) -> str:
    text = path.read_text(encoding="utf-8", errors="ignore")
    if path.suffix.lower() == ".json":
        try:
            payload = json.loads(text)
        except json.JSONDecodeError:
            return text
        return pretty_print_json(payload)
    return text


def extract_pdf_text(path: Path) -> str:
    data = path.read_bytes()
    return extract_pdf_text_from_bytes(data, source_name=path.name)


def extract_text_from_bytes(raw_bytes: bytes, file_type: str = "txt", source_name: str = "<memory>") -> str:
    suffix = f".{file_type.lower().lstrip('.')}"
    if suffix in {".txt", ".md", ".rst", ".yaml", ".yml"}:
        try:
            return raw_bytes.decode("utf-8")
        except UnicodeDecodeError:
            return raw_bytes.decode("latin-1", errors="ignore")
    if suffix == ".json":
        text = extract_text_from_bytes(raw_bytes, file_type="txt", source_name=source_name)
        try:
            payload = json.loads(text)
        except json.JSONDecodeError:
            return text
        return pretty_print_json(payload)
    if suffix == ".pdf":
        return extract_pdf_text_from_bytes(raw_bytes, source_name=source_name)
    if suffix in {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}:
        return extract_image_text(raw_bytes, source_name=source_name)
    try:
        return raw_bytes.decode("utf-8")
    except UnicodeDecodeError:
        return raw_bytes.decode("latin-1", errors="ignore")


def extract_pdf_text_from_bytes(data: bytes, source_name: str = "<memory>") -> str:
    for backend in (extract_pdf_text_with_pypdf_bytes, extract_pdf_text_with_pdfplumber_bytes, extract_pdf_text_with_ocr_bytes):
        text = backend(data)
        if text.strip():
            return normalize_text(text)
    pieces: List[str] = []
    for stream_data, is_flate in iter_pdf_streams(data):
        if is_flate:
            try:
                stream_data = zlib.decompress(stream_data)
            except zlib.error:
                continue
        text = extract_pdf_text_from_stream(stream_data)
        if text:
            pieces.append(text)
    if pieces:
        return normalize_text("\n".join(pieces))
    # Fallback: if the PDF has embedded plain strings, surface those too.
    fallback = extract_pdf_strings_from_bytes(data)
    if fallback:
        return normalize_text("\n".join(fallback))
    return ""


def extract_pdf_text_with_pypdf_bytes(data: bytes) -> str:
    if not find_spec("pypdf"):
        return ""
    try:
        import io
        from pypdf import PdfReader  # type: ignore
    except Exception:
        return ""
    try:
        reader = PdfReader(io.BytesIO(data))
    except Exception:
        return ""
    pages = []
    for page in reader.pages:
        try:
            pages.append(page.extract_text() or "")
        except Exception:
            continue
    return "\n".join(piece for piece in pages if piece.strip())


def extract_pdf_text_with_pdfplumber_bytes(data: bytes) -> str:
    if not find_spec("pdfplumber"):
        return ""
    try:
        import io
        import pdfplumber  # type: ignore
    except Exception:
        return ""
    pieces: List[str] = []
    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            for page in pdf.pages:
                try:
                    pieces.append(page.extract_text() or "")
                except Exception:
                    continue
    except Exception:
        return ""
    return "\n".join(piece for piece in pieces if piece.strip())


def extract_pdf_text_with_ocr_bytes(data: bytes) -> str:
    if not (find_spec("PIL") and find_spec("pypdfium2")):
        return ""
    try:
        from pypdfium2 import PdfDocument  # type: ignore
    except Exception:
        return ""
    tesseract = find_tesseract_executable()
    if not tesseract:
        return ""
    try:
        document = PdfDocument(data)
    except Exception:
        return ""
    pieces: List[str] = []
    try:
        for index in range(len(document)):
            try:
                page = document.get_page(index)
            except Exception:
                continue
            try:
                bitmap = page.render(scale=2.0)
                image = bitmap.to_pil()
                text = extract_text_from_pil_image(image, tesseract_path=tesseract)
                if text.strip():
                    pieces.append(text)
            except Exception:
                continue
            finally:
                try:
                    page.close()
                except Exception:
                    pass
    finally:
        try:
            document.close()
        except Exception:
            pass
    return "\n".join(pieces)


def extract_image_text(data: bytes, source_name: str = "<memory>") -> str:
    if not find_spec("PIL"):
        return ""
    try:
        from PIL import Image  # type: ignore
    except Exception:
        return ""
    try:
        image = Image.open(io.BytesIO(data))
    except Exception:
        return ""
    tesseract = find_tesseract_executable()
    if tesseract:
        return extract_text_from_pil_image(image, tesseract_path=tesseract, source_name=source_name)
    return ""


def extract_image_text_with_tesseract_cli(image: object, source_name: str = "<memory>") -> str:
    tesseract = find_tesseract_executable()
    if not tesseract:
        return ""
    return extract_text_from_pil_image(image, tesseract_path=tesseract, source_name=source_name)


def extract_text_from_pil_image(image: object, tesseract_path: str, source_name: str = "<memory>") -> str:
    try:
        with tempfile.TemporaryDirectory(prefix="ambitio_ocr_") as temp_dir:
            temp_input = Path(temp_dir) / "input.png"
            temp_output_prefix = Path(temp_dir) / "output"
            image.save(str(temp_input))
            command = [tesseract_path, str(temp_input), str(temp_output_prefix)]
            result = subprocess.run(command, capture_output=True, text=True, check=False)
            txt_path = Path(f"{temp_output_prefix}.txt")
            if txt_path.exists():
                return txt_path.read_text(encoding="utf-8", errors="ignore")
            if result.stdout.strip():
                return result.stdout
            if result.stderr.strip():
                return result.stderr
            return ""
    except Exception:
        return ""


def find_tesseract_executable() -> str:
    candidate = shutil.which("tesseract")
    if candidate:
        return candidate
    windows_default = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")
    if windows_default.exists():
        return str(windows_default)
    return ""


def pretty_print_json(payload: object, indent: int = 0) -> str:
    if isinstance(payload, dict):
        lines = []
        pad = " " * indent
        for key, value in payload.items():
            if isinstance(value, (dict, list)):
                lines.append(f"{pad}{key}:")
                lines.append(pretty_print_json(value, indent + 2))
            else:
                lines.append(f"{pad}{key}: {value}")
        return "\n".join(lines)
    if isinstance(payload, list):
        lines = []
        pad = " " * indent
        for item in payload:
            if isinstance(item, (dict, list)):
                lines.append(f"{pad}-")
                lines.append(pretty_print_json(item, indent + 2))
            else:
                lines.append(f"{pad}- {item}")
        return "\n".join(lines)
    return " " * indent + str(payload)


def iter_pdf_streams(data: bytes) -> Iterable[Tuple[bytes, bool]]:
    stream_re = re.compile(rb"<<(.*?)>>\s*stream\r?\n(.*?)\r?\nendstream", re.S)
    for match in stream_re.finditer(data):
        header = match.group(1)
        body = match.group(2)
        is_flate = b"/FlateDecode" in header
        yield body, is_flate


def extract_pdf_text_from_stream(stream: bytes) -> str:
    # This is intentionally pragmatic rather than a full PDF parser.
    # It recovers text from common text streams that use Tj/TJ operators.
    text_segments: List[str] = []
    i = 0
    while i < len(stream):
        ch = stream[i : i + 1]
        if ch == b"(":
            token, next_i = _read_pdf_literal_string(stream, i)
            if token:
                text_segments.append(token)
            i = next_i
            continue
        if stream[i : i + 2] in {b"T*", b"'", b'"'}:
            text_segments.append("\n")
            i += 1 if stream[i : i + 1] != b'"' else 2
            continue
        i += 1
    merged = "".join(text_segments)
    merged = merged.replace("\x00", "")
    merged = re.sub(r"[ \t]{2,}", " ", merged)
    merged = re.sub(r"\n\s*\n", "\n\n", merged)
    return merged.strip()


def _read_pdf_literal_string(data: bytes, start: int) -> Tuple[str, int]:
    depth = 0
    buf = bytearray()
    i = start
    while i < len(data):
        b = data[i]
        if b == 0x5C:  # backslash
            if i + 1 < len(data):
                nxt = data[i + 1]
                escapes = {
                    ord("n"): b"\n",
                    ord("r"): b"\r",
                    ord("t"): b"\t",
                    ord("b"): b"\b",
                    ord("f"): b"\f",
                    ord("("): b"(",
                    ord(")"): b")",
                    ord("\\"): b"\\",
                }
                if nxt in escapes:
                    buf.extend(escapes[nxt])
                    i += 2
                    continue
                if 48 <= nxt <= 55:
                    oct_digits = bytes([nxt])
                    j = i + 2
                    while j < len(data) and len(oct_digits) < 3 and 48 <= data[j] <= 55:
                        oct_digits += bytes([data[j]])
                        j += 1
                    try:
                        buf.append(int(oct_digits, 8))
                        i = j
                        continue
                    except ValueError:
                        pass
            buf.append(b)
            i += 1
            continue
        if b == 0x28:  # (
            depth += 1
            if depth > 1:
                buf.append(b)
            i += 1
            continue
        if b == 0x29:  # )
            depth -= 1
            if depth <= 0:
                text = buf.decode("latin-1", errors="ignore")
                return text, i + 1
            buf.append(b)
            i += 1
            continue
        buf.append(b)
        i += 1
    return "", len(data)


def extract_pdf_strings_from_bytes(data: bytes) -> List[str]:
    strings: List[str] = []
    for match in re.finditer(rb"\((?:\\.|[^\\)])+\)", data, re.S):
        token, _ = _read_pdf_literal_string(data, match.start())
        if token:
            strings.append(token)
    return strings


def normalize_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"-\n(?=[a-z])", "", text)
    text = _WHITESPACE_RE.sub(" ", text)
    text = re.sub(r"[ \t]*\n[ \t]*", "\n", text)
    text = _MULTI_NEWLINE_RE.sub("\n\n", text)
    return text.strip()


def extract_structured_fields(text: str, source_name: str) -> Dict[str, object]:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    fields: Dict[str, object] = {
        "source_name": source_name,
        "title": infer_title(lines),
        "dates": sorted(set(_DATE_RE.findall(text))),
        "case_or_file_numbers": sorted({match.group(1) for match in _CASE_RE.finditer(text)}),
        "key_value_pairs": [],
        "warnings": [],
    }
    kv_pairs = []
    for line in lines[:80]:
        match = _FIELD_RE.match(line)
        if match:
            kv_pairs.append({"field": match.group(1).strip(), "value": match.group(2).strip()})
    fields["key_value_pairs"] = kv_pairs
    if len(text) < 20:
        fields["warnings"].append("Document text is very short; extraction may be incomplete.")
    if not fields["title"]:
        fields["warnings"].append("Could not infer a stable title from the first lines.")
    return fields


def infer_title(lines: Sequence[str]) -> Optional[str]:
    for line in lines[:10]:
        candidate = line.strip(" -*#\t")
        if 4 <= len(candidate) <= 120 and not candidate.endswith(":"):
            if candidate.count(" ") <= 16:
                return candidate
    return None


def chunk_text(text: str, document_id: str, max_chars: int = 900, overlap: int = 120) -> List[Chunk]:
    paragraphs = [p.strip() for p in re.split(r"\n{2,}", text) if p.strip()]
    if not paragraphs:
        paragraphs = [text.strip()] if text.strip() else []
    chunks: List[Chunk] = []
    buffer = ""
    chunk_index = 1
    for paragraph in paragraphs:
        candidate = paragraph if not buffer else f"{buffer}\n\n{paragraph}"
        if len(candidate) <= max_chars:
            buffer = candidate
            continue
        if buffer:
            chunks.append(
                Chunk(
                    document_id=document_id,
                    chunk_id=f"{document_id}-c{chunk_index:03d}",
                    text=buffer,
                    page=None,
                    section=infer_title(buffer.splitlines()),
                )
            )
            chunk_index += 1
        if len(paragraph) > max_chars:
            start = 0
            while start < len(paragraph):
                end = min(len(paragraph), start + max_chars)
                piece = paragraph[start:end]
                chunks.append(
                    Chunk(
                        document_id=document_id,
                        chunk_id=f"{document_id}-c{chunk_index:03d}",
                        text=piece,
                        page=None,
                        section=infer_title(piece.splitlines()),
                    )
                )
                chunk_index += 1
                if end == len(paragraph):
                    break
                start = max(end - overlap, start + 1)
            buffer = ""
        else:
            buffer = paragraph
    if buffer:
        chunks.append(
            Chunk(
                document_id=document_id,
                chunk_id=f"{document_id}-c{chunk_index:03d}",
                text=buffer,
                page=None,
                section=infer_title(buffer.splitlines()),
            )
        )
    return chunks


def save_document_record(record: DocumentRecord, destination: Path) -> None:
    destination.write_text(json.dumps(record.to_dict(), indent=2), encoding="utf-8")
