# CPNS Nasional 2026 — Pencarian Formasi (Siap Deploy ke Vercel)

Folder ini berisi file statis yang sudah siap langsung di-upload ke Vercel (tanpa perlu build step / framework).

## Isi Folder
- `index.html` — Halaman utama aplikasi web (responsif desktop, tablet/iPad, mobile/iPhone)
- `cpns_data.js` — Dataset CPNS Nasional 2026 (`6.048` formasi, hasil ekstraksi dari SSCASN BKN)
- `vercel.json` — Konfigurasi header keamanan dan cache CDN Vercel

## Cara Deploy ke Vercel

### Opsi 1: Lewat Vercel CLI (Tercepat)
```powershell
cd "d:\New folder (32)\job_matcher\cpns_vercel"
vercel login    # jika belum login
vercel --prod
```

### Opsi 2: Lewat Website Vercel (GitHub)
1. Push repository ke GitHub.
2. Buka https://vercel.com/new dan import repository tersebut.
3. Pada **Root Directory**, pilih **`cpns_vercel`**.
4. **Framework Preset**: `Other` (kosongkan Build Command & Output Directory), lalu klik **Deploy**.

## Update Data Terbaru
Dari folder induk (`job_matcher`), jalankan:
```powershell
python sscasn_scraper.py
python build_cpns_data.py
```
Lalu deploy ulang folder `cpns_vercel`.

