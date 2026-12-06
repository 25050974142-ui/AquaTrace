# Panduan Memahami AquaTrace

## Masalah yang Ditangani

AquaTrace menyediakan alur pencatatan sumber air, pengajuan dan antrean sampel,
input hasil laboratorium, riwayat yang dapat ditelusuri, serta visualisasi
jaringan sumber. Aplikasi membantu mengatur proses dan memberi indikator
screening; aplikasi tidak menggantikan pemeriksaan laboratorium, verifikasi
lokasi, atau keputusan otoritas mutu air.

## Fitur per Role

- **Publik/anonim:** mencari dan melihat ringkasan sumber terverifikasi,
  peta/jaringan dan informasi hasil yang memang tersedia untuk publik.
- **Warga:** melaporkan sumber, mengajukan sampel, melihat status sumber milik
  sendiri serta status/posisi antrean, hasil, riwayat, dan rute ke sumber bersih
  yang dapat dicapai.
- **Petugas laboratorium:** melihat antrean, mengambil sampel, memasukkan
  pengukuran melalui wizard, meninjau riwayat, melakukan koreksi/penghapusan
  yang dapat di-Undo, dan menelusuri dampak pada jaringan tercatat.
- **Admin:** mengelola pengguna dan wilayah, memeriksa laporan sumber,
  memelihara konfigurasi diagnosis, edge jaringan, analitik dan ekspor.
  Endpoint tetap memeriksa role di server.

## Alur Demo Langkah demi Langkah

1. Gunakan database development terpisah dan akun yang dibuat secara lokal;
   jangan memakai kredensial produksi atau menampilkan data simulasi sebagai
   pemantauan nyata. Bila memakai `tests/dev_demo_data.py`, pastikan seluruh
   data berlabel simulasi dan tetap berada di database demo terpisah.
2. Tunjukkan halaman publik dan jelaskan sumber mana yang muncul. Laporan baru
   warga berstatus menunggu verifikasi dan tidak masuk peta publik sebelum
   diverifikasi.
3. Masuk sebagai warga, laporkan sumber dan tunjukkan sumber milik sendiri
   beserta sampel yang otomatis masuk antrean.
4. Masuk sebagai admin, verifikasi laporan tersebut jika demo memerlukan sumber
   itu tampil kepada publik. Tekankan bahwa tindakan ini verifikasi laporan,
   bukan sertifikasi mutu air.
5. Masuk sebagai petugas, buka antrean dan jelaskan lajur prioritas/FIFO.
   Ambil sampel, isi wizard dengan nilai demo yang memang berlabel simulasi.
6. Pada satu aksi yang aman, tunjukkan bahwa stack wizard dapat kembali ke
   langkah sebelumnya. Tunjukkan Undo aksi terakhir, lalu jelaskan bahwa
   pemulihan transaksional menggunakan catatan aksi tersimpan. Jika perlu
   menampilkan hasil akhir, proses sampel kembali dan simpan hasil.
7. Buka riwayat sumber dari petugas dan warga, lalu dashboard warga/admin.
   Tunjukkan status sampel dan hasil yang sama di setiap tampilan; label contoh
   bukan kesimpulan regulasi.
8. Di dashboard admin, jelaskan Tree wilayah dan bagaimana hasil per wilayah
   dihitung dari simpul turunan. Tampilkan panel “Lihat di balik layar” untuk
   struktur yang aktif.
9. Buka jaringan admin, sambungkan hanya edge yang sudah diverifikasi untuk
   skenario demo, lalu tunjukkan dampak hilir atau sumber bersih terdekat.
   Jelaskan bahwa hasil mengikuti edge tercatat dan bukan bukti hidrologis.
10. Akhiri dengan batasan yang belum diputuskan manusia: ambang resmi, sumber
    publikasi, koordinat pantau, kebijakan AI, dan kelengkapan data lapangan.

Urutan demo video lebih ringkas tersedia di
[docs/naskah-demo.md](./naskah-demo.md).

## Peta Fitur ke Struktur Data dan Berkas

