"""Conversational assistant replies and publish confirmation redirects."""

from typing import Any

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig

from app.graph.state import ThreadState
from app.services.llm import invoke_llm
from app.services.memory import load_recent_thread_messages
from app.services.prompts import render_prompt
from app.graph.nodes.db_context import node_db_session


async def chat_reply(state: ThreadState, config: RunnableConfig) -> dict[str, Any]:
    """Respond conversationally or instruct the user to use the HITL review drawer."""
    intent = state.get("intent", {})
    if intent.get("type") == "publish_request":
        if state.get("draft"):
            reply = (
                "Publishing always requires your explicit confirmation. "
                "I've opened the Review panel so you can inspect the final text and click "
                "**Approve & Publish**."
            )
            return {
                "assistant_reply": reply,
                "ui_action": "open_review",
                "messages": [AIMessage(content=reply)],
            }
        reply = (
            "There is no draft ready to publish in this thread yet. "
            "Ask me to write a post first, then review and confirm it in the Review panel."
        )
        return {
            "assistant_reply": reply,
            "ui_action": None,
            "messages": [AIMessage(content=reply)],
        }

    profile = state.get("thread_profile", {})
    recent_posts = state.get("recent_posts", [])
    posts_text = "\n".join(
        f"- {p.get('topic') or 'Post'}: {p.get('summary') or ''}" for p in recent_posts
    ) or "(none yet)"

    system_prompt = render_prompt(
        "chat_reply",
        mode=state.get("mode", "chat"),
        tone=profile.get("tone", ""),
        style_guide=profile.get("style_guide", ""),
        conversation_summary=state.get("conversation_summary") or "(none)",
        recent_posts=posts_text,
    )

    with node_db_session(config) as db:
        history = load_recent_thread_messages(db, state["thread_id"], limit=20)

    lc_messages: list[Any] = [SystemMessage(content=system_prompt)]
    for item in history:
        if item["role"] == "user":
            lc_messages.append(HumanMessage(content=item["content"]))
        elif item["role"] == "assistant":
            lc_messages.append(AIMessage(content=item["content"]))

    # Ensure latest state message is included if not yet persisted
    state_msgs = list(state.get("messages", []))
    if state_msgs:
        last_state_msg = state_msgs[-1]
        last_text = (
            last_state_msg.get("content", "")
            if isinstance(last_state_msg, dict)
            else getattr(last_state_msg, "content", "")
        )
        if not history or history[-1]["content"] != last_text:
            lc_messages.append(HumanMessage(content=str(last_text)))

    reply = await invoke_llm(
        "writing",
        lc_messages,
        model_override=profile.get("llm_model"),
    )
    return {
        "assistant_reply": reply,
        "ui_action": None,
        "messages": [AIMessage(content=reply)],
    }
