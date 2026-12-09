from datetime import date, datetime

from flask import Blueprint, render_template, request, redirect, url_for, flash, abort

from ..extensions import db
from ..models import Product, Warehouse, StockMovement, StockTransfer
from .. import services as sv
from ..utils import perm, can, cur, audit, paginate, parse_date, next_number, csv_response

bp = Blueprint("inventory", __name__, url_prefix="/inventory")


@bp.route("/stock")
@perm("inventory")
def stock():
    whs = Warehouse.query.filter_by(active=True).order_by(Warehouse.name).all()
    mat = sv.stock_matrix()
    tot = sv.stock_totals()
    q = Product.query.filter_by(active=True)
    cat, term = request.args.get("category"), request.args.get("q", "").strip()
    if cat:
        q = q.filter(Product.category == cat)
    if term:
        q = q.filter(Product.name.ilike(f"%{term}%") | Product.sku.ilike(f"%{term}%"))
    prods = q.order_by(Product.name).all()
    low_only = request.args.get("low") == "1"
    rows = []
    for p in prods:
        t = tot.get(p.id, 0)
        low = p.track_stock and t <= (p.reorder_level or 0)
        if low_only and not low:
            continue
        rows.append(dict(p=p, total=t, per=[mat.get((p.id, w.id), 0) for w in whs], low=low,
                         value=t * (p.purchase_price or 0)))
    if request.args.get("export"):
        return csv_response("stock.csv", ["SKU", "Product", "Category", "Unit"] + [w.name for w in whs] + ["Total", "Value"],
                            [[r["p"].sku, r["p"].name, r["p"].category, r["p"].unit] + r["per"] + [r["total"], r["value"]] for r in rows])
    cats = [c[0] for c in db.session.query(Product.category).distinct() if c[0]]
    return render_template("inventory/stock.html", rows=rows, whs=whs, cats=cats,
                           total_value=sum(r["value"] for r in rows), low_count=sum(1 for r in rows if r["low"]))


@bp.route("/low-stock")
@perm("inventory")
def low_stock():
    items = []
    for p, s in sv.low_stock_list():
        target = max(p.reorder_qty or 0, (p.reorder_level or 0) * 2 - s)
        items.append(dict(p=p, stock=s, level=p.reorder_level or 0, suggest=max(target, 1),
                          status="Out of stock" if s <= 0 else "Low"))
    items.sort(key=lambda i: i["stock"] - i["level"])
    return render_template("inventory/low_stock.html", items=items)


@bp.route("/movements")
@perm("inventory")
def movements():
    q = StockMovement.query
    pid, wid, kind = request.args.get("product"), request.args.get("warehouse"), request.args.get("kind")
    if pid and pid.isdigit():
        q = q.filter(StockMovement.product_id == int(pid))
    if wid and wid.isdigit():
        q = q.filter(StockMovement.warehouse_id == int(wid))
    if kind:
        q = q.filter(StockMovement.kind == kind)
    d0, d1 = parse_date(request.args.get("from")), parse_date(request.args.get("to"))
    if d0:
        q = q.filter(StockMovement.date >= datetime.combine(d0, datetime.min.time()))
    if d1:
        q = q.filter(StockMovement.date <= datetime.combine(d1, datetime.max.time()))
    q = q.order_by(StockMovement.date.desc(), StockMovement.id.desc())
    if request.args.get("export"):
        return csv_response("stock_movements.csv", ["Date", "Product", "Warehouse", "Type", "Qty", "Reference", "Note"],
                            [(m.date, m.product.name, m.warehouse.name, m.kind, m.qty, m.ref, m.note) for m in q.limit(20000)])
    kinds = [k[0] for k in db.session.query(StockMovement.kind).distinct() if k[0]]
    return render_template("inventory/movements.html", page=paginate(q), products=Product.query.order_by(Product.name).all(),
                           whs=Warehouse.query.all(), kinds=kinds, args={k: v for k, v in request.args.items() if k != "page"})


MODES = {"in": ("Stock In", "bi-box-arrow-in-down", "Receive stock into a warehouse (opening stock, found stock, production…)"),
         "out": ("Stock Out", "bi-box-arrow-up", "Issue stock from a warehouse (damage, internal use, samples…)"),
         "adjust": ("Stock Adjustment", "bi-sliders", "Set the counted quantity after a physical stock-take")}


