from __future__ import annotations

import json
from pathlib import Path
from datetime import datetime, timezone

from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR
from pptx.dml.color import RGBColor


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "presentation" / "Agent_Proposal.pptx"
TRACE_FILE = ROOT / "trace.json"


BLUE = RGBColor(29, 78, 216)
DARK = RGBColor(15, 23, 42)
GRAY = RGBColor(100, 116, 139)
GREEN = RGBColor(22, 163, 74)
ORANGE = RGBColor(234, 88, 12)
RED = RGBColor(220, 38, 38)
WHITE = RGBColor(255, 255, 255)


def set_bg(slide, color=WHITE):
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color


def add_title(slide, title, subtitle=None):
    box = slide.shapes.add_textbox(Inches(0.5), Inches(0.2), Inches(12.3), Inches(0.7))
    tf = box.text_frame
    p = tf.paragraphs[0]
    r = p.add_run()
    r.text = title
    r.font.size = Pt(28)
    r.font.bold = True
    r.font.color.rgb = DARK
    if subtitle:
        box2 = slide.shapes.add_textbox(Inches(0.5), Inches(0.9), Inches(12.3), Inches(0.4))
        tf2 = box2.text_frame
        p2 = tf2.paragraphs[0]
        r2 = p2.add_run()
        r2.text = subtitle
        r2.font.size = Pt(12)
        r2.font.color.rgb = GRAY


def add_bullets(slide, x, y, w, h, items, font_size=20):
    tx = slide.shapes.add_textbox(x, y, w, h)
    tf = tx.text_frame
    tf.word_wrap = True
    tf.margin_left = Pt(6)
    tf.margin_right = Pt(6)
    tf.margin_top = Pt(4)
    tf.margin_bottom = Pt(4)
    first = True
    for item in items:
        if isinstance(item, tuple):
            text, level = item
        else:
            text, level = item, 0
        if first:
            p = tf.paragraphs[0]
            first = False
        else:
            p = tf.add_paragraph()
        p.text = text
        p.level = level
        p.font.size = Pt(font_size - (level * 2))
        p.font.color.rgb = DARK
        p.space_after = Pt(6)
    return tx


def add_box(slide, x, y, w, h, text, fill=BLUE, font_size=16, color=WHITE, bold=True):
    shape = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, x, y, w, h)
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill
    shape.line.color.rgb = fill
    tf = shape.text_frame
    tf.word_wrap = True
    tf.margin_left = Pt(8)
    tf.margin_right = Pt(8)
    tf.margin_top = Pt(6)
    tf.margin_bottom = Pt(6)
    p = tf.paragraphs[0]
    p.alignment = 1
    r = p.add_run()
    r.text = text
    r.font.size = Pt(font_size)
    r.font.bold = bold
    r.font.color.rgb = color
    return shape


def add_arrow(slide, x1, y1, x2, y2, color=GRAY):
    line = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, x1, y1, x2, y2)
    line.line.color.rgb = color
    line.line.width = Pt(2)
    return line


