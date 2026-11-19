"""Résumé uploads: where they are kept and what we accept.

Résumés hold personal details, so they never go to the public media store. They live
under PRIVATE_MEDIA_ROOT, have random file names, and are read only through the
staff-only download view in the admin.

Accepted types follow the usual applicant-tracking set (PDF, Word, RTF, plain text).
Each file is checked by its contents, not only by its name.
"""

from __future__ import annotations

import os
import uuid
import zipfile
from typing import Any

from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.core.files.uploadedfile import UploadedFile
from django.utils import timezone
from django.utils.deconstruct import deconstructible
from django.utils.functional import cached_property
from rest_framework import serializers

ALLOWED_EXTENSIONS = (".pdf", ".doc", ".docx", ".rtf", ".txt")

_OLE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"  # legacy .doc


@deconstructible
class PrivateMediaStorage(FileSystemStorage):
    """File storage outside MEDIA_ROOT with no public URL."""

    @cached_property
    def base_location(self) -> str:
        return self._value_or_setting(self._location, settings.PRIVATE_MEDIA_ROOT)

    def _clear_cached_properties(self, setting: str, **kwargs: Any) -> None:
        super()._clear_cached_properties(setting, **kwargs)
        if setting == "PRIVATE_MEDIA_ROOT":
            self.__dict__.pop("base_location", None)
            self.__dict__.pop("location", None)

    def url(self, name: str | None) -> str:
        raise ValueError("Private files have no public URL; use the admin download view.")


private_storage = PrivateMediaStorage()


def resume_upload_to(instance: Any, filename: str) -> str:
    ext = os.path.splitext(filename)[1].lower()
    return f"resumes/{timezone.now():%Y/%m}/{uuid.uuid4().hex}{ext}"


def _looks_like(ext: str, f: UploadedFile) -> bool:
    f.seek(0)
    head = f.read(8192)
    f.seek(0)
    if ext == ".pdf":
        return head.startswith(b"%PDF-")
    if ext == ".doc":
        return head.startswith(_OLE)
    if ext == ".rtf":
        return head.startswith(b"{\\rtf")
    if ext == ".docx":
        try:
            with zipfile.ZipFile(f) as z:
                return "word/document.xml" in z.namelist()
        except zipfile.BadZipFile:
            return False
        finally:
            f.seek(0)
    if ext == ".txt":
        if b"\x00" in head and not head.startswith((b"\xff\xfe", b"\xfe\xff")):
            return False
        try:
            head.decode("utf-8")
        except UnicodeDecodeError as exc:
            # A multi-byte character cut at the 8 KB boundary is still text.
            return exc.start >= len(head) - 3
        return True
    return False


def validate_resume(f: UploadedFile) -> UploadedFile:
    name = os.path.basename(f.name or "")
    ext = os.path.splitext(name)[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise serializers.ValidationError("Upload a PDF, Word, RTF or plain-text file.", code="resume_type")
    if f.size > settings.MAX_RESUME_UPLOAD_BYTES:
        mb = settings.MAX_RESUME_UPLOAD_BYTES // (1024 * 1024)
        raise serializers.ValidationError(f"The file is larger than {mb} MB.", code="resume_size")
    if not _looks_like(ext, f):
        raise serializers.ValidationError("This file doesn't look like a valid résumé document.", code="resume_type")
    return f
