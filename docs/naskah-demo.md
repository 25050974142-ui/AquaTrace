# Naskah Video Demo AquaTrace (target 5–7 menit)

Target durasi: sekitar 6 menit. Pembagian pembicara memakai placeholder nama;
sesuaikan dengan `[N]` anggota tim. Gunakan hanya database demo terpisah dan
sebutkan data simulasi sebagai simulasi, bukan hasil pemantauan nyata.

| Layar | Ucapan |
|---|---|
| **0:00–0:45 — Halaman publik, judul AquaTrace, tujuan SDG 6.** Tampilkan peta/ringkasan dan badge sumber. | **[Nama anggota 1]**: “AquaTrace membantu menata pelaporan sumber air, antrean sampel laboratorium, hasil, dan jaringan sumber. Gagasan ini berkaitan dengan SDG 6 tentang air bersih dan sanitasi; hubungan dan target spesifik yang kami sampaikan perlu dirujuk pada sumber resmi SDG. [PERLU REFERENSI] Yang ditampilkan aplikasi adalah data yang tersedia, bukan pengganti uji laboratorium.” |
| **0:45–1:30 — Login Petugas; buka antrean sampel dan panel Queue.** Sorot FIFO dan lajur prioritas. | **[Nama anggota 2]**: “Laporan warga membuat sampel masuk antrean. Queue memisahkan lajur prioritas dan reguler, lalu mempertahankan FIFO di masing-masing lajur. Petugas memilih proses berikutnya. Objek antrean ini dibangun dari database; klaim sampel dilakukan atomik di database agar dua worker tidak mengambil sampel yang sama.” |
| **1:30–2:15 — Wizard diagnosis; tunjukkan kembali satu langkah, lalu riwayat aksi Undo.** | **[Nama anggota 2]**: “Jejak pengukuran memakai Stack: langkah terbaru berada di TOP, sehingga tombol Kembali dapat mengeluarkan langkah terakhir. Catatan aksi Undo disimpan di database; pemulihannya dilakukan transaksional. Untuk demo ini, pengukuran yang terlihat adalah data simulasi.” |
| **2:15–3:05 — Tampilkan hasil screening dan dashboard wilayah.** Buka “Lihat di balik layar” pada Tree/Decision Tree. | **[Nama anggota 3]**: “Pohon keputusan mengevaluasi kondisi pengukuran bertahap dan mengembalikan jejak. Tree wilayah mengelompokkan sumber berdasarkan parent-child dan menghitung total di subtree secara rekursif. Nilai diagnosis di lingkungan ini berlabel contoh/belum diverifikasi; hasilnya bukan pernyataan baku mutu.” |
| **3:05–3:50 — Buka riwayat sumber dari Petugas lalu dari Warga.** Tampilkan HEAD dan TAIL. | **[Nama anggota 4]**: “Hasil uji ditelusuri dalam urutan waktu melalui Linked List. Kita bisa melihat bagaimana elemen disambungkan dari HEAD sampai TAIL. Database tetap menjadi penyimpanan utama; Linked List dibangun untuk operasi dan visualisasi pada request ini.” |
| **3:50–5:35 — Buka jaringan Admin, tampilkan edge terarah, lalu hasil lacak dampak/sumber bersih terdekat.** | **[Nama anggota 5]**: “Graph menyimpan hubungan sumber sebagai edge berarah berbobot. BFS menemukan sumber yang dapat dicapai, sedangkan Dijkstra menghitung jarak terpendek pada edge yang ada. Hasil ini hanya mengikuti jaringan dalam aplikasi. Ia bukan bukti hubungan hidrologis di lapangan dan bukan konfirmasi pencemaran.” |
| **5:35–6:00 — Kembali ke ringkasan; tampilkan catatan nilai contoh dan batas data.** | **[Nama anggota 1]**: “AquaTrace memperlihatkan alur dari laporan hingga riwayat dan dashboard. Ambang resmi, sumber publikasi, koordinat pantau, referensi, kebijakan AI, dan informasi anggota harus diverifikasi atau dilengkapi manusia. Terima kasih.” |

Durasi sebenarnya mengikuti tempo dan transisi. Semua placeholder anggota, klaim
SDG, dan referensi perlu diperiksa sebelum video direkam atau dipublikasikan.
