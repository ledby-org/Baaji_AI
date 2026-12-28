"""Her chats live in her own browser, not on the server.

A serverless container forgets everything when it stops, and Modal stores disks and volumes in the United States.
So after every change the browser gets a sealed copy of her chats (encrypted, only the server can open it) and
hands it back when it meets a server that does not know her. web/ is unchanged; deploy/keep.js does the browser's part.
"""
import json
import zlib

from cryptography.fernet import Fernet, InvalidToken

DAYS = 90                 # as long as the cookie that says whose chats these are
MAX_CHATS = 1_500_000     # bytes of text, before compression. The oldest chats are dropped first
TABLES = ("checkins", "tickets", "review_queue")


class Keeper:
    def __init__(self, store, key):
        self.store, self.lock = store, Fernet(key)

    def seal(self, owner):
        chats, size = [], 0
        for session in self.store.sessions(owner):   # latest first
            size += len(json.dumps(session, ensure_ascii=False).encode())
            if chats and size > MAX_CHATS:
                break
            chats.append(session)
        ids = {session["id"] for session in chats}
        rows = {table: [{k: v for k, v in row.items() if k != "id"} for row in self.store.rows(table) if row["session_id"] in ids] for table in TABLES}
        data = json.dumps({"owner": owner, "chats": chats, "rows": rows}, ensure_ascii=False)
        return self.lock.encrypt(zlib.compress(data.encode())).decode()

    def restore(self, owner, sealed, forget=()):
        """Brings back the chats this server does not have. Returns how many."""
        try:
            data = json.loads(zlib.decompress(self.lock.decrypt(sealed.encode(), ttl=DAYS * 24 * 3600)))
        except InvalidToken:
            return 0
        if data["owner"] != owner:
            return 0
        restored = 0
        for session in data["chats"]:
            if session["id"] in forget or self.store.load_session(session["id"]):
                continue
            updated = session.pop("updated")
            self.store.save_session(session["id"], session)
            self.store.db.execute("UPDATE sessions SET updated = ? WHERE id = ?", (updated, session["id"]))
            for table in TABLES:
                for row in data["rows"][table]:
                    if row["session_id"] == session["id"]:
                        self.store.add(table, **row)
            restored += 1
        return restored
