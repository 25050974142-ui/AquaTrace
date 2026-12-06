# AquaTrace

AquaTrace adalah aplikasi web untuk pelaporan sumber, antrean dan diagnosis
sampel laboratorium, riwayat uji, serta pelacakan jaringan air. Bootstrap
produksi hanya membuat akun admin dari environment dan master parameter; tidak
membuat laporan, sampel, atau hasil uji.

## Persyaratan

- Python 3.11 atau lebih baru
- Neon PostgreSQL melalui connection pooler untuk produksi
- SQLite untuk pengembangan dan pengujian lokal; koneksi dikonfigurasi melalui
  `DATABASE_URL`

## Instalasi awal

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
# Isi ADMIN_EMAIL, ADMIN_NAME, dan ADMIN_PASSWORD di .env sebelum bootstrap.
python -m flask --app run.py db upgrade
python init_prod.py
python run.py
pytest
```

## Migrasi database

Database baru dibangun dari revisi Alembic dengan `flask --app run.py db upgrade`.
Untuk database lama yang sebelumnya dikelola melalui `db.create_all()` atau
`data_migrations.py`, buat backup dan pastikan skemanya sesuai baseline sebelum
menandainya dengan `flask --app run.py db stamp a9b1174ddd8f`; setelah itu
jalankan `flask --app run.py db upgrade` untuk menerapkan revisi berikutnya.
Jangan menjalankan baseline `upgrade` langsung terhadap database lama yang belum
di-stamp. `db.create_all()` hanya digunakan oleh tes terisolasi.

## Deployment produksi

Gunakan `.env.example` sebagai daftar konfigurasi, lalu isi `.env` atau secret
manager di lingkungan deployment. Produksi memerlukan `APP_ENV=production`,
`SECRET_KEY` acak yang kuat, dan `DATABASE_URL`; aplikasi menolak memakai nilai
development/SQLite implisit jika salah satu konfigurasi wajib tersebut tidak ada.
`FLASK_ENV` tetap didukung sebagai fallback jika `APP_ENV` belum diatur.

Instal dependensi dan terapkan migrasi, kemudian jalankan Gunicorn pada sistem
Linux/Unix:

```sh
python -m pip install -r requirements.txt
flask --app wsgi:app db upgrade
python init_prod.py
gunicorn --config gunicorn.conf.py --workers 1 --worker-class gevent --worker-connections 150 --bind 0.0.0.0:8000 wsgi:app
```

Letakkan Nginx atau reverse proxy tepercaya di depan Gunicorn untuk TLS. `ProxyFix`
aktif secara default pada mode produksi untuk meneruskan skema HTTPS dan alamat
klien ke Flask; atur `PROXY_FIX_X_FOR`, `PROXY_FIX_X_PROTO`, `PROXY_FIX_X_HOST`,
dan `PROXY_FIX_X_PORT` agar sesuai jumlah proxy yang benar-benar dipercaya.
Jangan aktifkan kepercayaan proxy untuk header yang dapat dikirim langsung oleh
klien publik. Gunicorn memakai satu worker gevent dengan psycogreen yang dikonfigurasi di
`gunicorn.conf.py`.

**Peringatan keamanan:** `SECRET_KEY` bawaan pada `config.py` hanya untuk
pengembangan. Sebelum deploy atau penggunaan di luar lingkungan lokal, wajib
tetapkan `SECRET_KEY` acak dan rahasia di `.env`/secret manager; jangan gunakan
nilai bawaan atau commit rahasia ke Git. `python init_prod.py` dapat dijalankan
berulang kali; admin yang sudah ada tidak diubah, sementara master parameter
diselaraskan ke nilai bootstrap.

## Fitur saat ini

- Akses role di server dan CSRF pada form.
- Warga dapat melaporkan sumber, mengajukan sampel, dan melihat antrean/status.
- Form laporan sumber menerima foto JPG/JPEG/PNG/WebP hingga 5 MB, mengompres
  foto di browser, dan dapat mengisi koordinat melalui Geolocation API; lokasi
  tetap dapat dimasukkan manual.
- Pengguna semua role dapat memperbarui nama dan mengganti kata sandi sendiri
  melalui pengaturan profil dengan verifikasi kata sandi lama.
- Pencarian sumber di halaman warga, admin, dan publik mendukung filter gabungan
  nama, sub-wilayah, jenis, status, rentang parameter uji terakhir, serta tanggal.
- Detail sumber warga dan daftar publik menandai potensi dampak dari hulu melalui
  jaringan sungai jika status uji terakhir di hulu `WASPADA` atau `TIDAK_LAYAK`;
  peringatan ini adalah indikasi jaringan, bukan konfirmasi pencemaran.
- Laporan warga masuk ke antrean sampel. Petugas dapat mengambil sampel FIFO,
  menginput pH, kekeruhan, TDS, dan sisa klorin, serta mengurungkan simpan,
  koreksi, dan penghapusan riwayat uji.
- Admin dapat melihat hitungan tercemar per wilayah dan mengelola edge jaringan.
- Admin dapat memilih preset screening yang merujuk Permenkes No. 2 Tahun 2023
  atau PP No. 22 Tahun 2021; nilai yang disimpan menjadi versi parameter baru
  beserta catatan preset. Batas kekeruhan pada preset sungai adalah nilai internal
  AquaTrace karena Lampiran VI PP 22/2021 mengatur TSS, bukan kekeruhan.
- Dashboard admin menyediakan tren IKA mingguan/bulanan dan perbandingan wilayah,
  dengan filter tanggal dan cakupan wilayah rekursif. Skor IKA AquaTrace memberi
  bobot 40% pH, 30% TDS, dan 30% kekeruhan; skor pH dihitung dari jarak ke pH 7,5
  (penalti 20 poin per unit), skor TDS dari 1000 mg/L, dan kekeruhan dari 50 NTU.
  Kategori: Sangat Baik (90–100), Baik (75–89,9), Sedang (50–74,9), dan Buruk
  (di bawah 50). Ini indikator screening internal, bukan indeks resmi atau
  sertifikasi kelayakan air.
- Petugas, admin, dan pemilik sampel warga dapat mengunduh sertifikat hasil uji
  PDF. Admin dapat mengekspor rekap sumber dan hasil uji terakhir ke CSV atau
  Excel, mengikuti filter pencarian yang sedang dipakai.
- Hasil laboratorium yang melewati ambang membuat log notifikasi dan memperbarui
  status sumber air. Rentang diagnosis dikelola Admin dan harus diverifikasi
  terhadap regulasi serta peruntukan yang berlaku.
- Notifikasi hasil lab dikirim ke warga pemilik sampel; potensi dampak
  hulu-hilir memberi peringatan kepada Admin dan Petugas. In-app selalu aktif;
  SMTP memakai `NOTIFICATION_SMTP_HOST`, `NOTIFICATION_SMTP_PORT`,
  `NOTIFICATION_SMTP_USERNAME`, `NOTIFICATION_SMTP_PASSWORD`, dan
  `NOTIFICATION_SMTP_FROM`. Set `NOTIFICATION_WEBHOOK_URL` untuk webhook umum,
  atau `NOTIFICATION_TELEGRAM_BOT_TOKEN` bersama `NOTIFICATION_TELEGRAM_CHAT_ID`
  untuk Telegram. Kanal eksternal yang belum dikonfigurasi dicatat sebagai
  `dry_run` tanpa koneksi jaringan.
- Peta publik memakai Leaflet/OpenStreetMap dengan marker kualitas air dan
  aliran jaringan sungai berarah; diagram topologi SVG tetap tersedia.
- Halaman publik dan Admin memperbarui status dan feed melalui SSE; antrean
  Petugas Lab juga live. Polling ringan menjadi fallback saat stream terputus.
- UI responsif tersedia untuk warga, petugas, admin, dan publik; visualisasi
  struktur data mengambil payload dari API role-aware.
- `/publik` menampilkan ringkasan terbatas data publik; `/styleguide` hanya
  tersedia bagi admin.

Lihat [docs/desain/design-system.md](./docs/desain/design-system.md) untuk
token visual, komponen, dan pedoman aksesibilitas.

## Sumber dan Kredit

- Geometri Kali Surabaya, Kali Jagir, dan Kali Mas diambil dari OpenStreetMap
  API/Overpass; jarak edge dihitung mengikuti urutan node way OSM. Arah way
  `waterway=river` mengikuti konvensi OSM dari hulu ke hilir
  ([dokumentasi OSM](https://wiki.openstreetmap.org/wiki/Tag:waterway%3Driver)).
  Kredit: **© OpenStreetMap contributors**. Data tersedia di bawah
  [ODbL 1.0](https://www.openstreetmap.org/copyright).
- Hierarki Provinsi Jawa Timur, kabupaten/kota, dan kecamatan bersumber dari
  [BPS WebGIS Kode Relasi Wilayah](https://sig.bps.go.id/kode-relasi), periode
  BPS 2024 dan Kemendagri 2025.
- Snapshot dan referensi sumber ada di `data/nyata/`. Titik geometri OSM bukan
  klaim lokasi bendung, intake PDAM, atau stasiun pantau. Titik yang belum
  terverifikasi dibiarkan `NULL` dan dicatat sebagai TODO. Hubungan ke kecamatan
  juga tidak diisi tanpa batas administratif resmi untuk spatial join.
- Belum ada hasil uji publikasi yang dimasukkan. Isi `data/nyata/hasil_uji.csv`
  hanya dari publikasi terverifikasi, lalu jalankan
  `python scripts/import_data_nyata.py --import-results`. Hasil publikasi
  disimpan tanpa vonis dari ambang contoh AquaTrace. Kekeruhan yang tidak
  dicantumkan publikasi boleh kosong dan tidak digunakan untuk menghitung IKA.
- Bootstrap produksi tidak mengisi sampel atau hasil uji. Data sintetis yang
  digunakan pengujian disimpan hanya di `tests/`.

## Kredit desain visual

Aturan visual proyek dicatat di
[docs/desain/AQUATRACE_PROMPT_DESAIN_META.md](./docs/desain/AQUATRACE_PROMPT_DESAIN_META.md);
implementasi dan rasio kontras ada di [docs/desain/design-system.md](./docs/desain/design-system.md).
Plus Jakarta Sans dimuat dari Google Fonts saat tersedia; JetBrains Mono v24 dan
Material Symbols Outlined v387 dihost lokal di `app/static/fonts/` untuk data
teknis dan dukungan offline. Lisensi OFL dan Apache-2.0
disertakan bersama aset. CSS dan JavaScript lokal menyediakan semua komponen;
Tailwind CDN tidak digunakan. `tailwind-config.js` menyimpan padanan token untuk
alat build Tailwind bila diperlukan, tetapi tidak dibutuhkan aplikasi runtime.
Tanpa internet, font/icon/font stack cadangan lokal/system tetap tersedia.

## Konfigurasi database

Contoh bentuk URL PostgreSQL (ganti placeholder dengan secret deployment):

```dotenv
DATABASE_URL=postgresql://USER:PASSWORD@NEON_POOLER_HOST:5432/DATABASE?sslmode=require
```

Contoh URL MySQL:

```dotenv
DATABASE_URL=mysql+pymysql://USER:PASSWORD@HOST:3306/DATABASE?charset=utf8mb4
```

`psycopg2-binary` dan `PyMySQL` disertakan sebagai driver. Buat database dan
akun secara manual; jangan gunakan kredensial contoh di lingkungan publik.

## Autentikasi dan multi-user

Pendaftaran publik membuat akun dengan role `warga`; akun admin bootstrap dibuat
dari environment dan akun staf dikelola admin. Kata sandi disimpan sebagai hash
Werkzeug, formulir POST dilindungi CSRF, dan akses role diperiksa di server.
Request mengambil data akun dari sesi dan database, bukan state antrean global
dalam memori. Operasi antrean lintas petugas harus dilakukan dalam transaksi
database dengan penguncian baris (`SELECT ... FOR UPDATE`) agar satu sampel
tidak diambil dua kali; SQLite menserialisasi penulisan dan PostgreSQL memakai
locking baris.

## Bootstrap akun admin dan parameter

`init_prod.py` membuat satu akun dengan role `admin` dari `ADMIN_EMAIL`,
`ADMIN_NAME`, dan `ADMIN_PASSWORD` di `.env`, lalu memastikan parameter master
untuk empat pengukuran laboratorium tersedia:

| Parameter | Batas minimum | Batas maksimum | Satuan |
|---|---:|---:|---|
| pH | 6.5 | 8.5 | — |
| Kekeruhan | — | 5.0 | NTU |
| TDS | — | 500 | mg/L |
| Sisa Klorin | 0.2 | 0.5 | mg/L |

Tabel di atas menunjukkan nilai fallback contoh dari `app/config/thresholds.py`;
konfigurasi diagnosis aktif di database menjadi sumber nilai jika tersedia.
Master parameter yang dibuat bootstrap mengikuti konfigurasi aktif tersebut.
Semua nilai berlabel **nilai contoh/belum diverifikasi**. Manusia wajib
memverifikasi setiap angka dan peruntukannya terhadap Permenkes No. 2 Tahun 2023
dan PP No. 22 Tahun 2021 sebelum penggunaan operasional. AquaTrace tidak
menyatakan angka contoh atau preset sebagai baku mutu resmi. Bootstrap tidak
membuat data laporan, sampel, atau hasil uji.

## Data dan batasan

Hanya geometri sungai dan hierarki administratif yang bersumber dari data nyata.
Bootstrap tidak mengisi pengukuran contoh. Data sintetis yang diperlukan untuk
pengujian hanya berada di `tests/`; data produksi harus berasal dari laporan,
petugas, atau impor publikasi. Parameter screening
tersedia di pengaturan Admin dan harus diverifikasi terhadap regulasi serta
peruntukan yang berlaku sebelum dipakai untuk keputusan. Nilai contoh
`app/config/thresholds.py` tetap menjadi fallback apabila belum ada konfigurasi
tersimpan.
Sistem ditujukan untuk screening, bukan pengganti pengujian laboratorium lengkap.
`app/config/thresholds.py` berisi nilai contoh untuk mendemonstrasikan cabang
pohon keputusan. Nilai tersebut bukan angka baku mutu resmi dan ditandai
`CONTOH, ISI DARI DOKUMEN RESMI`.

Untuk demo lokal opsional, jalankan `python -m tests.dev_demo_data`. Skrip hanya
membuat `instance/aquatrace-demo.sqlite`, menolak `APP_ENV=production`, menolak
`DATABASE_URL` non-SQLite atau yang menunjuk file yang sama, dan tidak membuat
akun. Semua sumber dan hasil ditandai `SIMULASI`; lokasi dibiarkan kosong.
Untuk membuka aplikasi dengan database demo, atur `DATABASE_URL` ke file itu
hanya pada lingkungan development. Jangan menjalankan database demo di produksi.

## Penggunaan AI

Implementasi awal dikerjakan dengan bantuan AI assistant menggunakan Copilot SDK
di VS Code. Peran AI adalah membantu membaca spesifikasi, menulis kode dan tes,
serta menjalankan validasi yang tercantum pada laporan pengerjaan. Kebijakan dan
pengungkapan penggunaan AI perlu dikonfirmasi kepada dosen pengampu.
