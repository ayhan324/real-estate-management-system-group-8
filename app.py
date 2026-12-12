from dataclasses import dataclass
from functools import wraps
import mimetypes
import os
import re
from flask import (
    Flask, abort, flash, redirect, render_template, request, session, url_for,
)
from flask_login import LoginManager, UserMixin, current_user, login_required, login_user, logout_user
from flask_wtf.csrf import CSRFError, CSRFProtect
from psycopg import errors, sql
from werkzeug.security import check_password_hash, generate_password_hash

from config import Config
from db import close_db, get_db
from records import (
    CONSTRAINT_MESSAGES, MODULES, REFERENCE_QUERIES, is_https_image_url, local_demo_image,
    validate_form,
)


login_manager = LoginManager()
login_manager.login_view = "login"
login_manager.login_message = None
csrf = CSRFProtect()
# Unknown usernames still go through password hash verification.
DUMMY_HASH = generate_password_hash("unknown-account-placeholder")


@dataclass
class User(UserMixin):
    user_id: int
    username: str
    role: str

    def get_id(self):
        return str(self.user_id)


@login_manager.user_loader
def load_user(user_id):
    row = get_db().execute(
        "SELECT user_id, username, role FROM app_users WHERE user_id = %s",
        (int(user_id),),
    ).fetchone()
    return User(**row) if row else None


def admin_required(view):
    @wraps(view)
    @login_required
    def guarded(*args, **kwargs):
        if current_user.role != "admin":
            abort(403)
        return view(*args, **kwargs)
    return guarded


def property_image_src(value):
    filename = local_demo_image(value)
    if filename:
        return url_for("static", filename=filename)
    if is_https_image_url(value):
        return value
    return None


def create_app(test_config=None):
    app = Flask(__name__)
    # The slim Docker image may not include a system MIME table for WebP.
    mimetypes.add_type("image/webp", ".webp")
    app.config.from_object(Config)
    if test_config is not None:
        app.config.update(test_config)
    if not app.config["SECRET_KEY"]:
        raise RuntimeError("Set SECRET_KEY before starting EstateDesk.")
    app.teardown_appcontext(close_db)
    login_manager.init_app(app)
    csrf.init_app(app)

    app.jinja_env.filters["try_money"] = lambda amount: f"₺{amount:,.2f}"
    app.jinja_env.filters["calendar_date"] = lambda value: value.strftime("%d %b %Y") if value else "—"
    app.jinja_env.globals.update(modules=MODULES, property_image_src=property_image_src)

    @app.after_request
    def security_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' https: data:; object-src 'none'; "
            "base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
        )
        if request.endpoint != "static":
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.errorhandler(CSRFError)
    def csrf_error(_error):
        return render_template("error.html", code=400, title="Form expired",
                               message="Reload the form and try again."), 400

    @app.errorhandler(403)
    def forbidden(_error):
        return render_template("error.html", code=403, title="Access denied",
                               message="Only administrators can change records."), 403

    @app.errorhandler(404)
    def not_found(_error):
        return render_template("error.html", code=404, title="Page not found",
                               message="The record or page may have been removed."), 404

    @app.errorhandler(errors.OperationalError)
    def database_unavailable(_error):
        app.logger.error("Could not reach PostgreSQL.")
        # Render without a session lookup, which also depends on PostgreSQL.
        return "The database is temporarily unavailable. Try again shortly.", 503

    app.add_url_rule("/login", view_func=login, methods=["GET", "POST"])
    app.add_url_rule("/signup", view_func=signup, methods=["GET", "POST"])
    app.add_url_rule("/logout", view_func=logout, methods=["POST"])
    app.add_url_rule("/", view_func=dashboard)
    section_route = "/<any(" + ",".join(MODULES) + "):section>"
    app.add_url_rule(section_route, view_func=record_list)
    app.add_url_rule(section_route + "/new", view_func=record_form, methods=["GET", "POST"])
    app.add_url_rule(section_route + "/<int:record_id>/edit", endpoint="edit_record",
                     view_func=record_form, methods=["GET", "POST"])
    app.add_url_rule(section_route + "/<int:record_id>/delete", view_func=delete_record, methods=["POST"])
    app.add_url_rule("/<any(properties,tenants):section>/<int:record_id>", view_func=record_detail)
    return app

