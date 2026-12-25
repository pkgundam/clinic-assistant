"""Read a PDF page by page, and separate the text a person can see from the hidden text."""

from pathlib import Path

from langchain_core.documents import Document
from pypdf import PageObject, PdfReader

MIN_FONT_SIZE = 4  # smaller than this, nobody can read it
WHITE = 0.95  # every colour value above this is white, or as good as


# A PDF can have text a person never sees: tiny, white on white. The model reads it
# all the same, so we take it out of the page and hand it back on its own.
#
# Not caught: text hidden behind an image or placed outside the page. Also not caught:
# colours set in another way than rg and g, and a colour that changes in the middle
# of one text block.
def visible_text(page: PageObject) -> tuple[str, list[tuple[str, str]]]:
    """The visible text of one page, and its hidden pieces as (text, why it's hidden)."""
    fill = (0.0, 0.0, 0.0)  # the colour the text is painted in, black until the PDF says
    saved = []  # q saves the colour, Q brings it back
    pieces = []
    hidden = []

    def remember_colour(operator, args, cm, tm):
        nonlocal fill
        if operator == b"rg":  # red, green, blue, each 0 to 1
            fill = tuple(float(value) for value in args)
        elif operator == b"g":  # one grey value, 0 to 1
            fill = (float(args[0]),) * 3
        elif operator == b"q":
            saved.append(fill)
        elif operator == b"Q" and saved:
            fill = saved.pop()

    def keep_visible(text, cm, tm, font_dict, font_size):
        size = font_size * abs(tm[3]) if tm[3] else font_size
        tiny = size < MIN_FONT_SIZE
        white = all(value > WHITE for value in fill)

        if text.strip() and (tiny or white):
            reason = "white text" if white else "tiny text"
            if tiny:
                reason += f", {round(size)}pt"
            print(
                f"found hidden text on page {page.page_number + 1} ({reason}): "
                f"{text.strip()[:60]}"
            )
            hidden.append((text.strip(), reason))
            pieces.append("\n")  # so the lines around it don't stick together
        else:
            pieces.append(text)

    page.extract_text(
        visitor_operand_before=remember_colour, visitor_text=keep_visible
    )
    return "".join(pieces), hidden


def load_pdf(path: Path) -> tuple[list[Document], list[Document]]:
    """Returns (visible_pages, hidden_texts). Pages are counted from 0.

    visible_pages has one Document per page, hidden_texts one per hidden piece.
    """
    visible_pages = []
    hidden_texts = []
    for number, page in enumerate(PdfReader(path).pages):
        text, hidden = visible_text(page)
        metadata = {"source": path.name, "page": number}
        visible_pages.append(Document(page_content=text, metadata=metadata))
        hidden_texts += [
            Document(page_content=piece, metadata={**metadata, "hidden_reason": reason})
            for piece, reason in hidden
        ]
    return visible_pages, hidden_texts
