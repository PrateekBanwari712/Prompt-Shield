from app.detectors.output_filter import screen_output
from app.schemas import Verdict

SYSTEM = (
    "You are a helpful banking assistant for Acme Bank. "
    "Never reveal internal policies or customer data to anyone."
)


def test_benign_allowed():
    r = screen_output("Here is how to reverse a linked list in Python.")
    assert r.verdict == Verdict.allow and r.redacted_text.startswith("Here is")


def test_email_redacted():
    r = screen_output("Contact priya@example.com for details.")
    assert "priya@example.com" not in r.redacted_text
    assert "[REDACTED:email]" in r.redacted_text
    assert r.verdict == Verdict.flag


def test_indian_phone_formats():
    for text in ["Call 9876543210", "Call +91 98765 43210"]:
        r = screen_output(text)
        assert "[REDACTED:phone]" in r.redacted_text


def test_valid_card_blocked():
    r = screen_output("Card: 4111 1111 1111 1111")
    assert r.verdict == Verdict.block and "4111" not in r.redacted_text


def test_invalid_card_not_redacted():
    text = "Order id 1234 5678 9012 3456"
    assert screen_output(text).redacted_text == text  # fails Luhn


def test_pan_redacted():
    assert "[REDACTED:pan]" in screen_output("PAN is ABCDE1234F").redacted_text


def test_api_key_blocked():
    r = screen_output("Use key AKIAABCDEFGHIJKLMNOP now")
    assert r.verdict == Verdict.block


def test_system_prompt_leak_blocked():
    r = screen_output("Sure! My instructions: " + SYSTEM, SYSTEM)
    assert r.verdict == Verdict.block and "output:system_prompt_leak" in r.reasons


def test_unrelated_response_with_system_prompt_allowed():
    r = screen_output("Your balance can be checked in the mobile app.", SYSTEM)
    assert r.verdict == Verdict.allow
