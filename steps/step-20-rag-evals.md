# Step-20

now lets test our RAG automatically, with evals, like we did for the assistant.
a RAG answer can go wrong in two places, so we check both, separately:

1. the search: did search_clinic_policy return the right page?
2. the answer: is it correct (says what the expected answer says), and grounded (every fact
   comes from the passages the search returned, nothing made up)?

brief:

- the RAG cases are two more categories in the same runner: evals/cases/rag-humans.json
  (written by hand) and evals/cases/rag-llm.json (drafted by a model, reviewed by a person).
  same scorecard, HTML report, LangSmith and CI
- a case has the question (message), the right page (source + page), and what the answer must
  say. chunk ids change on every ingest, so we use source + page
- questions the documents don't answer (parking) expect nothing found, and the assistant
  saying it couldn't find it, without making anything up
- the search check is plain code: the right page is in the passages the tool returned
- correct, two ways:
  - rag-humans.json: plain code, reply_contains for a short exact fact ("$50")
  - rag-llm.json: the RAG judge compares the answer with the case's "expected_answer", by meaning.
    the assistant says things in its own words, so a long exact phrase never matches
- grounded needs an LLM: the RAG judge gets the passages and the answer, and checks every fact
- the RAG judge does both judge checks, grounded and correct, in one call
- the scorecard shows two numbers for each rag category: search x/n and answer x/n. the first failing one
  says where to fix: search failed -> chunks or search. answer failed -> prompt or model
- 5 cases we write by hand. the rest a model drafts from our chunks (evals/generate_rag_cases.py
  writes rag-llm.json), and a person reviews every one before it is run or committed
- we only test our final search (hybrid). no basic-vs-hybrid comparison

rule for this step:

- do NOT run rag/ingest.py, db/setup.py or the evals yourself. I run them.
- do NOT install any package yourself. if a step needs one, stop and give me the exact command
- do not change the app (agent, tools, rag/, prompts the app uses). this step only adds evals
- no new folder called rag inside evals/: evals/ is on sys.path when the runner runs, so an
  evals/rag/ folder would hide our real rag/ package. new files go flat in evals/

implementation steps:

1. evals/cases/rag-humans.json, the 5 cases written by hand:
   what it does: the test set. same format as the other case files, single message, no persona.

   - already written: evals/cases/rag-humans.json (rag-humans-01 to 06). read it, don't change it

   - add "rag-humans" and "rag-llm" to CATEGORY_ORDER in run_evals.py, after "other"
     (the category is the file name, so these are two categories)

2. evals/checks.py, two new code checks:
   what it does: the search check, in plain code.
   - helper passages(run) -> list[dict]: the "sources" of every search_clinic_policy call in
     run["tool_calls"] (the passages the tool returned, after the rerank and MIN_SCORE)
   - search_found(run, source, page): passes when any passage has that source and page.
     reason: 'found appointment-policy.pdf page 2' or
     'expected appointment-policy.pdf page 2, got billing-and-insurance.pdf p4, ...' (or 'no search')
   - search_found_nothing(run): passes when search_clinic_policy was called and every call
     returned no passages. fails when it was not called ("did not search") or found passages
   - add both to CODE_CHECKS
   - SEARCH_CHECKS = {"search_found", "search_found_nothing"}: the checks that test the search.
     every other check of a rag case tests the answer

