import os
import json
import re
from typing import Dict, Any

try:
    from netmiko import ConnectHandler  # optional
    _NETMIKO_AVAILABLE = True
except Exception:
    _NETMIKO_AVAILABLE = False

from audit import record_event


READ_ONLY_COMMAND_PATTERNS = (
    r"^show\s+ip\s+bgp\s+summary$",
    r"^show\s+interfaces$",
    r"^show\s+interface\s+[\w./-]+$",
    r"^show\s+ip\s+interface\s+brief$",
)

DENIED_COMMAND_PATTERNS = (
    r"\bclear\b",
    r"\bconfigure\b",
    r"\bconf\s+t\b",
    r"\breload\b",
    r"\bshutdown\b",
    r"\bno\s+shutdown\b",
    r"\bwrite\b",
    r"\bcopy\b",
    r"\bdelete\b",
    r"\berase\b",
)


def validate_read_only_command(command: str) -> str:
    normalized = " ".join(command.strip().split())
    lowered = normalized.lower()
    if not normalized:
        raise PermissionError("Empty network command is not allowed")
    for pattern in DENIED_COMMAND_PATTERNS:
        if re.search(pattern, lowered):
            raise PermissionError(f"Network command is not allowed by guardrails: {normalized}")
    for pattern in READ_ONLY_COMMAND_PATTERNS:
        if re.match(pattern, lowered):
            return normalized
    raise PermissionError(f"Network command is outside the read-only allowlist: {normalized}")


class NetworkCLITool:
    """Network CLI tool supporting two modes:
    - mock mode: read JSON fixtures from `mocks/network/{router_ip}.json`
    - netmiko mode: connect to a live device using Netmiko (controlled by `USE_NETMIKO` env)
    """

    def __init__(self, mock_dir: str = None):
        self.use_netmiko = os.getenv("USE_NETMIKO", "false").lower() in ("1", "true", "yes")
        self.user_role = os.getenv("APP_USER_ROLE", "read_only")
        self.netmiko_host = os.getenv("NETMIKO_HOST")
        self.netmiko_device_type = os.getenv("NETMIKO_DEVICE_TYPE", "cisco_xe")
        self.netmiko_username = os.getenv("NETMIKO_USERNAME") or os.getenv("SSH_USERNAME")
        self.netmiko_password = os.getenv("NETMIKO_PASSWORD") or os.getenv("SSH_PASSWORD")
        # optional separate switch creds
        self.switch_host = os.getenv("SWITCH_HOST")
        self.switch_username = os.getenv("SWITCH_USERNAME") or os.getenv("SSH_USERNAME")
        self.switch_password = os.getenv("SWITCH_PASSWORD") or os.getenv("SSH_PASSWORD")
        base = os.path.dirname(os.path.dirname(__file__))
        self.mock_dir = mock_dir or os.path.join(base, "mocks", "network")

        if self.use_netmiko and not _NETMIKO_AVAILABLE:
            raise RuntimeError("USE_NETMIKO is true but netmiko is not installed. Install netmiko or disable USE_NETMIKO.")

    def _ensure_admin_for_live_connect(self):
        if self.user_role != "admin":
            raise PermissionError("Live network access is restricted to admin role only")

    def _run_live_show_command(self, router_ip: str, command: str) -> Dict[str, Any]:
        self._ensure_admin_for_live_connect()
        safe_command = validate_read_only_command(command)
        record_event(
            "network_live_access_attempt",
            user=os.getenv("APP_USERNAME", "unknown"),
            role=self.user_role,
            resource=router_ip,
            result="attempt",
            command=safe_command,
        )
        host = self.netmiko_host or router_ip
        conn_params = {
            "device_type": self.netmiko_device_type,
            "host": host,
            "username": self.netmiko_username,
            "password": self.netmiko_password,
        }
        conn = ConnectHandler(**conn_params)
        try:
            out = conn.send_command(safe_command)
        finally:
            conn.disconnect()
        return {"router": host, "command": safe_command, "raw_output": out}

    def _load_mock(self, router_ip: str) -> Dict[str, Any]:
        fn = os.path.join(self.mock_dir, f"{router_ip}.json")
        try:
            with open(fn, "r", encoding="utf-8") as fh:
                return json.load(fh)
        except FileNotFoundError:
            # fallback: return a simple mocked response
            return {
                "router": router_ip,
                "bgp_summary": [
                    {"neighbor": "10.0.0.6", "state": "Established", "prefixes": 120},
                    {"neighbor": "10.0.0.7", "state": "Idle", "prefixes": 0},
                ],
                "interfaces": [
                    {"name": "Gig0/0", "admin": "up", "oper": "up"},
                    {"name": "Gig0/1", "admin": "up", "oper": "down"},
                ],
            }

    def get_bgp_summary(self, router_ip: str) -> Dict[str, Any]:
        if self.use_netmiko:
            result = self._run_live_show_command(router_ip, "show ip bgp summary")
            return {"router": result["router"], "raw_bgp_output": result["raw_output"]}
        else:
            data = self._load_mock(router_ip)
            record_event("network_mock_bgp_check", user=os.getenv("APP_USERNAME", "unknown"), role=self.user_role, resource=router_ip, result="ok")
            return {"router": router_ip, "bgp_summary": data.get("bgp_summary")}

    def get_interfaces(self, router_ip: str) -> Dict[str, Any]:
        if self.use_netmiko:
            result = self._run_live_show_command(router_ip, "show interfaces")
            return {"router": result["router"], "raw_interfaces_output": result["raw_output"]}
        else:
            data = self._load_mock(router_ip)
            record_event("network_mock_interfaces_check", user=os.getenv("APP_USERNAME", "unknown"), role=self.user_role, resource=router_ip, result="ok")
            return {"router": router_ip, "interfaces": data.get("interfaces")}

    def mimic_bgp_check(self, router_ip: str) -> Dict[str, Any]:
        """Mimic a BGP check using fixture JSON or a lightweight Netmiko call to the switch host.

        This returns structured JSON suitable for agent reasoning. It intentionally does
        not attempt to parse complex vendor output for the prototype; instead we use the
        pre-made mock JSON files so the assignment requirements (mocked backends) are met.
        """
        # If a separate switch host is configured and netmiko is enabled, attempt a quick connect
        if self.use_netmiko and self.switch_host:
            self._ensure_admin_for_live_connect()
            safe_command = validate_read_only_command("show ip bgp summary")
            record_event("network_live_access_attempt", user=os.getenv("APP_USERNAME", "unknown"), role=self.user_role, resource=self.switch_host, result="attempt", command=safe_command)
            conn_params = {
                "device_type": self.netmiko_device_type,
                "host": self.switch_host,
                "username": self.switch_username,
                "password": self.switch_password,
            }
            conn = ConnectHandler(**conn_params)
            # run a safe, read-only show command and discard raw output (we still use fixtures)
            try:
                _ = conn.send_command(safe_command)
            finally:
                conn.disconnect()
        # return mock summary (from fixtures)
        data = self._load_mock(router_ip)
        record_event("network_mock_mimic_bgp_check", user=os.getenv("APP_USERNAME", "unknown"), role=self.user_role, resource=router_ip, result="ok")
        return {"router": router_ip, "bgp_summary": data.get("bgp_summary")}
