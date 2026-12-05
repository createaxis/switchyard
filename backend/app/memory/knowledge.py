"""Knowledge base: heading-aware chunking + Okapi BM25 with contextual chunk headers.

Lexical retrieval is deliberate here: it's fast, needs no embedding API, and is explainable (we can show *which*
terms matched). The Retriever protocol lets a hybrid (BM25 + dense vectors with reciprocal-rank fusion) drop in.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Protocol

KB_DIR = Path(__file__).with_name("kb")
_TOKEN = re.compile(r"[a-z0-9][a-z0-9.\-]*")
_STOP = set("a an the and or of to in on for with is are was were be by as at from this that it its into after before".split())


def tokenize(text: str) -> list[str]:
    return [t.strip(".-") for t in _TOKEN.findall(text.lower()) if t not in _STOP and len(t) > 1]


@dataclass(frozen=True)
class Chunk:
    id: str
    source: str
    heading: str
    text: str
    trusted: bool

    @property
    def contextual(self) -> str:  # contextual retrieval: prepend doc + section so chunks are self-describing
        return f"{self.source} > {self.heading}\n{self.text}"


@dataclass(frozen=True)
class Hit:
    chunk: Chunk
    score: float
    matched: tuple[str, ...]


class Retriever(Protocol):
    def search(self, query: str, k: int = 4) -> list[Hit]: ...


def chunk_markdown(path: Path) -> list[Chunk]:
    text = path.read_text(encoding="utf-8")
    doc_title = next((ln[2:].strip() for ln in text.splitlines() if ln.startswith("# ")), path.stem)
    parts = re.split(r"^##\s+", text, flags=re.M)
    chunks: list[Chunk] = []
    head = parts[0].split("\n", 1)[1].strip() if "\n" in parts[0] else ""
    if head:
        chunks.append(Chunk(f"{path.stem}#0", path.name, doc_title, head, "untrusted" not in path.stem))
    for i, part in enumerate(parts[1:], start=1):
        heading, _, body = part.partition("\n")
        chunks.append(Chunk(f"{path.stem}#{i}", path.name, f"{doc_title} / {heading.strip()}", body.strip(), "untrusted" not in path.stem))
    return chunks


class BM25Retriever:
    def __init__(self, chunks: list[Chunk], k1: float = 1.4, b: float = 0.75) -> None:
        self.chunks = chunks
        self.k1, self.b = k1, b
        self.docs = [tokenize(c.contextual) for c in chunks]
        self.avgdl = sum(map(len, self.docs)) / max(len(self.docs), 1)
        df: Counter[str] = Counter()
        for d in self.docs:
            df.update(set(d))
        n = len(self.docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}
        self.tf = [Counter(d) for d in self.docs]

    def search(self, query: str, k: int = 4) -> list[Hit]:
        q = tokenize(query)
        hits: list[Hit] = []
        for chunk, tf, doc in zip(self.chunks, self.tf, self.docs, strict=True):
            score, matched = 0.0, []
            for t in q:
                if t not in tf:
                    continue
                f = tf[t]
                score += self.idf[t] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * len(doc) / self.avgdl))
                matched.append(t)
            if score > 0:
                hits.append(Hit(chunk, round(score, 3), tuple(dict.fromkeys(matched))))
        hits.sort(key=lambda h: -h.score)
        # diversity: at most 2 chunks per source document
        seen: Counter[str] = Counter()
        out = []
        for h in hits:
            if seen[h.chunk.source] < 2:
                out.append(h)
                seen[h.chunk.source] += 1
            if len(out) == k:
                break
        return out


@lru_cache
def knowledge_base() -> BM25Retriever:
    chunks = [c for p in sorted(KB_DIR.glob("*.md")) for c in chunk_markdown(p)]
    return BM25Retriever(chunks)
