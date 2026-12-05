from __future__ import annotations

import re
import unicodedata

from voice_safety.api.schemas import ConversationTurn
from voice_safety.preprocessing.redaction import RedactionResult, redact_text

_WHITESPACE = re.compile(r"\s+")


def normalize_text(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = text.replace("\u00a0", " ")
    text = _WHITESPACE.sub(" ", text).strip()
    return text


def normalize_conversation(turns: list[ConversationTurn]) -> list[dict]:
    messages: list[dict] = []
    for i, turn in enumerate(turns):
        original = turn.text
        normalized = normalize_text(original)
        redaction: RedactionResult = redact_text(normalized)
        messages.append(
            {
                "sequence": i,
                "speaker": turn.speaker,
                "original_text": original,
                "normalized_text": normalized,
                "redacted_text": redaction.redacted,
                "contains_pii": redaction.contains_pii,
            }
        )
    return messages
