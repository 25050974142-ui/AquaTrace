
# AquaTrace

AquaTrace adalah aplikasi web untuk pelaporan sumber, antrean dan diagnosis
sampel laboratorium, riwayat uji, serta pelacakan jaringan air. Bootstrap
produksi hanya membuat akun admin dari environment dan master parameter; tidak
membuat laporan, sampel, atau hasil uji.

## Masalah
Kualitas air bersih sulit dipantau warga secara cepat dan transparan. Hasil uji laboratorium tersebar, tidak ada satu tempat untuk melihat status kelayakan sumber air di sekitar, dan pencemaran di hulu sulit dilacak dampaknya ke hilir.

## Tujuan
Menyediakan aplikasi web yang membantu warga melaporkan sumber air, mengajukan sampel uji, melihat antrean dan status kelayakan, serta melacak jaringan hulu-hilir berdasarkan ambang baku mutu Permenkes No. 2 Tahun 2023, untuk mendukung SDG 6 (Air Bersih dan Sanitasi Layak).

## Solusi
AquaTrace — aplikasi web multi-user (warga, petugas lab, admin) dengan diagnosis otomatis berdasarkan pH, kekeruhan, dan TDS, antrean sampel, riwayat uji, dan peta jaringan hulu-hilir. Enam struktur data (Stack, Queue, Linked List, Rekursi, Tree, Graph) diimplementasikan dari nol untuk operasi-operasi inti aplikasi.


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
- Ruang kerja Petugas Lab menyediakan ringkasan progres 7 hari, pemeriksaan
  aktif, antrean yang dapat dicari tanpa mengubah urutan prioritas/FIFO, daftar
  hasil dengan filter, serta riwayat aktivitas permanen yang terpisah dari Undo.
- Hasil pemeriksaan dapat ditelaah Admin atau Petugas Lab lain selain pemeriksa.
  Status telaah adalah review internal AquaTrace, bukan sertifikasi atau klaim
  kepatuhan terhadap standar kualitas air; koreksi hasil mengembalikannya ke
  status menunggu telaah.
- Petugas Lab dan Admin dapat membuka simulasi IoT manual untuk mencoba alur
  pembacaan. Ini dry-run yang tidak menulis data; ingest perangkat nyata belum
  aktif, dan skema sensor saat ini tidak mencakup suhu.
- Admin dapat melihat hitungan tercemar per wilayah dan mengelola edge jaringan.
- Dashboard admin merangkum pengguna, wilayah, sumber, sampel, pemeriksaan selesai,
  dan notifikasi belum dibaca; pemantauan sumber menampilkan status verifikasi,
  asal data, koordinat yang belum lengkap, dan status perangkat dari waktu ingest.
  Ingest IoT perangkat nyata belum aktif.
- Admin dapat memeriksa audit perubahan pengguna, wilayah, sumber, dan konfigurasi,
  termasuk nilai sebelum/sesudah; aktivitas laboratorium dan catatan keamanan IoT
  juga tersedia di riwayat audit.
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
- Notifikasi sampel baru dan hasil yang menunggu telaah dikirim kepada Admin dan
  Petugas; hasil lab dikirim ke warga pemilik sampel; permintaan pemeriksaan
  ulang dan potensi dampak hulu-hilir juga memberi peringatan. In-app selalu aktif;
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

## Penjelasan Struktur Data

Implementasi struktur data manual berada di `app/ds/`. Struktur ini dipakai
untuk menjelaskan operasi yang terlihat pada fitur dan panel “Lihat di balik
layar”; database tetap menjadi sumber kebenaran. Objek struktur data operasional
dibangun ulang dari database atau sesi per request.

