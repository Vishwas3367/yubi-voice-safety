from voice_safety.preprocessing.redaction import redact_text


def test_redacts_pan_and_email():
    result = redact_text("PAN ABCDE1234F email user@example.com")
    assert result.contains_pii
    assert "[PAN]" in result.redacted
    assert "[EMAIL]" in result.redacted
    assert "ABCDE1234F" not in result.redacted
