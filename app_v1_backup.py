import sqlite3, os
from functools import wraps
from flask import Flask, g, render_template, request, redirect, url_for, session, abort, flash, jsonify
from werkzeug.security import generate_password_hash, check_password_hash

BASE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(BASE, "data.db")
app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-change-me-in-production")

def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB); g.db.row_factory = sqlite3.Row
    return g.db

@app.teardown_appcontext
def close_db(_=None):
    if (d := g.pop("db", None)): d.close()

def init_db():
    c = sqlite3.connect(DB)
    c.executescript("""
    CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT UNIQUE, password_hash TEXT);
    CREATE TABLE IF NOT EXISTS products(id INTEGER PRIMARY KEY, name TEXT, category TEXT, price INTEGER, description TEXT, featured INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS leads(id INTEGER PRIMARY KEY, name TEXT, email TEXT, phone TEXT, interest TEXT, message TEXT, status TEXT DEFAULT 'baru', created_at TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY, name TEXT, email TEXT, product_id INTEGER, qty INTEGER DEFAULT 1, note TEXT, status TEXT DEFAULT 'baru', created_at TEXT DEFAULT CURRENT_TIMESTAMP);
    """)
    if not c.execute("SELECT 1 FROM users").fetchone():
        c.execute("INSERT INTO users(username,password_hash) VALUES(?,?)",
                  ("admin", generate_password_hash(os.environ.get("ADMIN_PASSWORD", "changeme123"))))
    if not c.execute("SELECT 1 FROM products").fetchone():
        seed = [
            ("Ebook: Mulai Bisnis Online dari Nol","Ebook",99000,"Panduan langkah demi langkah memulai bisnis online pertama Anda.",1),
            ("Paket 500 Desain Canva Siap Edit","Desain Canva",149000,"Template feed, poster, dan story untuk promosi harian.",1),
            ("Jasa Logo Profesional","Logo Design",199000,"Logo bisnis + revisi + file siap pakai (PNG/SVG).",1),
            ("Desain CV & Resume ATS","CV/Resume",99000,"CV modern ramah ATS, dikirim PDF + Word.",0),
            ("500+ AI Prompts Bisnis","AI Prompts",79000,"Prompt siap pakai untuk marketing, konten, dan copywriting.",0),
            ("Coaching 1-on-1 Bisnis Online (60 menit)","Coaching",299000,"Sesi privat: audit, rencana aksi, dan tanya jawab.",1),
        ]
        c.executemany("INSERT INTO products(name,category,price,description,featured) VALUES(?,?,?,?,?)", seed)
    c.commit(); c.close()

def login_required(f):
    @wraps(f)
    def w(*a, **kw):
        if not session.get("uid"): return redirect(url_for("login", next=request.path))
        return f(*a, **kw)
    return w

def rupiah(n): return "Rp" + f"{n:,}".replace(",", ".")

@app.route("/")
def home():
    rows = db().execute("SELECT * FROM products WHERE featured=1 ORDER BY id").fetchall()
    return render_template("index.html", products=rows, rupiah=rupiah)

@app.route("/produk")
def products():
    q = (request.args.get("q") or "").strip(); cat = (request.args.get("kategori") or "").strip()
    sql, args = "SELECT * FROM products WHERE 1=1", []
    if q: sql += " AND name LIKE ?"; args.append(f"%{q}%")
    if cat: sql += " AND category=?"; args.append(cat)
    cats = [r[0] for r in db().execute("SELECT DISTINCT category FROM products")]
    return render_template("products.html", products=db().execute(sql+" ORDER BY id", args).fetchall(), cats=cats, q=q, cat=cat, rupiah=rupiah)

@app.route("/kontak", methods=["GET","POST"])
def contact():
    if request.method == "POST":
        d = request.form
        if not d.get("name") or not d.get("email"): flash("Nama dan email wajib diisi.", "error"); return redirect(url_for("contact"))
        db().execute("INSERT INTO leads(name,email,phone,interest,message) VALUES(?,?,?,?,?)",
                     (d["name"], d["email"], d.get("phone",""), d.get("interest","Umum"), d.get("message","")))
        db().commit(); flash("Terima kasih. Pesan Anda sudah masuk, kami hubungi segera.", "ok"); return redirect(url_for("contact"))
    return render_template("contact.html")

