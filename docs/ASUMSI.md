# Asumsi dan Keputusan

Dokumen ini mencatat keputusan yang diperlukan karena workspace awal tidak
menyediakan implementasi atau data proyek.

## Status produksi (Tahap 1)

- Bootstrap produksi menggunakan `init_prod.py` dan nilai `ADMIN_EMAIL`,
  `ADMIN_NAME`, `ADMIN_PASSWORD` dari `.env`; skrip ini hanya membuat akun admin
  dan parameter master, tanpa membuat laporan, sampel, hasil uji, atau bacaan.
- Akun serta data sintetis yang masih diperlukan untuk tes berada di
  `tests/factories.py`; tidak digunakan oleh jalur startup atau deployment.
- Fitur perangkat dan telemetri IoT tidak aktif pada aplikasi web produksi.
  Tabel legacy dipertahankan agar riwayat database lama tidak terhapus; endpoint,
  service, halaman, dan navigasinya tidak tersedia.
- Jalankan migrasi Alembic sebelum bootstrap atau impor data produksi.

## Fase 0

- Workspace `D:\web\AquaTrace` kosong dan belum memiliki repositori Git. Repositori
  lokal diinisialisasi agar perubahan dapat dipisah sesuai fase.
- Python 3.12.5, `pip`, `pytest`, dan SQLite tersedia. Perintah `mysql` tidak
  ditemukan, sehingga pengembangan dan pengujian memakai SQLite. MySQL tetap
  menjadi opsi produksi melalui URL database di `.env`.
- File referensi `docs/desain/referensi/index.html` tidak tersedia di workspace.
  Tidak ada tata letak spesifik yang diasumsikan dari referensi yang tidak ada.
- `AQUATRACE_PRD_AGENT (1).md` dan `AQUATRACE_PROMPT_DESAIN_META.md` yang diberikan
  pengguna menjadi sumber kebutuhan. Prompt Meta mengatur visual bila fase UI
  dikerjakan; PRD mengatur fitur, data, database, dan IoT.
- Ambang baku mutu resmi tidak akan diisi tanpa verifikasi manusia terhadap
  dokumen regulasi. Fase 0–3 tidak menetapkan ambang.

## Fase 1–3

- Diagnosis membaca konfigurasi terakhir di `diagnosis_threshold_configs`; bila
  belum ada, `app/config/thresholds.py` menjadi fallback contoh. Bootstrap dan
  katalog `water_quality_parameters` menyinkronkan nilai yang sama dengan
  konfigurasi aktif. Preset yang dipilih admin menjadi versi database tersendiri;
  seluruh preset tetap perlu diverifikasi manusia dan bukan klaim baku mutu resmi.
- Laporan sumber baru dicek duplikatnya hanya di wilayah yang sama. Nama
  dibandingkan setelah whitespace berulang diringkas dan `casefold()` diterapkan;
  lokasi dibandingkan hanya bila kedua sumber memiliki koordinat, jenis sumber
  sama, dan jarak Haversine manual tidak lebih dari 50 meter. Perhitungan
  menggunakan radius bumi 6.371.000 meter.
- Sumber yang sudah ada saat migrasi dianggap terverifikasi agar visibilitas
  lama tetap tersedia; sumber selain laporan warga juga memakai default
  terverifikasi. Sumber yang dilaporkan warga berstatus menunggu dan sampelnya
  tetap langsung masuk antrean. Sumber berstatus menunggu/ditolak tidak tampil
  kepada publik; pemilik dan Admin dapat melihatnya, sedangkan Petugas melihat
  sumber yang terkait pekerjaan operasional. Pencarian publik, graf, dampak,
  sumber terdekat, analitik publik, serta hitungan sumber/wilayah hanya memakai
  sumber terverifikasi.
- Primary key dibuat integer auto-increment untuk kemudahan relasi, sementara
  tipe boolean dan timestamp dimodelkan secara portabel melalui SQLAlchemy.
- SQLite in-memory/file digunakan untuk tes; SQLite foreign key diaktifkan per
  koneksi. MySQL memakai driver PyMySQL dan mendukung transaksi SQLAlchemy.
- Tes autentikasi dan API memakai kredensial fixture di bawah `tests/`; tidak
  ada akun atau API key uji yang digunakan pada produksi.
- `Stack.pop()` dan `Stack.peek()` melempar `IndexError` saat kosong; operasi
  baca/hapus Queue dan Linked List mengembalikan `None` jika tidak ada elemen.