| Struktur | Fungsi dan operasi | Lokasi dan fitur pemakai | Alasan, kelebihan, dan keterbatasan |
|---|---|---|---|
| Queue | `enqueue`, `dequeue`, `peek`; `PriorityAwareQueue` punya lajur prioritas dan reguler, FIFO pada tiap lajur. | `app/ds/queue.py`; antrean petugas, posisi sampel warga, API antrean. Pemanggil: `app/services/antrean.py`. | Operasi ujung antrean O(1) dan urutan mudah dijelaskan. Queue dibangun dari database; klaim lintas petugas tetap dilakukan atomik di SQL, bukan oleh objek Queue di memori. |
| Stack | `push`, `pop`, `peek`, `to_list` dengan urutan LIFO. | `app/ds/stack.py`; tombol Kembali pada wizard diagnosis dan tampilan urutan aksi Undo. Pemanggil: `app/services/diagnosis.py` dan `app/services/undo.py`. | Push/pop O(1), sesuai jejak langkah yang kembali dari langkah terbaru. Aksi Undo disimpan di database; pemulihan aktual dijalankan transaksional dari catatan aksi. |
| Linked List | Singly linked list dengan HEAD/TAIL; tambah di ekor, telusuri, cari, hapus. | `app/ds/linked_list.py`; riwayat uji warga/petugas dan API. Pemanggil: `app/services/riwayat.py`. | Tambah di ekor O(1); pencarian/penghapusan berdasarkan ID O(n). Cocok sebagai representasi edukatif riwayat per request, tetapi bukan pengganti query/index database. |
| Tree | Pohon umum untuk hierarki wilayah dan pohon keputusan diagnosis. | `app/ds/tree.py`; dashboard wilayah, filter cakupan wilayah, evaluasi screening. Pemanggil: `app/services/wilayah.py` dan `app/services/diagnosis.py`. | Hubungan parent-child dan evaluasi cabang tampak jelas. Traversal/agregasi wilayah O(n); rekursi memakai call stack sesuai tinggi pohon. |
| Graph | Adjacency list berarah berbobot; BFS untuk node yang dapat dicapai, Dijkstra memakai MinHeap manual untuk jarak/rute terpendek. | `app/ds/graph.py`; jaringan admin, lacak dampak petugas, sumber bersih terdekat warga, jaringan publik. Pemanggil: `app/services/jaringan.py`. | Memodelkan edge yang tercatat dan menghitung rute. Hasil hanya mengikuti jaringan dalam database, bukan bukti hubungan hidrologis di lapangan. `Graph.dfs()` diuji/di-benchmark, tetapi tidak dipakai rute produksi yang diaudit. |
| Rekursi | Memanggil traversal subtree dan evaluasi cabang dari simpul anak. | `app/ds/tree.py`; total status sumber di dashboard dan evaluasi pohon keputusan. | Implementasi mengikuti bentuk pohon dan kompleksitas waktu O(n) untuk traversal atau O(h) untuk keputusan. Kedalaman pohon yang sangat besar berisiko mencapai batas rekursi Python. |

Kompleksitas dan hasil benchmark yang benar-benar dijalankan tersedia di
[docs/audit.md](./docs/audit.md) dan [docs/pengujian.md](./docs/pengujian.md).

## Diagram ER

Diagram menggambarkan relasi data inti. Tabel legacy IoT dipertahankan untuk
kompatibilitas; halaman simulasi IoT adalah dry-run manual, sedangkan ingest
perangkat nyata belum aktif.

```mermaid
erDiagram
    USERS o|--o{ WATER_SOURCES : creates
    REGIONS o|--o{ REGIONS : parent_of
    REGIONS o|--o{ WATER_SOURCES : contains
    USERS o|--o{ SAMPLES : submits
    WATER_SOURCES ||--o{ SAMPLES : receives
    SAMPLES o|--o| TEST_RESULTS : may_have_result
    WATER_SOURCES ||--o{ TEST_RESULTS : measured_at
    USERS o|--o{ TEST_RESULTS : tests
    USERS o|--o{ TEST_RESULTS : reviews
    USERS ||--o{ ENTRY_ACTIONS : records
    USERS o|--o{ LAB_ACTIVITY_LOGS : acts
    SAMPLES o|--o{ LAB_ACTIVITY_LOGS : tracks
    TEST_RESULTS o|--o{ LAB_ACTIVITY_LOGS : references
    WATER_SOURCES ||--o{ RIVER_EDGES : edge_from
    WATER_SOURCES ||--o{ RIVER_EDGES : edge_to
```

