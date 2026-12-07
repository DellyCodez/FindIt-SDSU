"""FindIt SDSU student project web application."""

from datetime import UTC, date, datetime, timedelta
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
from uuid import uuid4

from flask import Flask, abort, flash, g, make_response, redirect, render_template, request, send_file, session, url_for
from werkzeug.exceptions import SecurityError
from werkzeug.security import check_password_hash

from .analytics import dashboard_data
from .claim_tracking import receipt_digest
from .matching import possible_matches
from .item_attributes import AREAS, COLORS, ITEM_TYPES, ITEM_TYPE_CHOICES, ITEM_TYPE_CATEGORIES
from .photo_uploads import PhotoError, prepare_photos
from .storage import SQLiteStore
from .privacy import contains_contact
from . import campus, workspace
from .portal import MEMBER_ENDPOINTS, STAFF_ENDPOINTS, register_portal, safe_next
from .showcase import build_tour
from .search import normalize_filters


EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
PAGE_SIZE = 12
SENSITIVE_PROPERTY = re.compile(r"\b(passports?|red\s+id|sdsu\s*card|driver[’']?s?\s+licen[cs]e|(?:credit|debit)\s+cards?|social\s+security\s+cards?)\b", re.I)


def iso_date(value):
    try:
        parsed = date.fromisoformat(value)
        return value if parsed.isoformat() == value else ""
    except ValueError:
        return ""


def page_number():
    return max(1, min(request.args.get("page", 1, type=int), 100_000))


