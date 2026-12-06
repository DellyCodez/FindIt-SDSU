"""Routes for member workspaces, campus contacts and custodial inventory."""
import json
import re
from io import BytesIO
from urllib.parse import urlsplit

from flask import abort, flash, g, redirect, render_template, request, send_file, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from . import campus, workspace
from .demo_catalog import COMPARISON_CASES, DEMO_ACCOUNTS
from .search import normalize_filters


EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
DUMMY_HASH = generate_password_hash("non-account timing placeholder")
MEMBER_ENDPOINTS = {
    "new_item", "claim_item", "member_home", "save_listing", "store_search", "remove_search",
    "member_claim", "change_member_claim", "close_member_report", "edit_report", "read_notice",
}
STAFF_ENDPOINTS = {
    "admin_dashboard", "review_claims", "review_action", "moderation_items", "moderation_action",
    "staff_claim", "staff_matches", "staff_inventory", "inventory_item", "inventory_label", "inventory_qr", "staff_accounts",
}
SEARCH_FIELDS = ("q", "kind", "category", "location", "status", "from", "to", "brand", "color")
MEMBER_PANELS = {
    "overview": "Overview", "reports": "My reports", "matches": "Potential matches", "claims": "My claims",
    "saved": "Saved items", "notifications": "Notifications", "settings": "Settings",
}


def safe_next(raw, fallback):
    if not raw.startswith("/") or raw.startswith("//") or any(char in raw for char in "\\\r\n\t"):
        return fallback
    try:
        parsed = urlsplit(raw)
    except ValueError:
        return fallback
    return raw if not parsed.netloc and not parsed.scheme else fallback


