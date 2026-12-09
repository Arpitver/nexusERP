"""Generic, declarative CRUD engine. Resources declared in resources.py."""
from datetime import date

from flask import Blueprint, render_template, request, redirect, url_for, flash, abort
from markupsafe import Markup, escape
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError

from .extensions import db
from .utils import can, perm, audit, resolve, render_value, paginate, scope, csv_response, parse_date

RESOURCES = {}


class F:
    """Form field definition."""

    def __init__(self, name, label=None, kind="text", required=False, choices=None, model=None,
                 query=None, label_attr=None, default=None, col=6, help=None, step=None,
                 placeholder=None, readonly=False, nullable=True):
        self.name, self.kind, self.required = name, kind, required
        self.label = label or name.replace("_id", "").replace("_", " ").title()
        self.choices, self.model, self.query, self.label_attr = choices, model, query, label_attr
        self.default, self.col, self.help, self.step = default, col, help, step
        self.placeholder, self.readonly, self.nullable = placeholder, readonly, nullable

    def options(self):
        if self.kind == "fk":
            q = self.query() if self.query else self.model.query
            out = []
            for o in q.all():
                out.append((o.id, getattr(o, self.label_attr) if self.label_attr else str(o)))
            return sorted(out, key=lambda x: str(x[1]).lower())
        ch = self.choices() if callable(self.choices) else (self.choices or [])
        return [(c, c) if not isinstance(c, (tuple, list)) else tuple(c) for c in ch]

    def parse(self, form):
        raw = form.get(self.name)
        k = self.kind
        if k == "bool":
            return self.name in form
        if raw is None or str(raw).strip() == "":
            if k in ("number", "money"):
                return 0.0 if self.default is not None or self.required else None
            return None if k not in ("text", "textarea", "email", "tel") or self.nullable else ""
        raw = raw.strip()
        if k in ("number", "money"):
            return float(raw)
        if k == "select" and self.choices and not callable(self.choices) and \
                all(isinstance(c, (int, float)) for c in self.choices):
            return float(raw)
        if k == "int":
            return int(float(raw))
        if k == "fk":
            return int(raw)
        if k == "date":
            d = parse_date(raw)
            if d is None:
                raise ValueError(f"Invalid date for {self.label}")
            return d
        return raw

    def initial(self):
        d = self.default() if callable(self.default) else self.default
        if d is None and self.kind == "bool":
            return False
        return d


class Action:
    """Row action: either a link (href=callable→url) or a POST action (run=callable(obj))."""

    def __init__(self, label, href=None, run=None, icon="bi-arrow-right", cond=None,
                 cls="btn-outline-primary", confirm=None, perm_action="edit"):
        self.label, self.href, self.run, self.icon = label, href, run, icon
        self.cond, self.cls, self.confirm, self.perm_action = cond, cls, confirm, perm_action


class Resource:
    def __init__(self, key, title, model, module, fields, columns, singular=None, icon="bi-table",
                 search=(), filters=(), order=None, subtitle="", row_link=None, actions=(),
                 can_edit=None, can_delete=None, before_save=None, after_save=None, validate=None,
                 allow_create=True, form_note=None, scoped=False, base=None, new_label=None,
                 header_buttons=()):
        self.key, self.title, self.model, self.module = key, title, model, module
        self.fields, self.columns = fields, columns
        self.singular = singular or title.rstrip("s")
        self.icon, self.search, self.filters, self.order = icon, search, filters, order
        self.subtitle, self.row_link, self.actions = subtitle, row_link, actions
        self._can_edit, self._can_delete = can_edit, can_delete
        self.before_save, self.after_save, self.validate = before_save, after_save, validate
        self.allow_create, self.form_note, self.scoped, self.base = allow_create, form_note, scoped, base
        self.new_label = new_label or f"New {self.singular}"
        self.header_buttons = header_buttons
        self.field_map = {f.name: f for f in fields}
        for name in filters:  # filters on columns that are not form fields → distinct-value dropdown
            if name not in self.field_map:
                col = getattr(model, name)
                self.field_map[name] = F(name, kind="select", choices=lambda col=col: sorted(
                    {v[0] for v in db.session.query(col).distinct() if v[0] not in (None, "")}))

    # permissions on specific rows
    def row_can_edit(self, o):
        return can(self.module, "edit") and (self._can_edit(o) if self._can_edit else True)

    def row_can_delete(self, o):
        return can(self.module, "delete") and (self._can_delete(o) if self._can_delete else True)

    def query(self):
        q = self.base() if self.base else self.model.query
        if self.scoped:
            q = scope(q, self.model)
        return q

    def cell(self, obj, col):
        path, _label, fmt = (list(col) + [None])[:3]
        val = resolve(obj, path)
        out = render_value(val, fmt)
        if col is self.columns[0] and self.row_link:
            url = self.row_link(obj)
            if url:
                return Markup(f'<a class="fw-semibold text-decoration-none" href="{escape(url)}">{escape(out)}</a>')
        return out


def register(res):
    RESOURCES[res.key] = res
    return res


def get_res(key):
    r = RESOURCES.get(key)
    if not r:
        abort(404)
    return r


bp = Blueprint("crud", __name__, url_prefix="/manage")


def _filtered(res):
    q = res.query()
    term = (request.args.get("q") or "").strip()
    if term and res.search:
        q = q.filter(or_(*[getattr(res.model, s).ilike(f"%{term}%") for s in res.search]))
    for name in res.filters:
        v = request.args.get(name)
        if v not in (None, ""):
            f = res.field_map[name]
            col = getattr(res.model, name)
            if f.kind == "fk":
                q = q.filter(col == int(v))
            elif f.kind == "bool":
                q = q.filter(col == (v == "1"))
            else:
                q = q.filter(col == v)
    if res.order is not None:
        q = q.order_by(*res.order) if isinstance(res.order, (list, tuple)) else q.order_by(res.order)
    else:
        q = q.order_by(res.model.id.desc())
    return q


