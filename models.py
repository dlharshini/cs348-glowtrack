from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()

# Association (junction) tables
log_products = db.Table(
    "log_products",
    db.Column("log_id", db.Integer, db.ForeignKey("skin_logs.id", ondelete="CASCADE"), primary_key=True),
    db.Column("product_id", db.Integer, db.ForeignKey("products.id"), primary_key=True),
)

log_concerns = db.Table(
    "log_concerns",
    db.Column("log_id", db.Integer, db.ForeignKey("skin_logs.id", ondelete="CASCADE"), primary_key=True),
    db.Column("concern_id", db.Integer, db.ForeignKey("concerns.id"), primary_key=True),
)

class User(db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String, unique=True, nullable=False)
    name = db.Column(db.String)

class Product(db.Model):
    __tablename__ = "products"
    id = db.Column(db.Integer, primary_key=True)
    brand = db.Column(db.String)
    name  = db.Column(db.String, nullable=False)
    category = db.Column(db.String)

class Concern(db.Model):
    __tablename__ = "concerns"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String, unique=True, nullable=False)

class SkinLog(db.Model):
    __tablename__ = "skin_logs"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    log_date = db.Column(db.Date, nullable=False)
    rating = db.Column(db.Integer)          # 1–5
    notes = db.Column(db.Text)
    oiliness = db.Column(db.Integer)        # 1–5 
    dryness  = db.Column(db.Integer)        # 1–5 
    acne_count = db.Column(db.Integer)      # int 

    user = db.relationship("User")
    products = db.relationship("Product", secondary=log_products, lazy="subquery")
    concerns = db.relationship("Concern", secondary=log_concerns, lazy="subquery")