- `PriorityAwareQueue` menjaga FIFO pada tiap lajur dan selalu mengeluarkan
  antrean prioritas sebelum antrean reguler.
- Graph adalah berarah; bobot edge wajib positif dan berhingga. Edge ganda
  dengan arah sama serta edge ke diri sendiri ditolak.
- Node keputusan memakai kondisi biner `feature/operator/threshold` dengan dua
  cabang dan daun yang memiliki vonis. Evaluasi mengembalikan jejak kondisi;
  konfigurasi ambang untuk produk akan ditambahkan pada fase diagnosis.

## Fase 4

- SQLite tidak menyediakan `SELECT FOR UPDATE`. Klaim sampel menggunakan satu
  pernyataan `UPDATE ... WHERE id = (SELECT ... ORDER BY ... LIMIT 1) AND
  status='menunggu' RETURNING id`; pemilihan dan perubahan status terjadi atomik
  di satu statement. Penulis SQLite diserialisasi dan `busy_timeout=5000`
  memberi waktu menunggu lock. Predicate status mencegah klaim ulang. Tes
  paralel memakai koneksi/thread terpisah untuk memastikan dua petugas tidak
  menerima ID yang sama.
- Pada MySQL, baris kandidat dikunci memakai `SELECT ... FOR UPDATE`, lalu
  statusnya diubah dan transaksi di-commit.
- Struktur antrean dibangun ulang dari database per request; instance Queue
  bukan sumber kebenaran. Role admin dapat membuka endpoint operasional petugas.

## Fase 5

- `app/config/thresholds.py` memuat nilai demonstrasi saja dan menandainya
  `CONTOH, ISI DARI DOKUMEN RESMI`. Nilai ini bukan hasil verifikasi regulasi;
  `REGULATION_SOURCE` sengaja kosong dan UI memberi label nilai contoh.
- Pohon screening contoh menggolongkan pH di luar rentang contoh sebagai
  `TIDAK_LAYAK`; kekeruhan atau TDS di atas contoh sebagai `WASPADA`; nilai
  lainnya sebagai `BERSIH`. Ini hanya contoh alur keputusan, bukan keputusan
  kepatuhan terhadap baku mutu resmi.
- Rentang fisik untuk validasi masukan pH, kekeruhan, dan TDS mengikuti batas
  validasi simulasi PRD dan tidak dipakai sebagai ambang kelayakan.
- Pengukuran wizard disimpan sementara di sesi, lalu seluruh hasil, perubahan
  status sampel/sumber, dan aksi undo dipersistenkan dalam satu transaksi DB.
- Penyimpanan hasil memakai conditional update pada sampel `diproses` di SQLite
  dan `SELECT FOR UPDATE` di MySQL. Unique constraint satu hasil per sampel
  menjadi perlindungan tambahan; undo menghapus hasil itu sebelum sampel
  dikembalikan ke antrean.

## Fase 6

- Riwayat ditampilkan dari hasil uji pada database dalam urutan waktu naik dan
  dimuat ke `LinkedList` per request; database tetap menjadi sumber kebenaran.
- Daftar hasil dan telaah internal disimpan di `test_results`. Hanya Admin atau
  Petugas Lab selain penguji yang dapat menelaah; status telaah bukan sertifikasi.
  Koreksi mengatur ulang status telaah menjadi menunggu.
- Aktivitas pengajuan, mulai pemeriksaan, simpan/koreksi/hapus hasil, telaah, dan
  Undo dicatat pada `lab_activity_logs` dalam transaksi yang sama dengan
  perubahannya. Catatan ini tidak dihapus saat aksi Undo dipakai.
- Koreksi nilai menjalankan ulang pohon keputusan contoh dan memperbarui vonis
  serta jejak, tanpa mengubah tanggal uji. Penghapusan hasil mengembalikan
  sampel ke `menunggu`; status sumber lab dihitung ulang dari hasil terbaru,
  atau `belum_diuji` bila tidak ada yang tersisa.
- Riwayat sumber terverifikasi menampilkan hasil yang sudah ditelaah atau tidak
  memerlukan telaah; pemilik pengajuan juga dapat melihat hasil miliknya yang
  masih menunggu telaah. Identitas dan kontak warga lain tidak ditampilkan.
- Dashboard wilayah menyimpan hitungan sumber tercemar langsung pada simpul
  pohon; hitungan dikalkulasi rekursif dari `water_sources.status_terakhir`,
  berdasarkan hasil diagnosis laboratorium.

## Fase 7