@bp.route("/<key>/")
def list_view(key):
    res = get_res(key)
    if not can(res.module, "view"):
        abort(403)
    q = _filtered(res)
    page = paginate(q)
    fui = []
    for name in res.filters:
        f = res.field_map[name]
        opts = [("1", "Yes"), ("0", "No")] if f.kind == "bool" else f.options()
        fui.append((f, opts, request.args.get(name, "")))
    return render_template("crud/list.html", res=res, page=page, fui=fui, q=request.args.get("q", ""),
                           args={k: v for k, v in request.args.items() if k != "page"})


@bp.route("/<key>/export")
def export_view(key):
    res = get_res(key)
    if not can(res.module, "view"):
        abort(403)
    rows = []
    for o in _filtered(res).limit(20000).all():
        row = []
        for c in res.columns:
            v = resolve(o, c[0])
            row.append(v.isoformat() if isinstance(v, date) else v)
        rows.append(row)
    return csv_response(f"{res.key}.csv", [c[1] for c in res.columns], rows)


def _form(res, obj=None):
    new = obj is None
    if new:
        if not res.allow_create or not can(res.module, "create"):
            abort(403)
        obj = res.model()
    elif not res.row_can_edit(obj):
        flash("You cannot edit this record.", "warning")
        return redirect(url_for("crud.list_view", key=res.key))

    errors = []
    if request.method == "POST":
        data = {}
        for f in res.fields:
            if f.kind == "password":
                data[f.name] = request.form.get(f.name, "")
                if f.required and new and not data[f.name]:
                    errors.append(f"{f.label} is required")
                continue
            if f.readonly and not new:
                continue
            try:
                data[f.name] = f.parse(request.form)
            except ValueError as e:
                errors.append(str(e) if "Invalid" in str(e) else f"{f.label}: invalid value")
                continue
            if f.required and data[f.name] in (None, ""):
                errors.append(f"{f.label} is required")
        if not errors and res.validate:
            msg = res.validate(obj, data, new)
            if msg:
                errors.append(msg)
        if not errors:
            for f in res.fields:
                if f.kind == "password":
                    continue
                if f.name in data:
                    setattr(obj, f.name, data[f.name])
            try:
                if res.before_save:
                    res.before_save(obj, data, new)
                if new:
                    db.session.add(obj)
                db.session.flush()
                if res.after_save:
                    res.after_save(obj, data, new)
                audit("create" if new else "update", res.module, res.singular, obj.id, str(obj.id) if not hasattr(obj, "name") else str(getattr(obj, "name") or obj.id))
                db.session.commit()
                flash(f"{res.singular} {'created' if new else 'updated'} successfully.", "success")
                return redirect(request.args.get("next") or url_for("crud.list_view", key=res.key))
            except IntegrityError:
                db.session.rollback()
                errors.append("A record with the same unique value (code / SKU / username…) already exists.")
            except ValueError as e:
                db.session.rollback()
                errors.append(str(e))
        for e in errors:
            flash(e, "danger")

    values = {}
    for f in res.fields:
        if request.method == "POST":
            values[f.name] = request.form.get(f.name)
            if f.kind == "bool":
                values[f.name] = f.name in request.form
        elif new:
            pre = request.args.get(f.name)
            if pre is not None:
                values[f.name] = int(pre) if f.kind == "fk" and pre.isdigit() else pre
            else:
                values[f.name] = f.initial()
        else:
            values[f.name] = getattr(obj, f.name)
    opts = {f.name: f.options() for f in res.fields if f.kind in ("fk", "select")}
    return render_template("crud/form.html", res=res, obj=obj, new=new, values=values, opts=opts)


@bp.route("/<key>/new", methods=["GET", "POST"])
def new_view(key):
    res = get_res(key)
    return _form(res)


@bp.route("/<key>/<int:oid>/edit", methods=["GET", "POST"])
def edit_view(key, oid):
    res = get_res(key)
    if not can(res.module, "edit"):
        abort(403)
    obj = db.session.get(res.model, oid) or abort(404)
    return _form(res, obj)


@bp.route("/<key>/<int:oid>/delete", methods=["POST"])
def delete_view(key, oid):
    res = get_res(key)
    if not can(res.module, "delete"):
        abort(403)
    obj = db.session.get(res.model, oid) or abort(404)
    if not res.row_can_delete(obj):
        flash("This record cannot be deleted.", "warning")
    else:
        try:
            label = getattr(obj, "name", None) or getattr(obj, "title", None) or obj.id
            db.session.delete(obj)
            audit("delete", res.module, res.singular, oid, str(label))
            db.session.commit()
            flash(f"{res.singular} deleted.", "success")
        except IntegrityError:
            db.session.rollback()
            flash("This record is used elsewhere and cannot be deleted. Mark it inactive instead.", "danger")
    return redirect(request.referrer or url_for("crud.list_view", key=key))


@bp.route("/<key>/<int:oid>/do/<int:ai>", methods=["POST"])
def action_view(key, oid, ai):
    res = get_res(key)
    act = res.actions[ai]
    if not can(res.module, act.perm_action):
        abort(403)
    obj = db.session.get(res.model, oid) or abort(404)
    if act.run:
        act.run(obj)
        db.session.commit()
    return redirect(request.referrer or url_for("crud.list_view", key=key))
