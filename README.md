# Autonomous NetOps Agent (prototype)

This repository is a working prototype for the "Autonomous NetOps Agent" assignment. It demonstrates an agent that:

- parses a change-management intent
- queries a mocked ITSM system
- checks router state through a mocked CLI tool or optional Netmiko connection
- checks mocked IPAM/device context and overlapping change windows
- retrieves internal policy guidance with a RAG-style knowledge tool
- records a Thought -> Action -> Observation trace
- creates a Human-in-the-Loop (HITL) proposal when approval is required
- enforces two-user RBAC for `chirag` and `vikas`
- applies Guardrails AI plus deterministic NetOps checks for prompt injection, secrets, malformed tickets/IPs, advisory format, grounding, and UI sanitization
- supports app auth with API keys/tokens while keeping router credentials in `.env`
- includes an optional Streamlit UI for login, investigation runs, trace viewing, HITL proposal review, and audit viewing
- writes JSONL audit logs for login, proposal, and network events

## What Is Implemented

- **Agent orchestration**: a LangGraph ReAct agent. An `agent` node lets the LLM decide which tools to call; a conditional edge routes to a `tools` node while the LLM keeps requesting tools and to `finalize` once it stops. The tool sequence is chosen at runtime, not hardcoded, and the full Thought -> Action -> Observation trace is logged.
- **Tool 1 - Network_CLI_Tool**: mocked BGP/interface checks from JSON fixtures, with optional Netmiko live mode.
- **Tool 2 - ITSM_Query_Tool**: mocked change-ticket lookup for `CHG-402` and similar tickets.
- **Tool 3 - Knowledge_Retrieval_Tool**: FAISS plus OpenAI embeddings for policy retrieval.
- **Tool 4 - IPAM_Query_Tool**: mocked device context and overlapping change-window lookup.
- **HITL workflow**: creates proposal JSON files under `proposals/` when approval is needed.
- **RBAC**: `chirag` is admin; `vikas` is read-only.
- **Network command guardrails**: live network access uses a read-only command allowlist and blocks destructive commands such as `clear`, `configure`, `reload`, and `shutdown`.
- **Guardrails AI safety layer**: validates user intent before tool execution and validates the final advisory before it is shown or stored.
- **App auth**: API key/token login for users via `--api-key`.
- **Device auth**: router/switch access stays in `.env` with username/password for now.
- **Audit logging**: JSONL logs go to `logs/audit.log`.
- **Streamlit UI**: role-based frontend that reuses the same `chirag` / `vikas` authentication.
- **Tests**: `pytest` coverage for auth, proposal updates, tools, the required scenario, and the end-to-end runner.

## Repository Layout

### Application Code

| Path | Purpose |
|---|---|
| `streamlit_app.py` | Streamlit frontend for login, investigation runs, reasoning trace viewing, HITL proposal review, and audit viewing. |
| `agent/` | Agent package. Contains the LangGraph state graph and agent execution logic. |
| `agent/agent.py` | LangGraph ReAct orchestration: validates the intent, then runs an LLM tool-calling loop (agent node + tools node joined by a conditional edge) where the model selects tools, and finally validates the advisory, writes the trace, and creates HITL proposals. |
| `app/` | Streamlit helper package. Keeps UI role/permission helper logic separate from the frontend file. |
| `app/ui_helpers.py` | UI helper functions for role labels, proposal visibility, and admin-only review actions. |
| `tools/` | Tool package used by the agent. Each tool represents a mocked enterprise integration. |
| `tools/itsm.py` | Mock ITSM/ServiceNow-style change-ticket lookup. |
| `tools/network_cli.py` | Mock router CLI checks for BGP/interfaces, optional Netmiko live mode, and read-only command guardrails. |
| `tools/ipam.py` | Mock IPAM/device context and overlapping change-window lookup. |
| `tools/knowledge.py` | RAG-style policy retrieval using FAISS and OpenAI embeddings. |
| `safety/` | Safety and validation package. |
| `safety/guardrails_layer.py` | Guardrails AI wrapper plus deterministic checks for prompt injection, secrets, ticket/IP format, unsafe CLI, output recommendation format, grounding, and UI sanitization. |