def create_app(store=None):
    app = Flask(__name__)
    public = os.environ.get("FINDIT_PUBLIC") == "1"
    demo_mode = os.environ.get("FINDIT_DEMO") == "1"
    secret_key = os.environ.get("SECRET_KEY")
    password_hash = os.environ.get("PRESENTER_PASSWORD_HASH")
    if public and demo_mode:
        raise RuntimeError("Use a separate local database for demonstration mode.")
    if public and not secret_key:
        raise RuntimeError("Public mode requires SECRET_KEY")
    app.secret_key = secret_key or secrets.token_hex(32)
    app.config.update(DEMO_MODE=demo_mode, DATABASE_TOUR_ENABLED=not public,
                      PRESENTER_AUTH_ENABLED=bool(password_hash),
                      PRESENTER_PASSWORD_HASH=password_hash,
                      SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
                      SESSION_COOKIE_SECURE=public,
                      PERMANENT_SESSION_LIFETIME=timedelta(hours=8))
    if public:
        hosts = [host.strip() for host in os.environ.get("FINDIT_ALLOWED_HOSTS", "finditsdsu.pythonanywhere.com").split(",") if host.strip()]
        app.config["TRUSTED_HOSTS"] = hosts
    app.config["STORE"] = store if store is not None else SQLiteStore()
    app.config.update(MAX_CONTENT_LENGTH=18 * 1024 * 1024, MAX_FORM_PARTS=32)

    @app.errorhandler(413)
    def upload_too_large(_error):
        return render_template("error.html", heading="Upload too large",
                               message="Choose up to three photos, 5 MB each, and submit your report again."), 413

    @app.errorhandler(400)
    @app.errorhandler(403)
    @app.errorhandler(404)
    @app.errorhandler(405)
    def page_error(error):
        heading, message = {
            400: ("We couldn’t submit that request", "Reload the form and try again."),
            403: ("Access restricted", "Sign in with authorized access to continue."),
            404: ("Page not found", "The address may have changed or the report may no longer be public."),
            405: ("Action unavailable", "Open the page again to continue."),
        }[error.code]
        response = make_response(render_template("error.html", heading=heading, message=message), error.code)
        if error.code == 405 and error.valid_methods:
            response.headers["Allow"] = ", ".join(error.valid_methods)
        return response

    @app.errorhandler(SecurityError)
    def invalid_host(_error):
        return "Bad request", 400

    @app.errorhandler(500)
    def server_error(_error):
        g.error_page = True
        return render_template("error.html"), 500

    @app.errorhandler(429)
    def too_many_requests(_error):
        return render_template("error.html", rate_limited=True), 429, {
            "Retry-After": "900" if request.endpoint == "presenter_login" else "3600",
            "Cache-Control": "no-store"}

    @app.template_filter("readable_date")
    def readable_date(value):
        try:
            reported = date.fromisoformat(value)
        except ValueError:
            return value
        return f"{reported:%b} {reported.day}, {reported.year}"

    @app.template_filter("campus_event_date")
    def campus_event_date(value):
        try:
            stamp = datetime.fromisoformat(value)
        except ValueError:
            return value
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=UTC)
        return readable_date(stamp.astimezone(campus.CAMPUS_ZONE).date().isoformat())

    @app.context_processor
    def shared_template_data():
        if "csrf_token" not in session:
            session["csrf_token"] = secrets.token_urlsafe(24)
        member = getattr(g, "member", None)
        return {"member": member, "staff": getattr(g, "staff", False),
                "staff_surface": request.endpoint in STAFF_ENDPOINTS,
                "demo_mode": demo_mode,
                "unread_count": workspace.unread_notifications(store(), member["id"]) if member and not getattr(g, "error_page", False) else 0,
                "item_type_choices": ITEM_TYPE_CHOICES,
                "item_type_categories": ITEM_TYPE_CATEGORIES, "colors": COLORS,
                "csrf_token": session["csrf_token"], "today": campus.campus_date().isoformat(),
                "campus_map_url": campus.CAMPUS_MAP_URL,
                "presenter_auth_enabled": app.config["PRESENTER_AUTH_ENABLED"],
                "presenter_authenticated": bool(session.get("presenter"))}

    @app.before_request
    def verify_post_token():
        g.member = None
        if session.get("account_id") and request.endpoint != "static":
            g.member = workspace.account(store(), account_id=session["account_id"])
            if g.member:
                g.member.pop("password_hash")
        g.staff = bool((g.member and g.member["role"] == "staff") or
                       (app.config["PRESENTER_AUTH_ENABLED"] and session.get("presenter")))
        if request.endpoint in STAFF_ENDPOINTS and not g.staff:
            if request.method in ("GET", "HEAD") and not g.member:
                login = "presenter_login" if app.config["PRESENTER_AUTH_ENABLED"] else "sign_in"
                return redirect(url_for(login, next=request.path))
            abort(403)
        if request.endpoint in MEMBER_ENDPOINTS and not g.member:
            if request.method in ("GET", "HEAD"):
                return redirect(url_for("sign_in", next=request.full_path.rstrip("?")))
            abort(403)
        token = session.get("csrf_token")
        if request.method == "POST" and (not token or not hmac.compare_digest(
            request.form.get("csrf_token", "").encode("utf-8"), token.encode("ascii")
        )):
            abort(400, "Please reload the form and try again.")
        if request.method == "POST" and (public or request.endpoint in {"sign_in", "register_account"}) and request.endpoint in {
                "new_item", "claim_item", "presenter_login", "track_claim", "sign_in", "register_account"}:
            if request.form.get("website", ""):
                abort(400)
            action, limit, window = {
                "new_item": ("report", 4, 3600),
                "claim_item": ("claim", 8, 3600),
                "track_claim": ("claim", 30, 3600),
                "presenter_login": ("login", 10, 900),
                "sign_in": ("login", 12, 900),
                "register_account": ("login", 8, 3600),
            }[request.endpoint]
            actor = (request.remote_addr or "unknown").encode("utf-8")
            actor_key = hmac.new(app.secret_key.encode("utf-8"),
                                 request.endpoint.encode("ascii") + b":" + actor,
                                 "sha256").hexdigest()
            if not app.config["STORE"].reserve_submission(action, actor_key, limit, window):
                abort(429)

    @app.after_request
    def protect_private_responses(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' blob:; object-src 'none'; "
            "frame-src https://map.concept3d.com; "
            "base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
        if g.get("member") or request.endpoint in STAFF_ENDPOINTS | MEMBER_ENDPOINTS | {"sign_in", "register_account", "sign_out", "presenter_login", "presenter_logout", "claim_item",
                                                   "new_item", "claim_received", "track_claim", "forget_claim", "legacy_claim_action"}:
            response.headers["Cache-Control"] = "no-store"
            response.headers["Referrer-Policy"] = "no-referrer"
        if public:
            response.headers["Strict-Transport-Security"] = "max-age=31536000"
        return response

    @app.route("/presenter/login", methods=["GET", "POST"])
    @app.route("/admin/login", methods=["GET", "POST"])
    def presenter_login():
        if not app.config["PRESENTER_AUTH_ENABLED"]:
            return redirect(url_for("sign_in", next=url_for("admin_dashboard")))
        if g.staff:
            return redirect(url_for("admin_dashboard"))
        next_path = safe_next(request.values.get("next", ""), url_for("admin_dashboard"))
        error = None
        if request.method == "POST":
            if check_password_hash(app.config["PRESENTER_PASSWORD_HASH"],
                                   request.form.get("password", "")):
                session.clear()
                session["presenter"] = True
                session.permanent = True
                flash("Signed in to claim review.", "success")
                return redirect(next_path)
            error = "That presenter password was not recognized."
        return render_template("login.html", error=error, next_path=next_path)

    @app.post("/presenter/logout")
    def presenter_logout():
        session.clear()
        flash("You have signed out.", "success")
        return redirect(url_for("home"))

    def store():
        return app.config["STORE"]

    def item_or_404(item_id):
        item = store().get_item(item_id)
        if item is None:
            abort(404)
        return item

    @app.get("/")
    def home():
        today = campus.campus_date()
        latest = store().list_items({"status": "Open"}, limit=12)
        for item in latest:
            days = (today - date.fromisoformat(item["report_date"])).days
            item["when"] = "Today" if days <= 0 else "Yesterday" if days == 1 else f"{days} days ago"
        stats = {"open": store().count_items({"status": "Open"}),
                 "returned": store().count_items({"status": "Returned"}),
                 "places": sum(1 for name in store().list_locations()
                               if name != "Other" and store().count_items({"location": name}))}
        return render_template("home.html", items=latest[:4], latest=latest, stats=stats,
                               offices=campus.DIRECTORY, categories=store().list_categories(),
                               saved_ids=store().saved_item_ids(g.member["id"]) if g.member else set())

    def campus_help_url(office):
        directory = url_for("campus_locations")
        if not office:
            return directory
        if office["key"] in campus.DIRECTORY_KEYS:
            return url_for("campus_locations", _anchor=office["key"])
        return office["site"]

    @app.get("/about")
    def about():
        return render_template("about.html")

    @app.get("/product")
    def product():
        return render_template("product.html")

    @app.get("/blog")
    def blog():
        return render_template("blog.html")

    @app.get("/resources")
    def resources():
        archive = Path(app.static_folder) / "docs" / "findit-sdsu-phase2-source.zip"
        return render_template("resources.html", source_archive=archive.is_file())

    @app.get("/favicon.ico")
    def favicon():
        # Browsers request /favicon.ico even when a <link rel="icon"> exists; avoid a console 404.
        return redirect(url_for("static", filename="favicon.svg"), code=301)

    @app.get("/database")
    def database_showcase():
        """Local-only schema tour. Demonstrations run on an in-memory copy."""
        if not app.config["DATABASE_TOUR_ENABLED"]:
            abort(404)
        path = getattr(store(), "path", None)
        if path is None:
            abort(404)
        return render_template("database.html", tour=build_tour(path))

    @app.get("/items")
    def items():
        filters = {key: request.args.get(key, "").strip()[:120] for key in
                   ("q", "kind", "category", "location", "status", "from", "to", "sort", "brand", "color", "view")}
        raw_query = filters["q"]
        filters = normalize_filters(filters, campus.campus_date())
        selected_sort = filters["sort"] if filters["sort"] in ("relevance", "newest", "oldest") else ""
        if filters["kind"] not in ("", "Lost", "Found"):
            filters["kind"] = ""
        if filters["sort"] not in ("newest", "oldest", "relevance") or (
            filters["sort"] == "relevance" and not filters["q"]
        ):
            filters["sort"] = "relevance" if filters["q"] else "newest"
        if filters["status"] not in ("Open", "Awaiting collection", "Recovery in progress", "Returned", "Recovered", "Closed"):
            filters["status"] = ""
        date_error = None
        for key in ("from", "to"):
            if filters[key] and not iso_date(filters[key]):
                date_error = "Enter valid start and end dates."
                filters[key] = ""
        if filters["from"] and filters["to"] and filters["from"] > filters["to"]:
            date_error = "The start date must be on or before the end date."
        page = page_number()
        link_filters = dict(filters, sort=selected_sort)
        args = {key: value for key, value in link_filters.items() if value}
        advanced_count = sum(bool(link_filters[key]) for key in ("status", "sort", "brand", "color", "from", "to"))
        search_active = any(filters[key] for key in ("q", "kind", "category", "location", "status", "brand", "color", "from", "to"))
        results = [] if date_error else store().list_items(filters, limit=PAGE_SIZE + 1, offset=(page - 1) * PAGE_SIZE)
        office = campus.recommended_office(filters["location"])
        return render_template("items.html", items=results[:PAGE_SIZE], filters=link_filters, page=page,
                               selected_sort=selected_sort, advanced_count=advanced_count, search_active=search_active,
                               categories=store().list_categories(), locations=store().list_locations(),
                               count=0 if date_error else store().count_items(filters), raw_query=raw_query,
                               brands=store().brands(), office=office, office_url=campus_help_url(office),
                               saved_ids=store().saved_item_ids(g.member["id"]) if g.member else set(),
                               next_url=url_for("items", page=page + 1, **args) if len(results) > PAGE_SIZE else None,
                               previous_url=url_for("items", page=page - 1, **args) if page > 1 else None,
                               date_error=date_error)

    @app.route("/items/new", methods=["GET", "POST"])
    @app.route("/account/reports/<int:edit_id>/edit", methods=["GET", "POST"], endpoint="edit_report")
    def new_item(edit_id=None):
        owner = g.member["id"]
        original = workspace.report_for_owner(store(), edit_id, owner) if edit_id else None
        if edit_id and not original:
            abort(404)
        if edit_id:
            with store().connection() as db:
                if not workspace.eligible_report(db, edit_id, owner):
                    flash("Reports with an active claim, confirmed inventory, or a completed recovery cannot be edited.", "error")
                    return redirect(url_for("member_home", panel="reports"))
        kind = request.args.get("kind")
        values = original or ({"kind": kind} if kind in ("Lost", "Found") else {})
        checks = workspace.item_checks(store(), edit_id) if edit_id else []
        checks_frozen = bool(edit_id) and workspace.checks_locked(store(), edit_id)
        errors = {}
        photos = []
        choices = dict(categories=store().list_categories(), locations=store().list_locations(),
                       areas=AREAS, offices=campus.OFFICE_NAMES,
                       office_urls={location: campus_help_url(campus.OFFICES_BY_KEY[key])
                                    for location, key in campus.LOCATION_TO_OFFICE.items()},
                       editing=edit_id, check_questions=workspace.CHECK_QUESTIONS,
                       current_photos=store().list_photos(edit_id) if edit_id else [])
        if request.method == "POST":
            values = {key: request.form.get(key, "").strip() for key in
                      ("kind", "title", "description", "category", "location", "area",
                       "report_date", "item_type", "brand", "model", "color", "contact_email",
                       "distinguishing_features", "observed_time", "custody", "custody_office", "private_details", "remove_photos")}
            values["kind"] = original["kind"] if original else values["kind"]
            values["precision"] = "Approximate" if request.form.get("approximate") else "Exact"
            if not values["report_date"] and values["precision"] == "Approximate":
                values["report_date"] = campus.campus_date().isoformat()
            values["location"] = values["location"] or "Other"
            if values["kind"] == "Found":
                allowed_custody = ("With finder", "Turned in") + (("Staff intake",) if g.staff else ())
                if not values["custody"]:
                    values["custody"] = "With finder"
                if values["custody"] not in allowed_custody:
                    errors["custody"] = "Choose where the item is held."
                if values["custody"] == "Turned in":
                    if values["custody_office"] not in campus.OFFICE_NAMES:
                        errors["custody"] = "Choose the office that received the item."
                else:
                    values["custody_office"] = ""
            else:
                values["custody"] = values["custody_office"] = ""
            if values["observed_time"] and not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", values["observed_time"]):
                errors["observed_time"] = "Enter a valid time or leave it blank."
            if len(values["private_details"]) > 600:
                errors["private_details"] = "Use 600 characters or fewer."
            checks, check_error = workspace.read_checks(request.form)
            checks = [dict(question=question, answer=answer) for question, answer in checks]
            if values["kind"] == "Found" and check_error and not checks_frozen:
                errors["checks"] = check_error
            if SENSITIVE_PROPERTY.search(" ".join(values[key] for key in ("title", "description", "distinguishing_features"))):
                errors["title"] = "Use Campus locations for IDs, financial cards, and identity documents."
            if values["kind"] not in ("Lost", "Found"):
                errors["kind"] = "Choose lost or found."
            if not 4 <= len(values["title"]) <= 90:
                errors["title"] = "Enter a title between 4 and 90 characters."
            if not 12 <= len(values["description"]) <= 1200:
                errors["description"] = "Add at least 12 characters of detail (maximum 1,200)."
            elif contains_contact(values["description"]):
                errors["description"] = "Keep email addresses and phone numbers out of public details. Use the private contact field below."
            if values["distinguishing_features"] and not 3 <= len(values["distinguishing_features"]) <= 300:
                errors["distinguishing_features"] = "Use 3–300 characters for distinguishing features."
            elif contains_contact(values["distinguishing_features"]):
                errors["distinguishing_features"] = "Keep private contact details out of public features."
            for field in ("title", "brand", "model"):
                if contains_contact(values[field]):
                    errors[field] = "Keep email addresses and phone numbers out of public details."
            if values["contact_email"] and (not 5 <= len(values["contact_email"]) <= 120 or
                                            not EMAIL.fullmatch(values["contact_email"])):
                errors["contact_email"] = "Enter a valid email address or leave this blank."
            if values["category"] not in choices["categories"]:
                errors["category"] = "Choose a category."
            if values["item_type"] not in ITEM_TYPES.get(values["category"], ()):
                errors["item_type"] = "Choose an item type that fits the category."
            if len(values["brand"]) > 60:
                errors["brand"] = "Use 60 characters or fewer for the brand."
            if len(values["model"]) > 80:
                errors["model"] = "Use 80 characters or fewer for the model."
            if values["color"] and values["color"] not in COLORS:
                errors["color"] = "Choose a primary color from the list."
            if values["location"] not in choices["locations"]:
                errors["location"] = "Choose a location."
            if values["area"] and values["area"] not in AREAS:
                errors["area"] = "Choose an area from the list or leave it blank."
            try:
                report_date = date.fromisoformat(values["report_date"])
                if values["report_date"] != report_date.isoformat() or report_date > campus.campus_date():
                    raise ValueError
            except ValueError:
                errors["report_date"] = "Choose a valid date that is not in the future."
            try:
                if not errors:
                    files = request.files.getlist("photos") + request.files.getlist("camera_photo")
                    if (values["item_type"] == "Wallet" or "wallet" in values["title"].casefold()) and any(f.filename for f in files):
                        raise PhotoError("Please post a text-only wallet report. Keep cards and identification out of photos.")
                    if original and (values["item_type"] == "Wallet" or "wallet" in values["title"].casefold()):
                        values["remove_photos"] = "yes"
                    photos = prepare_photos(files)
            except PhotoError as error:
                errors["photos"] = str(error)
            if not errors:
                try:
                    pairs = [(check["question"], check["answer"]) for check in checks]
                    if edit_id:
                        if not store().edit_item(edit_id, owner, values, photos):
                            abort(409)
                        if values["kind"] == "Found" and not checks_frozen:
                            workspace.save_item_checks(store(), edit_id, pairs)
                        flash("Report updated.", "success")
                        return redirect(url_for("item_detail", item_id=edit_id))
                    # Two identical items are two records. The finder says so explicitly, and the
                    # submission gets a fresh nonce instead of being folded into the earlier report.
                    separate = request.form.get("separate_item") == "yes" and uuid4().hex
                    payload = json.dumps([owner, values] + ([separate] if separate else []), sort_keys=True).encode("utf-8")
                    fingerprint = hmac.new(app.secret_key.encode("utf-8"), payload, "sha256").hexdigest()
                    item = store().create_item(values, photos, fingerprint=fingerprint, account_id=owner)
                except OSError:
                    app.logger.exception("Report photos could not be saved")
                    errors["photos"] = "Photos could not be saved. Please try again."
                    return render_template("report.html", values=values, errors=errors, checks=checks, checks_frozen=checks_frozen, **choices), 503
                if item is not None and values["kind"] == "Found" and pairs:
                    workspace.save_item_checks(store(), item["id"], pairs)
                if item is None:
                    errors["duplicate"] = ("This report was already submitted from this browser. Check the latest reports before submitting again. "
                                           "If you found a second, identical item, tick the box below so each one gets its own record.")
                    return render_template("report.html", values=values, errors=errors, checks=checks, checks_frozen=checks_frozen, **choices), 409
                session["report_receipt_item_id"] = item["id"]
                # One-shot modal after posting a Lost report; Found never sets this.
                if values["kind"] == "Lost":
                    session["match_suggestions_item_id"] = item["id"]
                return redirect(url_for("item_detail", item_id=item["id"]))
        return render_template("report.html", values=values, errors=errors, checks=checks, checks_frozen=checks_frozen, **choices)

    @app.get("/items/<int:item_id>")
    def item_detail(item_id):
        item = item_or_404(item_id)
        report_saved = session.pop("report_receipt_item_id", None) == item_id
        show_suggestions = session.pop("match_suggestions_item_id", None) == item_id
        page = page_number()
        # Relevant reports only, ranked in Python after SQL narrows them. Anything weaker is
        # left to Browse, which the page links to with the same category already chosen.
        all_matches = possible_matches(store(), item, limit=12)
        per_page = 3
        matches = all_matches[(page - 1) * per_page:page * per_page]
        office = campus.OFFICES_BY_NAME.get(item["custody_office"])
        return render_template("detail.html", item=item, photos=store().list_photos(item_id),
                               custody_url=campus_help_url(office),
                               matches=matches, all_matches=all_matches, page=page,
                               next_url=url_for("item_detail", item_id=item["id"], page=page + 1)
                               if len(all_matches) > page * per_page else None,
                               previous_url=url_for("item_detail", item_id=item["id"], page=page - 1)
                               if page > 1 else None,
                               show_suggestions=show_suggestions, report_saved=report_saved,
                               custody_steps=workspace.custody_timeline(store(), item),
                               saved_ids=store().saved_item_ids(g.member["id"]) if g.member else set())

    @app.get("/photos/<int:photo_id>")
    def item_photo(photo_id):
        photo = store().get_photo(photo_id)
        if photo is None or not re.fullmatch(r"[0-9a-f]{32}\.webp", photo["file_name"]):
            abort(404)
        path = store().upload_dir / photo["file_name"]
        if not path.is_file():
            abort(404)
        response = send_file(path, mimetype="image/webp", conditional=True)
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.route("/items/<int:item_id>/claim", methods=["GET", "POST"])
    def claim_item(item_id):
        item = item_or_404(item_id)
        own = g.member
        if item["kind"] != "Found" or item["recovery_status"] != "Open" or item["account_id"] == own["id"]:
            abort(404)
        lost_reports = [report for report in store().owned_items(own["id"])
                        if report["kind"] == "Lost" and report["visibility"] == "Visible"
                        and report["recovery_status"] == "Open"]
        selected = request.values.get("lost_item_id", type=int)
        questions = workspace.item_checks(store(), item_id, answers=False)
        fields = workspace.evidence_fields(item)
        errors, values, answers, evidence, photos = {}, {}, {}, {}, []
        if request.method == "POST":
            values = dict(name=own["name"], contact=own["email"],
                          explanation=request.form.get("explanation", "").strip())
            answers = {check["id"]: " ".join(request.form.get(f"answer_{check['id']}", "").split())
                       for check in questions}
            if questions and not all(1 <= len(text) <= 200 for text in answers.values()):
                errors["answers"] = "Answer every question in 200 characters or fewer. If you don't know, say so."
            if questions and not values["explanation"]:
                values["explanation"] = workspace.ANSWERS_ONLY
            elif not 15 <= len(values["explanation"]) <= 1000:
                errors["explanation"] = "Add 15–1,000 characters to identify your item."
            if request.form.get("lost_item_id") and selected not in {report["id"] for report in lost_reports}:
                errors["explanation"] = "Choose one of your open lost reports or leave that field blank."
            evidence = workspace.read_evidence(request.form, item)
            if fields:
                try:
                    uploads = [file for file in request.files.getlist("earlier_photos") if file and file.filename]
                    if len(uploads) > 2:
                        raise PhotoError("Choose no more than two earlier photos.")
                    photos = prepare_photos(uploads)
                except PhotoError as error:
                    errors["photos"] = str(error)
            if not errors:
                try:
                    claim = store().submit_claim(item_id, values, account_id=own["id"], lost_item_id=selected,
                                                 answers=answers, evidence=evidence, photos=photos)
                except sqlite3.IntegrityError:
                    claim = None
                if claim and not claim.get("error"):
                    flash("Claim submitted. Track review and collection from your workspace.", "success")
                    return redirect(url_for("member_claim", claim_id=claim["id"]), code=303)
                reason = claim.get("error") if claim else None
                errors["explanation"] = (
                    "You have already answered the questions for this item. Each person gets one try. "
                    "Use the messages on your earlier claim if something needs correcting."
                    if reason == "answered" else
                    f"You already have {workspace.OPEN_CLAIM_LIMIT} open claims on {item['category']} items. "
                    "Wait for a decision on those, or withdraw one you're unsure about, before claiming another."
                    if reason == "limit" else
                    "This item is no longer available, or you already have an active claim.")
            if values["explanation"] == workspace.ANSWERS_ONLY:
                values["explanation"] = ""
        return render_template("claim.html", item=item, values=values, errors=errors, questions=questions,
                               answers=answers, lost_reports=lost_reports, selected=selected, fields=fields,
                               evidence=evidence, sensitive=workspace.sensitive_item(item))

    @app.get("/items/<int:item_id>/claim/received")
    def claim_received(item_id):
        code = session.get("claim_code", "")
        tracked = store().get_claim_receipt(receipt_digest(code)) if code else None
        if not tracked or tracked["item_id"] != item_id:
            abort(404)
        return render_template("claim_received.html", claim=tracked, code=code)

    @app.route("/claims/track", methods=["GET", "POST"])
    def track_claim():
        error = None
        if request.method == "POST":
            digest = receipt_digest(request.form.get("code", "").strip())
            if digest and store().get_claim_receipt(digest):
                session.pop("claim_code", None)
                session["tracking_digest"] = digest
                return redirect(url_for("track_claim"), code=303)
            error = "We couldn’t find a claim with that code. Check the complete code and try again."
        digest = session.get("tracking_digest")
        tracked = store().get_claim_receipt(digest) if digest and not error else None
        events = workspace.get_claim(store(), tracked["id"])[1] if tracked else []
        return render_template("track.html", claim=tracked, error=error, events=events), 400 if error else 200

    @app.post("/claims/track/update")
    def legacy_claim_action():
        digest = session.get("tracking_digest")
        claim = store().get_claim_receipt(digest) if digest else None
        if not claim:
            abort(404)
        if not workspace.change_claim(store(), claim["id"], request.form.get("action"),
                                      request.form.get("message", "").strip(), claimant=True):
            flash("This claim could not be updated.", "error")
        return redirect(url_for("track_claim"), code=303)

    @app.post("/claims/forget")
    def forget_claim():
        session.pop("tracking_digest", None)
        session.pop("claim_code", None)
        return redirect(url_for("track_claim"), code=303)

    @app.get("/admin")
    def admin_dashboard():
        today = max(campus.campus_date(), datetime.now(UTC).date())
        start = iso_date(request.args.get("from", "")) or "0001-01-01"
        end = iso_date(request.args.get("to", "")) or today.isoformat()
        if start > end:
            flash("Choose a start date on or before the end date.", "error")
            return redirect(url_for("admin_dashboard"))
        return render_template("admin.html", stats=dashboard_data(store(), start, end),
                               queue=store().list_claims("Needs review", limit=5),
                               inventory=store().inventory_records(state="In custody", limit=4),
                               start="" if start == "0001-01-01" else start, end=end)

    @app.get("/review/claims")
    @app.get("/admin/claims")
    def review_claims():
        status = request.args.get("status", "")
        if status not in workspace.CLAIM_STAGES + ("Needs review",):
            status = ""
        page = page_number()
        query = request.args.get("q", "").strip()[:120]
        results = store().list_claims(status, PAGE_SIZE + 1, (page - 1) * PAGE_SIZE, query=query)
        links = dict(status=status, q=query)
        return render_template("review.html", claims=results[:PAGE_SIZE], status=status, query=query, page=page,
                               stages=workspace.CLAIM_STAGES,
                               next_url=url_for("review_claims", page=page + 1, **links) if len(results) > PAGE_SIZE else None,
                               previous_url=url_for("review_claims", page=page - 1, **links) if page > 1 else None)

    @app.post("/review/claims/<int:claim_id>")
    @app.post("/admin/claims/<int:claim_id>")
    def review_action(claim_id):
        action = request.form.get("action", "")
        actor = g.member["id"] if g.member else None
        message = request.form.get("message", "").strip()
        review_steps = {
            "hold": (lambda: workspace.keep_in_review(store(), claim_id, actor, message),
                     "Claim kept under review.", "Add a short note (5 to 600 characters) on an open claim."),
            "verify": (lambda: workspace.arrange_verification(store(), claim_id, actor, message),
                       "In-person check arranged. The claimant can see the details in their messages.",
                       "Describe the check in 5 to 400 characters. Checks are only for claims under review."),
            "checked": (lambda: workspace.record_verification(store(), claim_id, actor, request.form.get("outcome", "")),
                        "Check outcome recorded. Approval is still your decision.", "That check has already been recorded."),
        }
        if action in review_steps or action in ("dispute", "resolve"):
            claim = workspace.get_claim(store(), claim_id)[0]
            if not claim:
                abort(404)
            if action == "dispute":
                review_steps[action] = (lambda: workspace.mark_disputed(store(), claim["item_id"], actor, message),
                                        "Ownership marked as disputed. Nobody can be approved or collect the item until you resolve it.",
                                        "Explain the dispute in 5 to 600 characters. An item can only have one open dispute.")
            elif action == "resolve":
                review_steps[action] = (lambda: workspace.resolve_dispute(store(), claim["item_id"], actor, message),
                                        "Dispute resolved. You can now approve the claim the evidence supports.",
                                        "Describe the resolution in 5 to 600 characters.")
            step, done, failed = review_steps[action]
            ok = step()
            flash(done if ok else failed, "success" if ok else "error")
            return redirect(url_for("staff_claim", claim_id=claim_id), code=303)
        if action == "collect" and (request.form.get("handover") != "yes" or
                                    request.form.get("verification") not in workspace.VERIFICATIONS):
            flash("Choose how ownership was verified and confirm the physical handover.", "error")
            return redirect(url_for("staff_claim", claim_id=claim_id), code=303)
        text = request.form.get("verification" if action == "collect" else "message", "").strip()
        if workspace.change_claim(store(), claim_id, action, text,
                                  g.member["id"] if g.member else None):
            flash("Claim reviewed. The report has been updated.", "success")
        else:
            flash("This claim could not be reviewed. It may already be resolved.", "error")
        return redirect(url_for("staff_claim", claim_id=claim_id), code=303)

    @app.get("/admin/items")
    def moderation_items():
        visibility = request.args.get("visibility", "")
        if visibility not in ("Visible", "Hidden"):
            visibility = ""
        page = page_number()
        kind = request.args.get("kind", "")
        if kind not in ("Lost", "Found"):
            kind = ""
        query = request.args.get("q", "").strip()[:120]
        results = store().list_moderation_items(visibility, PAGE_SIZE + 1, (page - 1) * PAGE_SIZE,
                                                kind=kind, query=query)
        return render_template("moderation.html", items=results[:PAGE_SIZE], visibility=visibility, page=page, kind=kind, query=query,
                               next_url=url_for("moderation_items", visibility=visibility, kind=kind, q=query, page=page + 1) if len(results) > PAGE_SIZE else None,
                               previous_url=url_for("moderation_items", visibility=visibility, kind=kind, q=query, page=page - 1) if page > 1 else None)

    @app.post("/admin/items/<int:item_id>/visibility")
    def moderation_action(item_id):
        visibility = request.form.get("visibility", "")
        if store().set_item_visibility(item_id, visibility):
            flash("Report visibility updated.", "success")
        else:
            flash("The report could not be updated.", "error")
        return redirect(url_for("moderation_items"))

    register_portal(app, store)
    return app
