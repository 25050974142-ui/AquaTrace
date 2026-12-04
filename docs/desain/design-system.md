# AquaTrace — Design System

## Identitas visual

Antarmuka menggunakan komposisi minimalis berbasis whitespace, kartu putih,
hairline border, dan aksen ocean blue ke teal. Landing, ringkasan publik,
dashboard, formulir, serta visualisasi berbagi sistem permukaan dan motion yang
sama. Ilustrasi landing dan autentikasi dibuat sebagai SVG lokal.

## Token warna

| Token | Nilai | Aturan penggunaan |
|---|---|---|
| `canvas` | `#F5F8FA` | Latar utama |
| `surface` | `#FFFFFF` | Kartu dan permukaan |
| `surface-soft` | `#EDF3F6` | Permukaan lembut |
| `ink-deep` | `#172B3A` | Judul dan teks utama |
| `ink` | `#263D4D` | Teks isi |
| `slate` | `#637480` | Teks sekunder |
| `hairline` | `#DCE6EC` | Batas kartu dan input |
| `primary-deep` | `#0B3B60` | Ocean blue untuk aksi dan fokus |
| `primary-action` | `#0E7188` | Aksi berteks putih dan aksen teks teal |
| `primary` | `#1597BB` | Aksen biru air |
| `teal` | `#38C6D9` | Aksen cyan dan telemetri |
| `success` | `#16A37A` | Status aman / bersih |
| `warning` | `#E9A23B` | Status waspada |
| `critical` | `#DC5B62` | Status tercemar / error |
| `critical-strong` | `#AD333B` | Tombol destructive berteks putih |
| `success-soft` | `#d1fae5` | Latar status aman |
| `warning-soft` | `#fef3c7` | Latar status waspada |
| `critical-soft` | `#ffe4e6` | Latar status tercemar |
| `telemetry-soft` | `#ccfbf1` | Latar data sensor |

Warna status badge memakai pasangan foreground gelap dan tint yang lembut;
warna saja tidak menjadi satu-satunya penanda. Aksi berteks putih memakai
warna ocean/teal yang lebih gelap. Fokus keyboard memakai ring 3px ocean blue dengan offset, dan semua aksi tetap
memiliki indikator fokus terlihat.

## Tipografi dan bentuk

- Plus Jakarta Sans dimuat dari Google Fonts; system sans menjadi fallback.
  JetBrains Mono lokal digunakan untuk nilai sensor dan data teknis. Material
  Symbols Outlined lokal dipakai untuk ikon.
- Hierarki tipografi mengutamakan judul ringkas dan kontras nyaman, dengan
  skala fluid pada viewport sempit.
- Kartu putih, border tipis, layered soft shadow, dan radius 12–22px menjaga
  hierarki tanpa dekorasi berat. Target sentuh minimal 44px.
- Dashboard memakai tabel yang dapat digulir, kartu responsif, sidebar staf,
  tab warga, dan navigasi bawah pada layar kecil.
- Navbar memakai floating glass surface; navigasi staf dan warga menyesuaikan
  ke drawer serta bottom navigation pada viewport mobile.
- Beranda dan dashboard menyajikan hitungan langsung dari basis data. Data
  simulasi/seed diberi provenance badge; tidak ada statistik contoh yang
  ditampilkan sebagai data produksi.
- Halaman masuk/daftar memakai panel split dengan ilustrasi air lokal; panel
  bertumpuk di atas form pada viewport mobile.

## Komponen dan adaptasi data

- Tombol utama memakai ocean blue/teal; aksi sekunder menggunakan permukaan
  putih dan border lembut; semua transisi memakai kurva
  `cubic-bezier(.22, 1, .36, 1)`.
- Badge kualitas air memakai emerald untuk bersih, amber untuk waspada, dan rose
  untuk tidak layak, selalu disertai label dan ikon.
- Visualisasi jaringan, queue, dan telemetri tetap memakai payload API; state
  loading/error/kosong dipertahankan dan data tetap dirender dengan `textContent`.
- Transisi hover/fokus singkat menghormati `prefers-reduced-motion`.
- Halaman publik menyediakan diagram jaringan dan plot koordinat lokal tanpa
  peta dasar eksternal. Node dapat dipilih dengan pointer atau keyboard untuk
  melihat status, pH, TDS, dan waktu pengukuran terbaru; filter sumber
  menyinkronkan kartu, node, dan koneksi yang terlihat.
- Aliran pipa menggunakan animasi stroke yang dapat dijeda. Ringkasan publik
  menghitung perangkat aktif dari bacaan yang diterima dalam lima menit
  terakhir, bukan dari status sensor statis.
- Entrance bertahap, mesh hero, count-up, dan ripple tombol dinonaktifkan atau
  disederhanakan saat `prefers-reduced-motion` aktif.

## Operasi dan fallback offline

Tailwind CDN tidak digunakan. Runtime memakai CSS dan JavaScript lokal.
`app/static/js/tailwind-config.js` menyimpan padanan token untuk pipeline build
opsional; file tersebut tidak memuat runtime Tailwind. Plus Jakarta Sans
memerlukan jaringan; system sans tetap tersedia sebagai fallback.
