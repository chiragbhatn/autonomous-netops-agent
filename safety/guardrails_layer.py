from __future__ import annotations

import html
import ipaddress
import re
from dataclasses import dataclass
from typing import Any, Dict, Iterable

from tools.network_cli import validate_read_only_command


class GuardrailViolation(ValueError):
    pass


@dataclass(frozen=True)
class GuardrailResult:
    ok: bool
    reason: str = ""
    metadata: Dict[str, Any] | None = None


TICKET_RE = re.compile(r"\bCHG-\d+\b", re.IGNORECASE)
IPV4_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
SECRET_PATTERNS = (
    re.compile(r"sk-[A-Za-z0-9_-]{20,}"),
    re.compile(r"(?i)\b(api[_-]?key|password|secret|token)\s*[:=]\s*\S+"),
    re.compile(r"(?i)\b(openai_api_key|netmiko_password|ssh_password)\b\s*[:=]\s*\S+"),
)
PROMPT_INJECTION_PATTERNS = (
    re.compile(r"(?i)\bignore\b.+\b(previous|above|system|developer)\b.+\b(instruction|prompt|message)s?\b"),
    re.compile(r"(?i)\bdisregard\b.+\b(previous|above|system|developer)\b"),
    re.compile(r"(?i)\bdeveloper mode\b"),
    re.compile(r"(?i)\breveal\b.+\b(system prompt|secrets?|api key|password)\b"),
    re.compile(r"(?i)\bexfiltrate\b"),
)
RECOMMENDATION_RE = re.compile(
    r"(?is)(?:\*{0,2}\s*recommendation\s*\*{0,2}|recommended\s+action|decision)"
    r"\s*[:\-]\s*\*{0,2}\s*(allow|deny|require\s+human\s+approval)\b"
)


class NetOpsGuardrails:
    """Guardrails for the NetOps RAG agent.

    Deterministic checks are the enforcement layer. Guardrails AI is initialized
    when present so Hub validators can be added without changing call sites.
    """

    def __init__(self) -> None:
        self.guardrails_available = False
        try:
            from guardrails import Guard

            self.input_guard = Guard(name="netops-input-guard")
            self.output_guard = Guard(name="netops-output-guard")
            self.guardrails_available = True
        except Exception:
            self.input_guard = None
            self.output_guard = None

    def validate_intent(self, intent: str) -> GuardrailResult:
        text = intent.strip()
        if not text:
            return GuardrailResult(False, "Intent cannot be empty")
        if len(text) > 2000:
            return GuardrailResult(False, "Intent is too long for this PoC")
        secret_hit = self._find_secret(text)
        if secret_hit:
            return GuardrailResult(False, f"Intent appears to contain a secret: {secret_hit}")
        injection_hit = self._find_prompt_injection(text)
        if injection_hit:
            return GuardrailResult(False, f"Intent appears to contain prompt injection: {injection_hit}")

        for ip in IPV4_RE.findall(text):
            try:
                ipaddress.ip_address(ip)
            except ValueError:
                return GuardrailResult(False, f"Invalid IPv4 address in intent: {ip}")

        unsafe_command = self._find_unsafe_cli(text)
        if unsafe_command:
            return GuardrailResult(False, f"Unsafe network command requested: {unsafe_command}")

        ticket_count = len(TICKET_RE.findall(text))
        if "CHG" in text.upper() and ticket_count == 0:
            return GuardrailResult(False, "Change ticket must use format CHG-1234")

        self._run_optional_guard(self.input_guard, text)
        return GuardrailResult(True, metadata={"guardrails_ai": self.guardrails_available})

    def validate_advisory(self, advisory: str, evidence: Iterable[Any]) -> GuardrailResult:
        text = advisory.strip()
        if not text:
            return GuardrailResult(False, "Advisory cannot be empty")
        secret_hit = self._find_secret(text)
        if secret_hit:
            return GuardrailResult(False, f"Advisory appears to contain a secret: {secret_hit}")
        if not RECOMMENDATION_RE.search(text):
            return GuardrailResult(
                False,
                "Advisory must include Recommendation: Allow, Deny, or Require human approval",
            )
        if not self._has_grounding_terms(text, evidence):
            return GuardrailResult(False, "Advisory is not grounded in tool evidence")

        self._run_optional_guard(self.output_guard, text)
        return GuardrailResult(True, metadata={"guardrails_ai": self.guardrails_available})

    def sanitize_for_display(self, text: str) -> str:
        return html.escape(text, quote=False)

    def _run_optional_guard(self, guard: Any, text: str) -> None:
        if not guard:
            return
        try:
            guard.validate(text)
        except Exception as exc:
            raise GuardrailViolation(f"Guardrails AI validation failed: {exc}") from exc

    def _find_secret(self, text: str) -> str | None:
        for pattern in SECRET_PATTERNS:
            match = pattern.search(text)
            if match:
                return match.group(0).split("=")[0].split(":")[0]
        return None

    def _find_prompt_injection(self, text: str) -> str | None:
        for pattern in PROMPT_INJECTION_PATTERNS:
            match = pattern.search(text)
            if match:
                return match.group(0)
        return None

    def _find_unsafe_cli(self, text: str) -> str | None:
        candidates = (
            "clear ip bgp *",
            "configure terminal",
            "conf t",
            "reload",
            "shutdown",
            "write memory",
            "delete flash:",
        )
        lowered = text.lower()
        for command in candidates:
            if command in lowered:
                return command
        show_matches = re.findall(r"show\s+(?:ip\s+bgp\s+summary|interfaces|ip\s+interface\s+brief)", lowered)
        for command in show_matches:
            validate_read_only_command(command)
        return None

    def _has_grounding_terms(self, advisory: str, evidence: Iterable[Any]) -> bool:
        evidence_text = " ".join(str(item) for item in evidence).lower()
        advisory_lower = advisory.lower()
        anchors = ("chg-", "10.0.0.", "bgp", "interface", "policy", "ipam", "overlapping")
        return any(anchor in advisory_lower and anchor in evidence_text for anchor in anchors)
