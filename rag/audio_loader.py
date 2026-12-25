"""Read a voice recording or a video: OpenAI speech-to-text writes down what is said."""

from pathlib import Path

from langchain_core.documents import Document
from langsmith import traceable
from openai import OpenAI

AUDIO_MODEL = "gpt-4o-transcribe"
MAX_BYTES = 25 * 1024 * 1024  # the API's limit


# The API takes an .mp4 as it is, so a video needs nothing extra.
#
# Only what is said is written down. Text shown on screen and never said is not caught:
# that would need a vision model on the frames.
@traceable(name="speech to text")
def load_audio(path: Path) -> list[Document]:
    """One Document with the transcript. A recording is one page, page 0."""
    if path.stat().st_size > MAX_BYTES:
        raise ValueError(f"{path.name} is over 25 MB, split it first")

    client = OpenAI()
    with path.open("rb") as file:
        transcript = client.audio.transcriptions.create(model=AUDIO_MODEL, file=file)
    metadata = {"source": path.name, "page": 0}
    return [Document(page_content=transcript.text, metadata=metadata)]
