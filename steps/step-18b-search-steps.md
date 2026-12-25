# Step-18b

now lets show what each step of the search did, in the UI. the /chat response gets a new key,
search_steps: for every search in the turn, the top rows after semantic search, keyword search,
rrf and the reranker. so on screen we can watch NP-20's chunk go from 4th (meaning) to 1st.

brief:

- the model never sees search_steps. the tool returns them as an "artifact": LangChain keeps an
  artifact on the ToolMessage but never sends it to the model. so the agent, its answers and
  its token use do not change
- the tool's result (what the model reads) stays exactly the same
- like sources, search_steps are only in the live response. they are not saved, so an old chat
  opened again shows the replies without them
- no new packages, no database change

rule for this step:

- do NOT run rag/ingest.py or db/setup.py yourself. I run them.
- do NOT install any package yourself. if a step needs one, stop and give me the exact command
- do not change anything in rag/. the 4 steps stay as they are

implementation steps:

1. tools/policy_tools.py, search_clinic_policy:
   what it does: also returns what each step found, for the UI.
   - @tool(response_format="content_and_artifact"), and the tool returns (result, search_steps)
     result is the same dict as now. a comment on what an artifact is (see the brief)
   - SHOW_K = 5 (how many rows of each step the UI shows)
   - search_steps:
     {
       "question": the question the agent searched with (its own words, after its rewrite),
       "keywords": normalize(question), the words keyword search used,
       "semantic": [...], "keyword": [...], "rrf": [...], "rerank": [...]
     }
   - semantic, keyword, rrf: the top SHOW_K of by_meaning, by_keywords and the fused list
     (all of the fused list, not only the RERANK_K the reranker read)
   - rerank: the TOP_K the reranker returned, each with "kept": true/false (score >= MIN_SCORE)
   - each row: {"rank", "id", "source", "page", "score", "text"}
     rank starts at 1, text = the first 100 characters of the chunk
     score rounded: semantic 2 decimals, keyword 3, rrf 4, rerank a whole number
   - one small helper, def as_rows(chunks, digits) -> list[dict], used for all 4 lists,
     so the tool body still reads as the 4 steps one by one

2. util/tool_calls.py, def get_search_steps(messages: list) -> list[dict]:
   what it does: takes the search steps out of this turn's messages, for the API.
   - only this turn: the messages after the last HumanMessage, like get_tool_calls
   - for each ToolMessage with name == "search_clinic_policy" and an artifact: take message.artifact
   - one item per search, in order. [] when there was no search
     (the agent can search twice in a turn, so it is a list)

3. the API response:
   what it does: search_steps goes out next to sources.
   - agents/clinic_agent.py, build_result: "search_steps": get_search_steps(state["messages"]),
     right after "sources". add it to the ask() docstring that lists the keys
   - services/chats.py, ask_and_save: return "search_steps" too, and "search_steps": [] in the
     still-waiting reply. update its docstring
   - services/approvals.py, decide_approval: return "search_steps": result["search_steps"] too
   - api.py: add search_steps to the comment on /chat that lists the response keys
     (and the decide-approval docstring)

4. tests:
   what it does: the unit tests still pass, and the new parts are tested.
   - tests/test_policy_tools.py: the existing tests invoke with {"question": ...}, which still
     returns only the result, so they stay the same. add one test that invokes with a full
     ToolCall ({"type": "tool_call", "id": "1", "name": "search_clinic_policy", "args": {...}})
     and checks the returned ToolMessage's .artifact has question, keywords and the 4 lists,
     with "kept" on the rerank rows
   - tests/test_util.py, get_search_steps:
     - takes the artifact from a search_clinic_policy ToolMessage
     - skips other tools' ToolMessages
     - only looks at this turn (a search before the last HumanMessage is not returned)
     - [] when there was no search
   - run uv run pytest, coverage stays >= 80%

5. try it:
   - restart the API, log in as Priya, ask "What is NP-20 on my bill?"
   - the /chat response has
     "search_steps": [{"question": "...", "keywords": "...", "semantic": [...], "keyword": [...],
                       "rrf": [...], "rerank": [...]}]
     NP-20's chunk (billing-and-insurance.pdf, page 4): about 4th in semantic, 1st in keyword,
     in the top 3 in rrf, 1st in rerank with kept: true
   - "Can I book for my knee?" -> no search, "search_steps": []
   - the model's tool result in tool_calls has no search_steps in it (only status, message, sources)

for the UI (I pass this to the UI repo myself):

- /chat and the decide-approval response now have search_steps, a list with one item per search
- under the reply, a collapsible "How the search worked" panel:
  - the question the agent searched with, and the keywords above the keyword table
  - one small table per step (Semantic, Keyword, RRF, Rerank): rank, "source p<page>", score, text
  - in the Rerank table, grey out rows with kept: false
  - hovering a row highlights the same chunk id in all 4 tables, so you can follow one chunk
