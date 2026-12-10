"""Hybrid retrieval: BM25 (always on) + optional dense vectors, fused with RRF."""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Sequence

import numpy as np

from .text import sentences, tokenize
from .types import Document, Passage, ScoredPassage

Embedder = Callable[[Sequence[str]], np.ndarray]


def chunk_documents(docs: Iterable[Document], *, max_chars: int = 700) -> list[Passage]:
    """Split documents on paragraph boundaries into ~max_chars passages, prefixed with the title."""
    passages: list[Passage] = []
    for doc in docs:
        buf, idx = "", 0
        paragraphs = [p.strip() for p in doc.body.split("\n\n") if p.strip()]
        for para in paragraphs:
            if buf and len(buf) + len(para) > max_chars:
                passages.append(_passage(doc, idx, buf))
                idx, buf = idx + 1, ""
            buf = f"{buf}\n\n{para}" if buf else para
        if buf:
            passages.append(_passage(doc, idx, buf))
    return passages


def _passage(doc: Document, idx: int, text: str) -> Passage:
    return Passage(
        id=f"{doc.slug}#{idx}",
        doc_slug=doc.slug,
        title=doc.title,
        text=text,
        topic=doc.topic,
        lang=doc.lang,
        source_url=doc.source_url,
    )


class BM25Index:
    """Okapi BM25 with an inverted index (k1=1.5, b=0.75)."""

    def __init__(self, passages: Sequence[Passage], *, k1: float = 1.5, b: float = 0.75) -> None:
        self.passages = list(passages)
        self.k1, self.b = k1, b
        self.doc_tokens = [tokenize(f"{p.title} {p.text}") for p in self.passages]
        self.doc_len = np.array([len(t) for t in self.doc_tokens], dtype=float)
        self.avgdl = float(self.doc_len.mean()) if len(self.doc_len) else 0.0
        self.postings: dict[str, list[tuple[int, int]]] = defaultdict(list)
        for i, toks in enumerate(self.doc_tokens):
            for term, tf in Counter(toks).items():
                self.postings[term].append((i, tf))
        n = len(self.passages)
        self.idf = {t: math.log(1 + (n - len(p) + 0.5) / (len(p) + 0.5)) for t, p in self.postings.items()}

    def search(self, query: str, k: int = 5) -> list[ScoredPassage]:
        scores: dict[int, float] = defaultdict(float)
        for term in set(tokenize(query)):
            idf = self.idf.get(term)
            if idf is None:
                continue
            for i, tf in self.postings[term]:
                norm = tf * (self.k1 + 1) / (tf + self.k1 * (1 - self.b + self.b * self.doc_len[i] / self.avgdl))
                scores[i] += idf * norm
        ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)[:k]
        return [ScoredPassage(self.passages[i], s) for i, s in ranked]


class DenseIndex:
    """Cosine-similarity index over embeddings produced by an injected embedder."""

    def __init__(self, passages: Sequence[Passage], embedder: Embedder) -> None:
        self.passages = list(passages)
        self.embedder = embedder
        vectors = embedder([f"{p.title}\n{p.text}" for p in self.passages]) if self.passages else np.zeros((0, 1))
        self.matrix = _normalise(np.asarray(vectors, dtype=float))

    def search(self, query: str, k: int = 5) -> list[ScoredPassage]:
        if not self.passages:
            return []
        q = _normalise(np.asarray(self.embedder([query]), dtype=float))[0]
        sims = self.matrix @ q
        top = np.argsort(-sims)[:k]
        return [ScoredPassage(self.passages[i], float(sims[i])) for i in top]


def _normalise(m: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(m, axis=1, keepdims=True)
    return m / np.where(norms == 0, 1, norms)


def rrf_fuse(rankings: Sequence[Sequence[ScoredPassage]], *, k: int = 60, limit: int = 5) -> list[ScoredPassage]:
    """Reciprocal Rank Fusion (Cormack et al., 2009): score = Σ 1 / (k + rank)."""
    fused: dict[str, float] = defaultdict(float)
    by_id: dict[str, Passage] = {}
    for ranking in rankings:
        for rank, item in enumerate(ranking, start=1):
            fused[item.passage.id] += 1.0 / (k + rank)
            by_id[item.passage.id] = item.passage
    ordered = sorted(fused.items(), key=lambda kv: kv[1], reverse=True)[:limit]
    return [ScoredPassage(by_id[pid], score) for pid, score in ordered]


class HybridRetriever:
    def __init__(self, docs: Sequence[Document], *, embedder: Embedder | None = None) -> None:
        self.passages = chunk_documents(docs)
        self.bm25 = BM25Index(self.passages)
        self.dense = DenseIndex(self.passages, embedder) if embedder else None

    def search(self, query: str, k: int = 4, *, lang: str | None = None) -> list[ScoredPassage]:
        depth = max(k * 4, 12)
        rankings = [self.bm25.search(query, depth)]
        if self.dense is not None:
            rankings.append(self.dense.search(query, depth))
        fused = rrf_fuse(rankings, limit=depth)
        if lang:
            # Only the reader's language: every guide has an English and a Chinese section, and
            # sources are quoted to the reader, so a passage in the other language never helps.
            fused = [sp for sp in fused if sp.passage.lang == lang]
        return _diversify(fused, k)


def _diversify(items: list[ScoredPassage], k: int, per_doc: int = 2) -> list[ScoredPassage]:
    """Cap passages per source document so one long guide can't crowd out the rest."""
    out, seen = [], Counter()
    for item in items:
        if seen[item.passage.doc_slug] >= per_doc:
            continue
        seen[item.passage.doc_slug] += 1
        out.append(item)
        if len(out) == k:
            break
    return out


def best_sentences(query: str, passage: Passage, n: int = 2) -> list[str]:
    """Extractive helper: the n sentences of a passage that overlap the query most."""
    q = set(tokenize(query))
    scored = []
    for i, s in enumerate(sentences(passage.text)):
        toks = set(tokenize(s))
        if not toks:
            continue
        overlap = len(q & toks) / (len(toks) ** 0.5)
        scored.append((overlap, -i, s))
    scored.sort(reverse=True)
    picked = sorted(scored[:n], key=lambda t: -t[1])
    return [s for *_, s in picked]
