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
- supports app auth with API keys/tokens while keeping router credentials in `.env`
- writes JSONL audit logs for login, proposal, and network events

## What Is Implemented

- **Agent orchestration**: a LangGraph-based agent flow that calls tools in sequence and logs the reasoning trace.
- **Tool 1 - Network_CLI_Tool**: mocked BGP/interface checks from JSON fixtures, with optional Netmiko live mode.
- **Tool 2 - ITSM_Query_Tool**: mocked change-ticket lookup for `CHG-402` and similar tickets.
- **Tool 3 - Knowledge_Retrieval_Tool**: FAISS plus OpenAI embeddings for policy retrieval.
- **Tool 4 - IPAM_Query_Tool**: mocked device context and overlapping change-window lookup.
- **HITL workflow**: creates proposal JSON files under `proposals/` when approval is needed.
- **RBAC**: `chirag` is admin; `vikas` is read-only.
- **Network command guardrails**: live network access uses a read-only command allowlist and blocks destructive commands such as `clear`, `configure`, `reload`, and `shutdown`.
- **App auth**: API key/token login for users via `--api-key`.
- **Device auth**: router/switch access stays in `.env` with username/password for now.
- **Audit logging**: JSONL logs go to `logs/audit.log`.
- **Tests**: `pytest` coverage for auth, proposal updates, tools, the required scenario, and the end-to-end runner.

## Repository Layout

| Path | Purpose |
|---|---|
| `agent/agent.py` | LangGraph orchestration, reasoning trace, OpenAI advisory synthesis, and HITL proposal creation |
| `auth.py` | Two-user API-key auth and role lookup (`chirag` admin, `vikas` read-only) |
| `audit.py` | JSONL audit logging helper |
| `examples/run_scenario.py` | Main demo runner for the sample change request |
| `scripts/approve_proposal.py` | CLI to list, approve, or deny HITL proposals (admin-only for approvals) |
| `tools/network_cli.py` | Mock router/switch CLI tool with optional Netmiko live mode |
| `tools/itsm.py` | Mock ITSM/ticketing tool |
| `tools/knowledge.py` | Knowledge retrieval tool with FAISS/OpenAI embeddings |
| `tools/ipam.py` | Mock IPAM and overlapping change-window context tool |
| `mocks/network/10.0.0.5.json` | Example mock router output for the demo scenario |
| `proposals/` | HITL proposal files created by the agent |
| `logs/audit.log` | JSONL audit trail created at runtime |
| `tests/` | Pytest suite with injected fakes for deterministic runs |
| `task.txt` | Original assignment prompt |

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
- read the mocked ITSM ticket
- read mocked BGP/interface state from JSON
- read mocked IPAM/device context and overlapping change windows
- query knowledge/policy guidance
- create a `trace.json` reasoning log
- create a `proposals/*.json` file when HITL is required
- write audit events to `logs/audit.log`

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
- knowledge tool OpenAI-backed retrieval path
- required CHG-402 scenario with ITSM, network, knowledge, trace, and HITL proposal checks
- end-to-end runner behavior with deterministic mock LLM

## Notes

- `trace.json` is generated by the demo run and captures the reasoning trace.
- `logs/audit.log` is appended to at runtime.
- The agent uses the OpenAI API for generation.
- The knowledge tool uses FAISS plus OpenAI embeddings for retrieval.
- Tests inject fakes to avoid live API calls, but runtime LLM and embeddings are OpenAI-backed only.
- PowerPoint work is intentionally left out of the current code-focused pass.
