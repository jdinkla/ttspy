"""Text preprocessing utilities for TTS."""

import re
from collections.abc import Callable

from .models import TextUnit


def strip_markdown(text: str) -> str:
    """Remove markdown formatting, keeping plain text for natural speech.

    Strips headers, bold, italic, links, images, code blocks, etc.
    """
    # Remove code blocks (fenced)
    text = re.sub(r"```[\s\S]*?```", "", text)
    # Remove inline code
    text = re.sub(r"`([^`]+)`", r"\1", text)
    # Remove images ![alt](url)
    text = re.sub(r"!\[([^\]]*)\]\([^)]+\)", r"\1", text)
    # Remove links [text](url)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    # Remove headers (# ... )
    text = re.sub(r"^#{1,6}\s+", "", text, flags=re.MULTILINE)
    # Remove bold **text** or __text__
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"__(.+?)__", r"\1", text)
    # Remove italic *text* or _text_ (but not mid-word underscores)
    text = re.sub(r"(?<!\w)\*(.+?)\*(?!\w)", r"\1", text)
    text = re.sub(r"(?<!\w)_(.+?)_(?!\w)", r"\1", text)
    # Remove strikethrough ~~text~~
    text = re.sub(r"~~(.+?)~~", r"\1", text)
    # Remove blockquote markers
    text = re.sub(r"^>\s?", "", text, flags=re.MULTILINE)
    # Remove horizontal rules
    text = re.sub(r"^[-*_]{3,}\s*$", "", text, flags=re.MULTILINE)
    # Remove HTML tags
    text = re.sub(r"<[^>]+>", "", text)
    # Collapse multiple blank lines into two
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _is_all_caps_line(line: str) -> bool:
    """Check if a line is predominantly ALL CAPS text."""
    alpha_chars = [c for c in line if c.isalpha()]
    if len(alpha_chars) < 6:
        return False
    upper_ratio = sum(1 for c in alpha_chars if c.isupper()) / len(alpha_chars)
    if upper_ratio <= 0.6:
        return False
    words = line.split()
    upper_words = sum(1 for w in words if any(c.isupper() for c in w) and w == w.upper()
                      and any(c.isalpha() for c in w))
    return upper_words >= 2


def _caps_line_to_speech(line: str) -> str:
    """Convert an ALL CAPS line to title case, preserving parenthesized acronyms."""
    # Extract parenthesized acronyms before title-casing
    acronyms: dict[str, str] = {}
    paren_pattern = re.compile(r"\([A-Z]{2,}\)")
    for match in paren_pattern.finditer(line):
        placeholder = f"__ACRONYM{len(acronyms)}__"
        acronyms[placeholder] = match.group()
    # Replace acronyms with placeholders
    modified = line
    for placeholder, original in acronyms.items():
        modified = modified.replace(original, placeholder, 1)
    # Title-case
    modified = modified.title()
    # Restore acronyms
    for placeholder, original in acronyms.items():
        modified = modified.replace(placeholder.title(), original)
        modified = modified.replace(placeholder, original)
    return modified


def normalize_for_speech(text: str) -> str:
    """Normalize text for natural TTS speech.

    Transforms symbols, currency, ALL CAPS, and other formatting
    that TTS engines tend to misread.
    """
    # ALL CAPS lines → title case (before symbol transforms to avoid re-casing)
    lines = text.split("\n")
    for i, line in enumerate(lines):
        if _is_all_caps_line(line):
            lines[i] = _caps_line_to_speech(line)
    text = "\n".join(lines)
    # § → "Section "
    text = text.replace("§", "Section ")
    # $18,440 → "18,440 dollars"
    text = re.sub(r"\$(\d[\d,]*(?:\.\d{1,2})?)", r"\1 dollars", text)
    # WILDFIRE+LIABILITY → "WILDFIRE and LIABILITY" (letter+letter around +)
    text = re.sub(r"([A-Za-z])\+([A-Za-z])", r"\1 and \2", text)
    # ADT^A01 → "ADT A01" (word char around ^)
    text = re.sub(r"(\w)\^(\w)", r"\1 \2", text)
    # v3.2 / V3.2 → "version 3.2" (word-boundary v + digits.digits)
    text = re.sub(r"\bv(\d+\.\d+)", r"version \1", text, flags=re.IGNORECASE)
    # Collapse multiple spaces
    text = re.sub(r"  +", " ", text)
    return text


# Where to split a paragraph that is too long, best place first: after a sentence, then between words.
_SPLIT_POINTS = (r"(?<=[.!?])(?=\s)|(?<=[。！？])", r"(?=\s)")


def split_text_into_chunks(text: str, max_length: int = 5000, unit: TextUnit = "characters") -> list[str]:
    """Split text into chunks of at most ``max_length``, at paragraph boundaries.

    1. Split by paragraphs (\\n\\n)
    2. Greedily accumulate paragraphs into chunks up to max_length
    3. If a single paragraph exceeds the limit, split by sentences. A sentence
       that is too long is split between words, a word between characters.

    Args:
        text: The text to split.
        max_length: Maximum length of a chunk, counted in ``unit``.
        unit: "characters", or "bytes" for the UTF-8 size (umlauts take 2 bytes, CJK 3).
    """

    def fits(chunk: str) -> bool:
        return (len(chunk.encode("utf-8")) if unit == "bytes" else len(chunk)) <= max_length

    chunks: list[str] = []
    current_chunk = ""

    for para in (p.strip() for p in text.split("\n\n")):
        if not para:
            continue
        joined = f"{current_chunk}\n\n{para}" if current_chunk else para
        if fits(joined):
            current_chunk = joined
            continue
        if current_chunk:
            chunks.append(current_chunk)
        if fits(para):
            current_chunk = para
        else:
            chunks.extend(_split_long(para, fits, _SPLIT_POINTS))
            current_chunk = ""

    if current_chunk:
        chunks.append(current_chunk)

    return chunks


def _split_long(text: str, fits: Callable[[str], bool], split_points: tuple[str, ...]) -> list[str]:
    """Split text that doesn't fit at the first split point, using the next ones for pieces still too long."""
    if len(text) < 2:
        return [text]
    pieces = re.split(split_points[0], text) if split_points else list(text)
    chunks: list[str] = []
    current = ""
    for piece in pieces:
        if fits((current + piece).strip()):
            current += piece
            continue
        if current.strip():
            chunks.append(current.strip())
        if fits(piece.strip()):
            current = piece
        else:
            *full, current = _split_long(piece.strip(), fits, split_points[1:])
            chunks.extend(full)
    if current.strip():
        chunks.append(current.strip())
    return chunks
