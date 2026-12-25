"""The one place that says how text becomes keywords.

Both rag/ingest.py and the keyword search import from here, so the chunks and the
question are always changed the SAME way.
"""

import re


def normalize(text: str) -> str:
    """Lowercase, and remove the dash from codes: "NP-20" becomes "np20".

    Postgres splits NP-20 into two words (np and -20) but keeps NP20 as one (np20),
    so without this the two never match. Words like follow-up (no digits) and phone
    numbers like 010-4400 (start with a digit) are left alone.
    """
    return re.sub(r"\b([a-z]+)-(\d+)\b", r"\1\2", text.lower())
