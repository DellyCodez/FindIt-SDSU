"""Read consistent administrative summaries from the current recovery records."""
from .workspace import CLAIM_STAGES


def dashboard_data(store, start, end):
    dates = (start, end)
    with store.connection() as db:
        db.execute("BEGIN")
        totals = dict(total=0,lost=0,found=0,returned=0,hidden=0,awaiting=0,active_lost=0,open_found=0)
        for row in db.execute("""SELECT kind,status,visibility,recovery_status,count(*) AS amount
              FROM report_2_status WHERE report_date BETWEEN ? AND ?
              GROUP BY kind,status,visibility,recovery_status""", dates):
            amount = row["amount"]
            totals["total"] += amount
            totals[row["kind"].lower()] += amount
            if row["status"] == "Returned":
                totals["returned"] += amount
            if row["visibility"] == "Hidden":
                totals["hidden"] += amount
            if row["recovery_status"] == "Awaiting collection":
                totals["awaiting"] += amount
            if row["recovery_status"] == "Open":
                totals["active_lost" if row["kind"] == "Lost" else "open_found"] += amount
        claims = dict.fromkeys(CLAIM_STAGES, 0)
        claims.update(dict(db.execute("""SELECT stage,count(*) FROM claims
            WHERE substr(created_at,1,10) BETWEEN ? AND ? GROUP BY stage""", dates)))
        custody = db.execute("""SELECT count(*) FROM inventory WHERE substr(received_at,1,10)
            BETWEEN ? AND ?""", dates).fetchone()[0]
        recoveries = dict(db.execute("""SELECT method,count(*) FROM recoveries
            WHERE substr(created_at,1,10) BETWEEN ? AND ? GROUP BY method""", dates))
        cohort = db.execute("""SELECT count(*), avg(max(0,julianday(substr(r.created_at,1,10))-julianday(i.report_date)))
            FROM recoveries r JOIN items i ON i.id=r.item_id WHERE r.method='Handover'
            AND i.report_date BETWEEN ? AND ? AND i.precision='Exact'""", dates).fetchone()
        completed_found = db.execute("""SELECT count(*) FROM recoveries r JOIN items i ON i.id=r.item_id
            WHERE r.method='Handover' AND i.report_date BETWEEN ? AND ?""", dates).fetchone()[0]
        breakdowns = {}
        for key in ("category", "location"):
            extra = "AND kind='Lost'" if key == "category" else ""
            breakdowns[key] = list(db.execute(f"""SELECT {key} AS label,count(*) AS amount FROM report_dimensions
               WHERE report_date BETWEEN ? AND ? {extra} GROUP BY {key} ORDER BY amount DESC,label LIMIT 8""", dates))
        timeline = list(db.execute("""SELECT substr(report_date,1,7) AS label,count(*) AS amount FROM report_dimensions
                         WHERE report_date BETWEEN ? AND ? GROUP BY label ORDER BY label DESC LIMIT 12""", dates))[::-1]
        activity = list(db.execute("""
            SELECT * FROM (
              SELECT ce.stage AS action,ce.created_at,i.title FROM claim_events ce
              JOIN claims c ON c.id=ce.claim_id JOIN items i ON i.id=c.item_id
              UNION ALL
              SELECT me.action,me.created_at,i.title FROM moderation_events me JOIN items i ON i.id=me.item_id
              UNION ALL
              SELECT 'Inventory: '||e.action,e.created_at,i.title FROM inventory_events e JOIN items i ON i.id=e.item_id
            ) WHERE substr(created_at,1,10) BETWEEN ? AND ? ORDER BY created_at DESC LIMIT 12""", dates))
    return dict(reports=totals,claims=claims,inventory=custody,recoveries=recoveries,activity=activity,
                breakdowns=breakdowns,timeline=timeline,pending=claims["Submitted"]+claims["In review"],
                return_rate=100*completed_found/totals["found"] if totals["found"] else None,
                completed_found=completed_found,mean_days=cohort[1],timed_count=cohort[0])
