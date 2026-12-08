# AquaTrace — Design System

## Identitas visual

Antarmuka memakai komposisi jernih dengan ruang lega, permukaan putih dan es,
batas ocean-blue yang tipis, serta gradasi cyan-teal. Landing, ringkasan
publik, dashboard, formulir, serta visualisasi berbagi sistem permukaan dan
motion yang sama. Foto air hero disajikan dari aset lokal
`app/static/img/hero-water.png`; ikon dan ilustrasi antarmuka lain tetap lokal.
Tidak ada font, skrip, gambar, atau pustaka animasi yang dimuat dari CDN.

## Token warna

| Token | Nilai | Aturan penggunaan |
|---|---|---|
| `canvas` | `#FFFFFF` | Latar utama |
| `surface` | `#FFFFFF` | Kartu dan permukaan |
| `surface-soft` | `#F4FAFD` | Permukaan es lembut |
| `ink-deep` | `#0A1F33` | Judul dan teks utama |
| `ink` | `#47627A` | Teks isi |
| `slate` | `#60798E` | Teks sekunder |
| `hairline` | `rgba(2, 132, 199, .13)` | Batas kartu dan input |
| `primary-deep` | `#0284C7` | Ocean blue untuk aksi dan fokus |
| `primary-action` | `#0284C7` | Aksi berteks putih |
| `primary` | `#06B6D4` | Pure cyan |
| `teal` | `#0D9488` | Mineral teal |
| `success` | `#059669` | Status bersih |
| `warning` | `#D97706` | Status waspada |
| `critical` | `#DC2626` | Status tidak layak / error |
| `critical-strong` | `#B91C1C` | Tombol destructive berteks putih |
| `success-soft` | `#ECFDF5` | Latar status bersih |
| `warning-soft` | `#FFFBEB` | Latar status waspada |
| `critical-soft` | `#FEF2F2` | Latar status tidak layak |

Warna status badge memakai pasangan foreground dan tint lembut: bersih
`#ECFDF5`, waspada `#FFFBEB`, dan tidak layak `#FEF2F2`. Warna saja tidak
menjadi satu-satunya penanda. Aksi berteks putih memakai ocean blue yang
memadai untuk kontras. Fokus keyboard memakai ring 3px ocean blue dengan
offset, dan semua aksi tetap memiliki indikator fokus terlihat.

## Tipografi dan bentuk

- System sans digunakan tanpa permintaan font eksternal. JetBrains Mono lokal
  digunakan untuk nilai pengukuran dan data teknis. Material
  Symbols Outlined lokal dipakai untuk ikon.
- Hierarki tipografi mengutamakan judul ringkas dan kontras nyaman, dengan
  skala fluid pada viewport sempit.
- Judul hero memakai bobot 800, tracking rapat, dan aksen gradasi ocean-cyan-teal
  pada frasa kunci; CTA dibatasi dua tombol sejajar dengan tautan teks sekunder.
- Kartu putih, border tipis, layered soft shadow, dan radius 12–22px menjaga
  hierarki tanpa dekorasi berat. Target sentuh minimal 44px.
- Dashboard memakai tabel yang dapat digulir, kartu responsif, sidebar staf,
  tab warga, dan navigasi bawah pada layar kecil.
- Navbar menutup lebar area atas dengan latar solid/frosted tanpa celah; navigasi
  staf dan warga menyesuaikan ke drawer serta bottom navigation pada viewport mobile.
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
- Visualisasi jaringan dan antrean tetap memakai payload API; state
  loading/error/kosong dipertahankan dan data tetap dirender dengan `textContent`.
- Reveal-on-scroll, count-up metrik saat terlihat, transisi hover, dan ripple
  tombol memakai browser-native APIs serta menghormati `prefers-reduced-motion`.
- Halaman publik menyediakan diagram jaringan dan peta koordinat dengan latar
  aqua lokal, tanpa permintaan gambar peta eksternal. Node dapat dipilih dengan pointer atau keyboard untuk
  melihat status, pH, TDS, dan waktu pengukuran terbaru; filter sumber
  menyinkronkan kartu, node, dan koneksi yang terlihat.
- Aliran pipa menggunakan animasi stroke yang dapat dijeda.
- Entrance bertahap, mesh hero, count-up, dan ripple tombol dinonaktifkan atau
  disederhanakan saat `prefers-reduced-motion` aktif.

## Operasi dan fallback offline

Tailwind CDN tidak digunakan. Runtime memakai CSS dan JavaScript lokal.
`app/static/js/tailwind-config.js` menyimpan padanan token untuk pipeline build
opsional; file tersebut tidak memuat runtime Tailwind. Font isi memakai system
sans, sementara font teknis dan ikon tersedia sebagai berkas lokal.
