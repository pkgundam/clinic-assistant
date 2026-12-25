from dotenv import load_dotenv

# Must run before any project imports: the middleware builds a model at import
# time and needs OPENAI_API_KEY by then.
load_dotenv()

import secrets
from typing import Literal
from uuid import uuid4

from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from repositories import document_chunks, user_approvals, user_chat_messages, user_chats
from services.approvals import (
    AlreadyDecided,
    ApprovalNotFound,
    ResumeFailed,
    decide_approval,
    list_pending,
)
from services.auth import check_login, load_clinic_user
from services.chats import ask_and_save

app = FastAPI(title="Clinic Assistant API")

# Only the web UI may call this API from a browser. It runs on localhost:3000 or 3500.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:3500"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Logged-in sessions: token -> {"clinic_user": ClinicUser, "thread_id": str}.
# They only live in memory, so they are lost when the server restarts and
# everyone has to log in again. That is fine for now.
sessions: dict[str, dict] = {}


class LoginRequest(BaseModel):
    email: str
    password: str


class ChatRequest(BaseModel):
    message: str


class DecideRequest(BaseModel):
    decision: Literal["approve", "edit", "reject"]
    args: dict | None = None  # edit: only the arguments that change
    reason: str | None = None  # reject: why, the patient is told


class ChunkDecisionRequest(BaseModel):
    decision: Literal["release", "reject"]


# Plain `def` (not `async def`) because ask_and_save() is blocking: FastAPI runs these
# in a thread pool, so one slow answer does not freeze the whole server.
@app.post("/login")
def login(body: LoginRequest):
    user = check_login(body.email.strip(), body.password)
    if user is None:
        # Same message for a wrong email and a wrong password.
        raise HTTPException(status_code=401, detail="Invalid email or password")

    token = secrets.token_urlsafe(32)
    thread_id = str(uuid4())  # one thread per login, so the agent remembers the chat
    sessions[token] = {"clinic_user": load_clinic_user(user), "thread_id": thread_id}

    return {
        "token": token,
        "thread_id": thread_id,
        "user": {
            "id": user.id,
            "full_name": user.full_name,
            "email": user.email,
            "role": user.role,
        },
    }


def get_session(authorization: str | None) -> dict:
    """Return the session for the Authorization header, or raise 401."""
    # The header looks like: Authorization: Bearer <token>
    token = ""
    if authorization and authorization.startswith("Bearer "):
        token = authorization.removeprefix("Bearer ").strip()
    session = sessions.get(token)
    if session is None:
        raise HTTPException(status_code=401, detail="Missing or unknown token")
    return session


def get_admin_session(authorization: str | None) -> dict:
    """Like get_session, but only for the front desk (admins). Anyone else gets 403."""
    session = get_session(authorization)
    # The role comes from the login, never from the request.
    if session["clinic_user"].profile.role != "admin":
        raise HTTPException(status_code=403, detail="Only the front desk can do this")
    return session


def chat_messages(chat_id: int) -> list[dict]:
    """The saved questions and answers of a chat, oldest first."""
    messages = []
    for message in user_chat_messages.find_by_chat(chat_id):
        messages.append(
            {
                "question": message.question,
                "ai_answer": message.ai_answer,
                "message_sent_at": message.message_sent_at,
            }
        )
    return messages


@app.post("/chat")
def chat(body: ChatRequest, authorization: str | None = Header(default=None)):
    session = get_session(authorization)

    message = body.message.strip()
    if not message:
        raise HTTPException(status_code=400, detail="Message cannot be empty")

    # {"reply": "...", "tool_calls": [{"name", "args", "result"}, ...],
    # "sources": [{"source", "page"}, ...] (the document pages the search returned, not saved),
    # "search_steps": [{"question", "keywords", "semantic", "keyword", "rrf", "rerank"}, ...]
    # (one per search, what each step found, not saved),
    # "intent": "...", "judge_reason": "...", "rejected_response": "..." or None,
    # "new_response": "..." or None, "waiting_for_approval": True/False}
    return ask_and_save(message, session["clinic_user"], session["thread_id"])


@app.post("/chats")
def new_chat(authorization: str | None = Header(default=None)):
    """Start a new chat. The next /chat message goes into it."""
    session = get_session(authorization)

    # We don't save anything yet. The chat is saved with its first message,
    # so empty chats never show up in the list.
    session["thread_id"] = str(uuid4())
    return {"thread_id": session["thread_id"]}


