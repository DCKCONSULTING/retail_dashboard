from __future__ import annotations

import uuid
from pathlib import Path

from django.conf import settings


def ensure_upload_root() -> Path:
    root = Path(settings.UPLOAD_STORAGE_PATH)
    if not root.is_absolute():
        root = Path(settings.BASE_DIR) / root
    root.mkdir(parents=True, exist_ok=True)
    return root


def user_upload_dir(user_id: int) -> Path:
    path = ensure_upload_root() / str(user_id)
    path.mkdir(parents=True, exist_ok=True)
    return path


def build_storage_path(user_id: int, original_filename: str) -> Path:
    suffix = Path(original_filename).suffix.lower()
    safe_stem = "".join(
        ch if ch.isalnum() or ch in {"-", "_"} else "_"
        for ch in Path(original_filename).stem
    )[:80] or "file"
    return user_upload_dir(user_id) / f"{safe_stem}_{uuid.uuid4().hex[:10]}{suffix}"
