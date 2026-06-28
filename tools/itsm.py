from typing import Dict, Any


class ITSMQueryTool:
    """Mocked ITSM tool that returns ticket details."""

    def __init__(self):
        pass

    def get_ticket(self, ticket_id: str) -> Dict[str, Any]:
        # Mocked tickets
        tickets = {
            "CHG-402": {"id": "CHG-402", "status": "Approved", "window": "2026-06-24T02:00:00Z", "owner": "netops"},
            "CHG-9981": {"id": "CHG-9981", "status": "Pending", "window": "2026-07-01T01:00:00Z", "owner": "app-team"},
            "CHG-1201": {"id": "CHG-1201", "status": "Approved", "window": "2026-07-02T03:00:00Z", "owner": "netops-edge"},
            "CHG-2207": {"id": "CHG-2207", "status": "Approved", "window": "2026-07-03T04:00:00Z", "owner": "core-network"},
            "CHG-3309": {"id": "CHG-3309", "status": "Pending", "window": "2026-07-04T01:30:00Z", "owner": "wan-ops"},
        }
        return tickets.get(ticket_id, {"id": ticket_id, "status": "Unknown", "window": None})
