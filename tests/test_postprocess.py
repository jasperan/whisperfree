"""Unit tests for the smart-formatting brain (postprocess.py)."""

from whisperfree.postprocess import (
    capitalize_sentences,
    format_email_phones,
    parse_command,
    smart_format,
    words_to_digits,
)


def test_punctuation_words_basic():
    out = smart_format("hello comma this is a test period", auto_period=False)
    assert out == "Hello, this is a test."


def test_multiword_punctuation_longest_match():
    out = smart_format("is this a question mark", auto_period=False)
    assert out == "Is this a?"


def test_exclamation_and_colon():
    out = smart_format("wow exclamation point warning colon danger", auto_period=False)
    assert out == "Wow! Warning: danger"


def test_newline_newparagraph():
    out = smart_format("first line new line second line new paragraph third line", auto_period=False)
    assert out == "First line\nsecond line\n\nThird line"


def test_quotes():
    out = smart_format("she said open quote hello close quote", auto_period=False)
    assert out == 'She said "hello"'


def test_auto_period():
    out = smart_format("hello world")
    assert out == "Hello world."


def test_auto_period_respects_existing():
    assert smart_format("hello world!") == "Hello world!"
    assert smart_format("what time is it?") == "What time is it?"


def test_standalone_i_capitalized():
    out = smart_format("i think i can")
    assert out == "I think I can."


def test_sentence_capitalization_after_punct():
    out = smart_format("hello period how are you question mark i am fine", auto_period=False)
    assert out == "Hello. How are you? I am fine"


def test_numbers_to_digits():
    assert words_to_digits("five five five one two three four") == "5551234"
    assert words_to_digits("call me at nine one one") == "call me at 911"


def test_email_formatting():
    out = format_email_phones("my email is jasper at example dot com")
    assert out == "my email is jasper@example.com"


def test_phone_grouping():
    out = format_email_phones("my number is 5551234")
    assert out == "my number is 555-1234"
    out = format_email_phones("reach me at 4155551234")
    assert out == "reach me at (415) 555-1234"


def test_full_email_phone_pipeline():
    out = smart_format(
        "my email is jasper at example dot com and my phone is five five five one two three four",
        auto_period=False,
    )
    assert out == "My email is jasper@example.com and my phone is 555-1234"


def test_filler_whitespace_normalized():
    out = smart_format("hello   comma    world  period", auto_period=False)
    assert out == "Hello, world."


def test_empty_input():
    assert smart_format("") == ""
    assert smart_format("   ") == ""


def test_doubled_punctuation_deduped():
    # whisper often adds its own punctuation around spoken punctuation words
    out = smart_format("add punctuation period. Question mark.", auto_period=False)
    assert out == "Add punctuation.?"


def test_whisper_merged_email():
    # whisper sometimes merges the domain: "jasper at example.com"
    out = format_email_phones("my email is jasper at example.com")
    assert out == "my email is jasper@example.com"


def test_ellipsis_from_dot_dot_dot():
    out = smart_format("dot dot dot", auto_period=False)
    assert out == "…"


def test_deduped_exclamation_and_question():
    assert smart_format("wow exclamation point!") == "Wow!"
    assert smart_format("really question mark?") == "Really?"


# --------------------------------------------------------------------------- #
# Command parsing
# --------------------------------------------------------------------------- #


def test_parse_command_basic():
    assert parse_command("press enter") == "enter"
    assert parse_command("Press Enter.") == "enter"
    assert parse_command("hit return") == "enter"
    assert parse_command("undo") == "undo"
    assert parse_command("select all") == "select_all"
    assert parse_command("delete that") == "delete_last"
    assert parse_command("scratch that") == "delete_last"


def test_parse_command_prefix_tolerance():
    assert parse_command("press enter now") == "enter"
    assert parse_command("please press tab") == "tab"
    assert parse_command("can you press escape") == "escape"


def test_parse_command_unknown():
    assert parse_command("make me a sandwich") is None
    assert parse_command("") is None


def test_capitalize_sentences():
    out = capitalize_sentences("first. second! third? fourth")
    assert out == "First. Second! Third? Fourth"


def test_parse_command_no_false_positive_on_dictation():
    # "enter" alone is ambiguous; only explicit command phrases should match
    assert parse_command("enter") == "enter"  # documented alias
    assert parse_command("I want to enter the building") is None
