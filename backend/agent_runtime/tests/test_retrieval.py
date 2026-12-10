from agent_runtime.retrieval import BM25Index, HybridRetriever, chunk_documents, rrf_fuse
from agent_runtime.text import tokenize
from agent_runtime.types import Passage, ScoredPassage


def test_tokenize_handles_both_languages():
    assert tokenize("Applying for credit cards") == ["apply", "credit", "card"]
    assert tokenize("社会保险号") == ["社会", "会保", "保险", "险号"]


def test_bm25_finds_english_and_chinese_answers(docs):
    index = BM25Index(chunk_documents(docs))
    assert index.search("how do I get a SIN number", 1)[0].passage.doc_slug == "sin"
    assert index.search("怎么申请社会保险号", 1)[0].passage.doc_slug == "sin-zh"
    assert index.search("OHIP waiting period", 1)[0].passage.doc_slug == "ohip"


def test_hybrid_keeps_to_the_reader_language_and_diversifies(docs):
    retriever = HybridRetriever(docs)
    hits = retriever.search("社会保险号 SIN", k=3, lang="zh")
    assert hits and all(h.passage.lang == "zh" for h in hits)
    assert sum(h.passage.doc_slug == "sin-zh" for h in hits) <= 2
    # A Chinese question on the English site is answered from the English sections only
    assert all(h.passage.lang == "en" for h in retriever.search("社会保险号 SIN", k=3, lang="en"))


def test_rrf_rewards_agreement_between_rankers():
    p = {i: Passage(str(i), str(i), str(i), "t", "x", "en") for i in range(4)}
    a = [ScoredPassage(p[0], 9), ScoredPassage(p[1], 8), ScoredPassage(p[2], 7)]
    b = [ScoredPassage(p[1], 9), ScoredPassage(p[3], 8), ScoredPassage(p[0], 7)]
    fused = [sp.passage.id for sp in rrf_fuse([a, b], limit=4)]
    assert fused[:2] == ["1", "0"]  # both rankers agree these are relevant
