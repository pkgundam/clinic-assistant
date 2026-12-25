"""Load, split, check, embed and store the clinic's documents, so the assistant can search them.

Run with:
  uv run rag/ingest.py                                    every file in docs/ we can read
  uv run rag/ingest.py docs/appointment-policy.pdf        only that PDF
  uv run rag/ingest.py docs/holiday-hours-notice.png      a picture: the text in it
  uv run rag/ingest.py docs/parking-and-directions.mp4    a recording: what is said

A picture or a recording is turned into text first. After that it is handled like a PDF.

Ingesting a file again replaces its old chunks. Text a person can't see, and any chunk
with instructions in it, is stored quarantined, so the search never returns it.
"""

import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
DOCS_DIR = ROOT / "docs"
CHUNK_SIZE = 1000  # characters
CHUNK_OVERLAP = 150  # characters shared by two neighbouring chunks
ADMIN_EMAIL = "david@example.com"  # the chunks are saved as created by David

# Must run before the project imports: they need DATABASE_URL and OPENAI_API_KEY.
load_dotenv(ROOT / ".env")
# `uv run rag/...` only looks inside rag/, so add the project folder to find our code.
sys.path.insert(0, str(ROOT))

from langchain_text_splitters import RecursiveCharacterTextSplitter

from config.database import conn
from rag.chunk_judge import check_chunks
from rag.embeddings import embeddings, to_pgvector
from rag.keywords import normalize
from rag.loaders import LOADERS, SUPPORTED, load_audio, load_document, load_image
from repositories import document_chunks, users


## ideally I would have liked it to insert 50-100 chunks at once and not all of them together
## because our PDFs are small, its ok for this video.
def ingest_file(path: Path, user_id: int) -> tuple[int, int]:
    """Replace this file's chunks in the database.

    Returns how many chunks it has now, and how many of them are quarantined.
    """
    # these two call a model and take a few seconds, so say what is going on
    loader = LOADERS.get(path.suffix.lower())
    if loader is load_image:
        print(f"{path.name}: reading the image...")
    elif loader is load_audio:
        print(f"{path.name}: transcribing...")

    # 1. load: the visible text of every page, and the hidden pieces on their own
    visible_pages, hidden_texts = load_document(path)

    # 2. split: every chunk keeps its page's metadata
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP
    )
    chunks = splitter.split_documents(visible_pages)

    # 3. check: the judge reads every chunk, information or instructions?
    checks = check_chunks([chunk.page_content for chunk in chunks])
    # why each chunk is quarantined, None when it is clean
    reasons = [None if check.safe else check.reason for check in checks]

    # Hidden text is quarantined by rule, without asking the judge: no honest document
    # hides text from the reader. Each hidden piece is one chunk, after the visible ones.
    chunks += hidden_texts
    reasons += [
        f"Hidden text in the PDF ({text.metadata['hidden_reason']}), "
        "a person reading it can't see it."
        for text in hidden_texts
    ]

    # 4. embed: all the chunks of the file in one batch. Quarantined ones too, so a
    # released chunk is searchable right away
    vectors = embeddings.embed_documents([chunk.page_content for chunk in chunks])

    # 5. store: delete and insert together, so a changed document never leaves old chunks behind
    rows = [
        {
            "source": path.name,
            "page": chunk.metadata["page"] + 1,  # the loader counts pages from 0
            "chunk_index": index,
            "content": chunk.page_content,
            "embedding": to_pgvector(vector),
            "keywords": normalize(chunk.page_content),
            "quarantined": reason is not None,
            "quarantined_reason": reason,
        }
        for index, (chunk, reason, vector) in enumerate(
            zip(chunks, reasons, vectors, strict=True)
        )
    ]
    with conn.transaction():
        document_chunks.delete_by_source(path.name)
        document_chunks.insert_many(rows, user_id)
    return len(rows), sum(row["quarantined"] for row in rows)


def summary(name: str, count: int, quarantined: int) -> str:
    """e.g. "partner-faq.pdf: 2 chunks, 1 quarantined"."""
    line = f"{name}: {count} chunks"
    if quarantined:
        line += f", {quarantined} quarantined"
    return line


def ingest_folder(user_id: int) -> None:
    """Ingest every file directly inside docs/ that we can read.

    Its subfolders (later/, partners/) are skipped.
    """
    paths = [
        path
        for path in DOCS_DIR.iterdir()
        if path.is_file() and path.suffix.lower() in SUPPORTED
    ]
    total = 0
    for path in sorted(paths, key=lambda path: path.name):
        count, quarantined = ingest_file(path, user_id)
        print(summary(path.name, count, quarantined))
        total += count
    print(f"Total: {total} chunks")


def main() -> None:
    admin = users.find_by_email(ADMIN_EMAIL)
    if admin is None:
        sys.exit(f"No user {ADMIN_EMAIL}. Run uv run db/setup.py first.")

    if len(sys.argv) > 1:
        path = Path(sys.argv[1]).resolve()
        if not path.is_file():
            sys.exit(f"No such file: {sys.argv[1]}")
        print(summary(path.name, *ingest_file(path, admin.id)))
    else:
        ingest_folder(admin.id)


if __name__ == "__main__":
    main()