def slide_title(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_bg(slide)
    add_box(slide, Inches(0.6), Inches(1.0), Inches(5.8), Inches(1.1), "Autonomous NetOps Agent", fill=DARK, font_size=24)
    add_box(slide, Inches(0.6), Inches(2.2), Inches(5.8), Inches(0.8), "Prototype proposal deck", fill=BLUE, font_size=18)
    tx = slide.shapes.add_textbox(Inches(0.7), Inches(3.4), Inches(6.2), Inches(1.5))
    p = tx.text_frame.paragraphs[0]
    r = p.add_run()
    r.text = "Enterprise network assistant for change-impact analysis, HITL approval, and safe tool calling."
    r.font.size = Pt(20)
    r.font.color.rgb = DARK
    p2 = tx.text_frame.add_paragraph()
    p2.text = "Generated from the working codebase in this repository."
    p2.font.size = Pt(12)
    p2.font.color.rgb = GRAY
    tx2 = slide.shapes.add_textbox(Inches(0.7), Inches(5.7), Inches(5.0), Inches(0.4))
    tx2.text_frame.text = f"Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}"
    tx2.text_frame.paragraphs[0].font.size = Pt(10)
    tx2.text_frame.paragraphs[0].font.color.rgb = GRAY
    return slide


def slide_summary(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_bg(slide)
    add_title(slide, "Executive Summary & Use Case", "Why an agentic approach beats a linear script")
    add_bullets(
        slide,
        Inches(0.6), Inches(1.3), Inches(6.0), Inches(4.8),
        [
            "Solves a multi-step network change triage workflow.",
            "Agent decomposes a natural-language intent into tool calls.",
            "Combines ITSM, network state, and policy guidance before advising.",
            "Creates a HITL proposal when approval is required.",
            "Logs a Thought -> Action -> Observation trace for auditability.",
        ],
        font_size=21,
    )
    add_box(slide, Inches(7.0), Inches(1.6), Inches(5.4), Inches(1.0), "Input: Intent\n\"Drain router 10.0.0.5 for ticket CHG-402\"", fill=ORANGE, font_size=16)
    add_box(slide, Inches(7.0), Inches(3.0), Inches(5.4), Inches(1.0), "Outputs: ticket state, BGP/interface state, policy findings, advisory", fill=GREEN, font_size=16)
    add_box(slide, Inches(7.0), Inches(4.4), Inches(5.4), Inches(1.0), "Guardrails: RBAC + HITL + audit logging", fill=DARK, font_size=16)
    return slide


def slide_architecture(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_bg(slide)
    add_title(slide, "Agentic Architecture", "High-level ecosystem and reasoning loop")
    add_box(slide, Inches(0.5), Inches(1.7), Inches(2.1), Inches(0.8), "User\n(chirag / vikas)", fill=BLUE, font_size=18)
    add_box(slide, Inches(3.0), Inches(1.7), Inches(2.2), Inches(0.8), "Agent Orchestrator\n(agent/agent.py)", fill=DARK, font_size=18)
    add_box(slide, Inches(5.9), Inches(1.7), Inches(2.0), Inches(0.8), "Tools\nITSM / Network / Knowledge", fill=ORANGE, font_size=18)
    add_box(slide, Inches(8.5), Inches(1.7), Inches(2.0), Inches(0.8), "LLM\n(OpenAI / mock)", fill=GREEN, font_size=18)
    add_box(slide, Inches(10.8), Inches(1.7), Inches(1.9), Inches(0.8), "HITL\nProposals", fill=RED, font_size=18)
    add_arrow(slide, Inches(2.6), Inches(2.1), Inches(3.0), Inches(2.1))
    add_arrow(slide, Inches(5.2), Inches(2.1), Inches(5.9), Inches(2.1))
    add_arrow(slide, Inches(7.9), Inches(2.1), Inches(8.5), Inches(2.1))
    add_arrow(slide, Inches(10.5), Inches(2.1), Inches(10.8), Inches(2.1))
    add_bullets(
        slide,
        Inches(0.7), Inches(3.1), Inches(12.0), Inches(3.5),
        [
            "Reasoning pattern: ReAct-style loop - parse intent, call tools, observe, synthesize advisory.",
            "Human-in-the-loop: when ticket is blocked or policies warn, a proposal is generated for admin review.",
            "RBAC: chirag = admin, vikas = read-only.",
            "Credentials: app auth via API keys; router auth via .env username/password for now.",
            "Hallucination control: final response is built from tool outputs and trace logs, not only free-form text.",
        ],
        font_size=18,
    )
    return slide


def slide_tools(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_bg(slide)
    add_title(slide, "Tool & Capability Design", "What the coded tools do")
    add_box(slide, Inches(0.6), Inches(1.5), Inches(3.8), Inches(1.0), "Tool 1 - Network_CLI_Tool\nMock BGP + interface checks; optional Netmiko live mode", fill=BLUE, font_size=15)
    add_box(slide, Inches(0.6), Inches(2.8), Inches(3.8), Inches(1.0), "Tool 2 - ITSM_Query_Tool\nMock change-ticket lookup (CHG-402, CHG-9981)", fill=ORANGE, font_size=15)
    add_box(slide, Inches(0.6), Inches(4.1), Inches(3.8), Inches(1.0), "Tool 3 - Knowledge_Retrieval_Tool\nFAISS/OpenAI embeddings for policy retrieval", fill=GREEN, font_size=15)
    add_bullets(
        slide,
        Inches(5.0), Inches(1.6), Inches(7.0), Inches(4.8),
        [
            "The network tool loads JSON fixtures from `mocks/network/` when live access is disabled.",
            "The ITSM tool returns structured ticket status and maintenance window metadata.",
            "The knowledge tool retrieves policy guidance such as core-router trading-hours restrictions.",
            "All outputs are structured JSON to keep the agent grounded.",
        ],
        font_size=19,
    )
    return slide


def slide_orchestration(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_bg(slide)
    add_title(slide, "Agent Orchestration & Prompts", "Why this prototype is grounded and safe")
    add_bullets(
        slide,
        Inches(0.6), Inches(1.4), Inches(6.0), Inches(4.8),
        [
            "Core loop is implemented in `agent/agent.py`.",
            "Prompt template combines intent + ticket + BGP + interfaces + policies.",
            "The response is turned into an advisory and optionally a HITL proposal.",
            "Trace entries record Thought / Action / Observation for auditability.",
            "The agent uses OpenAI/ChatGPT for generation; tests inject fakes only at the test layer.",
        ],
        font_size=19,
    )
    add_box(slide, Inches(7.0), Inches(1.8), Inches(5.2), Inches(0.9), "System Prompt\n\"Produce a concise pre-change advisory\"", fill=DARK, font_size=16)
    add_box(slide, Inches(7.0), Inches(3.0), Inches(5.2), Inches(0.9), "Guardrails\nRBAC + HITL + audit logs", fill=RED, font_size=16)
    add_box(slide, Inches(7.0), Inches(4.2), Inches(5.2), Inches(0.9), "Determinism\nmock LLM + simple backend for tests", fill=GREEN, font_size=16)
    return slide


def slide_code_snippet(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_bg(slide)
    add_title(slide, "Tool Registration & Code Snippet", "How tools are defined and passed to the agent")
    snippet = (
        "from tools.itsm import ITSMQueryTool\n"
        "from tools.network_cli import NetworkCLITool\n"
        "from tools.knowledge import KnowledgeRetrievalTool\n\n"
        "# Instantiate tools (mock mode for safe demos)\n"
        "itsm = ITSMQueryTool()\n"
        "network = NetworkCLITool()\n"
        "knowledge = KnowledgeRetrievalTool()\n\n"
        "# Register tools with the orchestrator\n"
        "from agent.agent import AutonomousAgent\n"
        "agent = AutonomousAgent(itsm, network, knowledge)\n"
        "result = agent.run(\"Drain router 10.0.0.5 for ticket CHG-402\")\n"
    )
    tx = slide.shapes.add_textbox(Inches(0.6), Inches(1.4), Inches(12.0), Inches(4.8))
    tf = tx.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = snippet
    p.font.size = Pt(12)
    p.font.name = 'Courier New'
    return slide


def slide_system_prompt(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_bg(slide)
    add_title(slide, "System Prompt / Persona", "Core instructions to keep the agent grounded and safe")
    prompt = (
        'You are a NetOps advisory assistant. Produce a concise pre-change advisory.\n\n'
        'Keep recommendations factual and cite tools used (ITSM, BGP, interfaces, policies).\n'
        'Do not fabricate device state. If ticket is not Approved or policies flag core-impact, recommend human approval.\n'
        'Avoid issuing raw CLI that could be executed without human review.'
    )
    add_bullets(slide, Inches(0.6), Inches(1.6), Inches(12.0), Inches(4.8), [prompt], font_size=16)
    return slide


def slide_appendix(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_bg(slide)
    add_title(slide, "Appendix & Repository", "Where to find the full source and how to run it")
    items = [
        "Local workspace: c:/Users/chira/PycharmProjects/PythonProject/tcs",
        "To publish: git init; git add .; git commit -m 'Initial'; git remote add origin <your-repo-url>; git push -u origin main",
        "Suggested repo URL (replace): git@github.com:your-org/autonomous-netops-agent.git",
        "Includes: requirements.txt, README.md, examples/, scripts/, tools/, agent/",
    ]
    add_bullets(slide, Inches(0.6), Inches(1.4), Inches(12.0), Inches(4.8), items, font_size=16)
    return slide


def slide_trace(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_bg(slide)
    add_title(slide, "Reasoning Trace (Demonstration)", "Evidence of the Thought -> Action -> Observation loop")
    trace_text = "Trace file not found. Run the scenario once to populate trace.json."
    if TRACE_FILE.exists():
        try:
            trace = json.loads(TRACE_FILE.read_text(encoding="utf-8"))
            chunks = []
            for entry in trace[:8]:
                kind = entry.get("kind", "")
                content = entry.get("content", {})
                if kind == "Thought":
                    chunks.append(f"THOUGHT: {content.get('text', '')}")
                elif kind == "Action":
                    chunks.append(f"ACTION: {content}")
                elif kind == "Observation":
                    chunks.append(f"OBS: {content.get('tool', '')}")
            trace_text = "\n\n".join(chunks)
        except Exception:
            trace_text = "Unable to parse trace.json"
    box = slide.shapes.add_textbox(Inches(0.7), Inches(1.5), Inches(12.0), Inches(4.8))
    tf = box.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = trace_text
    p.font.size = Pt(16)
    p.font.color.rgb = DARK
    return slide


def slide_full_trace(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_bg(slide)
    add_title(slide, "Full Reasoning Trace", "Complete Thought->Action->Observation JSON")
    trace_text = "No trace.json found. Run the scenario to create trace.json."
    if TRACE_FILE.exists():
        try:
            raw = TRACE_FILE.read_text(encoding="utf-8")
            # limit size to avoid huge slides
            if len(raw) > 12000:
                trace_text = raw[:12000] + "\n\n... (truncated)"
            else:
                trace_text = raw
        except Exception:
            trace_text = "Unable to read trace.json"
    box = slide.shapes.add_textbox(Inches(0.6), Inches(1.4), Inches(12.6), Inches(5.6))
    tf = box.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = trace_text
    p.font.size = Pt(10)
    p.font.name = 'Courier New'
    p.font.color.rgb = DARK
    return slide


def slide_proposal(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_bg(slide)
    add_title(slide, "HITL Proposal (if generated)", "Contents of the saved proposal file")
    proposal_text = "No proposal file found in proposals/. Run the scenario to generate proposals when HITL is triggered."
    # try common proposal filename from trace or CHG-402
    candidate = Path("proposals/CHG-402.json")
    if not candidate.exists():
        # pick any json in proposals
        pdir = Path("proposals")
        if pdir.exists():
            files = list(pdir.glob("*.json"))
            if files:
                candidate = files[0]
    if candidate.exists():
        try:
            proposal_text = candidate.read_text(encoding="utf-8")
            if len(proposal_text) > 12000:
                proposal_text = proposal_text[:12000] + "\n\n... (truncated)"
        except Exception:
            proposal_text = "Unable to read proposal file"
    box = slide.shapes.add_textbox(Inches(0.6), Inches(1.4), Inches(12.6), Inches(5.6))
    tf = box.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = proposal_text
    p.font.size = Pt(10)
    p.font.name = 'Courier New'
    p.font.color.rgb = DARK
    return slide


def slide_final_advisory(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_bg(slide)
    add_title(slide, "Final Advisory (Agent Output)", "Concise pre-change recommendation from the LLM")
    advisory_text = "No advisory found. Run the scenario to populate trace.json."
    # prefer llm observation from trace
    if TRACE_FILE.exists():
        try:
            trace = json.loads(TRACE_FILE.read_text(encoding="utf-8"))
            # find last Observation with tool 'llm'
            for entry in reversed(trace):
                if entry.get("kind") == "Observation":
                    content = entry.get("content", {})
                    if content.get("tool") == "llm":
                        advisory_text = content.get("result", "")
                        break
        except Exception:
            advisory_text = "Unable to parse trace.json"

    # fallback to proposal advisory
    if (not advisory_text or advisory_text.startswith("No advisory")):
        candidate = Path("proposals/CHG-402.json")
        if not candidate.exists():
            pdir = Path("proposals")
            if pdir.exists():
                files = list(pdir.glob("*.json"))
                if files:
                    candidate = files[0]
        if candidate.exists():
            try:
                pj = json.loads(candidate.read_text(encoding="utf-8"))
                advisory_text = pj.get("advisory", advisory_text)
            except Exception:
                pass

    # place the advisory in a large textbox
    box = slide.shapes.add_textbox(Inches(0.6), Inches(1.4), Inches(12.6), Inches(5.6))
    tf = box.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = advisory_text
    p.font.size = Pt(14)
    p.font.name = 'Calibri'
    p.font.color.rgb = DARK
    return slide


def slide_guardrails(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_bg(slide)
    add_title(slide, "Production Guardrails & Roadmap", "What is already in place and what can be hardened next")
    add_bullets(
        slide,
        Inches(0.6), Inches(1.4), Inches(6.1), Inches(4.9),
        [
            "RBAC: chirag = admin, vikas = read-only.",
            "App auth uses API keys/tokens; device auth remains in .env for now.",
            "HITL proposals are saved under `proposals/` with reviewer metadata.",
            "JSONL audit logging is written to `logs/audit.log`.",
            "Pytest covers auth, proposals, tools, and the end-to-end runner.",
        ],
        font_size=19,
    )
    add_box(slide, Inches(7.1), Inches(1.7), Inches(5.0), Inches(0.8), "Next hardening: Vault / key management", fill=BLUE, font_size=16)
    add_box(slide, Inches(7.1), Inches(2.9), Inches(5.0), Inches(0.8), "Next hardening: RBAC at tool adapter layer", fill=ORANGE, font_size=16)
    add_box(slide, Inches(7.1), Inches(4.1), Inches(5.0), Inches(0.8), "Next hardening: approval API/UI", fill=GREEN, font_size=16)
    return slide


def slide_files(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    set_bg(slide)
    add_title(slide, "What Each File Does", "Quick map of the implemented codebase")
    files = [
        "auth.py - two-user API-key auth helper and role lookup",
        "audit.py - JSONL audit logger",
        "agent/agent.py - main orchestration loop, trace logging, HITL proposal creation",
        "tools/network_cli.py - mocked router/switch tool with optional Netmiko live mode",
        "tools/itsm.py - mocked ITSM change-ticket tool",
        "tools/knowledge.py - policy retrieval tool with FAISS/OpenAI or simple fallback",
        "examples/run_scenario.py - demo runner that authenticates, calls the agent, and writes trace.json",
        "scripts/approve_proposal.py - admin-only proposal review CLI",
        "tests/ - pytest suite with injected fakes for deterministic runs",
        "mocks/network/10.0.0.5.json - sample router fixture",
    ]
    add_bullets(slide, Inches(0.7), Inches(1.4), Inches(12.0), Inches(5.0), files, font_size=16)
    return slide


def main():
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)

    slide_title(prs)
    slide_summary(prs)
    slide_architecture(prs)
    slide_tools(prs)
    slide_orchestration(prs)
    slide_trace(prs)
    slide_guardrails(prs)
    slide_files(prs)
    slide_code_snippet(prs)
    slide_system_prompt(prs)
    slide_appendix(prs)
    slide_full_trace(prs)
    slide_proposal(prs)

    prs.save(str(OUTPUT))
    print(f"Saved {OUTPUT}")


if __name__ == "__main__":
    main()