@app.route("/order/<int:pid>", methods=["POST"])
def order(pid):
    d = request.form
    p = db().execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
    if not p: abort(404)
    if not d.get("name") or not d.get("email"): flash("Nama dan email wajib untuk order.", "error"); return redirect(url_for("products"))
    try: qty = max(1, int(d.get("qty", 1)))
    except ValueError: qty = 1
    db().execute("INSERT INTO orders(name,email,product_id,qty,note) VALUES(?,?,?,?,?)", (d["name"], d["email"], pid, qty, d.get("note","")))
    db().commit(); flash(f"Order '{p['name']}' diterima. Konfirmasi pembayaran dikirim ke email Anda.", "ok"); return redirect(url_for("products"))

@app.route("/login", methods=["GET","POST"])
def login():
    if request.method == "POST":
        u = db().execute("SELECT * FROM users WHERE username=?", (request.form.get("username",""),)).fetchone()
        if u and check_password_hash(u["password_hash"], request.form.get("password","")):
            session["uid"] = u["id"]; return redirect(request.args.get("next") or url_for("admin"))
        flash("Username atau password salah.", "error")
    return render_template("login.html")

@app.route("/logout")
def logout(): session.clear(); return redirect(url_for("home"))

@app.route("/admin")
@login_required
def admin():
    d = db()
    stats = {t: d.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("products","leads","orders")}
    return render_template("admin.html", stats=stats,
        products=d.execute("SELECT * FROM products ORDER BY id DESC").fetchall(),
        leads=d.execute("SELECT * FROM leads ORDER BY id DESC").fetchall(),
        orders=d.execute("SELECT o.*, p.name pname FROM orders o LEFT JOIN products p ON p.id=o.product_id ORDER BY o.id DESC").fetchall(), rupiah=rupiah)

@app.route("/admin/produk", methods=["POST"])
@login_required
def product_save():
    d = request.form; pid = d.get("id")
    vals = (d.get("name","").strip(), d.get("category","").strip(), int(d.get("price") or 0), d.get("description","").strip(), 1 if d.get("featured") else 0)
    if not vals[0]: flash("Nama produk wajib.", "error"); return redirect(url_for("admin"))
    if pid: db().execute("UPDATE products SET name=?,category=?,price=?,description=?,featured=? WHERE id=?", (*vals, pid))
    else: db().execute("INSERT INTO products(name,category,price,description,featured) VALUES(?,?,?,?,?)", vals)
    db().commit(); flash("Produk tersimpan.", "ok"); return redirect(url_for("admin"))

@app.route("/admin/produk/<int:pid>/hapus", methods=["POST"])
@login_required
def product_del(pid):
    db().execute("DELETE FROM products WHERE id=?", (pid,)); db().commit(); return redirect(url_for("admin"))

@app.route("/admin/<table>/<int:iid>/status", methods=["POST"])
@login_required
def set_status(table, iid):
    if table not in ("leads","orders"): abort(404)
    db().execute(f"UPDATE {table} SET status=? WHERE id=?", (request.form.get("status","baru"), iid)); db().commit(); return redirect(url_for("admin"))

@app.route("/admin/<table>/<int:iid>/hapus", methods=["POST"])
@login_required
def del_row(table, iid):
    if table not in ("leads","orders"): abort(404)
    db().execute(f"DELETE FROM {table} WHERE id=?", (iid,)); db().commit(); return redirect(url_for("admin"))

@app.get("/api/health")
def health(): return jsonify(ok=True)

@app.get("/api/products")
def api_products(): return jsonify([dict(r) for r in db().execute("SELECT * FROM products")])

@app.post("/api/leads")
def api_leads():
    d = request.get_json(silent=True) or {}
    if not d.get("name") or not d.get("email"): return jsonify(error="name & email wajib"), 400
    db().execute("INSERT INTO leads(name,email,phone,interest,message) VALUES(?,?,?,?,?)",
                 (d["name"], d["email"], d.get("phone",""), d.get("interest","Umum"), d.get("message","")))
    db().commit(); return jsonify(ok=True), 201

if __name__ == "__main__":
    init_db(); app.run(host="127.0.0.1", port=5000, debug=True)
