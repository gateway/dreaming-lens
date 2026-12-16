import pytest


@pytest.fixture(autouse=True)
def isolated_accounting_database(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_TOOLS_HOME", str(tmp_path / "private-state"))
    monkeypatch.setenv("OPENAI_TOOLS_ACCOUNTING_DB", str(tmp_path / "default-ledger.sqlite3"))


@pytest.fixture(autouse=True)
def isolated_credentials(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    from openai_tools import credentials

    class EmptyStore:
        def get_password(self, service, account):
            return None

    monkeypatch.setattr(credentials, "_backend", EmptyStore)
