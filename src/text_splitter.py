"""Minimal text splitting strategies for imported project files."""

from __future__ import annotations

from pathlib import Path

from .project_store import ImportedFile

DEFAULT_RECURSIVE_SEPARATORS = ("\n\n", "\n", "。", "！", "？", ". ", "! ", "? ", " ")


def split_content(
    content: str,
    strategy: str,
    chunk_size: int = 1500,
    chunk_overlap: int = 200,
) -> list[str]:
    normalized = content.strip()
    if not normalized:
        return []
    _validate_chunk_settings(chunk_size, chunk_overlap)
    if strategy == "recursive":
        return _split_recursive(normalized, chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    if strategy in {"text", "character"}:
        return _split_text(normalized, chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    raise ValueError(f"Unsupported split strategy: {strategy}")


def split_imported_file(
    imported_file: ImportedFile,
    strategy: str,
    chunk_size: int = 1500,
    chunk_overlap: int = 200,
) -> list[str]:
    content = Path(imported_file.stored_path).read_text(encoding="utf-8")
    return split_content(
        content,
        strategy=strategy,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
    )


def _validate_chunk_settings(chunk_size: int, chunk_overlap: int) -> None:
    if chunk_size <= 0:
        raise ValueError("chunk_size must be greater than zero.")
    if chunk_overlap < 0:
        raise ValueError("chunk_overlap must be zero or greater.")
    if chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap must be smaller than chunk_size.")


def _split_text(content: str, chunk_size: int, chunk_overlap: int) -> list[str]:
    return _sliding_window_chunks(content, chunk_size=chunk_size, chunk_overlap=chunk_overlap)


def _split_recursive(content: str, chunk_size: int, chunk_overlap: int) -> list[str]:
    base_chunks = _recursive_split(content, chunk_size=chunk_size, separators=DEFAULT_RECURSIVE_SEPARATORS)
    merged_chunks: list[str] = []

    for chunk in base_chunks:
        if len(chunk) <= chunk_size:
            merged_chunks.append(chunk)
            continue
        merged_chunks.extend(_sliding_window_chunks(chunk, chunk_size=chunk_size, chunk_overlap=0))

    if chunk_overlap == 0:
        return merged_chunks

    overlapped_chunks: list[str] = []
    for index, chunk in enumerate(merged_chunks):
        if index == 0:
            overlapped_chunks.append(chunk)
            continue
        prefix = merged_chunks[index - 1][-chunk_overlap:]
        combined = f"{prefix}{chunk}" if prefix else chunk
        overlapped_chunks.append(combined[-chunk_size:])
    return overlapped_chunks


def _recursive_split(content: str, chunk_size: int, separators: tuple[str, ...]) -> list[str]:
    if len(content) <= chunk_size:
        return [content]
    if not separators:
        return _sliding_window_chunks(content, chunk_size=chunk_size, chunk_overlap=0)

    separator = separators[0]
    remainder = separators[1:]

    if separator and separator in content:
        pieces = [piece.strip() for piece in content.split(separator) if piece.strip()]
        if len(pieces) > 1:
            chunks: list[str] = []
            current = ""
            for piece in pieces:
                candidate = piece if not current else f"{current}{separator}{piece}"
                if len(candidate) <= chunk_size:
                    current = candidate
                    continue
                if current:
                    chunks.extend(_recursive_split(current, chunk_size=chunk_size, separators=remainder))
                current = piece
            if current:
                chunks.extend(_recursive_split(current, chunk_size=chunk_size, separators=remainder))
            return chunks

    return _recursive_split(content, chunk_size=chunk_size, separators=remainder)


def _sliding_window_chunks(content: str, chunk_size: int, chunk_overlap: int) -> list[str]:
    step = chunk_size - chunk_overlap
    chunks: list[str] = []
    start = 0
    while start < len(content):
        chunk = content[start : start + chunk_size].strip()
        if chunk:
            chunks.append(chunk)
        start += step
    return chunks
