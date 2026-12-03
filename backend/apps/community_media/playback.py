"""Authorize manifests; redirect segment bytes to storage, never buffer them in the API."""

import posixpath
import re

from django.core import signing
from django.http import HttpResponse, HttpResponseRedirect
from django.shortcuts import get_object_or_404

from apps.core.exceptions import DomainError
from apps.core.permissions import is_moderator

from .models import Video, VideoState
from .storage import ObjectStore

ASSET = re.compile(r"^(?:master\.m3u8|poster\.jpg|[1-9][0-9]{1,3}p/(?:index\.m3u8|seg_[0-9]{5}\.ts))$")
SALT = "coan.media.playback.v1"
PREVIEW_STATES = {VideoState.READY, VideoState.PENDING_REVIEW, VideoState.REJECTED}


def ticket(user, video_id):
    video = get_object_or_404(Video, pk=video_id)
    preview = video.state != VideoState.PUBLISHED
    if preview and not (
        user.is_authenticated and (video.creator_id == user.pk or is_moderator(user)) and video.state in PREVIEW_STATES
    ):
        raise DomainError("This video is not available.", status_code=404, code="not_found")
    token = signing.dumps(
        {"video": str(video.id), "generation": video.generation, "prefix": video.output_prefix, "preview": preview},
        salt=SALT,
        compress=True,
    )
    return {"url": f"/api/bff/media/playback/{video.id}/master.m3u8?ticket={token}", "expires_in": 1800}


def asset_response(video_id, asset, token="", store=None):
    if not ASSET.fullmatch(asset):
        raise DomainError("Media asset not found.", status_code=404, code="not_found")
    video = get_object_or_404(Video, pk=video_id)
    # Public posters can be displayed before a playback session is created.
    if asset != "poster.jpg" or video.state != VideoState.PUBLISHED:
        try:
            claim = signing.loads(token, salt=SALT, max_age=1800)
            allowed_state = video.state == VideoState.PUBLISHED or (claim["preview"] and video.state in PREVIEW_STATES)
            if (
                claim["video"] != str(video.id)
                or claim["generation"] != video.generation
                or claim["prefix"] != video.output_prefix
                or not allowed_state
            ):
                raise ValueError("ticket scope")
        except (signing.BadSignature, ValueError, KeyError, TypeError) as exc:
            raise DomainError(
                "Playback expired or the video was removed.", status_code=403, code="playback_expired"
            ) from exc
    if not video.output_prefix:
        raise DomainError("Media asset not found.", status_code=404, code="not_found")
    store = store or ObjectStore()
    if asset.endswith(".m3u8"):
        lines = []
        for line in store.text(video.output_prefix + asset).splitlines():
            if line and not line.startswith("#"):
                resolved = posixpath.normpath(posixpath.join(posixpath.dirname(asset), line))
                if not ASSET.fullmatch(resolved):
                    raise DomainError("Invalid media manifest.", status_code=503, code="invalid_manifest")
                line = f"{line}?ticket={token}"
            lines.append(line)
        response = HttpResponse("\n".join(lines) + "\n", content_type="application/vnd.apple.mpegurl")
    else:
        response = HttpResponseRedirect(store.asset_url(video.output_prefix + asset))
    response["Cache-Control"] = "private, no-store"
    response["Referrer-Policy"] = "no-referrer"
    return response
