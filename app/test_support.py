"""Named authentication fixtures for tests that focus on other workflows."""

def signed_in(client, store, *, email="member@example.test", staff=False, origin="http://localhost"):
    with store.connection() as db:
        db.execute("""INSERT OR IGNORE INTO accounts(name,email,password_hash,role)
                   VALUES ('Fictional Tester',?,'unused fixture password',?)""",
                   (email, "staff" if staff else "member"))
        account_id = db.execute("SELECT id FROM accounts WHERE email=?", (email,)).fetchone()[0]
    with client.session_transaction(base_url=origin) as state:
        state["account_id"] = account_id
    client.get("/", base_url=origin)
    return client
