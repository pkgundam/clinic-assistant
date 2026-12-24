# Step-17

now lets add RAG, so our assistant can answer questions from the clinic's own documents
(cancellation fees, insurance, bill codes) instead of from memory. this step is basic RAG:
ingestion (load, split, embed, store) and retrieval as a tool the agent decides to call.

brief:

- the clinic's documents are the PDFs in docs/ (patient-handbook, appointment-policy,
  billing-and-insurance). docs/later/ holds files for later videos, the ingestion skips it
- ingestion, done up front, not when a question comes in:
  1. load: read each PDF page by page, keep the file name and page number (metadata)
  2. split: LangChain's RecursiveCharacterTextSplitter, 1000 characters, 150 overlap
  3. embed: OpenAI text-embedding-3-small, all chunks of a file in one batch
  4. store: one row per chunk in document_chunks (Postgres with the pgvector extension),
     with an HNSW index on the vector column
  5. update: re-ingesting a file first deletes all its old chunks (by file name), then stores the new ones
- one rule we never break: the question is embedded with the SAME model as the chunks.
  so the embedding model lives in one place, and both ingestion and search use it
- retrieval is a tool, search_clinic_policy. the agent decides when to call it:
  embed the question, take the 3 closest chunks (top k = 3), return their text with source and page
- if no chunk is close enough, the tool says nothing was found, and the assistant says it
  couldn't find it and offers the front desk, instead of guessing
- the assistant answers ONLY from what the tool returned, and says where it came from
  ("from our appointment policy, page 2")
- the input guard already sends clinic_question to the agent, so the guard does not change
- I already created the new DB table.

rule for this step:

- do NOT run rag/ingest.py or db/setup.py yourself. I run them.
- do NOT install any package yourself (no uv add, uv sync or pip install).
  whenever a step needs a new package, stop and give me the exact command to run, for example:
  "please run: uv add pypdf"
  then wait until I tell you it is installed before you carry on

implementation steps:

1. packages:
   what it does: a PDF reader, LangChain's PDF loader and LangChain's text splitter.
   - ask me to run: uv add pypdf langchain-community langchain-text-splitters
   - OpenAI embeddings come from langchain-openai, which we already have
   - no pgvector python package: we send a vector to Postgres as text, "[0.1, 0.2, ...]"

2. database:
   what it does: turns on pgvector and creates the table for the chunks.
   - steps/step-17-dml.sql has the SQL. I run it on the dev database myself
   - db/schema.sql: add the same lines (create extension at the top, drop table with the
     other drops, the table and both indexes with the other tables)
   - db/setup.py: add document_chunks to TABLES

3. rag/embeddings.py:
   what it does: the one place that says which embedding model we use, for ingestion and search.
   - EMBEDDING_MODEL = "text-embedding-3-small"
   - embeddings = OpenAIEmbeddings(model=EMBEDDING_MODEL)
   - def to_pgvector(vector: list[float]) -> str: returns str(vector), the text pgvector reads

4. models/document_chunk.py:
   what it does: the dataclasses our repository returns, like every other table.
   - DocumentChunk: one row of document_chunks, every column, in the same style as models/user_intake.py.
     embedding: str (without the pgvector python package, Postgres gives the vector back as text)
   - ChunkMatch: one search result: source, page, content, similarity (float).
     a separate class because a search never needs the 1536 numbers back, only how close the chunk is