@bp.route("/move/<mode>", methods=["GET", "POST"])
@perm("inventory", "create")
def move(mode):
    if mode not in MODES:
        abort(404)
    if request.method == "POST":
        try:
            p = db.session.get(Product, int(request.form.get("product_id") or 0))
            wid = int(request.form.get("warehouse_id") or 0)
            qty = float(request.form.get("qty") or 0)
            note = request.form.get("note") or ""
            if not p or not wid:
                raise ValueError("Select a product and a warehouse.")
            if not p.track_stock:
                raise ValueError("This product is a service / non-stock item.")
            have = sv.available(p.id, wid)
            if mode == "adjust":
                if qty < 0:
                    raise ValueError("Counted quantity cannot be negative.")
                diff = qty - have
                if abs(diff) < 1e-9:
                    raise ValueError("Counted quantity equals the system quantity — nothing to adjust.")
                sv.add_movement(p, wid, diff, "Adjustment", note=note or f"Stock-take: {have:g} → {qty:g}")
            else:
                if qty <= 0:
                    raise ValueError("Quantity must be greater than zero.")
                if mode == "out":
                    if qty > have + 1e-9:
                        raise ValueError(f"Only {have:g} {p.unit} available in that warehouse.")
                    sv.add_movement(p, wid, -qty, "Stock Out", note=note)
                else:
                    cost = float(request.form.get("unit_cost") or p.purchase_price or 0)
                    sv.add_movement(p, wid, qty, "Stock In", cost=cost, note=note)
            audit("stock", "inventory", MODES[mode][0], p.id, f"{p.name} qty {qty:g}")
            db.session.commit()
            flash(f"{MODES[mode][0]} recorded for {p.name}.", "success")
            return redirect(url_for("inventory.movements"))
        except ValueError as e:
            db.session.rollback()
            flash(str(e), "danger")
    return render_template("inventory/move.html", mode=mode, meta=MODES[mode],
                           products=Product.query.filter_by(active=True, track_stock=True).order_by(Product.name).all(),
                           whs=Warehouse.query.filter_by(active=True).all(), pre=request.args.get("product", type=int))


@bp.route("/transfers")
@perm("inventory")
def transfers():
    page = paginate(StockTransfer.query.order_by(StockTransfer.date.desc(), StockTransfer.id.desc()))
    return render_template("inventory/transfers.html", page=page)


@bp.route("/transfers/new", methods=["GET", "POST"])
@perm("inventory", "create")
def transfer_new():
    if request.method == "POST":
        try:
            p = db.session.get(Product, int(request.form.get("product_id") or 0))
            a, b = int(request.form.get("from_wh_id") or 0), int(request.form.get("to_wh_id") or 0)
            qty = float(request.form.get("qty") or 0)
            if not p or not a or not b:
                raise ValueError("Select the product and both warehouses.")
            if a == b:
                raise ValueError("Source and destination warehouses must be different.")
            if qty <= 0:
                raise ValueError("Quantity must be greater than zero.")
            have = sv.available(p.id, a)
            if qty > have + 1e-9:
                raise ValueError(f"Only {have:g} {p.unit} of {p.name} available in the source warehouse.")
            num = next_number(StockTransfer, "number", "TRF", 4, with_year=True)
            t = StockTransfer(number=num, date=parse_date(request.form.get("date"), date.today()), from_wh_id=a, to_wh_id=b,
                              product_id=p.id, qty=qty, note=request.form.get("note"), user_id=cur().id)
            db.session.add(t)
            sv.add_movement(p, a, -qty, "Transfer Out", ref=num, note=f"To {db.session.get(Warehouse, b).name}")
            sv.add_movement(p, b, qty, "Transfer In", ref=num, note=f"From {db.session.get(Warehouse, a).name}")
            audit("transfer", "inventory", "StockTransfer", None, f"{num}: {p.name} × {qty:g}")
            db.session.commit()
            flash(f"Transfer {num} completed.", "success")
            return redirect(url_for("inventory.transfers"))
        except ValueError as e:
            db.session.rollback()
            flash(str(e), "danger")
    return render_template("inventory/transfer_form.html",
                           products=Product.query.filter_by(active=True, track_stock=True).order_by(Product.name).all(),
                           whs=Warehouse.query.filter_by(active=True).all(), today=date.today())


@bp.route("/product/<int:pid>")
@perm("inventory")
def product(pid):
    p = db.session.get(Product, pid) or abort(404)
    whs = Warehouse.query.all()
    per = [(w, p.stock_in(w.id)) for w in whs]
    moves = StockMovement.query.filter_by(product_id=pid).order_by(StockMovement.date.desc()).limit(50).all()
    return render_template("inventory/product.html", p=p, per=per, moves=moves)
