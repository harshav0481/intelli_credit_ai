"""
Document chunker for LLM processing. Splits large documents into overlapping chunks.
"""
from __future__ import annotations

import re
from typing import List


DEFAULT_CHUNK_SIZE = 3000
DEFAULT_OVERLAP = 300


def chunk_text(
    text: str,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    overlap: int = DEFAULT_OVERLAP,
    split_by: str = "sentence",
) -> List[str]:
    """
    Split text into overlapping chunks suitable for LLM context windows.

    Args:
        text: Raw document text
        chunk_size: Max characters per chunk
        overlap: Overlap between consecutive chunks
        split_by: "sentence" (prefer sentence boundaries) or "char" (hard split)

    Returns:
        List of text chunks
    """
    text = (text or "").strip()
    if not text:
        return []

    if len(text) <= chunk_size:
        return [text]

    if split_by == "sentence":
        return _chunk_by_sentences(text, chunk_size, overlap)
    return _chunk_by_chars(text, chunk_size, overlap)


def _chunk_by_sentences(text: str, chunk_size: int, overlap: int) -> List[str]:
    """Split by sentence boundaries when possible."""
    sentences = re.split(r'(?<=[.!?])\s+', text)
    chunks: List[str] = []
    current: List[str] = []
    current_len = 0

    for sent in sentences:
        sent = sent.strip()
        if not sent:
            continue
        sent_len = len(sent) + 1  # +1 for space

        if current_len + sent_len > chunk_size and current:
            chunk_text = " ".join(current)
            chunks.append(chunk_text)

            # Overlap: keep last N chars worth of overlap
            overlap_chars = overlap
            overlap_sentences: List[str] = []
            overlap_len = 0
            for s in reversed(current):
                if overlap_len + len(s) + 1 <= overlap_chars:
                    overlap_sentences.insert(0, s)
                    overlap_len += len(s) + 1
                else:
                    break
            current = overlap_sentences
            current_len = sum(len(s) + 1 for s in current) - 1

        current.append(sent)
        current_len += sent_len

    if current:
        chunks.append(" ".join(current))

    return chunks


def _chunk_by_chars(text: str, chunk_size: int, overlap: int) -> List[str]:
    """Hard split by character count with overlap."""
    chunks: List[str] = []
    start = 0
    while start < len(text):
        end = min(start + chunk_size, len(text))
        chunk = text[start:end]
        chunks.append(chunk)
        start = end - overlap
        if start >= len(text):
            break
    return chunks
