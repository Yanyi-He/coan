> **Superseded (2026-12-03).** The media backend now lives in the separate Shortloop service; COAN keeps only the identity bridge and the `/media` pages. See `docs/DESIGN.md` §4.7. This document is kept as the original design record.

# Community Media surface brief

Mode: Experience for browsing; Operate for creator studio and moderation.
Seed: none — the owner explicitly selected short-video browsing + categories + creator
studio. Inherit the established COAN visual world; no replacement identity or open-ended
composition tournament.

## Purpose

Meet neighbours through useful short community videos. Browse by topic, follow creators,
and upload footage for processing and review. Do not require an account just to watch.

## First viewport

Existing compact PageHead; Community Media title and concise invitation; a clear creator
studio action; then Latest/Following and topic filters above a focused vertical player with
caption/creator and restrained actions. Desktop pairs the player with useful community
context; mobile places actions around the player without trapping page scroll.

## Signature interaction

A single active clip pauses when it leaves view. Native video controls stay reachable;
keyboard and explicit next controls coexist with scrolling. Loading the next feed page
preserves the clips already available. Audio is never forced on by autoplay.

## State and content contract

Real backend content only. Empty feed invites the first contribution. API error is distinct
from no videos. No fabricated statistics or synthetic testimonials. The creator studio shows
upload, cancellation/recovery, processing, review, rejection and failure states. Generation
and live are not advertised as working features. Reviewer can preview then approve/reject.

## Responsive and accessibility contract

COAN typography/colors/tokens and PageHead remain authoritative. No redesign of home Intro.
Visible focus, native player controls, labelled buttons/filters, reduced motion and no
scroll-jacking. Fixed navigation cannot cover the player or its caption at small widths.

## Acceptance

English/Chinese parity; working navigation; unauthorized actions lead to login; real playback
with HLS fallback; resumable bounded upload; empty/error/later-page retry and cancel states;
mobile and desktop screenshots and an independent finish review.
