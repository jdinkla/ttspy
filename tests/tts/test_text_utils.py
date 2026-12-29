"""Tests for tts.text_utils — strip_markdown, normalize_for_speech, split_text_into_chunks."""

import pytest

from tts.text_utils import (
    _caps_line_to_speech,
    _is_all_caps_line,
    normalize_for_speech,
    split_text_into_chunks,
    strip_markdown,
)

# --- strip_markdown ---


class TestStripMarkdown:
    def test_removes_fenced_code_blocks(self):
        text = "Before\n```python\nprint('hi')\n```\nAfter"
        assert "print" not in strip_markdown(text)
        assert "Before" in strip_markdown(text)
        assert "After" in strip_markdown(text)

    def test_removes_inline_code(self):
        assert strip_markdown("Use `foo()` here") == "Use foo() here"

    def test_removes_images_keeps_alt(self):
        assert strip_markdown("![alt text](image.png)") == "alt text"

    def test_removes_links_keeps_text(self):
        assert strip_markdown("[click here](https://example.com)") == "click here"

    def test_removes_headers(self):
        assert strip_markdown("# Title") == "Title"
        assert strip_markdown("### Sub") == "Sub"

    def test_removes_bold(self):
        assert strip_markdown("**bold**") == "bold"
        assert strip_markdown("__bold__") == "bold"

    def test_removes_italic(self):
        assert strip_markdown("*italic*") == "italic"
        assert strip_markdown("_italic_") == "italic"

    def test_removes_strikethrough(self):
        assert strip_markdown("~~deleted~~") == "deleted"

    def test_removes_blockquote(self):
        result = strip_markdown("> quoted text")
        assert "quoted text" in result
        assert ">" not in result

    def test_removes_horizontal_rule(self):
        result = strip_markdown("Above\n---\nBelow")
        assert "---" not in result
        assert "Above" in result

    def test_removes_html_tags(self):
        assert strip_markdown("<b>bold</b>") == "bold"

    def test_collapses_blank_lines(self):
        result = strip_markdown("A\n\n\n\n\nB")
        assert "\n\n\n" not in result
        assert "A" in result and "B" in result

    def test_empty_string(self):
        assert strip_markdown("") == ""

    def test_plain_text_unchanged(self):
        text = "Just a normal sentence."
        assert strip_markdown(text) == text

    def test_combined_formatting(self):
        text = "# Header\n\n**Bold** and *italic* with [link](url)"
        result = strip_markdown(text)
        assert "Header" in result
        assert "Bold" in result
        assert "italic" in result
        assert "link" in result
        assert "#" not in result
        assert "**" not in result
        assert "*italic*" not in result


# --- _is_all_caps_line ---


class TestIsAllCapsLine:
    def test_all_caps_line(self):
        assert _is_all_caps_line("FIRE AND ICE OVERVIEW") is True

    def test_mixed_case_line(self):
        assert _is_all_caps_line("Fire and Ice Overview") is False

    def test_short_line_not_caps(self):
        # Fewer than 6 alpha chars
        assert _is_all_caps_line("ABC") is False

    def test_needs_at_least_two_upper_words(self):
        # Only one upper word
        assert _is_all_caps_line("HELLO world stuff here") is False

    def test_with_numbers(self):
        assert _is_all_caps_line("SECTION 42 OVERVIEW") is True

    def test_low_upper_ratio(self):
        assert _is_all_caps_line("Hello World this is normal text") is False


# --- _caps_line_to_speech ---


class TestCapsLineToSpeech:
    def test_basic_title_case(self):
        result = _caps_line_to_speech("FIRE AND ICE")
        assert result == "Fire And Ice"

    def test_preserves_parenthesized_acronyms(self):
        result = _caps_line_to_speech("UNITED STATES (USA) OVERVIEW")
        assert "(USA)" in result
        # Rest should be title-cased
        assert "United States" in result

    def test_multiple_acronyms(self):
        result = _caps_line_to_speech("THE (FBI) AND (CIA) REPORT")
        assert "(FBI)" in result
        assert "(CIA)" in result

    def test_no_acronyms(self):
        result = _caps_line_to_speech("HELLO WORLD")
        assert result == "Hello World"


# --- normalize_for_speech ---