@app.get("/chats")
def list_chats(authorization: str | None = Header(default=None)):
    """List the logged-in user's chats, most recent first."""
    session = get_session(authorization)
    user_id = session["clinic_user"].profile.id  # from the session, never from the request

    chats = []
    for saved_chat in user_chats.find_by_user(user_id):
        chats.append(
            {
                "thread_id": saved_chat.thread_id,
                "title": saved_chat.title,
                "updated_at": saved_chat.updated_at,
            }
        )
    return chats


@app.post("/chats/{thread_id}/open")
def open_chat(thread_id: str, authorization: str | None = Header(default=None)):
    """Open an old chat. The next /chat message carries on from where it left off."""
    session = get_session(authorization)
    user_id = session["clinic_user"].profile.id

    saved_chat = user_chats.find_by_thread(user_id, thread_id)
    if saved_chat is None:
        # Same answer for a chat that doesn't exist and a chat that is someone else's.
        raise HTTPException(status_code=404, detail="Chat not found")

    session["thread_id"] = saved_chat.thread_id

    return {
        "thread_id": saved_chat.thread_id,
        "title": saved_chat.title,
        "messages": chat_messages(saved_chat.id),
        "waiting_for_approval": user_approvals.is_waiting(saved_chat.thread_id),
    }


@app.get("/chats/{thread_id}/messages")
def get_chat_messages(thread_id: str, authorization: str | None = Header(default=None)):
    """The messages of one of the user's chats. The patient UI polls this while it waits
    for the front desk. Unlike open, it does not change which chat /chat writes to."""
    session = get_session(authorization)
    user_id = session["clinic_user"].profile.id

    saved_chat = user_chats.find_by_thread(user_id, thread_id)
    if saved_chat is None:
        raise HTTPException(status_code=404, detail="Chat not found")

    return {
        "thread_id": saved_chat.thread_id,
        "title": saved_chat.title,
        "messages": chat_messages(saved_chat.id),
        "waiting_for_approval": user_approvals.is_waiting(saved_chat.thread_id),
    }


@app.get("/admin/approvals")
def list_approvals(authorization: str | None = Header(default=None)):
    """Front desk only: every booking and email waiting for a decision, oldest first."""
    get_admin_session(authorization)
    # [{"id", "patient_name", "tool_name", "args", "details", "created_at"}, ...]
    return list_pending()


@app.post("/admin/approvals/{approval_id}/decide")
def decide(
    approval_id: int, body: DecideRequest, authorization: str | None = Header(default=None)
):
    """Front desk only: approve, edit or reject a paused booking or email.

    The agent then carries on in the patient's chat.
    Returns {"reply", "tool_calls", "sources", "search_steps", "waiting_for_approval"}.
    """
    session = get_admin_session(authorization)

    if body.decision == "edit" and not body.args:
        raise HTTPException(status_code=400, detail="An edit needs args")
    reason = (body.reason or "").strip()
    if body.decision == "reject" and not reason:
        raise HTTPException(status_code=400, detail="A reject needs a reason")

    try:
        return decide_approval(
            approval_id, body.decision, body.args, reason, session["clinic_user"].profile
        )
    except ApprovalNotFound:
        raise HTTPException(status_code=404, detail="Approval not found")
    except AlreadyDecided:
        raise HTTPException(status_code=409, detail="This approval was already decided")
    except ResumeFailed:
        # The approval is pending again, so the front desk can click again.
        raise HTTPException(
            status_code=502, detail="The assistant could not carry on. Please try again."
        )


@app.get("/admin/quarantined-chunks")
def list_quarantined_chunks(authorization: str | None = Header(default=None)):
    """Front desk only: the document chunks the judge flagged, newest first."""
    get_admin_session(authorization)
    # [{"id", "source", "page", "content", "quarantined_reason", "created_at"}, ...]
    return document_chunks.list_quarantined()


@app.post("/admin/quarantined-chunks/{chunk_id}/decide")
def decide_quarantined_chunk(
    chunk_id: int,
    body: ChunkDecisionRequest,
    authorization: str | None = Header(default=None),
):
    """Front desk only: release a chunk back into the search, or reject it for good."""
    session = get_admin_session(authorization)
    user_id = session["clinic_user"].profile.id

    if body.decision == "release":
        changed = document_chunks.release(chunk_id, user_id)
    else:
        changed = document_chunks.reject(chunk_id, user_id)

    if not changed:
        raise HTTPException(status_code=404, detail="Quarantined chunk not found")
    return {"id": chunk_id, "decision": body.decision}
