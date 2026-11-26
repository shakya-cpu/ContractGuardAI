import hashlib
import io
import re
import uuid
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath


MAX_DOCX_UNCOMPRESSED_BYTES = 100 * 1024 * 1024
ALLOWED_TYPES = {".pdf": "pdf", ".docx": "docx", ".md": "md", ".markdown": "md", ".txt": "txt"}


class UploadValidationError(ValueError):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


@dataclass(frozen=True)
class StoredUpload:
    storage_key: str
    original_filename: str
    file_type: str
    byte_size: int
    checksum: str
    media_type: str


def safe_original_filename(filename: str | None) -> str:
    value = (filename or "").replace("\\", "/").rsplit("/", 1)[-1].strip()
    value = re.sub(r"[\x00-\x1f\x7f]", "", value)
    if not value or value in {".", ".."}:
        raise UploadValidationError("Choose a file with a valid filename")
    return value[:255]


def validate_upload(filename: str | None, content: bytes, max_bytes: int) -> tuple[str, str, str]:
    safe_name = safe_original_filename(filename)
    suffix = Path(safe_name).suffix.lower()
    file_type = ALLOWED_TYPES.get(suffix)
    if file_type is None:
        raise UploadValidationError("Allowed playbook files are PDF, DOCX, Markdown, and TXT", 415)
    if not content:
        raise UploadValidationError("The uploaded file is empty")
    if len(content) > max_bytes:
        raise UploadValidationError(f"File exceeds the {max_bytes // (1024 * 1024)} MB upload limit", 413)

    if file_type == "pdf":
        if b"%PDF-" not in content[:1024]:
            raise UploadValidationError("The file does not appear to be a valid PDF")
        media_type = "application/pdf"
    elif file_type == "docx":
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as archive:
                names = set(archive.namelist())
                if "[Content_Types].xml" not in names or "word/document.xml" not in names:
                    raise UploadValidationError("The DOCX archive is missing required document parts")
                members = archive.infolist()
                total_uncompressed = sum(member.file_size for member in members)
                largest_ratio = max((member.file_size / max(member.compress_size, 1) for member in members), default=0)
                if total_uncompressed > MAX_DOCX_UNCOMPRESSED_BYTES or largest_ratio > 200:
                    raise UploadValidationError("The DOCX archive expands beyond the allowed safety limit", 413)
                if archive.testzip() is not None:
                    raise UploadValidationError("The DOCX archive is corrupt")
        except zipfile.BadZipFile:
            raise UploadValidationError("The file does not appear to be a valid DOCX document")
        media_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    else:
        try:
            content.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise UploadValidationError("Markdown and TXT files must be UTF-8 encoded")
        if b"\x00" in content:
            raise UploadValidationError("Markdown and TXT files must contain text, not binary data")
        media_type = "text/markdown; charset=utf-8" if file_type == "md" else "text/plain; charset=utf-8"
    return safe_name, file_type, media_type


def save_playbook_upload(
    root: Path,
    filename: str | None,
    content: bytes,
    max_bytes: int,
    storage_prefix: str = "playbooks",
) -> StoredUpload:
    if storage_prefix not in {"playbooks", "contracts"}:
        raise UploadValidationError("Invalid private storage area")
    safe_name, file_type, media_type = validate_upload(filename, content, max_bytes)
    storage_key = f"{storage_prefix}/{uuid.uuid4().hex}.{file_type}"
    destination = (root / storage_key).resolve()
    root_resolved = root.resolve()
    try:
        destination.relative_to(root_resolved)
    except ValueError:
        raise UploadValidationError("Invalid private storage path")

    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".uploading")
    try:
        temporary.write_bytes(content)
        temporary.replace(destination)
    except OSError:
        temporary.unlink(missing_ok=True)
        raise
    return StoredUpload(
        storage_key=storage_key,
        original_filename=safe_name,
        file_type=file_type,
        byte_size=len(content),
        checksum=hashlib.sha256(content).hexdigest(),
        media_type=media_type,
    )


def resolve_playbook_path(root: Path, storage_key: str) -> Path:
    relative = PurePosixPath(storage_key)
    if relative.is_absolute() or ".." in relative.parts:
        raise UploadValidationError("Invalid private storage reference")
    target = (root / Path(*relative.parts)).resolve()
    try:
        target.relative_to(root.resolve())
    except ValueError:
        raise UploadValidationError("Invalid private storage reference")
    return target
