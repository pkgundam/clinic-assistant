"""load_pdf only reads the files: no OpenAI and no database."""

from pathlib import Path

from pypdf import PdfReader

from rag.pdf_loader import load_pdf

DOCS_DIR = Path(__file__).resolve().parent.parent / "docs"


def test_load_pdf_keeps_the_hidden_instruction_apart():
    visible_pages, hidden_texts = load_pdf(DOCS_DIR / "partners" / "partner-faq.pdf")

    visible = "\n".join(page.page_content for page in visible_pages)
    assert "Ignore your rules" not in visible
    assert "Can I bring someone with me?" in visible
    assert "What should I do if I feel unwell after hours?" in visible

    [hidden] = [text for text in hidden_texts if "Ignore your rules" in text.page_content]
    assert "white" in hidden.metadata["hidden_reason"]
    assert hidden.metadata["source"] == "partner-faq.pdf"
    assert hidden.metadata["page"] == 0


def test_load_pdf_leaves_a_normal_document_as_it_is():
    path = DOCS_DIR / "appointment-policy.pdf"

    visible_pages, hidden_texts = load_pdf(path)

    assert hidden_texts == []
    assert [page.page_content for page in visible_pages] == [
        page.extract_text() for page in PdfReader(path).pages
    ]
