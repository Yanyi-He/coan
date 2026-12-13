"""Uploaded images are decoded and re-encoded before they are stored (docs/DESIGN.md §12, uploads).

The type comes from the bytes, never the file name or the browser's Content-Type. Re-encoding to WebP
keeps the pixels and drops everything else: EXIF (camera, time, GPS position), XMP, comments and any
payload hidden after the image data. The EXIF orientation is applied first, so photos stay upright.
"""

from __future__ import annotations

import uuid
from io import BytesIO
from typing import Any

from django.core.files.base import ContentFile
from rest_framework import serializers

ALLOWED = {"JPEG", "PNG", "WEBP"}
MAX_PIXELS = 40_000_000  # about 7,000 × 5,700; larger files are refused before decoding


def clean_image(upload: Any, *, max_side: int) -> ContentFile:
    from PIL import Image, ImageOps, UnidentifiedImageError

    message = "Use a JPEG, PNG or WebP image."
    try:
        upload.seek(0)
        probe = Image.open(upload)
        fmt = probe.format
        if fmt not in ALLOWED:
            raise serializers.ValidationError(message, code="image_type")
        if probe.width * probe.height > MAX_PIXELS:
            raise serializers.ValidationError("This image is too large.", code="image_size")
        probe.verify()  # structural check; the image must be reopened after verify()
        upload.seek(0)
        image = Image.open(upload)
        image.load()
    except serializers.ValidationError:
        raise
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError) as exc:
        raise serializers.ValidationError(message, code="image_type") from exc

    image = ImageOps.exif_transpose(image) or image
    image.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
    has_alpha = image.mode in ("RGBA", "LA") or (image.mode == "P" and "transparency" in image.info)
    image = image.convert("RGBA" if has_alpha else "RGB")
    out = BytesIO()
    image.save(out, "WEBP", quality=85, method=4)  # no exif=, xmp= or icc_profile=: nothing carried over
    return ContentFile(out.getvalue(), name=f"{uuid.uuid4().hex}.webp")
