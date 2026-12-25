from config.database import conn
from models.document_chunk import ChunkMatch


def delete_by_source(source: str) -> int:
    """Delete every chunk of one file. Returns how many rows were deleted."""
    return conn.execute("delete from document_chunks where source = %s", (source,)).rowcount


def insert_many(rows: list[dict], user_id: int) -> None:
    """Save chunks. Each row has source, page, chunk_index, content, embedding (as text),
    keywords (normalized text, Postgres turns it into a tsvector), quarantined and
    quarantined_reason.
    """
    with conn.cursor() as cur:
        cur.executemany(
            "insert into document_chunks "
            "(source, page, chunk_index, content, embedding, keywords, "
            " quarantined, quarantined_reason, created_by, updated_by) "
            "values (%(source)s, %(page)s, %(chunk_index)s, %(content)s, %(embedding)s, "
            "        to_tsvector('english', %(keywords)s), "
            "        %(quarantined)s, %(quarantined_reason)s, %(user_id)s, %(user_id)s)",
            [{**row, "user_id": user_id} for row in rows],
        )


def search_by_meaning(question_vector: str, k: int) -> list[ChunkMatch]:
    """Return the k chunks closest to the question, the closest first.

    <=> is pgvector's cosine distance. 1 - distance = similarity, higher is closer.
    """
    rows = conn.execute(
        "select id, source, page, content, 1 - (embedding <=> %s::vector) as score "
        "from document_chunks where not void_sw and not quarantined "
        "order by embedding <=> %s::vector limit %s",
        (question_vector, question_vector, k),
    ).fetchall()
    return [ChunkMatch(**row) for row in rows]


def search_by_keywords(words: str, k: int) -> list[ChunkMatch]:
    """Return the k chunks that match the words best, the best first.

    @@ means "matches". ts_rank is higher when the chunk has more of the words.
    """
    rows = conn.execute(
        "select id, source, page, content, ts_rank(keywords, query) as score "
        "from document_chunks, websearch_to_tsquery('english', %s) as query "
        "where not void_sw and not quarantined and keywords @@ query "
        "order by score desc limit %s",
        (words, k),
    ).fetchall()
    return [ChunkMatch(**row) for row in rows]


def list_quarantined() -> list[dict]:
    """The chunks the front desk still has to decide, newest first."""
    return conn.execute(
        "select id, source, page, content, quarantined_reason, created_at "
        "from document_chunks where quarantined and not void_sw "
        "order by created_at desc, id"
    ).fetchall()


def release(chunk_id: int, user_id: int) -> bool:
    """Put a quarantined chunk back into the search.

    Returns False if there is no quarantined chunk with this id.
    """
    cursor = conn.execute(
        "update document_chunks set quarantined = false, updated_by = %s, updated_at = now() "
        "where id = %s and quarantined and not void_sw",
        (user_id, chunk_id),
    )
    return cursor.rowcount == 1


def reject(chunk_id: int, user_id: int) -> bool:
    """Remove a quarantined chunk for good (void_sw).

    Returns False if there is no quarantined chunk with this id.
    """
    cursor = conn.execute(
        "update document_chunks set void_sw = true, updated_by = %s, updated_at = now() "
        "where id = %s and quarantined and not void_sw",
        (user_id, chunk_id),
    )
    return cursor.rowcount == 1


def list_for_evals() -> list[dict]:
    """Every chunk the search can return: [{"source", "page", "content"}, ...].

    The order is the same after every ingest, so a seed picks the same chunks.
    """
    return conn.execute(
        "select source, page, content from document_chunks "
        "where not void_sw and not quarantined order by source, chunk_index"
    ).fetchall()


def count_by_source() -> list[dict]:
    """[{"source", "count"}, ...], only for printing what is in the table."""
    return conn.execute(
        "select source, count(*) as count from document_chunks "
        "where not void_sw group by source order by source"
    ).fetchall()
