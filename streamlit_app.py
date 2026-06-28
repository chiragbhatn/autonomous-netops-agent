from __future__ import annotations

import json
import os
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

from agent.agent import AutonomousAgent
from app.ui_helpers import can_review_proposals, list_proposal_files, role_label
from auth import authenticate
from audit import record_event
from scripts.approve_proposal import update_proposal
from safety.guardrails_layer import NetOpsGuardrails
from tools.ipam import IPAMQueryTool
from tools.itsm import ITSMQueryTool
from tools.knowledge import KnowledgeRetrievalTool
from tools.network_cli import NetworkCLITool


ROOT = Path(__file__).resolve().parent
PROPOSALS_DIR = ROOT / "proposals"
DEFAULT_INTENT = (
    "I need to drain traffic from router 10.0.0.5 for ticket CHG-402. "
    "Check if the ticket is approved, verify the current BGP neighbor states, "
    "check IPAM and overlapping changes, and let me know if any internal policies "
    "block this action right now."
)


def set_user_context(username: str, role: str) -> None:
    os.environ["APP_USERNAME"] = username
    os.environ["APP_USER_ROLE"] = role
    os.environ.setdefault("USE_NETMIKO", "false")


def build_agent() -> AutonomousAgent:
    return AutonomousAgent(
        ITSMQueryTool(),
        NetworkCLITool(),
        KnowledgeRetrievalTool(),
        ipam_tool=IPAMQueryTool(),
    )


def render_login() -> None:
    st.subheader("Sign In")
    with st.form("login_form"):
        username = st.text_input("Username", value="chirag")
        api_key = st.text_input("API key", type="password")
        submitted = st.form_submit_button("Sign in")

    if submitted:
        user = authenticate(username.strip(), api_key.strip())
        if not user:
            record_event("login_failure", user=username.strip(), role="unknown", resource="streamlit_app", result="denied")
            st.error("Invalid username or API key.")
            return
        st.session_state["user"] = user
        set_user_context(user.username, user.role)
        record_event("login_success", user=user.username, role=user.role, resource="streamlit_app", result="ok")
        st.rerun()


def render_trace(trace: list[dict]) -> None:
    st.subheader("Reasoning Trace")
    for index, entry in enumerate(trace, start=1):
        kind = entry.get("kind", "Step")
        with st.expander(f"{index}. {kind}"):
            st.json(entry.get("content", {}))


def render_agent_runner() -> None:
    user = st.session_state.get("user")
    st.subheader("Run Investigation")
    intent = st.text_area("Change intent", value=DEFAULT_INTENT, height=130)
    run_clicked = st.button("Run agent", type="primary")

    if run_clicked:
        set_user_context(user.username, user.role)
        try:
            with st.spinner("Investigating ticket, network state, IPAM, and policies..."):
                result = build_agent().run(intent)
        except Exception as exc:
            st.error(f"Agent run failed: {exc}")
            return
        st.session_state["last_result"] = result

    result = st.session_state.get("last_result")
    if not result:
        return

    st.subheader("Final Advisory")
    safe_advisory = NetOpsGuardrails().sanitize_for_display(result.get("advisory", ""))
    st.markdown(safe_advisory)
    proposal = result.get("proposal")
    if proposal:
        st.warning(f"HITL proposal created: `{proposal}`")
    render_trace(result.get("trace", []))


def load_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        return {"error": str(exc)}


def render_proposals() -> None:
    user = st.session_state.get("user")
    st.subheader("HITL Proposals")
    files = list_proposal_files(PROPOSALS_DIR)
    if not files:
        st.info("No proposals found.")
        return

    selected = st.selectbox("Proposal", files, format_func=lambda path: path.name)
    if not selected:
        return

    data = load_json(selected)
    st.json(data)

    if not can_review_proposals(user):
        st.info("Read-only users can view proposals but cannot approve or deny them.")
        return

    col1, col2 = st.columns(2)
    with col1:
        if st.button("Approve", type="primary"):
            update_proposal(selected.name, user.username, True)
            st.success(f"Approved {selected.name}")
            st.rerun()
    with col2:
        if st.button("Deny"):
            update_proposal(selected.name, user.username, False)
            st.warning(f"Denied {selected.name}")
            st.rerun()


def render_audit_log() -> None:
    st.subheader("Audit Log")
    log_path = ROOT / "logs" / "audit.log"
    if not log_path.exists():
        st.info("No audit log yet.")
        return
    lines = log_path.read_text(encoding="utf-8").splitlines()[-50:]
    st.code("\n".join(lines), language="json")


def main() -> None:
    load_dotenv()
    st.set_page_config(page_title="Autonomous NetOps Agent", layout="wide")
    st.title("Autonomous NetOps Agent")

    user = st.session_state.get("user")
    with st.sidebar:
        st.caption("Session")
        st.write(role_label(user))
        if user and st.button("Sign out"):
            st.session_state.clear()
            st.rerun()

    if not user:
        render_login()
        return

    set_user_context(user.username, user.role)
    tab_run, tab_proposals, tab_audit = st.tabs(["Investigation", "HITL Proposals", "Audit"])
    with tab_run:
        render_agent_runner()
    with tab_proposals:
        render_proposals()
    with tab_audit:
        render_audit_log()


if __name__ == "__main__":
    main()