- Jaringan selalu dibangun ulang dari `water_sources` dan `river_edges` pada
  request; tidak ada cache graph yang dapat menjadi stale.
- Dampak hilir adalah semua node yang dapat dicapai melalui edge berarah, lalu
  diurutkan menurut jarak km terpendek hasil Dijkstra; rute terpilih ditampilkan
  bersama jarak.
- Pencarian sumber terdekat hanya mempertimbangkan sumber yang status hasil
  lab-nya `BERSIH` dan harus memiliki jalur berarah dari
  sumber asal. Jika tidak ada jalur, hasilnya kosong dengan pesan.
- Edge adalah berarah hulu-ke-hilir, jarak finite dan positif, tidak boleh
  menuju diri sendiri atau mengulang pasangan terarah yang sama. Validasi ada
  di service dan constraint database.

## Fase 7B — IoT legacy dinonaktifkan

- Jalur perangkat dan telemetri tidak menjadi fitur aplikasi web produksi.
  Blueprint, endpoint ingest/stream, service pemrosesan, halaman, dan tautan
  navigasinya dihapus atau tidak didaftarkan.
- Tabel legacy dan revisi migrasi terdahulu dipertahankan untuk menghindari
  penghapusan riwayat deployment. Data `iot` lama tidak masuk ke antrean sampel
  atau alur diagnosis yang aktif.

## Fase 8

- API visualisasi menggunakan envelope `{data, last_operation, complexity}` dan
  menyusun payload dari struktur data manual serta database, bukan array contoh.
- Endpoint staf dibatasi `@role_required` sesuai data dan fungsi; endpoint data
  publik terpisah hanya mengembalikan informasi sumber/jaringan yang memang
  tampil di halaman publik, tanpa data pengaju/penguji.
- Warga hanya menerima item antrean sampel miliknya; posisi dihitung dari data
  antrean berdasarkan prioritas/FIFO. Endpoint stack/decision tree dibatasi ke
  petugas/admin dan tree wilayah hanya admin.
- Laporan warga membuat sumber dan sampel antrean dalam satu transaksi. Sampel
  legacy ber-asal `iot` dikecualikan dari antrean dan statistik operasional.

## Fase 9

- Halaman `/publik` dan endpoint `/api/public/...` hanya menampilkan ringkasan
  sumber dan jaringan yang tersedia; identitas pengguna tidak ikut ditampilkan.
  Statistik halaman dihitung dari baris sumber yang ada.
- `/styleguide` hanya dapat diakses role `admin`, agar seluruh contoh visual
  memakai endpoint API yang memang mensyaratkan role staf/admin.
- Visualisasi utama dirender dari envelope API. Nilai status/hasil yang sudah
  menjadi bagian alur kerja tetap dapat ditampilkan server-side sebagai teks;
  mode tanpa JavaScript pada dashboard wilayah juga memiliki fallback berbasis
  data database.
- Visualisasi operasional hanya menampilkan struktur dan data web yang aktif;
  tidak ada feed atau grafik telemetri.
- Versi awal memakai font/icon/CDN eksternal; detail itu sudah digantikan oleh
  keputusan re-skin Fase 9 di bawah.

## Re-skin Fase 9

- Brief desain disimpan persis pada `docs/desain/AQUATRACE_PROMPT_DESAIN_META.md`.
  Pengguna secara eksplisit membatalkan pemakaian `docs/desain/referensi/index.html`;
  karena itu layout tidak disalin dari referensi tersebut.
- Tailwind CDN dihapus karena UI tidak memakai utility hasil kompilasi. CSS
  lokal menjadi runtime styling; `tailwind-config.js` adalah peta token lengkap
  untuk proses build Tailwind di masa mendatang, bukan ketergantungan runtime.
- Font Montserrat v31, JetBrains Mono v24, Material Symbols Outlined v387
  disimpan lokal bersama lisensinya agar tipografi/ikon tersedia tanpa internet.
  Font memiliki fallback system; tidak ada font proprietary Optimistic VF.
- `requirements.txt` dipasang dan dites di `.venv` yang baru. Semua versi
  dependensi dipin ke versi yang terpasang dan lolos `pytest`.
- Palet status tetap menggunakan success/warning/critical sesuai brief;
  teks pada badge hijau/amber memakai ink-deep, teks critical memakai putih,
  dan warna stone/primary-soft dibatasi ke penggunaan non-teks yang memenuhi
  kontras non-text.

## Fase D — data nyata

