import os
os.environ.setdefault("ADMIN_PASSWORD", "changeme123")
import app as m
m.init_db()
c = m.app.test_client()

r = c.get("/api/health"); assert r.status_code == 200 and r.get_json()["ok"], r.status_code
r = c.get("/"); assert r.status_code == 200 and b"5CF" in r.data, r.status_code
r = c.get("/produk"); assert r.status_code == 200 and b"Ebook" in r.data, r.status_code
r = c.get("/produk?q=Logo"); assert r.status_code == 200 and b"Logo" in r.data, r.status_code
r = c.post("/kontak", data={"name": "Tester", "email": "t@test.id", "interest": "Ebook", "message": "halo"}, follow_redirects=True)
assert r.status_code == 200 and b"Terima kasih" in r.data, r.status_code

pid = c.get("/api/products").get_json()[0]["id"]
r = c.post(f"/order/{pid}", data={"name": "Pembeli", "email": "b@test.id", "qty": "2"}, follow_redirects=True)
assert b"diterima" in r.data, r.status_code

r = c.get("/admin"); assert r.status_code == 302, r.status_code  # redirect ke login
r = c.post("/login", data={"username": "admin", "password": "changeme123"}, follow_redirects=True)
assert r.status_code == 200 and b"Dashboard Admin" in r.data, r.status_code

r = c.post("/admin/produk", data={"name": "Produk Tes", "category": "Tes", "price": "1000", "description": "x"}, follow_redirects=True)
assert b"Produk Tes" in r.data, r.status_code
print("ALL TESTS PASS")
