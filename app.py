from datetime import date, datetime
from flask import Flask, render_template, request, redirect, url_for, flash
from models import db, User, Product, Concern, SkinLog
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
import os


app = Flask(__name__)

# SQLite path handling (LOCAL vs GAE) 
if os.getenv("GAE_ENV", "").startswith("standard"):
    db_path = "/tmp/glowtrack.db"
else:
    db_path = os.path.join(os.path.dirname(__file__), "glowtrack.db")

app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///" + db_path

app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["SECRET_KEY"] = "dev"

db.init_app(app)


# setup helper

def setup_db(seed_demo=False):
    """
    Ensure tables and indexes exist.
    Optionally seed demo data when seed_demo=True.
    """
    # create tables if they don't exist
    db.create_all()

    # indexes for Stage 3
    db.session.execute(text(
        "CREATE INDEX IF NOT EXISTS idx_logs_date ON skin_logs(log_date)"
    ))
    db.session.execute(text(
        "CREATE INDEX IF NOT EXISTS idx_log_products_product ON log_products(product_id)"
    ))
    db.session.execute(text(
        "CREATE INDEX IF NOT EXISTS idx_log_concerns_concern ON log_concerns(concern_id)"
    ))
    db.session.commit()

    if seed_demo:
        # make sure we have core reference data 

        # user
        u = User.query.first()
        if u is None:
            u = User(email="demo@example.com", name="Harshini")
            db.session.add(u)
            db.session.commit()

        # products
        if Product.query.count() == 0:
            prods = [
                Product(brand="CeraVe", name="Foaming Cleanser", category="cleanser"),
                Product(brand="Byoma", name="Hydrating Milky Toner", category="toner"),
                Product(brand="Haruharu Wonder", name="Black Rice Moisture Airyfit Daily Sunscreen", category="sunscreen"),
                Product(brand="Aveeno", name="Skin Relief Moisturizing Lotion", category="moisturizer"),
                Product(brand="Differin", name="0.1% Adapalene Acne Treatment Gel", category="treatment"),
                Product(brand="Differin", name="Resurfacing Acne Scar Gel", category="treatment"),
                Product(brand="PanOxyl", name="10% Benzoyl Peroxide Acne Foaming Wash", category="cleanser"),
            ]
            db.session.add_all(prods)

        # concerns
        if Concern.query.count() == 0:
            cons = [
                Concern(name="acne"),
                Concern(name="dryness"),
                Concern(name="redness"),
                Concern(name="oiliness"),
            ]
            db.session.add_all(cons)

        db.session.commit()

        #  reset demo logs so /init is repeatable 

        # clear join tables first (to avoid UNIQUE violations)
        try:
            with db.session.begin_nested():
                db.session.execute(text("DELETE FROM log_products"))
                db.session.execute(text("DELETE FROM log_concerns"))
                db.session.execute(text("DELETE FROM skin_logs"))
            db.session.commit()
        except SQLAlchemyError:
            db.session.rollback()
            raise

        #  now re-seed demo logs 

        def add_log(d, rating, acne=None, oil=None, dry=None,
                    notes="", prod_names=(), cons_names=()):
            log = SkinLog(
                user_id=u.id,
                log_date=d,
                rating=rating,
                notes=notes,
                acne_count=acne,
                oiliness=oil,
                dryness=dry,
            )
            log.products = Product.query.filter(Product.name.in_(prod_names)).all()
            log.concerns = Concern.query.filter(Concern.name.in_(cons_names)).all()
            db.session.add(log)
            

        add_log(date.today(), 4, acne=2, oil=3, dry=1,
                prod_names=("Foaming Cleanser", "Skin Relief Moisturizing Lotion"),
                cons_names=("acne",))
        add_log(date.today().replace(day=max(1, date.today().day - 1)), 5, acne=0, oil=2, dry=2,
                prod_names=("Black Rice Moisture Airyfit Daily Sunscreen", "Skin Relief Moisturizing Lotion"),
                cons_names=("dryness",))
        add_log(date.today().replace(day=max(1, date.today().day - 2)), 3, acne=4, oil=4, dry=1,
                prod_names=("Foaming Cleanser", "0.1% Adapalene Acne Treatment Gel"),
                cons_names=("acne", "redness"))
        db.session.commit()

# because Flask 3 removed before_first_request, we simulate it with a flag
_db_initialized = False

@app.before_request
def ensure_db_setup():
    global _db_initialized
    if not _db_initialized:
        setup_db(seed_demo=False)
        _db_initialized = True



@app.route("/")
def home():
    return render_template("home.html")

# dev helper: initialize DB + seed data once, then remove
@app.route("/init")
def init_db():
    setup_db(seed_demo=True)
    flash("Database initialized with demo data.")
    return redirect(url_for("report"))