- Overpass mengembalikan 51 fitur. Waterway bernama yang ditemukan adalah Kali
  Surabaya (6 way), Kali Jagir (3 way), dan Kali Mas (4 way). Kali Wonokromo,
  Kalimas (ejaan persis), Kali Tengah, Kali Marmoyo, serta Bendung Mlirip dan
  Bendung Jagir tidak terverifikasi sebagai fitur yang diminta. Objek bernama
  seperti Canggu, Perning, Jrebeng, Cangkir, Bambe, Karangpilang, Sepanjang,
  Gunungsari, dan Ngagel ada di OSM, tetapi tidak membuktikan titik pantau,
  intake, bendung, atau posisi pada alur; koordinat titik samplingnya tetap
  `NULL`.
- Graf hanya memakai simpul geometri OSM: simpul di sisi Mlirip, simpang
  Kali Surabaya/Jagir, simpul Kali Jagir di Ngagel, dan ujung way Kali Mas.
  Label secara eksplisit menyebut bahwa ini simpul alur, bukan bendung/intake.
  Rantai way tersambung berdasarkan ID node OSM, dan jarak merupakan jumlah
  jarak great-circle pada koordinat geometri OSM, dibulatkan 3 desimal: Mlirip
  ke simpang Jagir 42.255 km, simpang ke Ngagel 0.404 km, dan cabang Kali Mas
  sampai node OSM 320089529 sejauh 4.717 km.
- Arah edge mengikuti urutan node way `waterway=river`, yang menurut dokumentasi
  OSM menggambar river ke arah hilir. Ini verifikasi berdasarkan konvensi
  pemetaan OSM, bukan survei hidrologi lapangan. OSM Way Kali Mas 24400892
  ditemukan tetapi tidak berbagi node dengan rantai yang dipakai, sehingga
  disimpan pada catatan TODO dan tidak disambungkan ke graf.
- File `data/nyata/osm_overpass.json` mempertahankan hasil query dan atribusi
  `© OpenStreetMap contributors`; `osm_river_geometry.json` mencatat way/node,
  referensi, metode jarak, simpul yang dipakai, edge, serta target yang belum
  terverifikasi. Dataset OSM digunakan sesuai ODbL 1.0.
- Data wilayah snapshot bersumber dari BPS WebGIS Kode Relasi Wilayah, kode
  administrasi Kemendagri periode 2025 dan periode BPS 2024. Cakupan snapshot
  meliputi Provinsi Jawa Timur dan Kabupaten Gresik, Sidoarjo, Mojokerto serta
  Kota Surabaya beserta kecamatan; nama dan kode diambil dari endpoint resmi.
  Batas poligon kecamatan tidak diunduh/di-overlay dengan titik OSM, sehingga
  `region_code`/`region_id` untuk simpul OSM tetap `NULL` dan tidak ditebak.
- Fixture sampel dan hasil uji sintetis hanya digunakan pada tes. Bootstrap
  produksi tidak membuat data tersebut. Snapshot wilayah
  nyata dan titik OSM tetap melalui atribusi dan tidak menerima pengukuran
  buatan.
  Tidak ada hasil publikasi yang dibuat. `hasil_uji.csv` hanya berisi header;
  impor publikasi menyimpan vonis `NULL` dan tidak menjalankan ambang contoh.
- Data TDS dari sumber yang melaporkan ppm diperlakukan sebagai mg/L dengan
  asumsi ppm ~ mg/L untuk larutan air encer; ini konversi kerja, bukan klaim
  bahwa semua publikasi menggunakan satuan atau metode yang sama.
- Kekeruhan dapat tidak dicantumkan publikasi; pada hasil publikasi nilainya
  disimpan sebagai `NULL`, tidak diberi vonis, dan hasil tanpa kekeruhan tidak
  dihitung dalam ringkasan IKA. Baris lama yang mengklaim hasil Kali Surabaya
  2026 tanpa referensi publikasi terverifikasi dihapus dari CSV.
- Kandidat publikasi Kali Surabaya di Jl. Jambangan Kebonsari (12 Maret 2023,
  pH 7,2, TDS 294) dengan referensi proyek Brantasae Universitas Brawijaya
  (`https://brantasae.ub.ac.id/projects/360/detail`) belum dimasukkan ke CSV.
  Manusia perlu memeriksa ulang halaman sumber, satuan/metode, dan kecocokan
  lokasi sebelum impor; nilai kekeruhan tidak diberikan dan harus tetap NULL.
