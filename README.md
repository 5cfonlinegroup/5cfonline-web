# 5CFOnline Web — Company Profile + Katalog Produk Digital

Web lengkap: **UI/UX design + frontend (Jinja2/HTML/CSS) + backend (Flask) + database SQLite.**

## Fitur
- Beranda: hero, produk unggulan, keunggulan
- Katalog produk: pencarian + filter kategori + order manual per produk
- Form kontak/lead → tersimpan di database
- Admin login (password ter-hash): tambah/hapus produk, ubah status order & lead, hapus data
- API JSON: `GET /api/health`, `GET /api/products`, `POST /api/leads`

## Cara menjalankan (Windows)
Di folder ini, pilih salah satu interpreter yang punya Flask:

```powershell
py -3.14 -m pip install flask
py -3.14 app.py
```
atau
```powershell
py -3.11 -m pip install flask
py -3.11 app.py
```

Buka: http://127.0.0.1:5000
Admin: http://127.0.0.1:5000/login — username `admin`, password default `changeme123`

## Ganti password & secret (wajib sebelum produksi)
```powershell
$env:ADMIN_PASSWORD="password-baru-yang-kuat"
$env:SECRET_KEY="string-acak-panjang"
py -3.14 app.py
```
Catatan: password admin hanya dibuat saat database pertama kali dibuat. Untuk mengganti setelahnya, hapus `data.db` lalu jalankan ulang dengan env baru.

## Struktur
- `app.py` — backend Flask + SQLite (seed 6 produk contoh)
- `templates/` — base, index, products, contact, login, admin
- `static/style.css` — desain responsif, tanpa framework eksternal

## Keamanan
Validasi input server-side, password ter-hash (werkzeug), query parameter aman (bukan string format). Session cookie default Flask. Layout masih lokal (127.0.0.1) — jangan deploy publik tanpa HTTPS + ganti secret.

## Penyesuaian lanjutan (belum termasuk)
- Payment gateway otomatis (Midtrans/Xendit) — saat ini order manual via status admin
- Upload gambar produk, keranjang belanja, email otomatis
- Domain + hosting produksi