def signup():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))

    if request.method == "GET":
        return render_template("signup.html", username="")

    username = request.form.get("username", "").strip().lower()
    password = request.form.get("password", "")
    confirm_password = request.form.get("confirm_password", "")

    if not re.fullmatch(r"[a-z0-9_]{3,50}", username):
        message = "Use 3–50 lowercase letters, numbers, or underscores."
    elif not 12 <= len(password) <= 128:
        message = "Use a password between 12 and 128 characters."
    elif password != confirm_password:
        message = "The passwords do not match."
    else:
        try:
            get_db().execute(
                """
                INSERT INTO app_users (username, email, password_hash, role)
                VALUES (%s, %s, %s, 'user')
                """,
                (
                    username,
                    f"{username}@signup.demo.invalid",
                    generate_password_hash(password),
                ),
            )
        except errors.UniqueViolation:
            message = "That username is already taken."
        else:
            flash("Account created. You can now sign in.", "success")
            return redirect(url_for("login"))

    flash(message, "danger")
    return render_template("signup.html", username=username), 400


def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))
    username = ""
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        row = None
        if 0 < len(username) <= 50 and "\x00" not in username and 0 < len(password) <= 256:
            row = get_db().execute(
                "SELECT user_id, username, password_hash, role FROM app_users WHERE username = %s",
                (username,),
            ).fetchone()
            valid = check_password_hash(row["password_hash"] if row else DUMMY_HASH, password)
            if row and valid:
                session.clear()
                login_user(User(row["user_id"], row["username"], row["role"]))
                return redirect(url_for("dashboard"))
        flash("Invalid username or password.", "danger")
        return render_template("login.html", username=username), 401
    return render_template("login.html", username=username)


@login_required
def logout():
    logout_user()
    session.clear()
    flash("You have signed out.", "success")
    return redirect(url_for("login"))


@login_required
def dashboard():
    connection = get_db()
    # Aggregates come from the same views used by the list filters.
    stats = connection.execute("""
        SELECT p.*, l.*, pay.*,
               (SELECT count(*) FROM owners) AS owners,
               (SELECT count(*) FROM tenants) AS tenants,
               CURRENT_DATE AS today
        FROM (
            SELECT count(*) AS properties,
                   count(*) FILTER (WHERE status = 'Available') AS available,
                   count(*) FILTER (WHERE status = 'Rented') AS rented,
                   count(*) FILTER (WHERE status = 'Maintenance') AS maintenance
            FROM property_overview
        ) p CROSS JOIN (
            SELECT count(*) AS active_leases, coalesce(sum(monthly_rent), 0) AS income
            FROM lease_overview WHERE status = 'Active'
        ) l CROSS JOIN (
            SELECT count(*) FILTER (WHERE status = 'Paid') AS paid,
                   count(*) FILTER (WHERE status = 'Pending') AS pending,
                   count(*) FILTER (WHERE status = 'Overdue') AS overdue
            FROM payment_overview
        ) pay
    """).fetchone()
    recent = connection.execute("""
        SELECT * FROM maintenance_overview
        ORDER BY request_date DESC, maintenance_id DESC LIMIT 5
    """).fetchall()
    return render_template("dashboard.html", stats=stats, recent=recent)


@login_required
def record_list(section):
    module = MODULES[section]
    term = request.args.get("q", "").strip()[:150].replace("\x00", "")
    filters = {}
    clauses, params = [], []
    if term:
        # Escape LIKE wildcards so a search term is treated literally.
        escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        clauses.append(sql.SQL("(") + sql.SQL(" OR ").join(
            sql.SQL("{} ILIKE %s").format(sql.Identifier(column)) for column in module.search
        ) + sql.SQL(")"))
        params.extend([f"%{escaped}%"] * len(module.search))
    for name, _label, choices in module.filters:
        selected = request.args.get(name)
        if selected in choices:
            filters[name] = selected
            clauses.append(sql.SQL("{} = %s").format(sql.Identifier(name)))
            params.append(selected)
    query = sql.SQL("SELECT * FROM {}").format(sql.Identifier(module.view))
    if clauses:
        query += sql.SQL(" WHERE ") + sql.SQL(" AND ").join(clauses)
    # order_by is a constant from records.py, never a request parameter.
    query += sql.SQL(" ORDER BY ") + sql.SQL(module.order_by)
    rows = get_db().execute(query, params).fetchall()
    return render_template(f"{section}.html", section=section, module=module,
                           rows=rows, term=term, filters=filters)


