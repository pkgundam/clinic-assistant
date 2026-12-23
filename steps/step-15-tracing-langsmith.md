# Step-15

now lets add tracing with LangSmith. right now our assistant is a black box: a message goes in,
a reply comes out, and we can't see anything in between. with tracing, every turn records every
step it takes (input guard, every model call, every tool call, output guard), how long each one
took and how many tokens it used, and sends it to LangSmith so we can open it and look inside.

brief:

- LangChain sends traces to LangSmith on its own once the LANGSMITH_* variables are in .env.
  no new package: langsmith is already installed with langchain
- so most of this step is making the traces easy to read and easy to find:
  - every agent gets a name, so the trace tree says "input_guard" instead of "LangGraph"
  - one tree per turn: @traceable on ask_and_save ("clinic turn") and decide_approval
    ("front desk decision"), so the agent and the chat title call sit inside one trace. Also, add this to the redact method so we can trace it.
  - every turn gets metadata: thread_id, user_id, prompt_version and model
- thread_id in the metadata makes LangSmith group all the turns of one chat together (its Threads tab)
- prompt_version lets us compare prompt v1 against v2 later, on speed, cost and evals
- privacy: send the user's id, never their email or name, in the metadata.
  the question is already redacted before it reaches the agent, so the SSN never reaches LangSmith.
  @traceable records a function's inputs, so we tell it what to keep: never the raw question
  (it is not redacted yet) and never the user object (email, date of birth)
- the evals send their traces to a separate project (clinic-assistant-evals), so they never mix
  with real conversations, and every eval trace is tagged with its case id

implementation steps:

1. .env and .env.example:
   what it does: turns tracing on. LangChain reads these and sends every run to LangSmith.
   - LANGSMITH_TRACING=true
   - LANGSMITH_API_KEY="lsv2_pt_xxxxxxxx"
   - LANGSMITH_PROJECT=clinic-assistant
   - (only if the account is in the EU region) LANGSMITH_ENDPOINT=https://eu.api.smith.langchain.com
   - .env.example gets the same names with placeholder values, never the real key

2. prompts/prompts.py:
   what it does: a version label for the system prompt, so every trace says which prompt answered.
   - PROMPT_VERSION = "v1" next to SYSTEM_PROMPT
   - change it by hand whenever the system prompt changes (v2, v3, ...)

3. give every agent a name (the `name=` argument of create_agent):
   what it does: the trace tree shows readable names for each step.
   - agents/clinic_agent.py: name="clinic_agent"
   - middleware/input_guardrails_middleware.py: name="input_guard"
   - middleware/output_guardrails_middleware.py: name="output_judge" and name="output_rewriter"
   - evals/judge.py: name="eval_judge"
   - evals/simulated_patient.py: name="simulated_patient"

4. agents/clinic_agent.py, one helper for the run config:
   what it does: builds the config both ask() and resume() send, so every trace gets the same labels.
   - MODEL_NAME = "gpt-5.4", use it in init_chat_model(f"openai:{MODEL_NAME}", ...)
   - def run_config(clinic_user, thread_id) -> dict returns:
     {
       "configurable": {"thread_id": thread_id},
       "metadata": {
         "thread_id": thread_id,                  # LangSmith groups the chat's turns by this key
         "user_id": clinic_user.profile.id,       # the id, never the email
         "prompt_version": PROMPT_VERSION,
         "model": MODEL_NAME,
       },
     }
   - ask() and resume(): config=run_config(clinic_user, thread_id)

5. services/chats.py, generate_title:
   what it does: the chat title call shows up with a clear name next to the turn it belongs to.
   - title_model.invoke(prompt, config={"run_name": "chat title", "metadata": {"thread_id": thread_id}})
   - pass thread_id into generate_title from ask_and_save

5b. one trace per turn with @traceable:
   what it does: the whole turn (agent, chat title) is one tree in LangSmith, with the turn on top.
   - from langsmith import traceable
     from langsmith.run_helpers import get_current_run_tree
   - services/chats.py, ask_and_save:
     @traceable(name="clinic turn", process_inputs=lambda inputs: {"thread_id": inputs["thread_id"]})
     - process_inputs keeps only the thread_id: the question here is not redacted yet,
       and clinic_user has the email and date of birth
     - first line in the function, so the Threads tab finds the turn:
       get_current_run_tree().add_metadata({"thread_id": thread_id, "user_id": clinic_user.profile.id})
       (get_current_run_tree() is None when tracing is off, so check it first)
   - services/approvals.py, decide_approval:
     @traceable(name="front desk decision",
                process_inputs=lambda inputs: {"approval_id": inputs["approval_id"], "decision": inputs["decision"]})
     - keeps out args, reason and admin (the admin is a user row with an email)
     - once the approval is loaded: add_metadata({"thread_id": approval.thread_id}) the same way
   - the outputs (the reply dict) are kept: the reply is the same text the agent's trace shows anyway
   - we don't trace redact(): its input is the raw question

6. evals/run_evals.py, top of the file (next to the DATABASE_URL swap, before any project import):
   what it does: eval traces go to their own project, so they never mix with real conversations.
   - os.environ["LANGSMITH_PROJECT"] = "clinic-assistant-evals"
   - the child processes get it too, they inherit os.environ

7. evals/run_evals.py, run_case:
   what it does: every trace from one case is tagged with the case id, so we can find it in LangSmith.
   - from langsmith import tracing_context
   - wrap the body of run_case in:
     with tracing_context(tags=["evals", case["category"]], metadata={"eval_case": case["id"]}):
   - LangChain adds these tags and metadata to every run inside the block

8. send the last traces before a script exits:
   what it does: traces are sent in the background, a short script can exit before they are sent.
   - from langchain_core.tracers.langchain import wait_for_all_tracers
   - call wait_for_all_tracers() at the end of run_child and at the end of main in run_evals.py,
     and when chat.py exits
   - api.py keeps running, it does not need it

9. try it:
   - uv run api.py, log in as Priya in the UI, book an appointment
   - open smith.langchain.com, project clinic-assistant:
     - the "clinic turn" trace: clinic_agent inside it with input_guard, each model call and
       tool call, then output_judge, plus "chat title" on the first turn.
       time per step on the right, total tokens and cost at the top
     - the inputs of "clinic turn" show only the thread_id, no question and no email
     - the HITL pause: one "clinic turn" that stops at book_appointment, then a
       "front desk decision" trace after David approves
     - the Threads tab: every turn of Priya's chat together
     - the metadata on a trace: thread_id, user_id, prompt_version, model
   - uv run evals/run_evals.py --case booking-05, then in project clinic-assistant-evals
     filter by metadata eval_case = booking-05
