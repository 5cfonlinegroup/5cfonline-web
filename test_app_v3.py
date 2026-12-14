import os, io, hashlib, json
os.environ.setdefault("ADMIN_PASSWORD", "changeme123")
os.environ.setdefault("MIDTRANS_SERVER_KEY", "SB-test-key-123")
import app as m
m.init_db()
c = m.app.test_client()

r = c.get("/api/health"); assert r.status_code == 200, r.status_code
prods = c.get("/api/products").get_json(); pid = prods[0]["id"]

# login + admin memuat tombol Edit
r = c.post("/login", data={"username": "admin", "password": "changeme123"}, follow_redirects=True)
assert b"Dashboard Admin" in r.data and b"editP(" in r.data, r.status_code

# EDIT produk via id (perbaikan v2)
before = {p["id"]: p for p in c.get("/api/products").get_json()}[pid]
r = c.post("/admin/produk", data={"id": str(pid), "name": "Ebook Edisi Revisi", "category": "Ebook",
    "price": "111000", "old_price": "222000", "stock": "42", "description": "revisi"}, follow_redirects=True)
assert r.status_code == 200 and b"Ebook Edisi Revisi" in r.data, r.status_code
after = {p["id"]: p for p in c.get("/api/products").get_json()}[pid]
assert after["id"] == pid and after["price"] == 111000 and after["stock"] == 42 and after["name"] == "Ebook Edisi Revisi", after

# checkout -> order kode
c.post(f"/keranjang/tambah/{pid}", data={"qty": "1"})
r = c.post("/checkout", data={"name": "Uji Bayar", "email": "u@test.id", "payment": "midtrans"}, follow_redirects=True)
assert b"Order Berhasil" in r.data, r.status_code
code = None
for chunk in r.data.decode("utf-8", "ignore").split("5CF-"):
    if len(chunk) >= 8 and chunk[:8].isalnum():
        code = "5CF-" + chunk[:8]; break
assert code, "kode order tidak ditemukan"

# webhook: signature VALID -> settlement = lunas
payload = {"order_id": code, "status_code": "200", "gross_amount": "111000.00", "transaction_status": "settlement", "fraud_status": "accept"}
payload["signature_key"] = hashlib.sha512((code + "200" + "111000.00" + "SB-test-key-123").encode()).hexdigest()
r = c.post("/midtrans/notif", data=json.dumps(payload), content_type="application/json")
assert r.status_code == 200, (r.status_code, r.data)
r = c.post("/lacak", data={"code": code}); assert b"lunas" in r.data, r.status_code

# webhook: signature SALAH -> 403, status tidak berubah
bad = dict(payload); bad["signature_key"] = "0" * 128
r = c.post("/midtrans/notif", data=json.dumps(bad), content_type="application/json")
assert r.status_code == 403, r.status_code

print("ALL TESTS PASS (v3)")
