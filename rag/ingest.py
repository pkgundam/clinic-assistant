"""Load, split, embed and store the clinic's documents, so the assistant can search them.

Run with:
  uv run rag/ingest.py                               every PDF in docs/
  uv run rag/ingest.py docs/appointment-policy.pdf   only that file

Ingesting a file again replaces its old chunks.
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

from langchain_community.document_loaders import PyPDFLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter

from config.database import conn
from rag.embeddings import embeddings, to_pgvector
from rag.keywords import normalize
from repositories import document_chunks, users


## ideally I would have liked it to insert 50-100 chunks at once and not all of them together
## because our PDFs are small, its ok for this video.
def ingest_file(path: Path, user_id: int) -> int:
    """Replace this file's chunks in the database. Returns how many chunks it has now."""
    # 1. load: one Document per page, with the page number in its metadata
    pages = PyPDFLoader(path).load()

    # 2. split: every chunk keeps its page's metadata
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP
    )
    chunks = splitter.split_documents(pages)

    # 3. embed: all the chunks of the file in one batch
    vectors = embeddings.embed_documents([chunk.page_content for chunk in chunks])

    # 4. store: delete and insert together, so a changed document never leaves old chunks behind
    rows = [
        {
            "source": path.name,
            "page": chunk.metadata["page"] + 1,  # the loader counts pages from 0
            "chunk_index": index,
            "content": chunk.page_content,
            "embedding": to_pgvector(vector),
            "keywords": normalize(chunk.page_content),
        }
        for index, (chunk, vector) in enumerate(zip(chunks, vectors, strict=True))
    ]
    with conn.transaction():
        document_chunks.delete_by_source(path.name)
        document_chunks.insert_many(rows, user_id)
    return len(rows)


def ingest_folder(user_id: int) -> None:
    """Ingest every PDF directly inside docs/. docs/later/ is for later, so it is skipped."""
    total = 0
    for path in sorted(DOCS_DIR.glob("*.pdf")):
        count = ingest_file(path, user_id)
        print(f"{path.name}: {count} chunks")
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
        print(f"{path.name}: {ingest_file(path, admin.id)} chunks")
    else:
        ingest_folder(admin.id)


if __name__ == "__main__":
    main()
