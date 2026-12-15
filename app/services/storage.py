"""File storage on a volume shared by every web and worker instance.

Keys are paths relative to GMEP_UPLOAD_DIR. Legacy rows hold absolute paths; those still resolve.
Writes are atomic (temp file + rename) so another instance never reads a half-written file.
"""
import os
import shutil
from pathlib import Path
from uuid import uuid4

from app.core.config import Settings


def root(settings: Settings) -> Path:
    return Path(settings.upload_dir)


def resolve(settings: Settings, key: str) -> Path:
    path = Path(key)
    if path.is_absolute():
        return path
    base = root(settings).resolve()
    full = (base / path).resolve()
    if base != full and base not in full.parents:
        raise ValueError("storage key escapes the upload directory")
    return full


def write(settings: Settings, key: str, data: bytes) -> None:
    target = resolve(settings, key)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(f".{target.name}.{uuid4().hex}.tmp")
    tmp.write_bytes(data)
    os.replace(tmp, target)


def delete_file(settings: Settings, key: str) -> None:
    resolve(settings, key).unlink(missing_ok=True)


def delete_tree(settings: Settings, key: str) -> None:
    shutil.rmtree(resolve(settings, key), ignore_errors=True)