class TestNormalizeForSpeech:
    def test_section_symbol(self):
        assert "Section " in normalize_for_speech("§42")

    def test_dollar_amount(self):
        result = normalize_for_speech("Costs $18,440 total")
        assert "18,440 dollars" in result
        assert "$" not in result

    def test_dollar_with_cents(self):
        result = normalize_for_speech("Price is $9.99")
        assert "9.99 dollars" in result

    def test_plus_between_words(self):
        result = normalize_for_speech("WILDFIRE+LIABILITY")
        assert "WILDFIRE and LIABILITY" in result

    def test_caret_between_words(self):
        result = normalize_for_speech("ADT^A01")
        assert "ADT A01" in result

    def test_version_number_lowercase(self):
        result = normalize_for_speech("Running v3.2 now")
        assert "version 3.2" in result

    def test_version_number_uppercase(self):
        result = normalize_for_speech("Running V3.2 now")
        assert "version 3.2" in result

    def test_collapses_spaces(self):
        result = normalize_for_speech("too   many    spaces")
        assert "  " not in result

    def test_all_caps_line_converted(self):
        result = normalize_for_speech("UNITED STATES OVERVIEW\nNormal line here.")
        # The all-caps line should be title-cased
        assert "UNITED STATES OVERVIEW" not in result
        assert "Normal line here." in result

    def test_plain_text_unchanged(self):
        text = "A normal sentence without special formatting."
        assert normalize_for_speech(text) == text


# --- split_text_into_chunks ---


class TestSplitTextIntoChunks:
    def test_short_text_single_chunk(self):
        text = "Hello world."
        chunks = split_text_into_chunks(text, max_length=100)
        assert len(chunks) == 1
        assert chunks[0] == "Hello world."

    def test_paragraphs_within_limit(self):
        text = "Para one.\n\nPara two.\n\nPara three."
        chunks = split_text_into_chunks(text, max_length=100)
        assert len(chunks) == 1

    def test_paragraphs_exceeding_limit(self):
        text = "A" * 50 + "\n\n" + "B" * 50
        chunks = split_text_into_chunks(text, max_length=60)
        assert len(chunks) == 2
        assert "A" in chunks[0]
        assert "B" in chunks[1]

    def test_long_paragraph_split_by_sentences(self):
        sentences = "First sentence. Second sentence. Third sentence."
        chunks = split_text_into_chunks(sentences, max_length=30)
        assert len(chunks) >= 2
        assert all(len(c) <= 30 for c in chunks)

    def test_empty_string(self):
        assert split_text_into_chunks("") == []

    def test_whitespace_only(self):
        assert split_text_into_chunks("   \n\n   ") == []

    def test_respects_max_length(self):
        text = "Short. " * 200  # ~1400 chars
        chunks = split_text_into_chunks(text, max_length=100)
        assert all(len(c) <= 100 for c in chunks)

    def test_default_max_length(self):
        # Default is 5000
        short_text = "Hello."
        chunks = split_text_into_chunks(short_text)
        assert len(chunks) == 1

    def test_preserves_paragraph_breaks(self):
        text = "Para one.\n\nPara two."
        chunks = split_text_into_chunks(text, max_length=1000)
        assert "\n\n" in chunks[0]

    def test_multiple_paragraphs_accumulate(self):
        paras = ["Word." for _ in range(10)]
        text = "\n\n".join(paras)
        chunks = split_text_into_chunks(text, max_length=1000)
        assert len(chunks) == 1

    @pytest.mark.parametrize("text", [
        "Über die Brücke gehen süße Mädchen täglich. " * 30,
        "\n\n".join(["Größe zählt für Bäcker."] * 30),
        "今日は天気がいいですね。散歩に行きましょう！" * 30,
        "🦜 " * 300,
        "🦜" * 300,
        "ü" * 1000,
    ])
    @pytest.mark.parametrize("limit", [99, 100, 101])
    def test_multibyte_text_stays_within_the_byte_limit(self, text, limit):
        chunks = split_text_into_chunks(text, max_length=limit, unit="bytes")
        assert all(0 < len(c.encode("utf-8")) <= limit for c in chunks)
        assert "".join("".join(chunks).split()) == "".join(text.split())  # nothing lost

    def test_unit_decides_what_is_counted(self):
        text = "ü" * 40 + "\n\n" + "ü" * 40
        assert len(split_text_into_chunks(text, max_length=100)) == 1
        assert len(split_text_into_chunks(text, max_length=100, unit="bytes")) == 2

    def test_long_paragraph_is_split_after_sentences(self):
        chunks = split_text_into_chunks("Schöne Grüße! Bis später. Tschüss.", max_length=30, unit="bytes")
        assert chunks == ["Schöne Grüße! Bis später.", "Tschüss."]
        assert split_text_into_chunks("今日は。明日は。", max_length=15, unit="bytes") == ["今日は。", "明日は。"]

    def test_long_sentence_is_split_between_words(self):
        chunks = split_text_into_chunks("one two three four. Five.", max_length=10)
        assert chunks == ["one two", "three", "four.", "Five."]

    def test_long_word_is_split_between_characters(self):
        assert split_text_into_chunks("abcdefgh ij", max_length=5) == ["abcde", "fgh", "ij"]
