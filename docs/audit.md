# Audit Struktur Data AquaTrace

Audit ini mencatat struktur data manual yang benar-benar dipakai fitur aplikasi,
bukan hanya kelas yang tersedia. Baris dan lokasi mengacu pada workspace saat
Fase 7 didokumentasikan.

| Struktur | Fitur nyata dan pemanggil | Berkas implementasi | Operasi yang dipakai |
|---|---|---|---|
| Queue | Antrean sampel laboratorium dan visualisasi posisi. `build_sample_queue()` membuat antrean dari baris database; halaman petugas memanggilnya di `app/routes/petugas.py:26`, dan API antrean di `app/routes/api.py:149`. | `app/ds/queue.py:12` | `enqueue`, `dequeue`, `display`, `size`. Dua lajur mempertahankan FIFO; lajur prioritas diambil lebih dulu. |
| Stack | Jejak pengukuran wizard dipakai saat petugas menekan Kembali (`app/routes/petugas.py:54`); stack aksi tersimpan divisualisasikan untuk Undo (`app/routes/petugas.py:121`, `app/routes/api.py:194`). | `app/ds/stack.py:12` | `push`, `pop`, `to_list`. Jejak wizard benar-benar di-pop saat mundur. Riwayat aksi Undo ditampilkan sebagai Stack, sementara aksi undo aktual membaca entri terbaru dari database secara transaksional. |
| Linked List | Riwayat hasil sumber dibangun dari hasil database berurutan di `app/services/riwayat.py:12`; dipakai halaman warga/petugas dan API riwayat `app/routes/api.py:237`. | `app/ds/linked_list.py:12` | `insert_tail`, `traverse`, `search`, `delete`. |
| Tree | Pohon wilayah/cakupan turunannya dibangun dan ditelusuri di `app/services/wilayah.py:14`, `:17`, dan `:43`; dashboard admin memanggil `region_dashboard_data()` di `app/routes/pages.py:133`. Pohon keputusan diagnosis dibangun di `app/services/diagnosis.py:203`. | `app/ds/tree.py:13` | `find`, `pre_order`, hitung rekursif, serta `DecisionTree.evaluate`. |
| Graph | Jaringan berarah sumber terverifikasi digunakan untuk pelacakan dampak, rute hilir, dan sumber bersih terdekat di `app/services/jaringan.py:10`, `:43`, dan `:102`; API/halaman memanggil fitur tersebut. | `app/ds/graph.py:72` | Adjacency list, BFS untuk keterjangkauan, Dijkstra untuk jarak/rute. Dijkstra memakai `MinHeap` manual di berkas yang sama. |
| Rekursi | Penelusuran pohon wilayah, serialisasi hierarki dashboard, hitungan status sumber, dan evaluasi pohon keputusan. | `app/ds/tree.py:29`, `:44`, `:85`, `:127`; `app/services/wilayah.py:86`, `:109` | DFS pada struktur pohon; memori call stack sebanding dengan tinggi pohon. |

## Batasan dan interpretasi

- Database adalah sumber kebenaran. Queue, Stack, Linked List, Tree, dan Graph
  operasional dibangun untuk request/visualisasi dan tidak menggantikan transaksi
  database.
- `process_next_sample()` di `app/services/antrean.py:48` mengklaim baris secara
  atomik di database. Queue manual menjelaskan urutan tampilan dan prioritas,
  bukan mekanisme lock lintas worker.
- Undo memulihkan/menghapus perubahan database dari catatan aksi yang
  dipersistenkan. Stack menyajikan urutan LIFO dan dipakai langsung untuk tombol
  Kembali wizard; stack bukan satu-satunya sumber keputusan Undo.
- `Graph.dfs()` tersedia dan dites, tetapi pencarian fitur produksi saat audit
  tidak menemukan pemanggilnya. Pengukuran DFS di `benchmarks/benchmark.py`
  adalah benchmark metode tersebut, bukan bukti DFS berjalan di rute produksi.
- Edge jaringan adalah edge tercatat dan berarah. Rute yang ditemukan bukan
  verifikasi hubungan hidrologis di lapangan.
- Rekursi membuat implementasi traversal ringkas, tetapi kedalaman sangat besar
  dapat mencapai batas rekursi Python. Data hierarchy saat ini harus tetap
  mengikuti batas wajar administrasi/wilayah.

## Ringkasan kompleksitas implementasi

| Struktur/operasi | Kompleksitas waktu | Kompleksitas ruang tambahan |
|---|---:|---:|
| Queue `enqueue` / `dequeue` | O(1) | O(1) per elemen |
| Queue `display` / posisi sampel | O(n) | O(n) |
| Stack `push` / `pop` | O(1) | O(1) per elemen |
| Linked List `insert_tail` / `search` / `delete` | O(1) / O(n) / O(n) | O(1) per operasi, selain hasil traversal |
| Tree traversal dan agregasi wilayah | O(n) | O(h) call stack; serialisasi menghasilkan O(n) data |
| Decision Tree | O(h) | O(h) |
| Graph BFS / DFS | O(V+E) | O(V) |
| Dijkstra dengan MinHeap manual | O((V+E) log V) | O(V+E) |

`n` adalah jumlah elemen, `h` tinggi pohon, `V` jumlah node, dan `E` jumlah edge.