`TEST_RESULTS.sample_id` dapat kosong untuk hasil publikasi dan memiliki
constraint unik bila merujuk sampel. `REGIONS.parent_id` membentuk hierarki
mandiri. Setiap `RIVER_EDGES` menghubungkan dua sumber melalui kolom arah asal
dan tujuan.

## Fitur per Role

| Role | Fitur utama |
|---|---|
| Publik/anonim | Melihat ringkasan, pencarian, peta dan jaringan sumber terverifikasi; data identitas warga tidak ditampilkan. |
| Warga | Melaporkan sumber dan mengajukan sampel, melihat status verifikasi sumber miliknya, antrean/status sampel, hasil dan riwayat, mencari sumber terdekat, serta mengelola profil. |
| Petugas laboratorium | Mengelola antrean prioritas/FIFO, melanjutkan pemeriksaan aktif, mengisi wizard pengukuran, menelaah hasil rekan, melihat riwayat aktivitas/hasil, memakai Undo, menjalankan simulasi IoT manual, dan melacak dampak pada jaringan tercatat. |
| Admin | Mengelola pengguna/wilayah/sumber, memverifikasi atau menolak laporan, mengatur parameter diagnosis, mengelola edge jaringan, melihat analitik dan ekspor, serta menggunakan fitur kerja petugas. |

Hak akses diperiksa server-side; tombol atau navigasi yang disembunyikan di UI
bukan pengganti pemeriksaan role pada endpoint.

## Hal yang Perlu Diisi Manusia

- Verifikasi dan tetapkan ambang/peruntukan resmi dari dokumen yang berlaku,
  termasuk Permenkes No. 2 Tahun 2023 dan PP No. 22 Tahun 2021. Semua nilai
  bawaan tetap berlabel **nilai contoh/belum diverifikasi**.
- Tambahkan daftar pustaka dan pastikan semua sumber data/publikasi, metode,
  satuan, lokasi, serta tanggal pengukuran telah diperiksa.
- Tentukan jurnal target, pedoman penulis, dan template artikel; jangan mengisi
  klaim bibliografis sebelum diverifikasi.
- Konfirmasi kebijakan penggunaan AI dan bentuk pengungkapan kepada dosen atau
  institusi.
- Rekam dan tinjau video demo; naskah awal ada di
  [docs/naskah-demo.md](./docs/naskah-demo.md).
- Isi nama anggota, pembagian peran, dan pembicara pada dokumen/demo.
- Periksa ulang kandidat data Kali Surabaya yang dicatat di
  [docs/ASUMSI.md](./docs/ASUMSI.md); kandidat tersebut belum diimpor dan bukan
  hasil uji terverifikasi.

  Dokumen implementasi dan penilaian: [audit struktur data](./docs/audit.md),
  [pengujian dan benchmark aktual](./docs/pengujian.md),
  [panduan memahami](./docs/PANDUAN-MEMAHAMI.md),
  [naskah demo](./docs/naskah-demo.md), dan
  [draf artikel](./docs/draf-artikel.md).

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
| Kekeruhan | — | 3.0 | NTU |
| TDS | — | 300 | mg/L |
| Sisa Klorin | 0.2 | 0.5 | mg/L |

Tabel di atas menunjukkan nilai fallback contoh dari `app/config/thresholds.py`;
konfigurasi diagnosis aktif di database menjadi sumber nilai jika tersedia.
`flask --app wsgi:app sync-thresholds` menyelaraskan konfigurasi aktif dengan
nilai pada `app/config/thresholds.py`; setiap nilai yang berubah ditambahkan
sebagai versi baru agar hasil lama tetap merujuk ke ambang yang dipakai saat
pemeriksaan. Perintah ini dijalankan juga saat bootstrap database kosong.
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
