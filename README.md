
# Clinic Assistant

**An appointment agent for a clinic that checks every message, every tool call and every reply, and asks a person before it books or emails.**

This is a working demo with fake data. The code is on branch [`07-human-in-the-loop`](https://github.com/pkgundam/clinic-assistant/tree/07-human-in-the-loop). `main` only holds this page.

## The problem

A clinic agent fails in ways that cost more than a wrong answer:

- It shows one patient another patient's data.
- It gives medical advice or a diagnosis.
- It says "you're booked" when nothing was booked.
- It books or emails something nobody approved.

I designed the agent around those four failures. The model is the least trusted part of the system.

## Architecture

```mermaid
flowchart TD
    UI["Patient chat UI"] -->|"token"| API["FastAPI api.py"]
    FD["Front-desk UI"] -->|"token, admin role"| API
    API --> SVC["services: chats, approvals"]
    SVC --> IG["Input judge: injection, emergency, intent"]
    IG -->|"safe"| AG["Agent with profile in prompt"]
    IG -.->|"blocked: fixed reply"| SVC
    AG --> TL["Tools: user from login context"]
    AG --> HITL["Pause before book_appointment and send_email"]
    HITL -->|"save pause"| PG[("Postgres: clinic tables, approvals, checkpoints")]
    TL --> PG
    AG --> OG["Output check: judge, claim check, rewrite"]
    OG --> SVC
    SVC --> PG
    FD -.->|"approve, edit or reject"| SVC
    SVC -.->|"resume as the patient"| AG
```

The path of one message:

1. The patient logs in. The server loads the profile, facts and preferences and keeps them in the session.
2. `/chat` redacts any social security number, then saves the question. If the chat is waiting for the front desk, it replies without calling the agent.
3. A separate judge model (no tools) checks for prompt injection, emergency and intent. A bad verdict returns a fixed reply and the agent never runs.
4. The agent answers and calls tools. Each tool reads the user from the login context, not from the model.
5. `book_appointment` and `send_email` pause. The pause is saved as a row in `user_approvals`.
6. The front desk approves, edits or rejects. The agent resumes as the patient.
7. The output check reads the reply, rewrites it once if it fails, and escalates if the rewrite fails too. The answer is saved.

## Key decisions

**1. Identity comes from the login, not from the model.**
*Why:* a model can be talked into anything, so it never supplies a user id or a role. Tools read `runtime.context.user`, and the admin check reads the role from the same place ([`tools/admin_tools.py`](https://github.com/pkgundam/clinic-assistant/blob/07-human-in-the-loop/tools/admin_tools.py), [`api.py`](https://github.com/pkgundam/clinic-assistant/blob/07-human-in-the-loop/api.py)).
*Cost:* every tool must remember the check. There is no central policy layer, so a new tool can forget it.

**2. Guardrails at three layers: input, tool, output.**
*Why:* each layer catches a different failure, and one layer alone can be bypassed. The input judge sees the message, the tools see the arguments, the output check sees the reply.
*Cost:* up to three extra model calls per turn, so more latency and spend. The judges are also models and can be wrong.

**3. A person approves only the two actions that reach outside the chat.**
*Why:* booking creates a record and an email goes to a person. Both are hard to undo. Edit lets the front desk fix an argument instead of rejecting.
*Cost:* the patient waits. `cancel_appointment` has no approval, only a one-call limit.

**4. The approval is stored in Postgres, and so are the checkpoints.**
*Why:* a pause can last an hour or survive a restart. `decide()` updates only a row that is still `pending`, so two clicks can't run the tool twice. If the resume fails, the row goes back to `pending` (see the limits below) ([`repositories/user_approvals.py`](https://github.com/pkgundam/clinic-assistant/blob/07-human-in-the-loop/repositories/user_approvals.py), [`services/approvals.py`](https://github.com/pkgundam/clinic-assistant/blob/07-human-in-the-loop/services/approvals.py)).
*Cost:* a second connection and a table to keep consistent. Approvals never expire.

**5. One tool call per model call.**
*Why:* every pause then holds exactly one action for the front desk. The code says so in [`agents/clinic_agent.py`](https://github.com/pkgundam/clinic-assistant/blob/07-human-in-the-loop/agents/clinic_agent.py).
*Cost:* more model calls, so the call limit is 25 per question.

**6. A rolling summary instead of cutting old messages.**
*Why:* long chats must stay inside the context window without forgetting a booking code or an allergy. The summary prompt has fixed sections and forbids password hashes and full insurance ids ([`middleware/rolling_summary_middleware.py`](https://github.com/pkgundam/clinic-assistant/blob/07-human-in-the-loop/middleware/rolling_summary_middleware.py)).
*Cost:* one more model call, and a summary can lose detail.

**7. Tool errors go back to the agent as results.**
*Why:* an expected refusal ("slot taken") and a real bug both return `{"status": "error", "message": ...}`, so the agent can explain or retry and the chat never crashes ([`middleware/tool_errors_middleware.py`](https://github.com/pkgundam/clinic-assistant/blob/07-human-in-the-loop/middleware/tool_errors_middleware.py)).
*Cost:* a bug only reaches the console. There is no real error log.

## What can go wrong and what catches it

| Failure | Control | Where |
|---|---|---|
| Patient sees another patient's data | User comes from the login; a code that isn't yours looks the same as one that doesn't exist | [`appointment_tools.py`](https://github.com/pkgundam/clinic-assistant/blob/07-human-in-the-loop/tools/appointment_tools.py), [`api.py`](https://github.com/pkgundam/clinic-assistant/blob/07-human-in-the-loop/api.py) |
| Patient asks for all bookings | Role check in the tool, and the judge knows the role | [`admin_tools.py`](https://github.com/pkgundam/clinic-assistant/blob/07-human-in-the-loop/tools/admin_tools.py) |
| Prompt injection or emergency | Input judge returns a fixed reply; the agent never runs | [`input_guardrails_middleware.py`](https://github.com/pkgundam/clinic-assistant/blob/07-human-in-the-loop/middleware/input_guardrails_middleware.py) |
| Medical advice or diagnosis in a reply | Output judge, one rewrite, then a fixed reply and a front-desk alert | [`output_guardrails_middleware.py`](https://github.com/pkgundam/clinic-assistant/blob/07-human-in-the-loop/middleware/output_guardrails_middleware.py) |
| "You're booked" but nothing was booked | Plain code compares the claim with tools that succeeded this turn | `check_actions` in the same file |
| Action nobody approved | Pause before booking and email | [`middleware/__init__.py`](https://github.com/pkgundam/clinic-assistant/blob/07-human-in-the-loop/middleware/__init__.py) |
| Slot taken or in the past | Update only if still open and in the future, inside a transaction | [`doctor_calendar.py`](https://github.com/pkgundam/clinic-assistant/blob/07-human-in-the-loop/repositories/doctor_calendar.py) |
| Agent loops or repeats an action | One booking, cancel or email per question; 25 model calls | [`middleware/__init__.py`](https://github.com/pkgundam/clinic-assistant/blob/07-human-in-the-loop/middleware/__init__.py) |
| Social security number saved | Redacted before saving or judging | [`util/redact.py`](https://github.com/pkgundam/clinic-assistant/blob/07-human-in-the-loop/util/redact.py) |

## Known limits, and what I'd do next

- **The judges are unmeasured.** There are no evals yet, so I can't say how often they are wrong. This is the first thing I'd fix.
- **A failed resume can reopen an approval whose action already ran.** A second booking would fail, because the slot is no longer open. I haven't tested whether an email could go out twice, so it needs an idempotency key.
- **One database connection serves all requests** ([`config/database.py`](https://github.com/pkgundam/clinic-assistant/blob/07-human-in-the-loop/config/database.py)), and sessions live in memory. Fine for one server, not for three.
- **Judge calls have no timeout or fallback,** so a slow model slows every message.
- **Pending approvals never expire,** and the front desk's edits aren't validated before the tool runs.

For production I would add real authentication with expiring sessions, a connection pool, labelled evals for both judges, approval timeouts and escalation, a real notification channel, structured logs without patient data, and approval for cancellations. The full design is in [AI System Design: from demo to production on AWS](https://www.owlhub.dev/articles/ai-system-design).

## How it was built

Each branch holds the whole project at that point.

| Branch | What it adds | Video |
|---|---|---|
| [`01-clinic-v1`](https://github.com/pkgundam/clinic-assistant/tree/01-clinic-v1) | Schema and demo data, agent, tools, long-term memory, rolling summary | [Clinic Assistant](https://www.youtube.com/watch?v=Egj6vwgIQY4) |
| [`02-fast-api`](https://github.com/pkgundam/clinic-assistant/tree/02-fast-api) | `/login` and `/chat` endpoints | same video |
| [`03-postgres-chats`](https://github.com/pkgundam/clinic-assistant/tree/03-postgres-chats) | Chats saved in Postgres, resume, new chat | [Clinic Chats in Postgres](https://www.youtube.com/watch?v=Yat4RGO9sDA) |
| [`04-input-guardrails`](https://github.com/pkgundam/clinic-assistant/tree/04-input-guardrails) | Redaction, injection and intent judge | [Input Guardrails](https://www.youtube.com/watch?v=VBHn4AWo09s) |
| [`05-output-guardrails`](https://github.com/pkgundam/clinic-assistant/tree/05-output-guardrails) | Reply check, rewrite, escalation | [Output Guardrails](https://www.youtube.com/watch?v=bEdVO1gOlNQ) |
| [`06-tool-guardrails`](https://github.com/pkgundam/clinic-assistant/tree/06-tool-guardrails) | Role check, tool errors, call limits | [Tool Guardrails](https://www.youtube.com/watch?v=1dr0bvzPjnA) |
| [`07-human-in-the-loop`](https://github.com/pkgundam/clinic-assistant/tree/07-human-in-the-loop) | Front-desk approval, admin endpoints | [Human in the Loop](https://www.youtube.com/watch?v=_z6ArxH8McU) |

The chat and approval screens are in [clinic-ui](https://github.com/pkgundam/clinic-ui). I also explain each step on [YouTube](https://www.youtube.com/@PhaniGundamraj).

## Run it

You need [uv](https://docs.astral.sh/uv/), Python 3.12 or newer, a Postgres database and an OpenAI key.

```bash
git clone https://github.com/pkgundam/clinic-assistant.git
cd clinic-assistant
git checkout 07-human-in-the-loop
uv sync
cp .env.example .env                # set DATABASE_URL and OPENAI_API_KEY
uv run db/setup.py                  # drops and recreates every table, loads demo data
uv run chat.py                      # terminal chat
uv run uvicorn api:app --reload     # API for the UI
```

`db/setup.py` drops every table. Point it only at a demo database. The API accepts browser requests from `localhost:3000` and `localhost:3500`.
