# Draf Artikel AquaTrace

## Judul

**AquaTrace: Aplikasi Web untuk Pengelolaan Laporan Sumber Air, Antrean Sampel,
dan Penelusuran Jaringan**

Judul dan cakupan publikasi perlu disesuaikan dengan pedoman jurnal target.

## Abstrak

AquaTrace adalah aplikasi web berbasis Flask untuk mengelola laporan sumber air,
antrean sampel laboratorium, input hasil pengukuran, riwayat, dan penelusuran
jaringan sumber. Implementasi memakai PostgreSQL sebagai target produksi dan
SQLite untuk pengujian, dengan struktur data manual Queue, Stack, Linked List,
Tree, dan Graph pada fitur terkait. Akses data dibatasi berdasarkan role;
laporan sumber warga menunggu verifikasi sebelum muncul pada tampilan publik.
Validasi dalam artikel ini berupa eksekusi pengujian perangkat lunak, bukan
pengukuran kualitas air. Pada eksekusi aktual, `pytest` melaporkan 117 tes lulus
dalam 128,40 detik. Benchmark lokal mengukur antrean dan graf sintetis dengan
ukuran yang dicatat pada dokumen pengujian. Nilai ambang bawaan adalah nilai
contoh/belum diverifikasi; sistem tidak menyatakan hasilnya sebagai sertifikasi
mutu. Penelitian lanjutan memerlukan evaluasi pengguna, verifikasi kebijakan
ambang, dan sumber data lapangan yang telah disetujui.

## Pendahuluan

Pengelolaan laporan sumber air dan tindak lanjut pemeriksaan memerlukan
pencatatan yang dapat ditelusuri. Kaitan isu air bersih dengan target
pembangunan berkelanjutan perlu dijelaskan dengan rujukan resmi.
**[PERLU REFERENSI]** Klaim mengenai kebutuhan pemantauan air, dampak kesehatan, atau
tantangan data daerah juga perlu didukung publikasi yang sesuai.

AquaTrace dikembangkan untuk menghubungkan beberapa langkah operasional dalam
satu aplikasi: warga melaporkan sumber, petugas memproses antrean dan memasukkan
hasil, sedangkan admin memelihara data wilayah serta jaringan. Aplikasi
memberikan alur kerja dan screening internal; ia tidak menggantikan pemeriksaan
laboratorium atau verifikasi otoritas. Kebaruan, pembanding sistem sejenis, dan
kontribusi ilmiah perlu dirumuskan setelah telaah pustaka. **[PERLU REFERENSI]**

## Metode

Sistem dibangun menggunakan Python dan Flask, SQLAlchemy serta migrasi Alembic.
Neon PostgreSQL merupakan target produksi; tes menggunakan database terisolasi
SQLite. Fitur dibagi berdasarkan role warga, petugas laboratorium, admin, dan
publik. Laporan warga mendapat status verifikasi menunggu; pemfilteran publik
hanya memakai sumber terverifikasi.

Struktur data manual digunakan pada fitur antrean sampel (Queue), jejak
pengukuran/Undo (Stack), riwayat hasil (Linked List), cakupan wilayah dan
screening (Tree/rekursi), serta jaringan berarah (Graph, BFS, Dijkstra dan
MinHeap). Database tetap menjadi sumber kebenaran. Klaim sampel dilakukan
transaksional di database; visualisasi struktur data tidak digunakan sebagai
pengganti kontrol konkurensi.

Pengujian fungsional dijalankan dengan `pytest` pada Windows, Python 3.12.5 dan
pytest 8.2.2. Benchmark menggunakan skrip standar-library, median tiga
pengulangan; Queue dibandingkan dengan `list.pop(0)`, dan DFS/Dijkstra diuji
pada graf pohon biner berarah berukuran 100, 1.000, dan 5.000 node. Benchmark
adalah pengukuran lokal pada graf sintetis, bukan evaluasi data lapangan.

## Hasil dan Pembahasan

Eksekusi suite yang dicatat menghasilkan **117 passed dalam 128,40 detik**.
Pengujian mencakup validasi role, alur laporan warga hingga dashboard, verifikasi
sumber, antrean konkuren, diagnosis, riwayat, jaringan, keadaan kosong, dan
migrasi SQLite.

Pada satu eksekusi benchmark, 30.000 enqueue dan 30.000 dequeue memerlukan
34,947 ms pada Queue manual dan 110,168 ms pada pembanding `list.append` plus
`list.pop(0)`. Untuk graf 5.000 node dan 4.999 edge, DFS memerlukan 3,436 ms dan
Dijkstra 75,932 ms; pembangunan graf tidak dihitung. Waktu bergantung pada
mesin, proses lain, bentuk graf, dan implementasi; spesifikasi CPU/RAM tidak
direkam sehingga hasil ini tidak dapat digeneralisasi.

Implementasi memisahkan representasi struktur data dari persistensi: Queue
ditampilkan dari query database, sedangkan pengambilan sampel memakai operasi
atomik database. Demikian pula, graf hanya menunjukkan edge yang dicatat dan
tidak menyimpulkan hubungan hidrologis nyata. Hasil diagnosis menggunakan
ambang contoh dan tidak boleh diperlakukan sebagai kepatuhan terhadap regulasi.
Evaluasi usability, performa pada lingkungan deployment, dan validasi oleh
laboratorium/otoritas belum dilakukan dalam pengujian ini.

## Kesimpulan

AquaTrace mengintegrasikan pelaporan sumber, antrean sampel, input hasil,
riwayat, dashboard, dan penelusuran jaringan dengan pembatasan role serta
struktur data yang dapat dipelajari. Eksekusi tes perangkat lunak dan benchmark
yang tercatat menunjukkan perilaku yang diuji pada kondisi tersebut; keduanya
bukan bukti kualitas air atau validasi lapangan. Pekerjaan selanjutnya adalah
memverifikasi ambang dan peruntukan, memasukkan publikasi yang diperiksa
manusia, menilai aplikasi bersama pengguna, serta melengkapi sumber ilmiah dan
protokol penelitian.

## Referensi

Daftar pustaka belum disusun. Setiap klaim yang ditandai **[PERLU REFERENSI]**
harus diberi sitasi yang diperiksa manusia dan sesuai pedoman jurnal target.
