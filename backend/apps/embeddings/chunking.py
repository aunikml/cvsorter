"""Text chunking utilities for splitting structured CV Markdown into embeddable chunks."""

from dataclasses import dataclass


@dataclass
class ChunkPayload:
    chunk_index: int
    section_name: str
    content: str


class SectionChunker:
    """Splits CV sections into bounded chunks with overlap for semantic embedding."""

    DEFAULT_MAX_CHARS = 1200
    DEFAULT_OVERLAP_CHARS = 150

    @classmethod
    def chunk_sections(
        cls,
        sections: dict[str, str],
        max_chars: int = DEFAULT_MAX_CHARS,
        overlap_chars: int = DEFAULT_OVERLAP_CHARS,
    ) -> list[ChunkPayload]:
        chunks: list[ChunkPayload] = []
        index = 0

        for section_name, body in sections.items():
            cleaned = (body or "").strip()
            if not cleaned:
                continue

            if len(cleaned) <= max_chars:
                chunks.append(
                    ChunkPayload(
                        chunk_index=index,
                        section_name=section_name[:120],
                        content=f"## {section_name}\n{cleaned}",
                    )
                )
                index += 1
                continue

            start = 0
            while start < len(cleaned):
                end = min(start + max_chars, len(cleaned))
                slice_text = cleaned[start:end].strip()
                if slice_text:
                    chunks.append(
                        ChunkPayload(
                            chunk_index=index,
                            section_name=section_name[:120],
                            content=f"## {section_name}\n{slice_text}",
                        )
                    )
                    index += 1
                if end >= len(cleaned):
                    break
                start = max(end - overlap_chars, start + 1)

        return chunks
