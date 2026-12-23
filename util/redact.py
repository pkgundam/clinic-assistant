import re

from langsmith import traceable

SSN_PATTERN = re.compile(r"\b\d{3}[-\s]?\d{2}[-\s]?\d{4}\b")


# The input is the raw question, so LangSmith only gets its length, never the text.
# The output is already redacted, so it is safe to keep.
@traceable(
    name="redact",
    process_inputs=lambda inputs: {"text_length": len(inputs["text"])},
)
def redact(text: str) -> str:
    """Replace any social security number in the text with [REDACTED SSN]."""
    return SSN_PATTERN.sub("[REDACTED SSN]", text)