| Fitur | Struktur data | Berkas implementasi utama |
|---|---|---|
| Antrean prioritas/FIFO | PriorityAwareQueue | `app/ds/queue.py`, `app/services/antrean.py`, `app/routes/petugas.py` |
| Wizard dan Undo | Stack; catatan aksi disimpan di database | `app/ds/stack.py`, `app/services/diagnosis.py`, `app/services/undo.py`, `app/routes/petugas.py` |
| Riwayat uji | Linked List yang dibangun dari hasil DB | `app/ds/linked_list.py`, `app/services/riwayat.py`, `app/routes/warga.py`, `app/routes/petugas.py` |
| Rekap/cakupan wilayah | Tree dan rekursi | `app/ds/tree.py`, `app/services/wilayah.py`, `app/routes/pages.py`, `app/routes/api.py` |
| Screening diagnosis | Decision Tree rekursif | `app/ds/tree.py`, `app/services/diagnosis.py` |
| Jaringan dan rute | Graph, BFS, Dijkstra, MinHeap manual | `app/ds/graph.py`, `app/services/jaringan.py`, `app/routes/pages.py`, `app/routes/petugas.py`, `app/routes/api.py` |
| Panel struktur data | API visualisasi dengan metadata operasi/kompleksitas | `app/templates/partials/_visualisasi.html`, `app/templates/partials/_di_balik_layar.html`, `app/static/js/visualisasi.js` |

Audit pemanggil dan kompleksitas rinci ada di
[docs/audit.md](./audit.md).

## Kekurangan dan Batasan yang Diketahui

- Nilai diagnosis fallback adalah nilai contoh/belum diverifikasi. Penggunaan
  operasional menunggu verifikasi manusia terhadap regulasi dan peruntukan.
- Hasil publikasi nyata belum dimasukkan; kandidat publikasi yang perlu
  diverifikasi tercatat di `docs/ASUMSI.md`.
- Titik yang belum memiliki sumber koordinat pantau tepercaya tetap kosong.
  Geometri jaringan OSM bukan lokasi intake atau stasiun pantau yang telah
  diverifikasi.
- Jaringan hanya mengolah edge berarah yang dicatat. Tidak ada jalur di aplikasi
  tidak membuktikan tidak adanya hubungan sungai di lapangan.
- IoT tetap nonaktif. Tabel legacy dipertahankan, tetapi tidak ada endpoint
  ingest/stream aktif.
- Struktur data dibangun per request; database tetap sumber kebenaran. Operasi
  pencarian Linked List linear dan traversal Tree/DFS memakai rekursi.
- Hasil diagnosis contoh bukan pengganti pengujian laboratorium atau penilaian
  profesional.
- Kebijakan AI, jurnal target, referensi ilmiah, video demo, serta nama dan
  pembagian anggota perlu dilengkapi dan disetujui manusia.

## Pertanyaan Dosen dan Jawaban Ideal

### Queue

1. **Mengapa antrean memakai FIFO?** — Sampel reguler diproses sesuai urutan
   waktunya agar urutan layanan mudah dipahami; lajur prioritas terpisah agar
   prioritas tidak mengubah urutan FIFO di lajurnya.
2. **Apakah Queue di memori menjamin dua petugas tidak mengambil sampel sama?**
   — Tidak. Klaim aktual memakai transaksi/update atomik database; Queue
   dibangun ulang untuk menyajikan urutan.
3. **Apa kompleksitas enqueue dan dequeue?** — O(1), karena pointer HEAD/TAIL
   pada node berantai diperbarui tanpa menggeser seluruh elemen.
4. **Bagaimana posisi warga dihitung?** — Dari antrean aktif yang dibangun ulang
   dalam urutan prioritas lalu FIFO; API warga hanya mengembalikan sampel akun
   itu dengan posisi globalnya.
5. **Apa keterbatasan lajur prioritas?** — Jika sampel prioritas terus masuk,
   lajur reguler dapat menunggu lama; kebijakan prioritas perlu ditentukan
   manusia/operasional.

### Stack

1. **Apa sifat Stack?** — LIFO: elemen terakhir yang dimasukkan dibaca/dikeluarkan
   lebih dahulu.
2. **Di mana Stack dipakai langsung?** — Jejak langkah diagnosis memakai `pop()`
   saat tombol Kembali; urutan aksi tersimpan Undo juga divisualisasikan LIFO.
3. **Apakah aksi Undo hanya disimpan di Stack memori?** — Tidak. Aksi dan payload
   disimpan di database; Undo memulihkan data secara transaksional.
