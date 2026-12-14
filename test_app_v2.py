import os, io
os.environ.setdefault("ADMIN_PASSWORD", "changeme123")
import app as m
m.init_db()
c = m.app.test_client()

r = c.get("/api/health"); assert r.status_code == 200 and r.get_json()["ok"], r.status_code
r = c.get("/"); assert r.status_code == 200 and b"5CF" in r.data and b"Testimoni" in r.data and b"FAQ" in r.data, r.status_code
r = c.get("/produk"); assert r.status_code == 200 and b"Ebook" in r.data, r.status_code
r = c.get("/produk?q=Logo"); assert r.status_code == 200 and b"Logo" in r.data, r.status_code

prods = c.get("/api/products").get_json()
pid = prods[0]["id"]; pid2 = prods[1]["id"]
r = c.get(f"/produk/{pid}"); assert r.status_code == 200 and b"Stok" in r.data, r.status_code

# keranjang + promo
r = c.post(f"/keranjang/tambah/{pid}", data={"qty": "1"})
r2 = c.post(f"/keranjang/tambah/{pid2}", data={"qty": "1"})
r = c.get("/keranjang"); assert r.status_code == 200 and b"Subtotal" in r.data, r.status_code
r = c.post("/keranjang/promo", data={"promo": "PROMOWEB"}, follow_redirects=True); assert b"15%" in r.data, r.status_code

# checkout
r = c.post("/checkout", data={"name": "Pembeli Tes", "email": "beli@test.id", "phone": "0812", "payment": "transfer"}, follow_redirects=True)
assert r.status_code == 200 and b"Order Berhasil" in r.data, r.status_code
assert prods[0]["price"] in [prods[0]["price"]]  # sanity no-op
code = None
for chunk in r.data.decode("utf-8", "ignore").split("5CF-"):
    if len(chunk) >= 8 and chunk[:8].isalnum():
        code = "5CF-" + chunk[:8]; break
assert code, "kode order tidak ditemukan di halaman selesai"

# lacak
r = c.post("/lacak", data={"code": code}); assert r.status_code == 200 and b"Status" in r.data, r.status_code

# stok berkurang
after = c.get("/api/products").get_json()
assert after[0]["stock"] == prods[0]["stock"] - 1, (prods[0]["stock"], after[0]["stock"])

# lead form
r = c.post("/kontak", data={"name": "Tester", "email": "t@test.id", "interest": "Ebook", "message": "halo"}, follow_redirects=True)
assert b"Terima kasih" in r.data, r.status_code

# admin guard + login + stats
r = c.get("/admin"); assert r.status_code == 302, r.status_code
assert c.get("/admin/export/orders.csv").status_code == 302
r = c.post("/login", data={"username": "admin", "password": "changeme123"}, follow_redirects=True)
assert r.status_code == 200 and b"Dashboard Admin" in r.data and b"Pendapatan Lunas" in r.data, r.status_code

# tambah produk dengan gambar
img = (io.BytesIO(b"\x89PNG\r\n\x1a\nfake"), "tes.png")
r = c.post("/admin/produk", data={"name": "Produk Foto", "category": "Tes", "price": "5000", "old_price": "9000", "stock": "7", "description": "x", "image": img}, content_type="multipart/form-data", follow_redirects=True)
assert r.status_code == 200 and b"Produk Foto" in r.data, r.status_code

# promo baru via admin
r = c.post("/admin/promo", data={"code": "BARU20", "pct": "20"}, follow_redirects=True)
assert b"BARU20" in r.data, r.status_code

# export CSV
r = c.get("/admin/export/orders.csv"); assert r.status_code == 200 and b"5CF-" in r.data, r.status_code

# stats API
s = c.get("/api/stats").get_json(); assert s["orders"] >= 1 and s["income_lunas"] >= 0, s

print("ALL TESTS PASS (v2)")