5. repositories/document_chunks.py:
   what it does: all the SQL for chunks, like our other repositories.
   - delete_by_source(source) -> int (returns how many rows were deleted)
   - insert_many(rows, user_id) (rows: source, page, chunk_index, content, embedding text)
   - search(question_vector, k=3) -> list[ChunkMatch]:
     select source, page, content, 1 - (embedding <=> %s::vector) as similarity
     from document_chunks where not void_sw
     order by embedding <=> %s::vector limit %s
     (<=> is pgvector's cosine distance. 1 - distance = similarity, higher is closer)
   - count_by_source() -> list[dict] (source and count, only for printing what is in the table)

6. rag/ingest.py:
   what it does: load, split, embed and store every PDF in docs/, or one file you name.
   - DOCS_DIR = ROOT / "docs", CHUNK_SIZE = 1000, CHUNK_OVERLAP = 150
   - def ingest_file(path, user_id) -> int, returns the number of chunks:
     1. load: PyPDFLoader(path).load() gives one Document per page,
        with metadata["page"] (starts at 0, so store page + 1)
     2. split: RecursiveCharacterTextSplitter(chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP)
        .split_documents(pages). every chunk keeps its page's metadata
     3. embed: embeddings.embed_documents([chunk.page_content for chunk in chunks]), one batch
     4. store, in one transaction (with conn.transaction()):
        delete_by_source(path.name), then insert_many(...)
        so a changed document never leaves old chunks behind
   - def ingest_folder(user_id) -> None: every \*.pdf directly inside docs/ (not docs/later/),
     print "appointment-policy.pdf: 6 chunks" for each, then the total
   - it is a script. the chunks are saved with David (the admin) as created_by / updated_by:
     look him up by email, david@example.com
     uv run rag/ingest.py every PDF in docs/
     uv run rag/ingest.py docs/appointment-policy.pdf only that file
     (sys.path like evals/run_evals.py, so it can import our code)
   - do NOT run the ingestion yourself. I run it

7. evals/run_evals.py, right after the reseed:
   what it does: the evals reseed (which empties document_chunks), so they ingest the documents again.
   - db/setup.py does NOT ingest. on the dev database we run rag/ingest.py ourselves
   - in run_evals.py, inside the same `if "--child" not in sys.argv:` block, after the reseed:
     print("Ingesting the clinic's documents...")
     subprocess.run(["uv", "run", "rag/ingest.py"], check=True, cwd=ROOT)
     (DATABASE_URL already points at the evals database here, so it ingests into the evals branch)
   - CI gets the documents the same way. it costs a fraction of a cent per run
   - note: after `uv run db/setup.py` on dev, document_chunks is empty again, so run rag/ingest.py again

8. tools/policy_tools.py, search_clinic_policy(question: str) -> dict:
   what it does: the R in RAG, as a tool the agent calls when it needs the clinic's documents.
   - MIN_SIMILARITY = 0.3 (below this a chunk is not close enough to count)
   - vector = embeddings.embed_query(question)
   - chunks = document_chunks.search(to_pgvector(vector), k=3) (a list of ChunkMatch)
   - keep only chunks with chunk.similarity >= MIN_SIMILARITY
   - none left: {"status": "success", "message": "Nothing in the clinic's documents answers this.", "sources": []}
   - otherwise: {"status": "success", "message": "3 matching passages found.",
     "sources": [{"source", "page", "text", "similarity" rounded to 2}]}
   - docstring: search the clinic's documents (appointment policy, billing and insurance guide,
     patient handbook) for policies, fees, bill codes, insurance rules, referrals, opening hours,
     prescriptions, records and privacy. pass the patient's question in plain words.
     examples: "Can I cancel on the same day?", "What is NP-20 on my bill?"
   - add it to clinic_tools in tools/**init**.py

9. prompts/routines/7_clinic_questions.md:
   what it does: tells the agent when to search and how to answer from the results.
   - when the patient asks about a clinic policy, fee, bill code, insurance rule, referral,
     opening hours, prescriptions, records or privacy, call search_clinic_policy first
   - answer only from the passages it returns. never from your own knowledge
   - say where the answer came from, in plain words: "from our appointment policy, page 2"
   - if it found nothing, say you couldn't find it in the clinic's documents and offer to
     pass the question to the front desk. never guess
   - insurance on file and doctors still use get_insurance_details and get_doctors (5_quick_questions.md)
   - keep it short, like the other routines

10. sources in the API response:
    what it does: the UI gets the sources as a clean list, so it can show them under the reply,
    without digging through tool_calls.

- util/tool_calls.py: def get_sources(tool_calls) -> list[dict]
  - from every search_clinic_policy call in this turn, take result["sources"]
  - keep only {"source", "page"} (no text, no similarity), drop duplicates, keep the order
  - [] when the tool was not called or found nothing
- agents/clinic_agent.py, build_result: add "sources": get_sources(tool_calls)
  (update the ask() docstring that lists the keys)
- services/chats.py, ask_and_save: return "sources" too, and "sources": [] in the
  still-waiting reply
- services/approvals.py, decide_approval: return "sources": result["sources"] too
- api.py: update the comment on /chat that lists the response keys
- like tool_calls, sources are only in the live response. they are not saved, so an old
  chat opened again shows the replies without them
- these are the passages the search returned, not proof the model used each one,
  so the UI labels them "Sources searched"

11. .github/workflows/ci.yml:
    what it does: the CI database needs pgvector too.

- both jobs: image: pgvector/pgvector:pg17 instead of postgres:17 (Postgres with pgvector built in)

12. try it:
    - run steps/step-17-dml.sql on the dev database
    - check in Neon: select source, page, left(content, 80) from document_chunks order by source, chunk_index;
    - restart the API, log in as Priya, ask:
      - "Can I cancel my appointment on the same day?" -> $50 fee, from the appointment policy, page 2
        (the document says "withdrawn", not "cancel": found by meaning)
      - "Do I need a referral to see Dr. Rao?" -> HMO plans need one, from the billing guide
      - "Is there parking at the clinic?" -> couldn't find it, offers the front desk
      - "I want to book for my knee" -> the agent does NOT search, it starts the booking routine
    - the policy changes (the 34 demo): copy docs/later/fee-60/appointment-policy.pdf over
      docs/appointment-policy.pdf, run uv run rag/ingest.py docs/appointment-policy.pdf,
      ask the same-day question again -> $60, and no $50 chunks left in the table
      (git checkout docs/appointment-policy.pdf to put the $50 version back)
    - the /chat response for the same-day question has
      "sources": [{"source": "appointment-policy.pdf", "page": 2}, ...]
    - LangSmith: the trace shows search_clinic_policy with the 3 passages it returned
