"use client";

import { useInfiniteQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { useTranslations } from "next-intl";
import { type FormEvent, useEffect, useRef, useState } from "react";

import { LoadState } from "@/components/ui/LoadState";
import { type ApiVideo, MEDIA_CATEGORIES, mediaApi, validMediaFile, type VideoPage } from "@/lib/media";
import { type UploadDraft, uploadVideo } from "@/lib/media-upload";

import { MediaPlayer } from "./MediaPlayer";

function StudioVideo({ video, review, onUpdate }: { video: ApiVideo; review: boolean; onUpdate: () => void }) {
  const t = useTranslations("media");
  const [preview, setPreview] = useState(false);
  const [note, setNote] = useState("");
  const mutation = useMutation({ mutationFn: (action: string) => mediaApi(`/videos/${video.id}/transition`, { method: "POST", json: { action, note } }), onSuccess: onUpdate });
  const canPreview = ["ready", "pending_review", "published", "rejected"].includes(video.state);
  return <article className="studio-video">
    <div className="studio-video__summary"><div><h3>{video.title}</h3><p>{t(`categories.${video.category}`)} · {new Intl.DateTimeFormat(undefined, { dateStyle: "medium" }).format(new Date(video.created_at_ms))}</p></div><span className={`studio-state studio-state--${video.state}`}>{t(`states.${video.state}`)}</span></div>
    {video.review_note ? <p className="studio-review-note">{video.review_note}</p> : null}
    {video.state === "failed" ? <p className="media-error">{t("processingFailed")}</p> : null}
    {["queued", "processing"].includes(video.state) && video.job?.attempts ? <p className="source-note">{t("processingAttempt", { attempt: video.job.attempts })}</p> : null}
    {video.quality_warnings?.length ? <p className="source-note">{t("qualityNote")}: {video.quality_warnings.map((w) => t(`warnings.${w}`)).join(" · ")}</p> : null}
    <div className="l-cluster">
      {canPreview ? <button type="button" className="c-btn c-btn--secondary c-btn--sm" aria-expanded={preview} onClick={() => setPreview(!preview)}>{preview ? t("closePreview") : t("preview")}</button> : null}
      {!review && ["ready", "rejected"].includes(video.state) ? <button className="c-btn c-btn--action c-btn--sm" disabled={mutation.isPending} onClick={() => mutation.mutate("submit")}>{t("submitReview")}</button> : null}
      {!review && !["withdrawn", "initializing", "uploading"].includes(video.state) ? <button className="media-text-button" disabled={mutation.isPending} onClick={() => mutation.mutate("withdraw")}>{t("withdraw")}</button> : null}
      {review && video.state === "pending_review" ? <><button className="c-btn c-btn--action c-btn--sm" disabled={mutation.isPending} onClick={() => mutation.mutate("approve")}>{t("approve")}</button><button className="c-btn c-btn--secondary c-btn--sm" disabled={mutation.isPending || !note.trim()} onClick={() => mutation.mutate("reject")}>{t("reject")}</button></> : null}
    </div>
    {review ? <label className="studio-moderation-note">{t("reviewNote")}<textarea className="c-textarea" rows={2} maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} /></label> : null}
    {mutation.isPending ? <p role="status">{t("saving")}</p> : mutation.isError ? <p role="alert">{t("actionError")}</p> : null}
    {preview && canPreview ? <div className="studio-preview"><MediaPlayer video={video} active preview muted={false} /></div> : null}
  </article>;
}