### Support Files

| Path | Purpose |
|---|---|
| `auth.py` | Two-user API-key authentication and role lookup (`chirag` admin, `vikas` read-only). |
| `audit.py` | JSONL audit logging helper used by login, network checks, and proposal events. |
| `examples/` | Example CLI entry points. |
| `examples/run_scenario.py` | CLI demo runner for the required NetOps scenario. |
| `scripts/` | Operational helper scripts. |
| `scripts/approve_proposal.py` | CLI to list, approve, or deny HITL proposals. Approval is admin-only. |
| `mocks/` | Mock backend data used by tools. |
| `mocks/network/*.json` | Mock router fixtures with BGP neighbor and interface state for multiple routers. |
| `tests/` | Pytest suite with fakes for deterministic tests and no live OpenAI calls. |
| `requirements.txt` | Python dependencies for LangGraph, OpenAI, FAISS, Streamlit, Guardrails AI, tests, and optional Netmiko. |
| `.env.example` | Safe example environment file. Copy to `.env` and fill real values. |
| `.gitignore` | Keeps secrets, generated files, caches, local dependency folders, and logs out of Git. |

### Runtime Output

| Path | Purpose |
|---|---|
| `proposals/` | HITL proposal JSON files created at runtime. Only `.gitkeep` should be committed. |
| `logs/` | Runtime audit logs. Ignored by Git. |
| `trace.json` | Generated reasoning trace from CLI runs. Ignored by Git. |

### Local / Ignored Folders

These may exist locally but should not be committed:

- `.env` - real secrets and runtime configuration
- `.venv/` - local virtual environment
- `.python_deps/` - local dependency install folder used during troubleshooting
- `.pytest_cache*/` and `.pytest_tmp*/` - test caches/temp folders
- `.idea/` - local IDE settings
- `__pycache__/` - Python bytecode cache
- `.git/` - Git repository metadata
- `.agents/` - local Codex/agent metadata

## Quick Start

```bash
python -m venv .venv
.venv\\Scripts\\activate
pip install -r requirements.txt
```

Create a `.env` file from `.env.example`, then run the demo:

```bash
python examples/run_scenario.py --user chirag --api-key chirag-admin-token --intent "Drain router 10.0.0.5 for ticket CHG-402"
```

The run will:

- authenticate the user
- validate the intent with Guardrails before tools run
- read the mocked ITSM ticket
- read mocked BGP/interface state from JSON
- read mocked IPAM/device context and overlapping change windows
- query knowledge/policy guidance
- create a `trace.json` reasoning log
- create a `proposals/*.json` file when HITL is required
- write audit events to `logs/audit.log`

## Mock Network Inventory

The PoC includes multiple mocked routers so different change scenarios can be demonstrated without live device access:

| Router | Mock hostname | Role | Site | Example ticket |
|---|---|---|---|---|
| `10.0.0.5` | `edge-router-02` | edge | BOM-DC1 | `CHG-402` |
| `10.0.0.6` | `edge-router-03` | edge | BOM-DC1 | `CHG-1201` |
| `10.0.1.1` | `core-router-01` | core | BOM-DC1 | `CHG-2207` |
| `10.0.2.1` | `wan-router-01` | wan | DEL-DC1 | `CHG-3309` |

Example prompts:

```text
Drain traffic from router 10.0.0.6 for ticket CHG-1201 and check BGP, interfaces, IPAM, overlapping changes, and policy blockers.
```

```text
Prepare core router 10.0.1.1 for ticket CHG-2207. Check ticket approval, current BGP state, IPAM context, overlapping changes, and internal policy blockers.
```