def find_record(source, key, record_id):
    if record_id > 2147483647:
        abort(404)
    row = get_db().execute(
        sql.SQL("SELECT * FROM {} WHERE {} = %s").format(sql.Identifier(source), sql.Identifier(key)),
        (record_id,),
    ).fetchone()
    if row is None:
        abort(404)
    return row


@login_required
def record_detail(section, record_id):
    module = MODULES[section]
    record = find_record(module.view, module.key, record_id)
    related = get_db().execute(
        sql.SQL("SELECT * FROM lease_overview WHERE {} = %s ORDER BY start_date DESC, lease_id DESC")
        .format(sql.Identifier(module.key)),
        (record_id,),
    ).fetchall()
    return render_template("detail.html", section=section, module=module, record=record, related=related)


@admin_required
def record_form(section, record_id=None):
    module = MODULES[section]
    connection = get_db()
    before = find_record(section, module.key, record_id) if record_id is not None else None
    today = None
    if section in ("maintenance", "payments"):
        today = connection.execute("SELECT CURRENT_DATE AS today").fetchone()["today"]
    values = {}
    for field in module.fields:
        value = before[field.name] if before else field.default
        values[field.name] = today if value == "today" else ("" if value is None else value)
    if section == "payments" and before and before["payment_date"] is None and request.args.get("mark") == "paid":
        values["payment_date"] = today

    field_errors, form_error = {}, None
    status_code = 200
    if request.method == "POST":
        values, cleaned, field_errors = validate_form(module, request.form)
        if field_errors:
            status_code = 422
        else:
            try:
                with connection.transaction():
                    if before:
                        assignments = sql.SQL(", ").join(
                            sql.SQL("{} = %s").format(sql.Identifier(name)) for name in cleaned
                        )
                        result = connection.execute(
                            sql.SQL("UPDATE {} SET {} WHERE {} = %s").format(
                                sql.Identifier(section), assignments, sql.Identifier(module.key)
                            ),
                            (*cleaned.values(), record_id),
                        )
                        if not result.rowcount:
                            abort(404)
                    else:
                        connection.execute(
                            sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
                                sql.Identifier(section),
                                sql.SQL(", ").join(map(sql.Identifier, cleaned)),
                                sql.SQL(", ").join(sql.Placeholder() for _ in cleaned),
                            ),
                            tuple(cleaned.values()),
                        )
            except (errors.IntegrityError, errors.DataError) as error:
                # The transaction context has already rolled back.
                form_error = constraint_message(error)
                status_code = 422
            else:
                flash(f"{module.singular} saved.", "success")
                return redirect(url_for("record_list", section=section), code=303)

    references = {
        field.name: connection.execute(REFERENCE_QUERIES[field.reference]).fetchall()
        for field in module.fields if field.reference
    }
    return render_template(
        "form.html", section=section, module=module, record_id=record_id,
        values=values, field_errors=field_errors, form_error=form_error, references=references, today=today,
    ), status_code


@admin_required
def delete_record(section, record_id):
    module = MODULES[section]
    if record_id > 2147483647:
        abort(404)
    connection = get_db()
    try:
        with connection.transaction():
            result = connection.execute(
                sql.SQL("DELETE FROM {} WHERE {} = %s").format(
                    sql.Identifier(section), sql.Identifier(module.key)
                ),
                (record_id,),
            )
            if not result.rowcount:
                abort(404)
    except errors.ForeignKeyViolation:
        flash(f"This {module.singular.lower()} is linked to other records and cannot be deleted.", "danger")
    else:
        flash(f"{module.singular} deleted.", "success")
    return redirect(url_for("record_list", section=section), code=303)


def constraint_message(error):
    if isinstance(error, errors.ForeignKeyViolation):
        return "A selected related record no longer exists. Choose another record."
    return CONSTRAINT_MESSAGES.get(
        error.diag.constraint_name, "Check the dates, amounts, and required fields and try again."
    )


app = create_app()