function UploadForm({ ownerId, onUploaded }: { ownerId: number; onUploaded: () => void }) {
  const t = useTranslations("media");
  const form = useRef<HTMLFormElement>(null);
  const controller = useRef<AbortController | null>(null);
  const draftRef = useRef<UploadDraft | null>(null);
  const storageKey = `coan-media-upload:${ownerId}`;
  const [draft, setDraft] = useState<UploadDraft | null>(null);
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState({ done: 0, total: 0 });
  const [message, setMessage] = useState<"" | "invalidSize" | "invalidType" | "uploadFailed" | "paused" | "uploaded" | "differentFile" | "cancelled">("");
  const [cancelling, setCancelling] = useState(false);
  const remember = (value: UploadDraft | null) => {
    draftRef.current = value; setDraft(value);
    try { if (value) localStorage.setItem(storageKey, JSON.stringify(value)); else localStorage.removeItem(storageKey); } catch { /* Upload remains usable when browser storage is disabled. */ }
  };
  useEffect(() => {
    try {
      const value = JSON.parse(localStorage.getItem(storageKey) ?? "null") as UploadDraft | null;
      if (value?.key && value.fingerprint && value.request) { draftRef.current = value; setDraft(value); }
    } catch { localStorage.removeItem(storageKey); }
    return () => controller.current?.abort();
  }, [storageKey]);
  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const file = data.get("file");
    if (!(file instanceof File)) return;
    const invalid = validMediaFile(file);
    if (invalid) { setMessage(invalid === "size" ? "invalidSize" : "invalidType"); return; }
    const operation = new AbortController(); controller.current = operation;
    setBusy(true); setMessage("");
    try {
      await uploadVideo({ file, previous: draftRef.current, signal: operation.signal,
        metadata: { title: String(data.get("title") ?? ""), description: String(data.get("description") ?? ""), category: String(data.get("category") ?? "community"), language: String(data.get("language") ?? "en"), rights_confirmed: data.get("rights") === "on" },
        onSession: remember, onProgress: (done, total) => setProgress({ done, total }),
      });
      remember(null); form.current?.reset(); setProgress({ done: 0, total: 0 }); setMessage("uploaded"); onUploaded();
    } catch (error) {
      setMessage(operation.signal.aborted ? "paused" : error instanceof Error && error.message === "different_file" ? "differentFile" : "uploadFailed");
    } finally { setBusy(false); controller.current = null; }
  };
  const cancel = async () => {
    const current = draftRef.current;
    if (!current) return;
    setCancelling(true);
    try {
      const id = current.id ?? (await mediaApi<{ video_id: string }>("/uploads", { method: "POST", json: current.request, headers: { "Idempotency-Key": current.key } })).video_id;
      await mediaApi(`/uploads/${id}`, { method: "DELETE" });
      remember(null); setProgress({ done: 0, total: 0 }); setMessage("cancelled"); onUploaded();
    } catch { setMessage("uploadFailed"); } finally { setCancelling(false); }
  };
  return <section className="studio-upload" aria-labelledby="upload-title">
    <div><h2 id="upload-title">{t("uploadTitle")}</h2>{draft ? <div className="studio-resume" role="status"><p>{t("resumeNotice")}</p>{draft.request.title ? <strong>{draft.request.title}</strong> : null}</div> : null}</div>
    <form ref={form} onSubmit={(e) => void submit(e)} className="studio-form">
      <div><label htmlFor="media-file">{t("chooseFile")}</label><input id="media-file" className="c-input" type="file" name="file" accept="video/mp4,video/webm,video/quicktime" required disabled={busy || cancelling} aria-describedby="file-help" /><p className="source-note" id="file-help">{t("fileHelp")}</p></div>
      <fieldset disabled={busy || cancelling || Boolean(draft)} className="studio-metadata">
        <div><label htmlFor="media-title">{t("videoTitle")}</label><input id="media-title" name="title" className="c-input" maxLength={160} required /></div>
        <div><label htmlFor="media-description">{t("description")}</label><textarea id="media-description" name="description" className="c-textarea" rows={3} maxLength={2000} /></div>
        <div className="studio-fields"><div><label htmlFor="media-category">{t("topic")}</label><select id="media-category" className="c-select" name="category">{MEDIA_CATEGORIES.map((c) => <option key={c} value={c}>{t(`categories.${c}`)}</option>)}</select></div><div><label htmlFor="media-language">{t("language")}</label><select id="media-language" className="c-select" name="language"><option value="en">English</option><option value="zh">中文</option><option value="bilingual">English / 中文</option></select></div></div>
      </fieldset>
      <label className="studio-rights"><input type="checkbox" name="rights" required disabled={busy || cancelling} />{t("rights")}</label>
      {progress.total ? <div className="studio-progress" role="status"><progress value={progress.done} max={progress.total} aria-label={t("uploadProgress")} /><span>{t("partsUploaded", { done: progress.done, total: progress.total })}</span></div> : null}
      {message ? <p role={["uploadFailed", "invalidSize", "invalidType", "differentFile"].includes(message) ? "alert" : "status"}>{t(message)}</p> : null}
      <div className="l-cluster"><button type="submit" className="c-btn c-btn--action" disabled={busy || cancelling}>{busy ? t("uploading") : draft ? t("resumeUpload") : t("upload")}</button>
        {busy ? <button className="c-btn c-btn--secondary" type="button" onClick={() => controller.current?.abort()}>{t("pauseUpload")}</button> : draft ? <button className="media-text-button" type="button" disabled={cancelling} onClick={() => void cancel()}>{cancelling ? t("saving") : t("cancelUpload")}</button> : null}</div>
    </form>
  </section>;
}

