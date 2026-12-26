"""Rebuild the SDE deck's local audio and API allowlist. See docs/CONTENT-SOURCES.md.

Use Python 3.12 with kokoro-onnx==0.5.0 and lameenc. Only the resulting MP3s ship.
"""

import hashlib
import json
import re
import subprocess
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "src/content/words.json"
REV = "707b475535483e45dacb65643fb7a13e445ac693"
BASE = f"https://raw.githubusercontent.com/designfuchen/word-atlas/{REV}"
KOKORO = (
    "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0"
)
WEIGHTS = {
    "kokoro-v1.0.onnx": "7d5df8ecf7d4b1878015a32686053fd0eebe2bc377234608764cc0ef3636a6c5",
    "voices-v1.0.bin": "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d",
}
# Keep the intended part of speech and engineering reading for ambiguous words.
LOCAL = set(
    "extract estimate increment decrement convert overload attribute abstract object insert defect "
    "instrument invalid read row update archive compact construct".split()
)
SAY = {
    "REST": "rest",
    "GraphQL": "graph Q L",
    "DOM": "dom",
    "virtual DOM": "virtual dom",
    "deque": "deck",
    "quicksort": "quick sort",
    "trie": "try",
    "subclass": "sub class",
    "refactor": "ree factor",
    "rebase": "ree base",
    "submodule": "sub module",
    "monorepo": "mono repo",
    "deduplicate": "dee duplicate",
    "enqueue": "en queue",
    "dequeue": "dee queue",
    "dereference": "dee reference",
    "deserialize": "dee serialize",
    "rerender": "ree render",
    "backfill": "back fill",
    "denormalize": "dee normalize",
    "upsert": "up sert",
    "daemon": "demon",
    "middleware": "middle ware",
    "lockfile": "lock file",
    "boolean": "boolean",
    "changelog": "change log",
    "backpressure": "back pressure",
    "webhook": "web hook",
    "dropdown": "drop down",
    "allowlist": "allow list",
    "runbook": "run book",
    "keep-alive": "keep alive",
    "detached HEAD": "detached head",
    "setup": "set up",
    "teardown": "tare down",
    "rollback": "roll back",
    "IP address": "I P address",
    "JavaScript": "Java Script",
    "TypeScript": "Type Script",
    "HTML": "H T M L",
    "CSS": "C S S",
    "URL": "U R L",
    "cache": "cash",
    "CPU usage": "C P U usage",
}


