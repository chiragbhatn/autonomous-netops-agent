from auth import authenticate


def test_auth_admin_and_readonly_roles(monkeypatch):
    monkeypatch.setenv("ADMIN_USERNAME", "chirag")
    monkeypatch.setenv("CHIRAG_API_KEY", "chirag-admin-token")
    monkeypatch.setenv("READONLY_USERNAME", "vikas")
    monkeypatch.setenv("VIKAS_API_KEY", "vikas-readonly-token")

    admin = authenticate("chirag", "chirag-admin-token")
    readonly = authenticate("vikas", "vikas-readonly-token")

    assert admin is not None
    assert admin.role == "admin"
    assert readonly is not None
    assert readonly.role == "read_only"


def test_auth_rejects_wrong_key(monkeypatch):
    monkeypatch.setenv("ADMIN_USERNAME", "chirag")
    monkeypatch.setenv("CHIRAG_API_KEY", "chirag-admin-token")

    assert authenticate("chirag", "wrong") is None
