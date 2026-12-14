import sqlite3, os, csv, io, secrets, string, base64, hashlib, json, urllib.request, urllib.error
from functools import wraps
from flask import (Flask, g, render_template, request, redirect, url_for, session,
                   abort, flash, jsonify, send_file)
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

BASE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(BASE, "data.db")
UPLOAD = os.path.join(BASE, "static", "uploads")
os.makedirs(UPLOAD, exist_ok=True)
app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-change-me-in-production")
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024
IMG_EXT = {"png", "jpg", "jpeg", "webp", "gif"}
MIDTRANS_SERVER_KEY = os.environ.get("MIDTRANS_SERVER_KEY", "")
MIDTRANS_CLIENT_KEY = os.environ.get("MIDTRANS_CLIENT_KEY", "")
MIDTRANS_IS_PROD = os.environ.get("MIDTRANS_IS_PROD", "false").lower() == "true"
MIDTRANS_API = "https://api.midtrans.com" if MIDTRANS_IS_PROD else "https://app.sandbox.midtrans.com"
MIDTRANS_SNAP = "https://app.midtrans.com/snap/v1/transactions" if MIDTRANS_IS_PROD else "https://app.sandbox.midtrans.com/snap/v1/transactions"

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
    CREATE TABLE IF NOT EXISTS products(id INTEGER PRIMARY KEY, name TEXT, category TEXT, price INTEGER,
        old_price INTEGER DEFAULT 0, description TEXT, image TEXT DEFAULT '', stock INTEGER DEFAULT 999,
        featured INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS leads(id INTEGER PRIMARY KEY, name TEXT, email TEXT, phone TEXT, interest TEXT,
        message TEXT, status TEXT DEFAULT 'baru', created_at TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY, code TEXT UNIQUE, name TEXT, email TEXT, phone TEXT,
        address TEXT, payment TEXT DEFAULT 'transfer', promo TEXT DEFAULT '', discount INTEGER DEFAULT 0,
        total INTEGER DEFAULT 0, status TEXT DEFAULT 'baru', created_at TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS order_items(id INTEGER PRIMARY KEY, order_id INTEGER, product_id INTEGER,
        name TEXT, price INTEGER, qty INTEGER);
    CREATE TABLE IF NOT EXISTS promos(code TEXT PRIMARY KEY, pct INTEGER, active INTEGER DEFAULT 1);
    CREATE TABLE IF NOT EXISTS testimonials(id INTEGER PRIMARY KEY, name TEXT, role TEXT, text TEXT, stars INTEGER DEFAULT 5);
    CREATE TABLE IF NOT EXISTS faqs(id INTEGER PRIMARY KEY, q TEXT, a TEXT);
    """)
    cols = {r[1] for r in c.execute("PRAGMA table_info(products)")}
    for col, ddl in [("old_price", "ALTER TABLE products ADD COLUMN old_price INTEGER DEFAULT 0"),
                     ("image", "ALTER TABLE products ADD COLUMN image TEXT DEFAULT ''"),
                     ("stock", "ALTER TABLE products ADD COLUMN stock INTEGER DEFAULT 999")]:
        if col not in cols: c.execute(ddl)
    oc = {r[1] for r in c.execute("PRAGMA table_info(orders)")}
    for col, ddl in [("code", "ALTER TABLE orders ADD COLUMN code TEXT"),
                     ("phone", "ALTER TABLE orders ADD COLUMN phone TEXT"),
                     ("address", "ALTER TABLE orders ADD COLUMN address TEXT"),
                     ("payment", "ALTER TABLE orders ADD COLUMN payment TEXT DEFAULT 'transfer'"),
                     ("promo", "ALTER TABLE orders ADD COLUMN promo TEXT DEFAULT ''"),
                     ("discount", "ALTER TABLE orders ADD COLUMN discount INTEGER DEFAULT 0"),
                     ("total", "ALTER TABLE orders ADD COLUMN total INTEGER DEFAULT 0")]:
        if col not in oc: c.execute(ddl)
    if not c.execute("SELECT 1 FROM users").fetchone():
        c.execute("INSERT INTO users(username,password_hash) VALUES(?,?)",
                  ("admin", generate_password_hash(os.environ.get("ADMIN_PASSWORD", "changeme123"))))
    if not c.execute("SELECT 1 FROM products").fetchone():
        seed = [
            ("Ebook: Mulai Bisnis Online dari Nol","Ebook",99000,149000,"Panduan langkah demi langkah memulai bisnis online pertama Anda — dari riset produk, toko online, sampai closing pertama.",1),
            ("Paket 500 Desain Canva Siap Edit","Desain Canva",149000,249000,"Template feed, poster, dan story untuk promosi harian. Ganti teks & warna, langsung posting.",1),
            ("Jasa Logo Profesional","Logo Design",199000,299000,"Logo bisnis + revisi + file siap pakai (PNG/SVG). 2 konsep awal, revisi sampai cocok.",1),
            ("Desain CV & Resume ATS","CV/Resume",99000,0,"CV modern ramah ATS, dikirim PDF + Word. Cocok untuk fresh graduate dan profesional.",0),
            ("500+ AI Prompts Bisnis","AI Prompts",79000,129000,"Prompt siap pakai untuk marketing, konten, dan copywriting. Copy-paste, hasil langsung.",0),
            ("Coaching 1-on-1 Bisnis Online (60 menit)","Coaching",299000,499000,"Sesi privat: audit bisnis, rencana aksi 30 hari, dan tanya jawab langsung.",1),
        ]
        c.executemany("INSERT INTO products(name,category,price,old_price,description,featured) VALUES(?,?,?,?,?,?)", seed)
    for code, pct in [("HEMAT10", 10), ("PROMOWEB", 15)]:
        c.execute("INSERT OR IGNORE INTO promos(code,pct) VALUES(?,?)", (code, pct))
    if not c.execute("SELECT 1 FROM testimonials").fetchone():
        c.executemany("INSERT INTO testimonials(name,role,text,stars) VALUES(?,?,?,?)", [
            ("Rina Amelia","Pemilik Olshop, Surabaya","Ebook-nya jelas banget, bahasanya gampang diikuti. Minggu pertama langsung dapat order pertama!",5),
            ("Budi Santoso","UMKM, Medan","Paket Canva-nya hemat waktu konten. Tinggal edit, posting selesai. Recommended!",5),
            ("Sari Dewi","Freelancer Desain, Bandung","Coaching 1-on-1 sangat membantu. Dibuatkan rencana aksi yang realistis dan terukur.",5),
        ])
    if not c.execute("SELECT 1 FROM faqs").fetchone():
        c.executemany("INSERT INTO faqs(q,a) VALUES(?,?)", [
            ("Bagaimana cara pembayaran?","Transfer bank / QRIS. Setelah checkout, tim kami mengirim instruksi pembayaran ke email & WhatsApp Anda."),
            ("Berapa lama produk dikirim?","Produk digital dikirim maksimal 1x24 jam setelah pembayaran terkonfirmasi."),
            ("Apakah ada garansi?","Ada. Jika produk tidak sesuai deskripsi atau ada kendala teknis, kami ganti baru atau refund penuh."),
            ("Bisa konsultasi dulu sebelum beli?","Bisa. Isi form kontak atau pesan sesi coaching, kami bantu rekomendasikan produk yang tepat."),
        ])
    c.commit(); c.close()

def login_required(f):
    @wraps(f)
    def w(*a, **kw):
        if not session.get("uid"): return redirect(url_for("login", next=request.path))
        return f(*a, **kw)
    return w

def rupiah(n): return "Rp" + f"{int(n or 0):,}".replace(",", ".")

def cart():
    return session.setdefault("cart", {})

def cart_items():
    items, total = [], 0
    for pid, qty in cart().items():
        p = db().execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
        if p:
            sub = p["price"] * qty; total += sub
            items.append({"p": p, "qty": qty, "sub": sub})
    return items, total

def promo_pct(code):
    if not code: return 0
    r = db().execute("SELECT pct FROM promos WHERE code=? AND active=1", (code.upper(),)).fetchone()
    return r["pct"] if r else 0

def gen_code():
    return "5CF-" + "".join(secrets.choice(string.ascii_uppercase + string.digits) for _ in range(8))

def midtrans_headers():
    raw = (MIDTRANS_SERVER_KEY + ":").encode()
    return {"Accept": "application/json", "Content-Type": "application/json",
            "Authorization": "Basic " + base64.b64encode(raw).decode()}

def midtrans_create(order, items):
    body = {
        "transaction_details": {"order_id": order["code"], "gross_amount": int(order["total"])},
        "customer_details": {"first_name": order["name"], "email": order["email"], "phone": order["phone"] or ""},
        "item_details": [{"id": str(it["product_id"]), "price": int(it["price"]), "quantity": int(it["qty"]), "name": it["name"][:50]} for it in items],
    }
    req = urllib.request.Request(MIDTRANS_SNAP, data=json.dumps(body).encode(), headers=midtrans_headers(), method="POST")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode())

def midtrans_verify(payload):
    if not MIDTRANS_SERVER_KEY: return False
    oid = payload.get("order_id", ""); status = payload.get("status_code", "")
    gross = payload.get("gross_amount", ""); sig = payload.get("signature_key", "")
    expect = hashlib.sha512((oid + status + gross + MIDTRANS_SERVER_KEY).encode()).hexdigest()
    return secrets.compare_digest(expect, sig)

def save_image():
    f = request.files.get("image")
    if not f or not f.filename: return ""
    if f.filename.rsplit(".", 1)[-1].lower() not in IMG_EXT: return None
    name = secure_filename(f.filename)
    path = os.path.join(UPLOAD, f"{secrets.token_hex(6)}_{name}")
    f.save(path)
    return "/static/uploads/" + os.path.basename(path)

@app.route("/")
def home():
    d = db()
    return render_template("index.html",
        products=d.execute("SELECT * FROM products WHERE featured=1 ORDER BY id").fetchall(),
        testimonials=d.execute("SELECT * FROM testimonials ORDER BY id").fetchall(),
        faqs=d.execute("SELECT * FROM faqs ORDER BY id").fetchall(), rupiah=rupiah)

@app.route("/produk")
def products():
    q = (request.args.get("q") or "").strip(); cat = (request.args.get("kategori") or "").strip()
    sql, args = "SELECT * FROM products WHERE stock>0", []
    if q: sql += " AND name LIKE ?"; args.append(f"%{q}%")
    if cat: sql += " AND category=?"; args.append(cat)
    cats = [r[0] for r in db().execute("SELECT DISTINCT category FROM products WHERE category!=''")]
    return render_template("products.html", products=db().execute(sql+" ORDER BY id", args).fetchall(),
        cats=cats, q=q, cat=cat, rupiah=rupiah)

@app.route("/produk/<int:pid>")
def product_detail(pid):
    p = db().execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
    if not p: abort(404)
    related = db().execute("SELECT * FROM products WHERE category=? AND id!=? LIMIT 3", (p["category"], pid)).fetchall()
    return render_template("product_detail.html", p=p, related=related, rupiah=rupiah)

@app.route("/keranjang/tambah/<int:pid>", methods=["POST"])
def cart_add(pid):
    p = db().execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
    if not p: abort(404)
    try: qty = max(1, int(request.form.get("qty", 1)))
    except ValueError: qty = 1
    c = cart(); key = str(pid)
    c[key] = min(c.get(key, 0) + qty, p["stock"] if p["stock"] else 999)
    session["cart"] = c
    flash(f"'{p['name']}' masuk keranjang.", "ok")
    return redirect(request.referrer or url_for("cart_view"))

@app.route("/keranjang")
def cart_view():
    items, total = cart_items()
    code = session.get("promo", ""); pct = promo_pct(code)
    disc = total * pct // 100
    return render_template("cart.html", items=items, total=total, disc=disc, pct=pct, code=code, rupiah=rupiah)

@app.route("/keranjang/ubah", methods=["POST"])
def cart_update():
    c = cart()
    for pid, qty in request.form.items():
        if pid == "promo": continue
        try: q = int(qty)
        except ValueError: continue
        if q <= 0: c.pop(pid, None)
        else: c[pid] = q
    session["cart"] = c
    return redirect(url_for("cart_view"))

@app.route("/keranjang/hapus/<pid>", methods=["POST"])
def cart_del(pid):
    cart().pop(str(pid), None); session["cart"] = cart()
    return redirect(url_for("cart_view"))

@app.route("/keranjang/promo", methods=["POST"])
def cart_promo():
    code = (request.form.get("promo") or "").strip().upper()
    if promo_pct(code): session["promo"] = code; flash(f"Kode {code} aktif: diskon {promo_pct(code)}%.", "ok")
    else: session.pop("promo", None); flash("Kode promo tidak valid.", "error")
    return redirect(url_for("cart_view"))

@app.route("/checkout", methods=["GET", "POST"])
def checkout():
    items, total = cart_items()
    if request.method == "POST":
        if not items: flash("Keranjang kosong.", "error"); return redirect(url_for("products"))
        d = request.form
        if not d.get("name") or not d.get("email"): flash("Nama dan email wajib.", "error"); return redirect(url_for("checkout"))
        code = session.get("promo", ""); pct = promo_pct(code); disc = total * pct // 100
        final = total - disc
        c = db(); code_order = gen_code()
        payment = d.get("payment", "transfer")
        if payment in ("qris", "midtrans"): payment = "midtrans"
        cur = c.execute("INSERT INTO orders(code,name,email,phone,address,payment,promo,discount,total,status) VALUES(?,?,?,?,?,?,?,?,?,'baru')",
                        (code_order, d["name"], d["email"], d.get("phone",""), d.get("address",""),
                         payment, code, disc, final))
        oid = cur.lastrowid
        for it in items:
            c.execute("INSERT INTO order_items(order_id,product_id,name,price,qty) VALUES(?,?,?,?,?)",
                      (oid, it["p"]["id"], it["p"]["name"], it["p"]["price"], it["qty"]))
            c.execute("UPDATE products SET stock=stock-? WHERE id=?", (it["qty"], it["p"]["id"]))
        c.commit()
        session.pop("cart", None); session.pop("promo", None)
        return redirect(url_for("order_done", code=code_order))
    code = session.get("promo", ""); pct = promo_pct(code); disc = total * pct // 100
    return render_template("checkout.html", items=items, total=total, disc=disc, pct=pct, code=code, rupiah=rupiah,
                           methods=[("midtrans","Midtrans (QRIS / VA / E-Wallet)"),("transfer","Transfer Bank Manual"),("cod","Bayar di Tempat (COD)")],
                           midtrans_ready=bool(MIDTRANS_SERVER_KEY))

@app.route("/order-selesai/<code>")
def order_done(code):
    o = db().execute("SELECT * FROM orders WHERE code=?", (code,)).fetchone()
    if not o: abort(404)
    items = db().execute("SELECT * FROM order_items WHERE order_id=?", (o["id"],)).fetchall()
    return render_template("order_done.html", o=o, items=items, rupiah=rupiah, midtrans_ready=bool(MIDTRANS_SERVER_KEY), client_key=MIDTRANS_CLIENT_KEY)

@app.route("/bayar/<code>", methods=["POST"])
def pay_now(code):
    o = db().execute("SELECT * FROM orders WHERE code=?", (code,)).fetchone()
    if not o: abort(404)
    if not MIDTRANS_SERVER_KEY:
        flash("Payment gateway belum dikonfigurasi (MIDTRANS_SERVER_KEY kosong). Pakai pembayaran manual.", "error")
        return redirect(url_for("order_done", code=code))
    items = db().execute("SELECT * FROM order_items WHERE order_id=?", (o["id"],)).fetchall()
    try:
        resp = midtrans_create(o, items)
    except Exception as e:
        flash(f"Gagal membuat transaksi Midtrans: {e}", "error"); return redirect(url_for("order_done", code=code))
    db().execute("UPDATE orders SET payment='midtrans' WHERE id=?", (o["id"],)); db().commit()
    return redirect(resp.get("redirect_url") or url_for("order_done", code=code))

@app.route("/midtrans/notif", methods=["POST"])
def midtrans_notif():
    payload = request.get_json(silent=True) or {}
    if not midtrans_verify(payload):
        return jsonify(error="invalid signature"), 403
    oid = payload.get("order_id", ""); tx = payload.get("transaction_status", "")
    o = db().execute("SELECT * FROM orders WHERE code=?", (oid,)).fetchone()
    if not o: return jsonify(error="order tidak ditemukan"), 404
    fraud = payload.get("fraud_status", "")
    if tx in ("capture", "settlement") and fraud != "challenge":
        db().execute("UPDATE orders SET status='lunas' WHERE code=?", (oid,))
    elif tx in ("deny", "expire", "cancel"):
        db().execute("UPDATE orders SET status='batal' WHERE code=?", (oid,))
    elif tx == "pending":
        db().execute("UPDATE orders SET status='diproses' WHERE code=? AND status='baru'", (oid,))
    db().commit()
    return jsonify(ok=True)

@app.route("/lacak", methods=["GET", "POST"])
def track():
    o = None
    if request.method == "POST" or request.args.get("code"):
        code = (request.form.get("code") or request.args.get("code") or "").strip().upper()
        o = db().execute("SELECT * FROM orders WHERE code=?", (code,)).fetchone()
        if not o: flash("Kode order tidak ditemukan.", "error")
    items = db().execute("SELECT * FROM order_items WHERE order_id=?", (o["id"],)).fetchall() if o else []
    return render_template("track.html", o=o, items=items, rupiah=rupiah)

@app.route("/kontak", methods=["GET", "POST"])
def contact():
    if request.method == "POST":
        d = request.form
        if not d.get("name") or not d.get("email"): flash("Nama dan email wajib diisi.", "error"); return redirect(url_for("contact"))
        db().execute("INSERT INTO leads(name,email,phone,interest,message) VALUES(?,?,?,?,?)",
                     (d["name"], d["email"], d.get("phone",""), d.get("interest","Umum"), d.get("message","")))
        db().commit(); flash("Terima kasih. Pesan Anda sudah masuk, kami hubungi segera.", "ok"); return redirect(url_for("contact"))
    cats = [r[0] for r in db().execute("SELECT DISTINCT category FROM products WHERE category!=''")]
    return render_template("contact.html", cats=cats)

@app.route("/login", methods=["GET", "POST"])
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
    income = d.execute("SELECT COALESCE(SUM(total),0) FROM orders WHERE status IN ('lunas','selesai')").fetchone()[0]
    pending = d.execute("SELECT COALESCE(SUM(total),0) FROM orders WHERE status NOT IN ('batal')").fetchone()[0]
    stats = {"products": d.execute("SELECT COUNT(*) FROM products").fetchone()[0],
             "leads": d.execute("SELECT COUNT(*) FROM leads").fetchone()[0],
             "orders": d.execute("SELECT COUNT(*) FROM orders").fetchone()[0],
             "income": income, "pending": pending}
    top = d.execute("SELECT p.name, SUM(oi.qty) q FROM order_items oi JOIN products p ON p.id=oi.product_id GROUP BY oi.product_id ORDER BY q DESC LIMIT 5").fetchall()
    return render_template("admin.html", stats=stats, top=top,
        products=d.execute("SELECT * FROM products ORDER BY id DESC").fetchall(),
        leads=d.execute("SELECT * FROM leads ORDER BY id DESC").fetchall(),
        orders=d.execute("SELECT * FROM orders ORDER BY id DESC").fetchall(),
        promos=d.execute("SELECT * FROM promos").fetchall(),
        testimonials=d.execute("SELECT * FROM testimonials ORDER BY id").fetchall(),
        faqs=d.execute("SELECT * FROM faqs ORDER BY id").fetchall(), rupiah=rupiah)

@app.route("/admin/produk", methods=["POST"])
@login_required
def product_save():
    d = request.form; pid = d.get("id")
    img = save_image()
    if img is None: flash("Format gambar tidak didukung (png/jpg/webp/gif).", "error"); return redirect(url_for("admin"))
    try: stock = max(0, int(d.get("stock") or 999))
    except ValueError: stock = 999
    vals = (d.get("name","").strip(), d.get("category","").strip(), int(d.get("price") or 0),
            int(d.get("old_price") or 0), d.get("description","").strip(), stock, 1 if d.get("featured") else 0)
    if not vals[0]: flash("Nama produk wajib.", "error"); return redirect(url_for("admin"))
    if pid:
        if img: db().execute("UPDATE products SET name=?,category=?,price=?,old_price=?,description=?,stock=?,featured=?,image=? WHERE id=?", (*vals, img, pid))
        else: db().execute("UPDATE products SET name=?,category=?,price=?,old_price=?,description=?,stock=?,featured=? WHERE id=?", (*vals, pid))
    else:
        db().execute("INSERT INTO products(name,category,price,old_price,description,stock,featured,image) VALUES(?,?,?,?,?,?,?,?)", (*vals, img or ""))
    db().commit(); flash("Produk tersimpan.", "ok"); return redirect(url_for("admin"))

@app.route("/admin/produk/<int:pid>/hapus", methods=["POST"])
@login_required
def product_del(pid):
    db().execute("DELETE FROM products WHERE id=?", (pid,)); db().commit(); return redirect(url_for("admin"))

@app.route("/admin/<table>/<int:iid>/status", methods=["POST"])
@login_required
def set_status(table, iid):
    if table not in ("leads", "orders"): abort(404)
    db().execute(f"UPDATE {table} SET status=? WHERE id=?", (request.form.get("status","baru"), iid)); db().commit(); return redirect(url_for("admin"))

@app.route("/admin/<table>/<int:iid>/hapus", methods=["POST"])
@login_required
def del_row(table, iid):
    if table not in ("leads", "orders"): abort(404)
    db().execute(f"DELETE FROM {table} WHERE id=?", (iid,)); db().commit(); return redirect(url_for("admin"))

@app.route("/admin/promo", methods=["POST"])
@login_required
def promo_save():
    d = request.form; code = (d.get("code") or "").strip().upper()
    if not code: flash("Kode wajib.", "error"); return redirect(url_for("admin"))
    try: pct = max(1, min(90, int(d.get("pct") or 0)))
    except ValueError: pct = 0
    db().execute("INSERT INTO promos(code,pct,active) VALUES(?,?,1) ON CONFLICT(code) DO UPDATE SET pct=excluded.pct, active=1", (code, pct))
    db().commit(); flash(f"Promo {code} tersimpan.", "ok"); return redirect(url_for("admin"))

@app.route("/admin/promo/<code>/hapus", methods=["POST"])
@login_required
def promo_del(code):
    db().execute("DELETE FROM promos WHERE code=?", (code,)); db().commit(); return redirect(url_for("admin"))

@app.route("/admin/testimoni", methods=["POST"])
@login_required
def testi_save():
    d = request.form
    try: stars = max(1, min(5, int(d.get("stars") or 5)))
    except ValueError: stars = 5
    db().execute("INSERT INTO testimonials(name,role,text,stars) VALUES(?,?,?,?)",
                 (d.get("name","").strip(), d.get("role","").strip(), d.get("text","").strip(), stars))
    db().commit(); return redirect(url_for("admin"))

@app.route("/admin/faq", methods=["POST"])
@login_required
def faq_save():
    d = request.form
    db().execute("INSERT INTO faqs(q,a) VALUES(?,?)", (d.get("q","").strip(), d.get("a","").strip()))
    db().commit(); return redirect(url_for("admin"))

@app.route("/admin/export/<table>.csv")
@login_required
def export_csv(table):
    if table not in ("orders", "leads", "products"): abort(404)
    rows = db().execute(f"SELECT * FROM {table}").fetchall()
    out = io.StringIO(); w = csv.writer(out)
    if rows:
        w.writerow([k for k in rows[0].keys()])
        for r in rows: w.writerow([r[k] for k in rows[0].keys()])
    return send_file(io.BytesIO(out.getvalue().encode("utf-8-sig")), mimetype="text/csv",
                     download_name=f"{table}.csv", as_attachment=True)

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

@app.get("/api/stats")
def api_stats():
    d = db()
    return jsonify(products=d.execute("SELECT COUNT(*) FROM products").fetchone()[0],
                   orders=d.execute("SELECT COUNT(*) FROM orders").fetchone()[0],
                   leads=d.execute("SELECT COUNT(*) FROM leads").fetchone()[0],
                   income_lunas=d.execute("SELECT COALESCE(SUM(total),0) FROM orders WHERE status IN ('lunas','selesai')").fetchone()[0])

if __name__ == "__main__":
    init_db(); app.run(host="127.0.0.1", port=5000, debug=True)
