# Pengujian dan Benchmark

## Lingkungan dan hasil suite

Eksekusi aktual pada Windows, Python 3.12.5, pytest 8.2.2:

| Perintah | Hasil aktual | Status |
|---|---|---|
| `pytest` | 117 passed dalam 128,40 detik. Seluruh suite memakai fixture tes; database produksi tidak disentuh. | Lulus |
| `pytest tests/test_route_smoke.py` | 2 passed dalam 7,34 detik, termasuk rute kosong/data minimum dan alur warga sampai dashboard. | Lulus |
| `pytest tests/test_ui_smoke.py` | 5 passed dalam 9,11 detik, termasuk aset Leaflet lokal dan panel edukasi visualisasi. | Lulus |
| `rg -n -i "\bdeque\b|queue\.Queue|\bheapq\b|\bnetworkx\b|pop\(0\)" app` | Tidak ada kecocokan di `app/` (exit code 1 karena hasil kosong). | Bersih |
| `git diff --check` | Tidak ada masalah whitespace. | Lulus |

Suite lengkap juga menjalankan tes migrasi SQLite upgrade/downgrade,
perlindungan role, verifikasi sumber, transaksi antrean, struktur data manual,
serta render rute saat data kosong dan fixture minimal. Angka benchmark di bawah
berasal dari satu eksekusi nyata, bukan target performa atau jaminan produksi.

## Hasil fungsional

| No | Fitur/Struktur Data | Skenario | Input | Hasil Diharapkan | Hasil Aktual | Status |
|---:|---|---|---|---|---|---|
| 1 | Queue prioritas | Urutkan sampel prioritas lalu FIFO per lajur | Dua sampel prioritas dan dua reguler dengan waktu berbeda | Prioritas dilayani lebih dahulu; urutan FIFO terjaga | `test_queue_prioritizes_urgent_then_preserves_fifo` lulus; urutan ID sesuai antrian | Lulus |
| 2 | Klaim sampel konkuren | Dua worker mengambil dua sampel secara serentak | Dua worker, dua sampel menunggu, koneksi SQLite terpisah | Tidak ada ID sampel yang diberikan ke dua worker | `test_two_concurrent_workers_cannot_claim_same_sample` lulus; kedua ID unik dan seluruh sampel terambil | Lulus |
| 3 | Stack dan Undo | Simpan hasil, lalu urungkan aksi terbaru | Empat pengukuran valid dan aksi simpan | Jejak LIFO benar; Undo mengembalikan sampel ke antrean dan memulihkan status sumber | Tes diagnosis/Undo lulus; vonis dan status sebelum Undo dipulihkan | Lulus |
| 4 | Wizard diagnosis | Tolak input di luar rentang fisik, simpan pengukuran valid | pH 99 ditolak; pH 7, kekeruhan 1 NTU, TDS 100 mg/L, klorin 0,3 mg/L | Kesalahan ditampilkan; input valid disimpan dan PDF tersedia | `test_wizard_validates_inputs_and_saves_result` lulus; sampel selesai dengan vonis contoh `BERSIH`, PDF HTTP 200 | Lulus |
| 5 | Linked List riwayat | Cari, koreksi, hapus dan pulihkan hasil | ID hasil dalam riwayat fixture | Operasi menyasar ID benar; kronologi dan status sumber konsisten | Tes riwayat/koreksi/Undo lulus | Lulus |
| 6 | Tree dan rekursi | Hitung status sumber dalam hierarki wilayah | Pohon wilayah dan hasil fixture | Jumlah rekursif sama dengan akumulasi simpul sumber | `test_recursive_region_tree_counts_contaminated_sources_from_database` lulus | Lulus |
| 7 | Graph dan Dijkstra | Pilih rute hilir terpendek dan sumber bersih terjangkau | Graf fixture dengan beberapa jalur | Jarak minimum dan urutan hasil benar; tanpa jalur menghasilkan `None` | Tes jaringan lulus; rute contoh fixture mengikuti jarak 0,5/1,25/2,25 km | Lulus |
| 8 | Verifikasi publik | Bandingkan sumber menunggu, terverifikasi, dan ditolak | Tiga sumber dengan status berbeda | Hanya sumber terverifikasi muncul ke publik; aksi admin mengubah visibilitas | Tes publik, API, statistik dan POST verifikasi lulus | Lulus |
| 9 | Keadaan kosong dan role | Buka seluruh rute GET untuk anonim/warga/petugas/admin saat kosong dan berisi data minimal | Database fixture kosong lalu sumber, sampel, dan hasil minimum | Tidak ada HTTP 500; halaman jaringan tanpa jalur memberi petunjuk | Smoke test lulus untuk seluruh rute yang dipetakan aplikasi | Lulus |
| 10 | Alur end-to-end | Warga melapor, petugas memproses, riwayat dan dashboard menampilkan hasil | Pengukuran pH 7, NTU 1, TDS 100, klorin 0,3 | Sampel selesai, hasil terlihat pada riwayat warga/petugas dan dashboard admin | `test_end_to_end_citizen_report_lab_history_and_dashboards` lulus; hasil contoh `BERSIH` tampil dan status sampel `selesai` | Lulus |
| 11 | Panel “Lihat di balik layar” | Render visualisasi per role dan publik | Landing, publik, warga, petugas, admin, styleguide | Setiap visualisasi menampilkan metadata operasi/kompleksitas | `test_ui_smoke.py`: 5 passed; panel landing, publik, antrean/riwayat warga, diagnosis, jaringan, wilayah, dan styleguide terverifikasi | Lulus |
| 12 | Migrasi database | Upgrade/downgrade schema dan validasi data legacy | Database SQLite khusus tes | Revisi berjalan portabel dan data/foreign key tetap konsisten | Empat tes `test_migrations.py` lulus dalam suite lengkap | Lulus |

