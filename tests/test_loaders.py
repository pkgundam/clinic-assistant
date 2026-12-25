"""Which files we can read. No OpenAI and no database: nothing is loaded."""

from pathlib import Path

import pytest

from rag.loaders import SUPPORTED, load_document


def test_load_document_says_no_to_a_file_type_we_cannot_read():
    with pytest.raises(ValueError, match="can't read .docx files"):
        load_document(Path("letter.docx"))


def test_pdfs_pictures_and_videos_are_supported():
    assert {".pdf", ".png", ".mp4"} <= set(SUPPORTED)
