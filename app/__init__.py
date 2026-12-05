"""FindIt SDSU student project web application."""

from datetime import UTC, date, datetime, timedelta
import hmac
import json
import os
from pathlib import Path
import re
import secrets

from flask import Flask, abort, flash, make_response, redirect, render_template, request, send_file, session, url_for
from werkzeug.exceptions import SecurityError
from werkzeug.security import check_password_hash

from .analytics import dashboard_data
from .claim_tracking import new_receipt, receipt_digest
from .matching import possible_matches
from .item_attributes import COLORS, ITEM_TYPES, ITEM_TYPE_CHOICES, ITEM_TYPE_CATEGORIES
from .photo_uploads import PhotoError, prepare_photos
from .storage import SQLiteStore
from .privacy import contains_contact


EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
PAGE_SIZE = 12
ADMIN_ENDPOINTS = {"admin_dashboard", "review_claims", "review_action", "moderation_items", "moderation_action"}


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
    secret_key = os.environ.get("SECRET_KEY")
    password_hash = os.environ.get("PRESENTER_PASSWORD_HASH")
    if public and (not secret_key or not password_hash):
        raise RuntimeError("Public mode requires SECRET_KEY and PRESENTER_PASSWORD_HASH")
    app.secret_key = secret_key or secrets.token_hex(32)
    app.config.update(PRESENTER_AUTH_ENABLED=public or bool(password_hash),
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

    @app.context_processor
    def shared_template_data():
        if "csrf_token" not in session:
            session["csrf_token"] = secrets.token_urlsafe(24)
        return {"item_type_choices": ITEM_TYPE_CHOICES,
                "item_type_categories": ITEM_TYPE_CATEGORIES, "colors": COLORS,
                "csrf_token": session["csrf_token"], "today": date.today().isoformat(),
                "presenter_auth_enabled": app.config["PRESENTER_AUTH_ENABLED"],
                "presenter_authenticated": bool(session.get("presenter"))}

    @app.before_request
    def verify_post_token():
        if (app.config["PRESENTER_AUTH_ENABLED"] and request.endpoint in
                ADMIN_ENDPOINTS and
                not session.get("presenter")):
            if request.method in ("GET", "HEAD"):
                return redirect(url_for("presenter_login", next=request.path))
            abort(403)
        token = session.get("csrf_token")
        if request.method == "POST" and (not token or not hmac.compare_digest(
            request.form.get("csrf_token", ""), token
        )):
            abort(400, "Please reload the form and try again.")
        if public and request.method == "POST" and request.endpoint in {"new_item", "claim_item", "presenter_login", "track_claim"}:
            if request.form.get("website", ""):
                abort(400)
            action, limit, window = {
                "new_item": ("report", 4, 3600),
                "claim_item": ("claim", 8, 3600),
                "track_claim": ("claim", 30, 3600),
                "presenter_login": ("login", 10, 900),
            }[request.endpoint]
            actor = (request.remote_addr or "unknown").encode("utf-8")
            actor_key = hmac.new(app.secret_key.encode("utf-8"),
                                 (b"track:" if request.endpoint == "track_claim" else action.encode("ascii") + b":") + actor,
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
            "base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
        if request.endpoint in ADMIN_ENDPOINTS | {"presenter_login", "presenter_logout", "claim_item",
                                                   "new_item", "claim_received", "track_claim", "forget_claim"}:
            response.headers["Cache-Control"] = "no-store"
            response.headers["Referrer-Policy"] = "no-referrer"
        if public:
            response.headers["Strict-Transport-Security"] = "max-age=31536000"
        return response

    @app.route("/presenter/login", methods=["GET", "POST"])
    @app.route("/admin/login", methods=["GET", "POST"])
    def presenter_login():
        if not app.config["PRESENTER_AUTH_ENABLED"]:
            return redirect(url_for("home"))
        if session.get("presenter"):
            return redirect(url_for("admin_dashboard"))
        next_path = request.values.get("next", url_for("review_claims"))
        if not next_path.startswith("/") or next_path.startswith("//") or any(
                character in next_path for character in ("\\", "\r", "\n")):
            next_path = url_for("review_claims")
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
        return render_template("home.html", items=store().list_items({"status": "Open"}, limit=3))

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

    @app.get("/contributions")
    def contributions():
        return render_template("contributions.html")

    @app.get("/items")
    def items():
        filters = {key: request.args.get(key, "").strip()[:120] for key in
                   ("q", "kind", "category", "location", "status", "from", "to", "sort")}
        if filters["kind"] not in ("", "Lost", "Found"):
            filters["kind"] = ""
        if filters["sort"] not in ("newest", "oldest", "relevance") or (
            filters["sort"] == "relevance" and not filters["q"]
        ):
            filters["sort"] = "relevance" if filters["q"] else "newest"
        if filters["status"] not in ("Open", "Returned"):
            filters["status"] = ""
        date_error = None
        for key in ("from", "to"):
            if filters[key] and not iso_date(filters[key]):
                date_error = "Enter valid start and end dates."
                filters[key] = ""
        if filters["from"] and filters["to"] and filters["from"] > filters["to"]:
            date_error = "The start date must be on or before the end date."
        page = page_number()
        args = {key: value for key, value in filters.items() if value}
        results = [] if date_error else store().list_items(filters, limit=PAGE_SIZE + 1, offset=(page - 1) * PAGE_SIZE)
        return render_template("items.html", items=results[:PAGE_SIZE], filters=filters, page=page,
                               categories=store().list_categories(), locations=store().list_locations(),
                               next_url=url_for("items", page=page + 1, **args) if len(results) > PAGE_SIZE else None,
                               previous_url=url_for("items", page=page - 1, **args) if page > 1 else None,
                               date_error=date_error)

    @app.route("/items/new", methods=["GET", "POST"])
    def new_item():
        kind = request.args.get("kind")
        values = {"kind": kind} if kind in ("Lost", "Found") else {}
        errors = {}
        photos = []
        choices = dict(categories=store().list_categories(), locations=store().list_locations())
        if request.method == "POST":
            values = {key: request.form.get(key, "").strip() for key in
                      ("kind", "title", "description", "category", "location",
                       "report_date", "item_type", "brand", "model", "color", "contact_email",
                       "distinguishing_features")}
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
            try:
                report_date = date.fromisoformat(values["report_date"])
                if values["report_date"] != report_date.isoformat() or report_date > date.today():
                    raise ValueError
            except ValueError:
                errors["report_date"] = "Choose a valid date that is not in the future."
            try:
                if not errors:
                    photos = prepare_photos(request.files.getlist("photos") +
                                            request.files.getlist("camera_photo"))
            except PhotoError as error:
                errors["photos"] = str(error)
            if not errors:
                try:
                    payload = json.dumps([session["csrf_token"], values], sort_keys=True).encode("utf-8")
                    fingerprint = hmac.new(app.secret_key.encode("utf-8"), payload, "sha256").hexdigest()
                    item = store().create_item(values, photos, fingerprint=fingerprint)
                except OSError:
                    app.logger.exception("Report photos could not be saved")
                    errors["photos"] = "Photos could not be saved. Please try again."
                    return render_template("report.html", values=values, errors=errors, **choices), 503
                if item is None:
                    errors["duplicate"] = "This report was already submitted from this browser. Check the latest reports before submitting again."
                    return render_template("report.html", values=values, errors=errors, **choices), 409
                session["report_receipt_item_id"] = item["id"]
                return redirect(url_for("item_detail", item_id=item["id"]))
        return render_template("report.html", values=values, errors=errors, **choices)

    @app.get("/items/<int:item_id>")
    def item_detail(item_id):
        item = item_or_404(item_id)
        report_saved = session.pop("report_receipt_item_id", None) == item_id
        return render_template("detail.html", item=item, photos=store().list_photos(item_id),
                               matches=possible_matches(store(), item), report_saved=report_saved)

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
        if item["kind"] != "Found" or item["status"] != "Open":
            abort(404)
        values = {}
        errors = {}
        if request.method == "POST":
            values = {key: request.form.get(key, "").strip() for key in ("name", "contact", "explanation")}
            if not 2 <= len(values["name"]) <= 80:
                errors["name"] = "Enter your name (2–80 characters)."
            if not 5 <= len(values["contact"]) <= 120 or not EMAIL.fullmatch(values["contact"]):
                errors["contact"] = "Enter a valid email address."
            if not 15 <= len(values["explanation"]) <= 1000:
                errors["explanation"] = "Add 15–1,000 characters to identify your item."
            if not errors:
                code, digest = new_receipt()
                claim = store().submit_claim(item_id, values, receipt_digest=digest)
                if claim is None:
                    flash("This item can no longer be claimed.", "error")
                    return redirect(url_for("item_detail", item_id=item_id))
                if claim.get("error") == "duplicate":
                    errors["contact"] = "We couldn’t accept this claim. If you already submitted it, use your tracking code."
                    return render_template("claim.html", item=item, values=values, errors=errors), 409
                session["claim_code"] = code
                session["tracking_digest"] = digest
                return redirect(url_for("claim_received", item_id=item_id))
        return render_template("claim.html", item=item, values=values, errors=errors)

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
        return render_template("track.html", claim=tracked, error=error), 400 if error else 200

    @app.post("/claims/forget")
    def forget_claim():
        session.pop("tracking_digest", None)
        session.pop("claim_code", None)
        return redirect(url_for("track_claim"), code=303)

    @app.get("/admin")
    def admin_dashboard():
        today = max(date.today(), datetime.now(UTC).date())
        start = iso_date(request.args.get("from", "")) or "0001-01-01"
        end = iso_date(request.args.get("to", "")) or today.isoformat()
        if start > end:
            flash("Choose a start date on or before the end date.", "error")
            return redirect(url_for("admin_dashboard"))
        return render_template("admin.html", stats=dashboard_data(store(), start, end),
                               start="" if start == "0001-01-01" else start, end=end)

    @app.get("/review/claims")
    @app.get("/admin/claims")
    def review_claims():
        status = request.args.get("status", "")
        if status not in ("Pending", "Approved", "Rejected"):
            status = ""
        page = page_number()
        results = store().list_claims(status, PAGE_SIZE + 1, (page - 1) * PAGE_SIZE)
        return render_template("review.html", claims=results[:PAGE_SIZE], status=status, page=page,
                               next_url=url_for("review_claims", status=status, page=page + 1) if len(results) > PAGE_SIZE else None,
                               previous_url=url_for("review_claims", status=status, page=page - 1) if page > 1 else None)

    @app.post("/review/claims/<int:claim_id>")
    @app.post("/admin/claims/<int:claim_id>")
    def review_action(claim_id):
        action = request.form.get("action", "")
        if store().review_claim(claim_id, action):
            flash("Claim reviewed. The report has been updated.", "success")
        else:
            flash("This claim could not be reviewed. It may already be resolved.", "error")
        return redirect(url_for("review_claims"))

    @app.get("/admin/items")
    def moderation_items():
        visibility = request.args.get("visibility", "")
        if visibility not in ("Visible", "Hidden"):
            visibility = ""
        page = page_number()
        results = store().list_moderation_items(visibility, PAGE_SIZE + 1, (page - 1) * PAGE_SIZE)
        return render_template("moderation.html", items=results[:PAGE_SIZE], visibility=visibility, page=page,
                               next_url=url_for("moderation_items", visibility=visibility, page=page + 1) if len(results) > PAGE_SIZE else None,
                               previous_url=url_for("moderation_items", visibility=visibility, page=page - 1) if page > 1 else None)

    @app.post("/admin/items/<int:item_id>/visibility")
    def moderation_action(item_id):
        visibility = request.form.get("visibility", "")
        if store().set_item_visibility(item_id, visibility):
            flash("Report visibility updated.", "success")
        else:
            flash("The report could not be updated.", "error")
        return redirect(url_for("moderation_items"))

    return app