```text
Assess WAN router 10.0.2.1 for ticket CHG-3309. Check ticket status, BGP neighbors, interface state, IPAM, and policy risks.
```

## Guardrails

The PoC uses a layered guardrail model:

- input validation for prompt-injection patterns, secrets, malformed `CHG-123` tickets, invalid IPv4 addresses, and unsafe CLI requests
- output validation requiring a recommendation of `Allow`, `Deny`, or `Require human approval`
- grounding checks so the advisory references tool evidence rather than invented state
- HTML escaping before Streamlit display
- deterministic RBAC, HITL, and read-only network command allowlists as hard controls

Guardrails AI is initialized in `safety/guardrails_layer.py`. Hub validators such as RegexMatch, Secrets/PII detection, prompt-injection detection, and provenance checks can be plugged into the same layer as they are installed.

## Streamlit UI

Run the frontend with:

```bash
streamlit run streamlit_app.py
```

The UI uses the same app auth as the CLI:

- `chirag` can run investigations and approve or deny HITL proposals.
- `vikas` can run investigations and view outputs, but cannot approve or deny proposals.

The UI is a demo layer. The backend guardrails still live in the agent, tool, RBAC, and proposal-review code.

## App Auth and Roles

App/user login uses API keys/tokens:

- `chirag` = admin
- `vikas` = read-only

Use these environment variables if you want to override defaults:

- `ADMIN_USERNAME`
- `CHIRAG_API_KEY`
- `READONLY_USERNAME`
- `VIKAS_API_KEY`

## Device Auth

Device access remains in `.env` for now:

- `SSH_USERNAME`
- `SSH_PASSWORD`
- `CISCO_HOSTNAME`

Optional live device testing with Netmiko:

- `USE_NETMIKO=true`
- `NETMIKO_HOST`
- `NETMIKO_USERNAME`
- `NETMIKO_PASSWORD`
- optional separate switch settings: `SWITCH_HOST`, `SWITCH_USERNAME`, `SWITCH_PASSWORD`

When `USE_NETMIKO=false`, the agent uses JSON fixtures from `mocks/network/`.

## HITL Workflow

When the agent detects a blocked or risky action, it creates a proposal file under `proposals/` with:

- ticket metadata
- router metadata
- network observations
- policy observations
- risk summary
- recommendation and status
- reviewer fields (`reviewed_by`, `reviewed_at`)

Approve or deny proposals with the CLI:

```powershell
# list proposals
python scripts/approve_proposal.py --user chirag --api-key chirag-admin-token --list

# approve a proposal
python scripts/approve_proposal.py --user chirag --api-key chirag-admin-token --approve CHG-9981.json --approver "alice"

# deny a proposal
python scripts/approve_proposal.py --user chirag --api-key chirag-admin-token --deny CHG-9981.json --approver "alice"
```

## Tests

Run the test suite with pytest:

```bash
pytest -q
```

Expected coverage includes:

- auth validation for `chirag` and `vikas`
- proposal review metadata updates
- mock network tool responses
- network command guardrails for unsafe CLI strings
- IPAM/change-overlap context in the required scenario
- Guardrails validation for unsafe prompts, invalid tickets/IPs, advisory recommendations, and UI sanitization
- knowledge tool OpenAI-backed retrieval path
- required CHG-402 scenario with ITSM, network, knowledge, trace, and HITL proposal checks
- end-to-end runner behavior with deterministic mock LLM

## Notes

- `trace.json` is generated by the demo run and captures the reasoning trace.
- `logs/audit.log` is appended to at runtime.
- The agent uses the OpenAI API for generation.
- The knowledge tool uses FAISS plus OpenAI embeddings for retrieval.
- Tests inject fakes to avoid live API calls, but runtime LLM and embeddings are OpenAI-backed only.
- PowerPoint artifacts are intentionally not included in this code repository.
