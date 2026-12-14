"""Deterministic, source-bound recursive chunks and parent references."""

from __future__ import annotations

import re
from dataclasses import dataclass

from demo.assistant.models import Source, digest


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    parent_id: str
    text: str
    parent_text: str
    input_hash: str
    ordinal: int


def chunk(source: Source, max_chars: int = 1800) -> list[Chunk]:
    if max_chars < 200:
        raise ValueError("Chunk limit is too small")
    # Newlines are normalized; numbers, case, punctuation and internal spaces survive.
    text = source.text.replace("\r\n", "\n").replace("\r", "\n").strip()
    sections = re.split(r"(?m)(?=^#{1,4} )", text)
    result: list[Chunk] = []
    for section in sections:
        section = section.strip()
        if not section:
            continue
        parent_id = digest([source.storage_id, source.version, section])
        paragraphs = re.split(r"\n\s*\n", section)
        buffer = ""
        pieces: list[str] = []
        for paragraph in paragraphs:
            # A pathological long line is cut at sentence/word boundaries first.
            atoms = re.split(r"(?<=[.!?])\s+", paragraph)
            for atom in atoms:
                while len(atom) > max_chars:
                    cut = atom.rfind(" ", 0, max_chars)
                    cut = cut if cut >= max_chars // 2 else max_chars
                    if buffer:
                        pieces.append(buffer)
                        buffer = ""
                    pieces.append(atom[:cut].strip())
                    atom = atom[cut:].strip()
                if len(buffer) + len(atom) + 2 > max_chars and buffer:
                    pieces.append(buffer)
                    buffer = ""
                buffer = (buffer + "\n" + atom).strip()
        if buffer:
            pieces.append(buffer)
        for piece in pieces:
            ordinal = len(result)
            result.append(
                Chunk(
                    digest([source.storage_id, source.version, ordinal, piece]),
                    parent_id,
                    piece,
                    section[:12000],
                    digest(piece),
                    ordinal,
                )
            )
    return result
