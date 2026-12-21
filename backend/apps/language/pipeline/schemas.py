"""The weekly reading's fixed JSON shape (pydantic). The frontend reads exactly these fields."""

from __future__ import annotations

import warnings
from typing import Literal

from pydantic import BaseModel, Field


class Bilingual(BaseModel):
    en: str
    zh: str


# ---- model outputs ------------------------------------------------------------------------
class SentenceTranslation(BaseModel):
    id: str
    zh: str = Field(min_length=1)


class TranslationBatch(BaseModel):
    translations: list[SentenceTranslation]


class Chunk(BaseModel):
    text: str
    role: str = Field(description="Grammatical role, e.g. subject, main verb, object, relative clause, adverbial")
    zh: str


class LongSentence(BaseModel):
    sentence_id: str
    chunks: list[Chunk] = Field(min_length=2)
    explanation_zh: str
    explanation_en: str = Field("", description="The same explanation in plain English, for the English site")


class VocabularyItem(BaseModel):
    word: str
    lemma: str
    pos: str
    ipa: str = ""
    cefr: Literal["A1", "A2", "B1", "B2", "C1", "C2"]
    meaning_zh: str
    meaning_en: str
    sentence_id: str
    collocations: list[str] = Field(default_factory=list, max_length=4)
    example: Bilingual


# "register" is part of the JSON contract; it only shadows ABCMeta.register, which pydantic warns about.
warnings.filterwarnings("ignore", message='Field name "register"', category=UserWarning)


class IdiomItem(BaseModel):
    phrase: str
    meaning_zh: str
    meaning_en: str
    register: Literal["casual", "neutral", "formal", "coarse"]
    sentence_id: str
    note_zh: str = ""


class IeltsWriting(BaseModel):
    expression: str
    function: str = Field(description="What it does in an essay: contrast, concession, example, cause, conclusion...")
    example: str
    zh: str


class IeltsSpeaking(BaseModel):
    expression: str
    topic: str
    example: str
    zh: str


class Ielts(BaseModel):
    writing: list[IeltsWriting]
    speaking: list[IeltsSpeaking]


class LanguageNotes(BaseModel):
    long_sentences: list[LongSentence]
    vocabulary: list[VocabularyItem]
    idioms: list[IdiomItem] = Field(default_factory=list)
    ielts: Ielts


class QuizItem(BaseModel):
    question: str
    options: list[str] = Field(min_length=3, max_length=4)
    answer_index: int = Field(ge=0, le=3)
    explanation_zh: str
    explanation_en: str = Field("", description="The same explanation in English")


class SummaryQuiz(BaseModel):
    summary: Bilingual
    discussion: list[Bilingual]
    quiz: list[QuizItem]


class GuidedNotes(BaseModel):
    """For headline-only picks: background and what to watch for, no article text."""

    background: Bilingual
    pre_reading: list[VocabularyItem]
    watch_for: list[IdiomItem]


# ---- the stored payload -------------------------------------------------------------------
class Sentence(BaseModel):
    id: str
    en: str
    zh: str


class Paragraph(BaseModel):
    id: str
    sentences: list[Sentence]


class Meta(BaseModel):
    title: str
    source: str
    author: str = ""
    url: str
    published_at: str | None = None
    license: str = ""
    license_url: str = ""
    attribution: str = ""
    word_count: int
    cefr: str
    read_minutes: int
    topics: list[str] = Field(default_factory=list)


class WeeklyPayload(BaseModel):
    meta: Meta
    summary: Bilingual
    paragraphs: list[Paragraph] = Field(default_factory=list)
    long_sentences: list[LongSentence] = Field(default_factory=list)
    vocabulary: list[VocabularyItem] = Field(default_factory=list)
    idioms: list[IdiomItem] = Field(default_factory=list)
    ielts: Ielts | None = None
    discussion: list[Bilingual] = Field(default_factory=list)
    quiz: list[QuizItem] = Field(default_factory=list)
    background: Bilingual | None = None  # guided mode only
