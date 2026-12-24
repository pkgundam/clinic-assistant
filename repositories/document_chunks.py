from config.database import conn
from models.document_chunk import ChunkMatch


def delete_by_source(source: str) -> int:
    """Delete every chunk of one file. Returns how many rows were deleted."""
    return conn.execute("delete from document_chunks where source = %s", (source,)).rowcount


def insert_many(rows: list[dict], user_id: int) -> None:
    """Save chunks. Each row has source, page, chunk_index, content and embedding (as text)."""
    with conn.cursor() as cur:
        cur.executemany(
            "insert into document_chunks "
            "(source, page, chunk_index, content, embedding, created_by, updated_by) "
            "values (%(source)s, %(page)s, %(chunk_index)s, %(content)s, %(embedding)s, "
            "        %(user_id)s, %(user_id)s)",
            [{**row, "user_id": user_id} for row in rows],
        )


def search(question_vector: str, k: int = 3) -> list[ChunkMatch]:
    """Return the k chunks closest to the question, the closest first.

    <=> is pgvector's cosine distance. 1 - distance = similarity, higher is closer.
    """
    rows = conn.execute(
        "select source, page, content, 1 - (embedding <=> %s::vector) as similarity "
        "from document_chunks where not void_sw "
        "order by embedding <=> %s::vector limit %s",
        (question_vector, question_vector, k),
    ).fetchall()
    return [ChunkMatch(**row) for row in rows]


def count_by_source() -> list[dict]:
    """[{"source", "count"}, ...], only for printing what is in the table."""
    return conn.execute(
        "select source, count(*) as count from document_chunks "
        "where not void_sw group by source order by source"
    ).fetchall()