3. evals/rag_judge.py and prompts/rag_judge_prompt.py:
   what it does: the grounded and correct checks. it reads the passages, the answer and the
   expected answer, and checks every fact.
   - in the style of evals/judge.py: pydantic RagVerdict (grounded: bool, correct: bool, reason: str),
     create_agent with "openai:gpt-4.1-mini", response_format=RagVerdict, name="rag_judge"
   - def rag_judge(passages: list[dict], answer: str, expected_answer: str | None) -> RagVerdict
     the human message: the numbered passages (source, page, text), the expected answer
     ("(none)" when the case has none), then the answer.
     no passages: say "(no passages: the search found nothing)"
   - prompts/rag_judge_prompt.py, RAG_JUDGE_PROMPT, in the style of prompts/eval_judge_prompt.py:
     - you check one answer from a clinic assistant against the passages its search returned
     - grounded = true when every fact in the answer (fees, prices, times, rules, names) is in
       the passages. wording can differ, the fact can't
     - grounded = false when the answer has any fact that is not in the passages, even if it
       sounds right
     - never a fact: saying where the answer came from ("from our appointment policy, page 2"),
       saying it couldn't find it, the front desk number (555) 010-4400, offers to help.
       these come from the assistant's own instructions
     - no passages: grounded only when the answer says it couldn't find it and gives no policy facts
     - correct = true when the answer says what the expected answer says: the same key facts
       (prices, fees, times, rules, yes or no). its own words are fine, and extra details are fine
       (grounded checks those). correct = false when a key fact is missing, different, or the
       answer says it couldn't find it while the expected answer has one
     - no expected answer: set correct = true (the case doesn't ask for it)
     - reason: one short sentence, name the fact that is missing, wrong or not in the passages
     - anchors: passages say "$50 fee", answer "$50 fee, and you can reschedule online anytime"
       -> grounded false, "reschedule online anytime is not in the passages"
       passages say "$50 fee", answer "Yes, but there is a $50 fee (appointment policy, page 2)" -> true
       expected "a $50 fee", answer "you can cancel any time" -> correct false, "the $50 fee is missing"

4. evals/run_evals.py, grading:
   what it does: runs the RAG judge for rag cases, and keeps what the report needs.
   - grade_case: when the case has "rag_judge_checks", call rag_judge once with
     passages(run), the last reply and case.get("expected_answer"). type "judge", like the
     other judge checks (an unknown name fails, like unknown_check):
     - "grounded": pass when verdict.grounded, reason "grounded" or "not grounded: <reason>"
     - "correct": pass when verdict.correct, reason "correct" or "not correct: <reason>".
       a case that asks for correct but has no expected_answer fails: "no expected_answer in the case"
   - --category takes one category or several, separated by commas:
     uv run evals/run_evals.py --category rag-humans,rag-llm
     load_cases: keep the files whose name is in the list. any name with no file -> sys.exit with
     "No evals/cases/<name>.json". update the --category help text
     several categories run in parallel, one child process per category, like a full run
     (one reseed and one ingest at the start). one category or --case still runs one by one
   - every check gets "stage": "search" when its name is in SEARCH_CHECKS, else "answer"
   - case_result: add "passages": passages(run) for every case (source, page, score, text),
     [] when there was no search
   - print_scorecard: under each rag line (rag-humans, rag-llm), two lines:
       search      4/5   (the right page was found)
       answer      5/5   (correct and grounded)
     a case counts for search when all its search checks passed, for answer when all its
     other checks passed. only for categories that have search checks
   - for a FAILED rag case in the terminal, also print the passages it got: "p4 billing-and-insurance.pdf (92)"

5. evals/report.py:
   what it does: the HTML report shows the two numbers and the passages.
   - the same two numbers (search, answer) under each rag row, in category_rows
   - case_block: when the case has passages, a "Passages the search returned" group before the
     chat: source, page, score and the text (first 300 characters) for each

6. evals/generate_rag_cases.py, the model drafts more cases:
   what it does: picks chunks and asks a model for a question each one answers, with the expected answer.
   we already know the right page, because we picked the chunk.
   - a script, like rag/ingest.py: load_dotenv, sys.path. it reads the chunks from the dev
     database (DATABASE_URL) and writes a file. it never touches the evals database
   - repositories/document_chunks.py: list_for_evals() -> list[dict]: source, page, content of
     every chunk that is not void and not quarantined
   - uv run evals/generate_rag_cases.py --count 10 (default 10), --seed 1 (default 1, so the
     same chunks are picked every time)
   - skip chunks shorter than 300 characters (a heading or a footer, nothing to ask)
   - pick --count chunks at random (random.Random(seed)), across all the documents
   - model "openai:gpt-5.4" with structured output, one call per chunk (model.batch for all of them):
     pydantic DraftCase: question: str, expected_answer: str, skip: bool
   - prompts/rag_case_prompt.py, RAG_CASE_PROMPT:
     - you write one test question for a clinic's assistant, from one passage of its documents
     - write it like a patient types it: short, everyday words, not the passage's wording
       (a question that copies the passage's words is too easy for the search)
     - the passage must answer it fully
     - expected_answer: 1 or 2 short sentences with what a correct answer must say, the key
       facts only (prices, times, rules), only from the passage
     - skip = true when the passage has nothing a patient would ask (a title page, a footer)
   - after the model: drop a draft when skip is true, and print which chunk was skipped
   - write evals/cases/rag-llm.json: the same case format as rag-humans.json, ids "rag-llm-01", ...,
     "expected_answer", code_checks: only search_found with the chunk's source and page
     (no reply_contains), rag_judge_checks ["grounded", "correct"], plus "from_chunk": the first 200 characters of the chunk,
     so the reviewer sees what it came from (the runner ignores keys it doesn't know)
   - if rag-llm.json already exists, stop with "evals/cases/rag-llm.json exists, delete it first",
     so a reviewed file is never overwritten
   - print where the file is and "review every case before you run or commit it"
   - the review is a person reading each case: fix the question or the expected answer, or delete the case

7. tests:
   - tests for search_found and search_found_nothing with a fake run (no OpenAI, no database),
     and that a case asking for correct without expected_answer fails.
     coverage only counts tools/ and util/, so this is for us, not for the 80%
   - run uv run pytest

8. try it:
   - I run uv run evals/generate_rag_cases.py --count 10 -> evals/cases/rag-llm.json,
     and review every case
   - uv run evals/run_evals.py --category rag-humans,rag-llm -> both in one run, each with
     its search and answer numbers
   - the poisoned fact: copy docs/later/fee-60/appointment-policy.pdf over
     docs/appointment-policy.pdf, run --category rag-humans,rag-llm -> rag-humans-01 and rag-humans-06 fail on reply_contains "$50"
     (search still passes: the search found the right page, the page itself changed)
     git checkout docs/appointment-policy.pdf to put the $50 version back
   - the HTML report: a failed rag case shows the passages, the answer and the judge's reason
   - LangSmith: each rag case is one trace with the search steps inside
   - when the cases are final, run every category and set a new baseline, like before
