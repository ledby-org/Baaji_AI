"""On a server, her chats are kept in her browser: a sealed copy that a server which has forgotten them can open again."""
import copy

import pytest

pytest.importorskip("cryptography")
from cryptography.fernet import Fernet  # noqa: E402

from baaji.store import Store  # noqa: E402
from deploy.keep import Keeper  # noqa: E402

KEY = Fernet.generate_key()


def server(config, path, key=KEY):
    config = copy.deepcopy(config)
    config["app"]["database"] = str(path)
    return Keeper(Store(config), key)


@pytest.fixture
def sealed(config, tmp_path):
    old = server(config, tmp_path / "old.db")
    for chat in ("a", "b"):
        old.store.save_session(chat, {"id": chat, "owner": "zara", "log": [{"text": "अब्बू"}]})
    old.store.save_session("c", {"id": "c", "owner": "someone else", "log": []})
    old.store.add("checkins", session_id="a", topic="raise", due=1.0)
    return old.seal("zara")


def test_a_new_server_gets_her_chats_back(config, tmp_path, sealed):
    new = server(config, tmp_path / "new.db")
    assert new.restore("zara", sealed) == 2
    assert {s["id"] for s in new.store.sessions("zara")} == {"a", "b"} and not new.store.load_session("c")
    assert new.store.load_session("a")["log"][0]["text"] == "अब्बू"
    assert [r["topic"] for r in new.store.rows("checkins")] == ["raise"]
    assert new.restore("zara", sealed) == 0   # nothing twice
    assert len(new.store.rows("checkins")) == 1


def test_a_deleted_chat_stays_deleted(config, tmp_path, sealed):
    new = server(config, tmp_path / "new.db")
    assert new.restore("zara", sealed, forget=["a"]) == 1
    assert not new.store.load_session("a")


def test_nobody_else_can_use_or_read_it(config, tmp_path, sealed):
    new = server(config, tmp_path / "new.db")
    assert "zara" not in sealed
    assert new.restore("another visitor", sealed) == 0
    assert new.restore("zara", sealed[:-9] + "AAAAAAAA=") == 0
    assert server(config, tmp_path / "third.db", Fernet.generate_key()).restore("zara", sealed) == 0
