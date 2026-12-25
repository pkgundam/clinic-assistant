from models.document_chunk import ChunkMatch
from rag.rrf import fuse


def chunk(id):
    return ChunkMatch(id, "appointment-policy.pdf", 1, f"chunk {id}", 0.5)


def ids(chunks):
    return [chunk.id for chunk in chunks]


def test_a_chunk_in_both_lists_beats_a_first_place_in_one():
    by_meaning = [chunk(1), chunk(2)]
    by_keywords = [chunk(3), chunk(2)]

    assert ids(fuse(by_meaning, by_keywords))[0] == 2


def test_a_chunk_in_both_lists_comes_back_once():
    assert ids(fuse([chunk(1)], [chunk(1)])) == [1]


def test_empty_lists_give_nothing():
    assert fuse([], []) == []