- Rute pada fitur lacak dampak dan sumber bersih terdekat hanya mengikuti edge
  berarah yang tercatat dan sumber terverifikasi. Tidak ditemukannya jalur berarti
  jaringan aplikasi belum menghubungkan sumber-sumber tersebut; itu bukan bukti
  bahwa tidak ada hubungan hidrologis di lapangan.
- Migrasi menambah kolom provenance secara aditif. SQLite mematikan pemeriksaan
  FK pada koneksi migrasi sebelum transaksi, merekonstruksi tabel hanya untuk
  mengubah check constraint/nullability yang tidak dapat diubah langsung,
  menjalankan `foreign_key_check` sebelum commit, lalu mengaktifkan FK kembali.
  MySQL mengubah nullability/check melalui `ALTER TABLE`.
- Hasil publikasi ditampilkan read-only pada riwayat agar tidak bisa dikoreksi
  atau diklasifikasikan dengan pohon ambang contoh. Pembaruan data harus berasal
  dari publikasi sumber, bukan diagnosis AquaTrace.

## Fase 7 — dokumentasi dan benchmark

- Benchmark Queue memakai 30.000 enqueue dan 30.000 dequeue; pembanding
  `list.pop(0)` hanya ada di `benchmarks/benchmark.py` untuk mengukur baseline,
  tidak dipakai oleh aplikasi. Benchmark Graph memakai graf pohon biner berarah
  sintetis agar DFS mencapai semua node pada ukuran 100/1.000/5.000 tanpa
  membangun rantai rekursi yang terlalu dalam. Graf sintetis hanya dibuat oleh
  skrip benchmark.
- Hasil benchmark adalah median tiga pengulangan pada mesin pengembangan
  Windows; spesifikasi CPU/RAM tidak direkam dan angka tidak dianggap jaminan
  performa produksi.
- Panel “Lihat di balik layar” ditampilkan pada seluruh visualisasi API,
  termasuk pratinjau graph landing, agar metadata operasi/kompleksitas tersedia
  pada setiap halaman visual.
- Leaflet pada halaman publik disajikan dari aset lokal
  `app/static/vendor/leaflet/`. Ekspektasi smoke test diperbarui agar memeriksa
  aset lokal yang benar-benar dirender, bukan URL CDN yang tidak dipakai
  aplikasi.
- Benchmark, audit struktur data, dan dokumen demo/artikel tidak membuat data
  hasil uji atau koordinat pantau. Graf benchmark sintetis tidak digunakan
  aplikasi produksi.

## Fase 10 — fitur warga

- Peta Warga menggunakan koordinat sumber yang tersimpan. Marker hanya dibuat
  untuk koordinat valid; sumber tanpa koordinat tetap muncul di daftar. Warga
  hanya dapat mencari sumber terverifikasi dan sumber yang dibuat oleh akun
  sendiri. Jarak dihitung di browser sebagai jarak garis lurus setelah izin
  geolokasi diberikan, bukan sebagai jarak perjalanan.
- Tile peta menggunakan OpenStreetMap melalui jaringan. Jika tile tidak
  tersedia, pencarian dan daftar sumber tetap dapat dipakai. Kebijakan umur
  kedaluwarsa hasil belum dikonfigurasi, sehingga aplikasi menampilkan tanggal
  pemeriksaan tanpa mengarang status kedaluwarsa.
- Status sampel tetap memakai workflow backend `menunggu`, `diproses`, dan
  `selesai`; timeline berasal dari `lab_activity_logs`. Daftar, detail, polling,
  dan laporan PDF warga membatasi sampel ke pemiliknya. Kunci unik nullable
  mencegah pengiriman ulang formulir yang sama, dan pengajuan aktif ganda untuk
  sumber milik pemohon diarahkan ke pengajuan yang sedang berjalan.
- Warga dapat melihat hasil milik sendiri, termasuk hasil yang masih menunggu
  telaah dengan label sementara. Pada sumber terverifikasi, hasil publik hanya
  tersedia setelah telaah internal selesai atau ketika tidak memerlukan telaah.
  Informasi telaah tidak mengubah status verifikasi sumber.
- Hasil pemeriksaan menyimpan referensi konfigurasi ambang yang digunakan.
  Hasil lama tanpa referensi tersebut tidak dibandingkan dengan konfigurasi
  terbaru. Pembanding hanya ditampilkan bila hasil memiliki catatan basis
  preset; nilai itu tetap disebut screening dan bukan klaim baku mutu resmi.
  Suhu belum menjadi parameter pada model hasil saat ini.