def download(url, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    data = subprocess.check_output(
        ["curl", "-fsSL", "--retry", "3", "--max-time", "420", url]
    )
    path.write_bytes(data)


def atlas_words(words, cache):
    source = cache / "word-atlas.json"
    if not source.exists():
        download(f"{BASE}/data/word-atlas.json", source)
    atlas = {e["w"]: e for e in json.loads(source.read_text())}
    return {
        w: atlas[w]
        for w in words
        if w in atlas and w not in LOCAL and w not in IPA and atlas[w]["id"] == w
    }


def clip(root, accent, word):
    return root / accent / (word.lower().replace(" ", "-") + ".mp3")


def fetch_atlas(words, cache, target):
    atlas = atlas_words(words, cache)

    def one(pair):
        accent, w = pair
        path = clip(target, accent, w)
        if not path.exists():
            download(f"{BASE}/public/atlas/audio/{accent}/{w}.mp3", path)
        validate(path)

    with ThreadPoolExecutor(5) as pool:
        list(pool.map(one, ((a, w) for w in atlas for a in ("uk", "us"))))


def validate(path):
    data = path.read_bytes()
    if len(data) < 850 or not (data.startswith(b"ID3") or data[0] == 255):
        raise ValueError(path)


# Explicit stress for verbs and technical terms frequently misread in isolation.
IPA = {
    "extract": ("ɪkˈstɹækt", "ɪkˈstɹækt"),
    "estimate": ("ˈɛstɪmeɪt", "ˈɛstəmeɪt"),
    "increment": ("ˈɪŋkɹɪmɛnt", "ˈɪŋkɹəmɛnt"),
    "decrement": ("ˈdɛkɹɪmɛnt", "ˈdɛkɹəmɛnt"),
    "overload": ("ˈəʊvələʊd", "ˈoʊvɚloʊd"),
    "abstract": ("æbˈstɹækt", "æbˈstɹækt"),
    "insert": ("ɪnˈsɜːt", "ɪnˈsɜːɹt"),
    "instrument": ("ˈɪnstɹʊmɛnt", "ˈɪnstɹəmɛnt"),
    "update": ("ʌpˈdeɪt", "ʌpˈdeɪt"),
    "coroutine": ("ˈkəʊɹuːtiːn", "ˈkoʊɹuːtiːn"),
    "reentrant": ("ɹiːˈɛntɹənt", "ɹiːˈɛntɹənt"),
    "JSON": ("ˈdʒeɪsən", "ˈdʒeɪsən"),
    "retry": ("ɹiːˈtɹaɪ", "ɹiːˈtɹaɪ"),
}


def pronunciation(tokenizer, w, accent):
    if w in IPA:
        return IPA[w][0 if accent == "uk" else 1]
    lang = "en-gb" if accent == "uk" else "en-us"
    text = SAY.get(w, w)
    phones = tokenizer.phonemize(text, lang)
    if w.startswith("asynchronous"):
        phones = "ˌeɪsˈɪŋkɹənəs" + (
            " " + tokenizer.phonemize("job", lang) if w.endswith(" job") else ""
        )
    if w.startswith("idempot"):
        phones = "ˌaɪdəmˈpoʊtənt" if w == "idempotent" else "ˌaɪdəmˈpoʊtənsi kˈiː"
        if accent == "uk":
            phones = phones.replace("oʊ", "əʊ")
    return phones


def synthesize(words, cache, target, accents=("uk", "us")):
    import lameenc
    import numpy as np
    import onnxruntime as ort
    from kokoro_onnx import Kokoro

    for name, digest in WEIGHTS.items():
        path = cache / name
        if not path.exists():
            download(f"{KOKORO}/{name}", path)
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(f"Unexpected hash for {name}")
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 2
    session = ort.InferenceSession(
        str(cache / "kokoro-v1.0.onnx"),
        sess_options=opts,
        providers=["CPUExecutionProvider"],
    )
    tts = Kokoro.from_session(session, str(cache / "voices-v1.0.bin"))
    atlas = atlas_words(words, cache)
    for accent in accents:
        lang, voice = ("en-gb", "bf_emma") if accent == "uk" else ("en-us", "af_heart")
        for i, w in enumerate(words):
            path = clip(target, accent, w)
            if w in atlas or path.exists():
                continue
            phones = pronunciation(tts.tokenizer, w, accent)
            samples, rate = tts.create(
                phones + ".", lang=lang, voice=voice, speed=0.94, is_phonemes=True
            )
            peak = np.max(np.abs(samples))
            if not np.isfinite(peak) or peak < 0.005 or len(samples) < rate / 5:
                raise ValueError((w, accent))
            pcm = np.pad(samples * (28500 / peak), (1000, 1800)).astype("<i2")
            enc = lameenc.Encoder()
            enc.set_in_sample_rate(rate)
            enc.set_channels(1)
            enc.set_bit_rate(64)
            enc.set_quality(2)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(enc.encode(pcm.tobytes()) + enc.flush())
            validate(path)
            if i % 50 == 0:
                print(accent, i, w, flush=True)


def main():
    rows = json.loads(SOURCE.read_text())
    words = [r["word"] for r in rows]
    if (
        len(words) != 1000
        or len({w.lower() for w in words}) != 1000
        or not all(re.fullmatch(r"[a-zA-Z -]{1,40}", w) for w in words)
    ):
        raise ValueError("Expected 1,000 unique SDE terms")
    counts = Counter(row["topic"] for row in rows)
    if len(counts) != 20 or set(counts.values()) != {50}:
        raise ValueError("Expected 20 topics of 50 terms each")
    target = ROOT / "public/words"
    if len({clip(target, "uk", w) for w in words}) != len(words):
        raise ValueError("Audio file name collision")
    if len(sys.argv) == 2:
        cache = Path(sys.argv[1])
        fetch_atlas(words, cache, target)
        synthesize(words, cache, target)
    for w in words:
        for a in ("uk", "us"):
            validate(clip(target, a, w))
    (ROOT.parent / "backend/apps/language/data/words.json").write_text(
        json.dumps(words, indent=2) + "\n"
    )


if __name__ == "__main__":
    main()
