from typing import Any, Dict, List


class IPAMQueryTool:
    """Mocked IPAM/change-calendar context tool.

    The assignment mentions IPAM subnet lookup and overlapping maintenance
    windows. This combines both as a lightweight mocked enterprise context tool.
    """

    def __init__(self):
        self.devices = {
            "10.0.0.5": {
                "hostname": "edge-router-02",
                "role": "edge",
                "site": "BOM-DC1",
                "subnets": ["10.0.0.0/24", "172.16.20.0/24"],
                "owner": "netops",
            }
        }
        self.overlapping_changes = {
            "CHG-402": [
                {
                    "id": "CHG-401",
                    "summary": "Firewall policy update in BOM-DC1",
                    "window": "2026-06-24T01:30:00Z/2026-06-24T03:00:00Z",
                    "risk": "medium",
                }
            ],
            "CHG-9981": [
                {
                    "id": "CHG-9980",
                    "summary": "WAN provider maintenance",
                    "window": "2026-07-01T00:30:00Z/2026-07-01T02:30:00Z",
                    "risk": "high",
                }
            ],
        }

    def get_device_context(self, router_ip: str) -> Dict[str, Any]:
        return self.devices.get(
            router_ip,
            {
                "hostname": None,
                "role": "unknown",
                "site": "unknown",
                "subnets": [],
                "owner": "unknown",
            },
        )

    def get_overlapping_changes(self, ticket_id: str) -> List[Dict[str, Any]]:
        return self.overlapping_changes.get(ticket_id, [])