# create + Delete 
@app.route("/logs/new", methods=["GET", "POST"])
def new_log():
    # If demo DB not initialized yet
    if User.query.count() == 0 or Product.query.count() == 0 or Concern.query.count() == 0:
        flash("Please click 'Init Demo DB' first to load products/concerns.", "warning")
        return redirect(url_for("home"))
    
    products = Product.query.order_by(Product.name).all()
    concerns = Concern.query.order_by(Concern.name).all()

    if request.method == "POST":
        u = User.query.first()
        dstr = request.form.get("log_date")
        d = datetime.strptime(dstr, "%Y-%m-%d").date() if dstr else date.today()

        log = SkinLog(
            user_id=u.id,
            log_date=d,
            rating=int(request.form["rating"]) if request.form.get("rating") else None,
            notes=request.form.get("notes") or None,
            oiliness=int(request.form["oiliness"]) if request.form.get("oiliness") else None,
            dryness=int(request.form["dryness"]) if request.form.get("dryness") else None,
            acne_count=int(request.form["acne_count"]) if request.form.get("acne_count") else None,
        )

        sel_products = [int(x) for x in request.form.getlist("product_ids")]
        sel_concerns = [int(x) for x in request.form.getlist("concern_ids")]
        if sel_products:
            log.products = Product.query.filter(Product.id.in_(sel_products)).all()
        if sel_concerns:
            log.concerns = Concern.query.filter(Concern.id.in_(sel_concerns)).all()

        try:
            db.session.add(log)
            db.session.commit()
        except SQLAlchemyError as e:
            db.session.rollback()
            app.logger.exception(e)
            flash(f"Error saving log: {e}", "error")
            return redirect(url_for("new_log"))

        flash("Log added.")
        return redirect(url_for("report"))

    return render_template("log_form.html", products=products, concerns=concerns)

@app.route("/logs/<int:log_id>/edit", methods=["GET", "POST"])
def edit_log(log_id):
    log = SkinLog.query.get_or_404(log_id)
    products = Product.query.order_by(Product.name).all()
    concerns = Concern.query.order_by(Concern.name).all()

    if request.method == "POST":
        dstr = request.form.get("log_date")
        if dstr:
            log.log_date = datetime.strptime(dstr, "%Y-%m-%d").date()

        log.rating = int(request.form["rating"]) if request.form.get("rating") else None
        log.acne_count = int(request.form["acne_count"]) if request.form.get("acne_count") else None
        log.oiliness = int(request.form["oiliness"]) if request.form.get("oiliness") else None
        log.dryness  = int(request.form["dryness"])  if request.form.get("dryness")  else None
        log.notes = request.form.get("notes") or None

        # replace many-to-many links
        sel_products = [int(x) for x in request.form.getlist("product_ids")]
        sel_concerns = [int(x) for x in request.form.getlist("concern_ids")]
        log.products = Product.query.filter(Product.id.in_(sel_products)).all() if sel_products else []
        log.concerns = Concern.query.filter(Concern.id.in_(sel_concerns)).all() if sel_concerns else []

        db.session.commit()
        flash("Log updated.")
        return redirect(url_for("report"))

    # GET: render the same form, prefilled
    return render_template("log_form.html", products=products, concerns=concerns, log=log)

@app.route("/logs/<int:log_id>/delete", methods=["POST"])
def delete_log(log_id):
    SkinLog.query.filter_by(id=log_id).delete()
    db.session.commit()
    flash("Log deleted.")
    return redirect(url_for("report"))

# requirement 2: filterable report 
@app.route("/report")
def report():
    if User.query.count() == 0:
        flash("Please click 'Init Demo DB' first to load example data.", "warning")
        return redirect(url_for("home"))
    q = SkinLog.query
    start = request.args.get("start")
    end   = request.args.get("end")
    prod  = request.args.get("product_id")
    con   = request.args.get("concern_id")

    if start:
        q = q.filter(SkinLog.log_date >= start)
    if end:
        q = q.filter(SkinLog.log_date <= end)
    if prod:
        q = q.filter(SkinLog.products.any(Product.id == int(prod)))
    if con:
        q = q.filter(SkinLog.concerns.any(Concern.id == int(con)))

    logs = q.order_by(SkinLog.log_date.desc()).all()

    # Product.query.filter(Product.name.like(f"%{search_term}%)).all()
    # db.session.execute("SELECT * FROM products WHERE name = '" + user_input + '"'")

    def avg(nums):
        xs = [n for n in nums if n is not None]
        return round(sum(xs)/len(xs), 2) if xs else None

    stats = {
        "total_logs": len(logs),
        "avg_rating": avg([l.rating for l in logs]),
        "avg_acne":   avg([l.acne_count for l in logs]),
        "avg_oil":    avg([l.oiliness for l in logs]),
        "avg_dry":    avg([l.dryness for l in logs]),
    }

    products = Product.query.order_by(Product.name).all()
    concerns = Concern.query.order_by(Concern.name).all()

    return render_template("logs_report.html",
                           logs=logs, stats=stats,
                           products=products, concerns=concerns,
                           start=start or "", end=end or "",
                           prod=int(prod) if prod else None,
                           con=int(con) if con else None)

@app.route("/demo_transaction")
def demo_transaction():
    u = User.query.first()
    prod = Product.query.first()

    try:
        # NESTED begins a new SAVEPOINT inside the outer request-level transaction
        with db.session.begin_nested():
            bad_log = SkinLog(
                user_id=u.id,
                log_date=date.today(),
                rating=5,
                notes="This log should be rolled back."
            )
            db.session.add(bad_log)
            db.session.flush()  # ensures bad_log.id exists

            # Link to a product
            bad_log.products.append(prod)

            # FORCE an error
            1 / 0

        return "Transaction unexpectedly succeeded."
    except Exception as e:
        db.session.rollback()
        return f"Transaction rolled back: {e}"



@app.route("/explain_report")
def explain_report():
    """
    Stage 3: show EXPLAIN QUERY PLAN for a typical report query.
    """
    sql = """
    EXPLAIN QUERY PLAN
    SELECT sl.*
    FROM skin_logs sl
    JOIN log_products lp ON sl.id = lp.log_id
    WHERE sl.log_date >= '2025-11-01'
      AND sl.log_date <= '2025-11-30'
      AND lp.product_id = 1;
    """
    result = db.session.execute(text(sql))
    lines = [str(row) for row in result]
    return "<br>".join(lines)

if __name__ == "__main__":
    app.run(debug=True, port=5001)
