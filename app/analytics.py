"""Read consistent administrative summaries without fetching private evidence."""

def dashboard_data(store, start, end):
    with store.connection() as db:
        db.execute("BEGIN")
        report_counts = {
            "total": 0, "lost": 0, "found": 0, "returned": 0, "hidden": 0,
        }
        dimensions = "FROM report_dimensions WHERE report_date BETWEEN ? AND ?"
        dates = (start, end)
        for row in db.execute(f"""SELECT kind, status, visibility, count(*) AS amount
                                  {dimensions} GROUP BY kind, status, visibility""", dates):
            amount = row["amount"]
            report_counts["total"] += amount
            report_counts[row["kind"].lower()] += amount
            if row["status"] == "Returned":
                report_counts["returned"] += amount
            if row["visibility"] == "Hidden":
                report_counts["hidden"] += amount

        claims = {"Pending": 0, "Approved": 0, "Rejected": 0}
        claims.update(dict(db.execute("""SELECT status, count(*) FROM claims
                                         WHERE created_at BETWEEN ? AND ? GROUP BY status""", dates)))
        breakdowns = {}
        for field in ("category", "location"):
            breakdowns[field] = [dict(row) for row in db.execute(
                f"""SELECT {field} AS label, count(*) AS amount {dimensions}
                    GROUP BY {field} HAVING count(*) > 0
                    ORDER BY amount DESC, label LIMIT 7""", dates)]
        timeline = [dict(row) for row in db.execute(f"""
            SELECT substr(report_date, 1, 7) AS label, count(*) AS amount {dimensions}
            GROUP BY label ORDER BY label""", dates)]
        activity = [dict(row) for row in db.execute("""
            SELECT e.action, e.created_at, i.title, e.item_id, e.claim_id
            FROM moderation_events AS e JOIN items AS i ON i.id = e.item_id
            WHERE e.created_at >= ? AND e.created_at <= ? || 'T23:59:59Z'
            ORDER BY e.id DESC LIMIT 10""", dates)]

    found = report_counts["found"]
    rate = 100 * report_counts["returned"] / found if found else None
    return dict(reports=report_counts, claims=claims, breakdowns=breakdowns,
                timeline=timeline, activity=activity, return_rate=rate)
