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
        }
        return tickets.get(ticket_id, {"id": ticket_id, "status": "Unknown", "window": None})
