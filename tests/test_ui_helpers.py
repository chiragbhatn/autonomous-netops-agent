from auth import UserContext
from app.ui_helpers import can_review_proposals, role_label, visible_review_actions


def test_ui_role_helpers_distinguish_admin_and_readonly():
    admin = UserContext(username="chirag", role="admin")
    readonly = UserContext(username="vikas", role="read_only")

    assert can_review_proposals(admin) is True
    assert can_review_proposals(readonly) is False
    assert tuple(visible_review_actions(admin)) == ("Approve", "Deny")
    assert tuple(visible_review_actions(readonly)) == ()
    assert role_label(admin) == "chirag (admin)"
    assert role_label(None) == "Not signed in"