4. **Apa biaya push/pop?** — O(1) dengan node pada TOP.
5. **Apa yang terjadi jika Stack kosong?** — `pop()` dan `peek()` melempar
   `IndexError`; pemanggil wizard memeriksa kekosongan sebelum `pop()`.

### Tree

1. **Mengapa wilayah dimodelkan sebagai Tree?** — Wilayah memiliki hubungan
   parent-child dan dashboard perlu mengagregasi nilai dari turunannya.
2. **Apa beda Tree wilayah dan Decision Tree?** — Tree wilayah menyimpan
   hierarki administrasi/sumber; Decision Tree memilih cabang berdasarkan
   pengukuran dan menghasilkan screening.
3. **Bagaimana hitungan status wilayah dihitung?** — Traversal post-order
   menjumlahkan simpul sumber pada subtree; hasil diperiksa silang dengan
   fungsi rekursif.
4. **Apa kompleksitas traversal?** — O(n) waktu untuk mengunjungi seluruh node,
   dengan O(h) call stack pada implementasi rekursif.
5. **Apa risiko Tree rekursif?** — Hierarki yang terlalu dalam bisa melebihi
   batas rekursi Python; data hierarki perlu dibatasi atau implementasi
   iteratif dipertimbangkan jika kedalaman bertambah.

### Rekursi

1. **Apa base case pada traversal pohon?** — Tidak ada anak lagi atau fungsi
   sudah mencapai daun; pada Decision Tree base case adalah simpul vonis.
2. **Mengapa agregasi wilayah memakai rekursi?** — Operasi yang sama diterapkan
   pada tiap subtree dan hasil anak dijumlahkan ke parent.
3. **Bagaimana mencegah loop tak berujung?** — Struktur hierarki harus berbentuk
   pohon tanpa siklus; setiap panggilan bergerak ke anak yang lebih dalam dan
   berakhir di daun.
4. **Apakah rekursi selalu lebih cepat?** — Tidak. Rekursi dipilih karena cocok
   dengan bentuk data; ada overhead pemanggilan dan batas kedalaman.
5. **Apakah `Graph.dfs()` digunakan fitur produksi?** — Tidak ditemukan
   pemanggil fitur produksi saat audit. Metode itu diuji dan diukur benchmark;
   BFS dan Dijkstra yang dipakai fitur jaringan aktif.

### Linked List

1. **Mengapa riwayat menggunakan Linked List?** — Sebagai representasi manual
   untuk menelusuri node hasil dan mendemonstrasikan operasi; baris tetap
   dibaca dari database.
2. **Apa kompleksitas tambah di ekor?** — O(1) karena pointer TAIL tersedia.
3. **Apa kompleksitas pencarian ID?** — O(n), karena node dikunjungi dari HEAD
   sampai ditemukan atau mencapai akhir.
4. **Mengapa tidak menjadikan list ini penyimpanan permanen?** — Relasi,
   transaksi, constraint dan persistensi dikelola database; struktur dibuat
   ulang per request.
5. **Bagaimana penghapusan elemen memperbarui list?** — Pointer node sebelumnya
   diarahkan ke node berikutnya dan HEAD/TAIL disesuaikan jika node terhapus
   berada di salah satu ujung.

### Graph

1. **Mengapa graph berarah?** — Edge merepresentasikan arah aliran hulu-ke-hilir
   yang dicatat, sehingga rute balik tidak otomatis dianggap ada.
2. **Apa beda BFS dan Dijkstra di fitur ini?** — BFS mencari node yang dapat
   dicapai; Dijkstra menghitung jarak berbobot minimum dan predecessor rute.
3. **Mengapa bobot harus positif dan berhingga?** — Dijkstra mengandalkan bobot
   non-negatif; validasi lebih ketat menolak nol, negatif, NaN, dan tak hingga.
4. **Apakah rute terdekat adalah jarak geografis lurus?** — Bukan. Jarak adalah
   jumlah bobot pada edge jaringan tercatat; kandidat sumber bersih harus dapat
   dicapai melalui arah edge.
5. **Apakah hasil graph membuktikan dampak pencemaran di lapangan?** — Tidak.
   Hasil hanya indikasi berdasarkan status uji terakhir dan jaringan aplikasi,
   bukan konfirmasi pencemaran/hidrologi.
