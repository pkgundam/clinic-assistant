"""The one place that knows which loader reads which file."""

from pathlib import Path

from langchain_core.documents import Document

from rag.audio_loader import load_audio
from rag.image_loader import load_image
from rag.pdf_loader import load_pdf

LOADERS = {
    ".pdf": load_pdf,
    ".png": load_image,
    ".jpg": load_image,
    ".jpeg": load_image,
    ".mp3": load_audio,
    ".m4a": load_audio,
    ".wav": load_audio,
    ".mp4": load_audio,
}
SUPPORTED = LOADERS.keys()  # the file types we can read


def load_document(path: Path) -> tuple[list[Document], list[Document]]:
    """Returns (pages, hidden_texts), whatever kind of file it is."""
    extension = path.suffix.lower()
    if extension not in LOADERS:
        raise ValueError(f"can't read {extension} files")

    loader = LOADERS[extension]
    if loader is load_pdf:
        return load_pdf(path)
    # a picture or a recording has no hidden text
    return loader(path), []