export function CreatorStudio({ ownerId, review = false }: { ownerId: number; review?: boolean }) {
  const t = useTranslations("media");
  const client = useQueryClient();
  const resource = review ? "/review" : "/me/videos";
  const list = useInfiniteQuery({ queryKey: ["media-studio", resource, ownerId], initialPageParam: "",
    queryFn: ({ pageParam }) => mediaApi<VideoPage>(`${resource}${pageParam ? `?cursor=${encodeURIComponent(pageParam)}` : ""}`),
    getNextPageParam: (page) => page.next_cursor || undefined,
    refetchInterval: (query) => query.state.data?.pages.some((page) => page.videos.some((v) => ["initializing", "uploading", "queued", "processing"].includes(v.state))) ? 3000 : false,
    retry: 1,
  });
  const update = () => { void client.invalidateQueries({ queryKey: ["media-studio"] }); void client.invalidateQueries({ queryKey: ["media-feed"] }); };
  const videos = [...new Map((list.data?.pages.flatMap((p) => p.videos) ?? []).map((video) => [video.id, video])).values()];
  return <div className="l-container media-studio">
    {!review ? <UploadForm ownerId={ownerId} onUploaded={update} /> : null}
    <section className="studio-library" aria-labelledby="library-title"><div className="section-row"><h2 id="library-title" className="t-h2">{review ? t("reviewTitle") : t("yourVideos")}</h2><button className="media-text-button" disabled={list.isFetching} onClick={() => void list.refetch()}>{t("refresh")}</button></div>
      {list.isPending ? <p role="status">{t("loading")}</p> : null}
      {list.isError ? <LoadState title={t("studioError")} error><button className="c-btn c-btn--secondary" onClick={() => void list.refetch()}>{t("retry")}</button></LoadState> : null}
      {!list.isPending && !list.isError && !videos.length ? <LoadState title={review ? t("reviewEmpty") : t("studioEmpty")} /> : null}
      {videos.map((video) => <StudioVideo key={video.id} video={video} review={review} onUpdate={update} />)}
      {list.isFetchNextPageError ? <p role="alert">{t("moreError")}</p> : null}
      {list.hasNextPage ? <button className="c-btn c-btn--secondary" disabled={list.isFetchingNextPage} onClick={() => void list.fetchNextPage()}>{list.isFetchingNextPage ? t("loading") : list.isFetchNextPageError ? t("retry") : t("loadMore")}</button> : null}
    </section>
  </div>;
}