Nilai `BERSIH` pada fixture diagnosis hanya memeriksa alur pohon contoh AquaTrace,
bukan hasil pemantauan lapangan atau sertifikasi mutu.

## Kompleksitas

| Fitur/operasi | Kompleksitas waktu | Kompleksitas ruang | Catatan |
|---|---:|---:|---|
| Queue `enqueue` dan `dequeue` | O(1) | O(1) per elemen | Implementasi node berantai dengan pointer HEAD/TAIL |
| Tampilan Queue dan posisi sampel | O(n) | O(n) | Antrean dibangun dari hasil query database |
| Stack `push` dan `pop` | O(1) | O(1) per elemen | `to_list()` memerlukan O(n) |
| Linked List `insert_tail` | O(1) | O(1) | Pointer TAIL dipertahankan |
| Linked List `search`/`delete`/`traverse` | O(n) | O(1) tambahan; O(n) untuk hasil salinan | Riwayat tidak menggantikan database |
| Tree traversal/agregasi | O(n) | O(h) call stack | `h` adalah tinggi pohon |
| Decision Tree | O(h) | O(h) | Hanya cabang pada jalur keputusan yang dievaluasi |
| Graph BFS/DFS | O(V+E) | O(V) | DFS rekursif tersedia; tidak dipanggil fitur produksi yang diaudit |
| Graph Dijkstra | O((V+E) log V) | O(V+E) | Memakai MinHeap manual |

`n` adalah jumlah elemen, `h` tinggi pohon, `V` jumlah node, dan `E` jumlah edge.

## Benchmark aktual

Perintah `python benchmarks/benchmark.py`, Python 3.12.5 di Windows. Median dari
tiga pengulangan per pengukuran:

### Queue, 30.000 enqueue + 30.000 dequeue

| Implementasi | Waktu median |
|---|---:|
| Queue manual berantai AquaTrace | 34,947 ms |
| `list.append` + `list.pop(0)` sebagai baseline pembanding | 110,168 ms |

`list.pop(0)` hanya digunakan di `benchmarks/benchmark.py`, bukan kode aplikasi.
Angka di atas membandingkan implementasi pada mesin dan kondisi eksekusi ini;
angka tidak mewakili beban produksi.

### Graph

Waktu konstruksi graf tidak termasuk pengukuran; graf benchmark berbentuk pohon
biner berarah dengan `n-1` edge. DFS dan Dijkstra masing-masing diukur terpisah.

| Node | Edge | DFS (ms) | Dijkstra (ms) |
|---:|---:|---:|---:|
| 100 | 99 | 0,052 | 0,813 |
| 1.000 | 999 | 0,499 | 9,517 |
| 5.000 | 4.999 | 3,436 | 75,932 |

Graf sintetis ini dibuat hanya di skrip benchmark untuk pengukuran algoritme,
bukan generator atau fixture produksi. Rincian CPU/RAM tidak direkam; waktu
bersifat mesin-spesifik dan dapat berubah antareksekusi.
