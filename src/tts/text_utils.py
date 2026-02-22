"""Text preprocessing utilities for TTS."""

import re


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


def split_text_into_chunks(text: str, max_chars: int = 5000) -> list[str]:
    """Split text into chunks at paragraph boundaries.

    1. Split by paragraphs (\\n\\n)
    2. Greedily accumulate paragraphs into chunks up to max_chars
    3. If a single paragraph exceeds the limit, split by sentences
    """
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    chunks: list[str] = []
    current_chunk = ""

    for para in paragraphs:
        if len(para) > max_chars:
            # Flush current chunk first
            if current_chunk:
                chunks.append(current_chunk.strip())
                current_chunk = ""
            # Split long paragraph by sentences
            sentences = re.split(r"(?<=[.!?])\s+", para)
            sentence_chunk = ""
            for sentence in sentences:
                if sentence_chunk and len(sentence_chunk) + len(sentence) + 1 > max_chars:
                    chunks.append(sentence_chunk.strip())
                    sentence_chunk = ""
                if sentence_chunk:
                    sentence_chunk += " " + sentence
                else:
                    sentence_chunk = sentence
            if sentence_chunk:
                chunks.append(sentence_chunk.strip())
        elif current_chunk and len(current_chunk) + len(para) + 2 > max_chars:
            chunks.append(current_chunk.strip())
            current_chunk = para
        else:
            if current_chunk:
                current_chunk += "\n\n" + para
            else:
                current_chunk = para

    if current_chunk:
        chunks.append(current_chunk.strip())

    return chunks