def register_portal(app, store):
    @app.route("/sign-in", methods=["GET", "POST"])
    @app.route("/register", methods=["GET", "POST"], endpoint="register_account")
    def sign_in():
        creating = request.endpoint == "register_account"
        next_path = safe_next(request.values.get("next", ""), url_for("member_home"))
        if g.member:
            return redirect(next_path)
        error = None
        values = {}
        if request.method == "POST":
            values = {key: request.form.get(key, "").strip() for key in ("name", "email")}
            password = request.form.get("password", "")
            email = values["email"].casefold()
            if creating:
                if (not 2 <= len(values["name"]) <= 80 or
                        not 5 <= len(email) <= 120 or not EMAIL.fullmatch(email)):
                    error = "Enter a full name and a valid email address."
                elif not 12 <= len(password) <= 128 or password != request.form.get("confirm"):
                    error = "Use 12 to 128 characters and make sure both passwords match."
                else:
                    identity = workspace.create_account(store(), values["name"], email, password)
                    if not identity:
                        error = "This address already has an account. Sign in to continue."
            else:
                account = workspace.account(store(), email=email) if len(email) <= 120 else None
                supplied = password if len(password) <= 128 else ""
                verified = check_password_hash(account["password_hash"] if account else DUMMY_HASH, supplied)
                identity = account["id"] if account and verified else None
                if not identity:
                    error = "That email and password did not match."
            if not error:
                session.clear()
                session["account_id"] = identity
                session.permanent = True
                return redirect(next_path, code=303)
        return render_template("auth.html", creating=creating, next_path=next_path, error=error, values=values), 400 if error else 200

    @app.post("/sign-out")
    def sign_out():
        session.clear()
        return redirect(url_for("home"), code=303)

    @app.get("/locations")
    def campus_locations():
        return render_template("locations.html", offices=campus.DIRECTORY, map_url=campus.MAP,
                               police=campus.POLICE, key_issue=campus.KEYS, card=campus.CARD)

    @app.route("/account", defaults={"panel": "overview"}, methods=["GET", "POST"])
    @app.route("/account/<panel>", methods=["GET", "POST"])
    def member_home(panel):
        if panel not in MEMBER_PANELS:
            abort(404)
        owner = g.member["id"]
        error = None
        if request.method == "POST":
            if panel != "settings":
                abort(405)
            name = request.form.get("name", "").strip()
            if not 2 <= len(name) <= 80:
                error = "Enter a name between 2 and 80 characters."
            else:
                with store().connection() as db:
                    db.execute("UPDATE accounts SET name=? WHERE id=?", (name, owner))
                flash("Account details updated.", "success")
                return redirect(url_for("member_home", panel="settings"), code=303)
        reports, saved, saved_queries, matches, notices, claims = [], [], [], [], [], []
        if panel in ("overview", "reports", "matches"):
            reports = store().owned_items(owner)
        if panel in ("overview", "notifications"):
            notices = workspace.notifications(store(), owner, limit=5 if panel == "overview" else 100)
        if panel in ("overview", "claims"):
            with store().connection() as db:
                claims = db.execute(workspace.CLAIM_SELECT + """ WHERE c.account_id=?
                                    ORDER BY CASE c.stage WHEN 'Information requested' THEN 0
                                    WHEN 'Awaiting collection' THEN 1 WHEN 'Submitted' THEN 2
                                    WHEN 'In review' THEN 2 ELSE 3 END, c.id DESC LIMIT 100""",
                                    (owner,)).fetchall()
        if panel in ("overview", "matches"):
            from .matching import possible_matches
            open_reports = [report for report in reports if report["visibility"] == "Visible"
                            and report["recovery_status"] == "Open"]
            if panel == "overview":
                open_reports.sort(key=lambda report: report["report_date"], reverse=True)
                open_reports.sort(key=lambda report: report["kind"] != "Lost")
            for report in open_reports:
                if panel == "matches" or len(matches) < 3:
                    candidates = possible_matches(store(), report)
                    matches.extend((report, candidate) for candidate in
                                   (candidates if panel == "matches" else candidates[:1]))
                else:
                    break
        if panel == "saved":
            saved = store().saved_items(owner)
            with store().connection() as db:
                saved_queries = [(row[0], json.loads(row[1])) for row in db.execute(
                    "SELECT id,criteria FROM saved_searches WHERE account_id=? ORDER BY id DESC", (owner,))]
        return render_template("workspace.html", panel=panel, panels=MEMBER_PANELS, reports=reports,
                               matches=matches, notices=notices, claims=claims, saved=saved,
                               saved_queries=saved_queries, error=error)

    @app.post("/account/reports/<int:item_id>/close")
    def close_member_report(item_id):
        if not workspace.report_for_owner(store(), item_id, g.member["id"]):
            abort(404)
        if workspace.close_report(store(), item_id, g.member["id"], request.form.get("action")):
            flash("Report updated.", "success")
        else:
            flash("This report has an active claim, checked-in inventory, or is already closed.", "error")
        return redirect(url_for("member_home", panel="reports"), code=303)

    @app.post("/items/<int:item_id>/save")
    def save_listing(item_id):
        save = request.form.get("action") != "remove"
        if save and not store().get_item(item_id):
            abort(404)
        workspace.save_item(store(), g.member["id"], item_id, save)
        flash("Item saved." if save else "Item removed from saved items.", "success")
        return redirect(safe_next(request.form.get("next", ""), url_for("member_home", panel="saved")), code=303)

    @app.post("/account/searches")
    def store_search():
        filters = {key: request.form.get(key, "").strip()[:120] for key in SEARCH_FIELDS}
        filters = normalize_filters(filters, campus.campus_date())
        if not any(filters.values()):
            flash("Enter keywords or choose filters before saving a search.", "error")
        elif not workspace.save_search(store(), g.member["id"], filters):
            flash("Remove a saved search before adding another. The limit is 20.", "error")
        else:
            flash("Search saved. Matches will appear in your notifications.", "success")
        return redirect(url_for("member_home", panel="saved"), code=303)

    @app.post("/account/searches/<int:search_id>/remove")
    def remove_search(search_id):
        with store().connection() as db:
            db.execute("DELETE FROM saved_searches WHERE id=? AND account_id=?", (search_id, g.member["id"]))
        return redirect(url_for("member_home", panel="saved"), code=303)

    @app.post("/account/notifications/read")
    def read_notice():
        notice_id = request.form.get("id", type=int)
        with store().connection() as db:
            sql = "UPDATE notifications SET read_at=CURRENT_TIMESTAMP WHERE account_id=? AND read_at IS NULL"
            if notice_id is None:
                if request.form.get("all") != "yes":
                    abort(400)
                db.execute(sql, (g.member["id"],))
            else:
                db.execute(sql + " AND id=?", (g.member["id"], notice_id))
        return redirect(url_for("member_home", panel="notifications"), code=303)

    @app.get("/account/claims/<int:claim_id>")
    def member_claim(claim_id):
        claim, events = workspace.get_claim(store(), claim_id, g.member["id"])
        if not claim:
            abort(404)
        return render_template("claim_status.html", claim=claim, events=events)

    @app.post("/account/claims/<int:claim_id>")
    def change_member_claim(claim_id):
        if not workspace.get_claim(store(), claim_id, g.member["id"])[0]:
            abort(404)
        if not workspace.change_claim(store(), claim_id, request.form.get("action"),
                                      request.form.get("message", "").strip(), g.member["id"], claimant=True):
            flash("This claim could not be updated. Check the instructions and try again.", "error")
        else:
            flash("Claim updated.", "success")
        return redirect(url_for("member_claim", claim_id=claim_id), code=303)

    @app.get("/demo/comparisons")
    def demo_comparisons():
        if not app.config["DEMO_MODE"]:
            abort(404)
        titles = {title for _, _, _, lost, found in COMPARISON_CASES for title in (lost, found)}
        reports = {}
        for _, email, _ in DEMO_ACCOUNTS:
            owner = workspace.account(store(), email=email)
            if owner:
                for item in store().owned_items(owner["id"]):
                    if item["visibility"] == "Visible" and item["title"] in titles:
                        reports[item["title"]] = item
        cases = [
            (name, signal, note, reports[lost], reports[found])
            for name, signal, note, lost, found in COMPARISON_CASES
            if lost in reports and found in reports
        ]
        return render_template("demo_comparisons.html", cases=cases)

    @app.get("/reports/<int:left_id>/compare/<int:right_id>")
    def compare_reports(left_id, right_id):
        from .matching import possible_matches, same_attribute
        left, right = store().get_item(left_id), store().get_item(right_id)
        if not left or not right or left["kind"] == right["kind"]:
            abort(404)
        match = next((match for match in possible_matches(store(), left, limit=20)
                      if match["item"]["id"] == right_id), None)
        return render_template("compare.html", left=left, right=right, match=match,
                               same_model=same_attribute(left, right, "model"),
                               found=left if left["kind"] == "Found" else right,
                               lost=left if left["kind"] == "Lost" else right)

    @app.get("/admin/claims/<int:claim_id>")
    def staff_claim(claim_id):
        claim, events = workspace.get_claim(store(), claim_id)
        if not claim:
            abort(404)
        with store().connection() as db:
            record = db.execute("""SELECT i.title,i.description,i.private_details,i.report_date,coalesce(i.contact_email,reporter.email) AS reporter_contact,c.name AS category,
                l.name AS location,iv.storage,lo.name AS stored_at,p.id AS photo_id
                FROM items i JOIN categories c ON c.id=i.category_id JOIN locations l ON l.id=i.location_id
                LEFT JOIN accounts reporter ON reporter.id=i.account_id
                LEFT JOIN inventory iv ON iv.item_id=i.id LEFT JOIN locations lo ON lo.id=iv.location_id
                LEFT JOIN item_photos p ON p.item_id=i.id AND p.position=1 WHERE i.id=?""",
                (claim["item_id"],)).fetchone()
            lost = db.execute("SELECT title,report_date,description FROM items WHERE id=?",
                              (claim["lost_item_id"],)).fetchone() if claim["lost_item_id"] else None
            owner = db.execute("""SELECT coalesce(a.name,u.name) AS name, coalesce(a.email,u.email) AS email
                FROM claims c JOIN users u ON u.id=c.claimant_id
                LEFT JOIN accounts a ON a.id=c.account_id WHERE c.id=?""", (claim_id,)).fetchone()
        return render_template("staff_claim.html", claim=claim, events=events, record=record, owner=owner, lost=lost)

    @app.get("/admin/matches")
    def staff_matches():
        from .matching import possible_matches
        page = max(1, min(request.args.get("page", 1, type=int), 100_000))
        reports = store().list_items({"kind": "Lost", "status": "Open"}, limit=13, offset=(page-1)*12)
        matches = [(item, match) for item in reports[:12] for match in possible_matches(store(), item)]
        return render_template("staff_matches.html", matches=matches, page=page,
                               previous_url=url_for("staff_matches", page=page-1) if page>1 else None,
                               next_url=url_for("staff_matches", page=page+1) if len(reports)>12 else None)

    @app.get("/admin/inventory")
    def staff_inventory():
        query = request.args.get("q", "").strip()[:120]
        state = request.args.get("state", "")
        if state not in ("In custody", "Collected", "Archived"):
            state = ""
        sort = request.args.get("sort", "newest")
        page = max(1, min(request.args.get("page", 1, type=int), 100_000))
        rows = store().inventory_records(query=query, state=state, sort=sort, offset=(page-1)*12)
        return render_template("inventory.html", records=rows[:12], query=query, state=state, sort=sort, page=page,
                               previous_url=url_for("staff_inventory", q=query, state=state, sort=sort, page=page-1) if page > 1 else None,
                               next_url=url_for("staff_inventory", q=query, state=state, sort=sort, page=page+1) if len(rows)>12 else None)

    @app.route("/admin/inventory/<int:item_id>", methods=["GET", "POST"])
    def inventory_item(item_id):
        with store().connection() as db:
            record = db.execute("""SELECT i.id,i.title,i.status,i.resolution,iv.storage,iv.condition,iv.notes,iv.archived_at,
                l.name AS location FROM items i LEFT JOIN inventory iv ON iv.item_id=i.id
                JOIN locations l ON l.id=coalesce(iv.location_id,i.location_id) WHERE i.id=? AND i.kind='Found'""",
                (item_id,)).fetchone()
            if not record:
                abort(404)
            history = db.execute("""SELECT e.action,e.storage,e.created_at,l.name AS location
                FROM inventory_events e JOIN locations l ON l.id=e.location_id WHERE e.item_id=? ORDER BY e.id DESC""",
                (item_id,)).fetchall()
            claims = db.execute("SELECT id,stage FROM claims WHERE item_id=? ORDER BY id DESC", (item_id,)).fetchall()
        if request.method == "POST":
            updated = workspace.record_inventory(store(), item_id, g.member["id"] if g.member else None,
                                                 request.form.get("action"), request.form)
            flash("Inventory updated." if updated else "Update unavailable. Check the storage, condition, and item status.",
                  "success" if updated else "error")
            return redirect(url_for("inventory_item", item_id=item_id), code=303)
        return render_template("inventory_item.html", item=record, history=history, claims=claims,
                               locations=store().list_locations())

    @app.get("/admin/inventory/<int:item_id>/label")
    def inventory_label(item_id):
        with store().connection() as db:
            if not db.execute("SELECT 1 FROM inventory WHERE item_id=?", (item_id,)).fetchone():
                abort(404)
        return render_template("inventory_label.html", item_id=item_id)

    @app.get("/admin/inventory/<int:item_id>/qr")
    def inventory_qr(item_id):
        import qrcode
        with store().connection() as db:
            if not db.execute("SELECT 1 FROM inventory WHERE item_id=?", (item_id,)).fetchone():
                abort(404)
        qr = qrcode.make(url_for("inventory_item", item_id=item_id, _external=True))
        output = BytesIO()
        qr.save(output, format="PNG")
        output.seek(0)
        return send_file(output, mimetype="image/png")

    @app.get("/admin/accounts")
    def staff_accounts():
        page = max(1, min(request.args.get("page", 1, type=int), 100_000))
        query = request.args.get("q", "").strip()[:120]
        with store().connection() as db:
            records = db.execute("""SELECT id,name,role,created_at FROM accounts
                WHERE instr(lower(name),lower(?))>0 OR ?='' ORDER BY id DESC LIMIT 13 OFFSET ?""",
                (query, query, (page-1)*12)).fetchall()
        return render_template("staff_accounts.html", records=records[:12], query=query, page=page,
                               previous_url=url_for("staff_accounts", q=query, page=page-1) if page > 1 else None,
                               next_url=url_for("staff_accounts", q=query, page=page+1) if len(records)>12 else None)
