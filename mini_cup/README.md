# Mini Cup — Modul Odoo 16 Klasemen Multi-Cabor (Tenis Meja & Lainnya)

Modul Odoo 16 untuk pengelolaan turnamen dan perhitungan klasemen **Mini Cup** yang dirancang modular agar siap pakai untuk **Tenis Meja** dan mudah dikembangkan ke cabang olahraga (cabor) lainnya seperti Badminton, Futsal, Voli, Basket, maupun Catur.

---

## Fitur Utama

### 1. Skema Tenis Meja (Siap Pakai / Default)
- **Format Best of 5 (3 Set Kemenangan)**: Maksimal 5 set per pertandingan. Validasi otomatis menolak hasil yang belum mencapai 3 set menang maupun set tambahan setelah pertandingan selesai (misal input set ke-4 padahal skor sudah 3-0).
- **11 Poin per Set + Sistem Deuce (Jus)**:
  - Normal: pemenang tepat **11 poin** dengan lawan 0–9 poin (contoh: `11-0`, `11-9`).
  - **Deuce (Jus)**: saat mencapai `10-10`, permainan berlanjut tanpa batas atas hingga selisih tepat **2 poin** (contoh valid: `12-10`, `13-11`, `15-13`; otomatis menolak `11-10`, `13-10`, `12-9`, dll.).
- **Dukungan Walkover (WO)**: Kemenangan otomatis `3-0` (poin `33-0`) dengan pencatatan poin kalah WO terpisah (`0` poin).

### 2. Pemisahan 3 Kelas / Grade Terpisah & Integrasi Employee / Registrasi
- Terhubung langsung ke **Karyawan (`hr.employee`)** dan **`tournament_registration`** (tidak lagi memakai Contacts/`res.partner`).
- Tersedia tombol **Import Peserta dari Registrasi** (1-klik) di form Turnamen yang otomatis menarik karyawan terdaftar, departemen, dan grade dari `tournament.registration` lalu menempatkannya ke 3 kelas terpisah:
  1. **Grade A+ & A** *(digabung dalam 1 kelas/klasemen; badge grade asal `Grade A+` / `Grade A` tetap tampil pada profil peserta dan klasemen)*
  2. **Grade B** *(terpisah)*
  3. **Grade C** *(terpisah)*
- Memilih peserta secara manual dari **Registrasi Turnamen** atau **Karyawan (Employee)** juga otomatis mengisi Nama, Departemen, Grade Asal, dan Kelas.
- Peserta dari kelas berbeda **tidak dapat dipertemukan** dalam satu pertandingan.

### 3. Perhitungan Klasemen Otomatis & Tiebreaker
Setiap kali pertandingan diselesaikan (*Selesai & Update Klasemen*), dibatalkan, atau dikembalikan ke Draft, klasemen dihitung ulang otomatis per kelas:
- Kolom lengkap: **Pos, Peserta, Grade Asal, Main, Menang (M), Kalah (K), WO, Set (+), Set (-), Selisih Set, Rasio Set, Poin (+), Poin (-), Selisih Poin, Rasio Poin, dan Poin Klasemen**.
- Sistem poin default mengikuti standar **ITTF Tenis Meja** (`Menang = 2`, `Kalah Main = 1`, `Kalah WO = 0`) dan dapat diubah kapan saja per Cabor maupun per Turnamen (misal ingin diubah ke `Menang = 3, Kalah = 0`).
- **Urutan Tiebreaker**:
  1. Total Poin Klasemen
  2. *Head-to-Head* mini-table (khusus antar peserta yang memiliki poin sama: poin H2H → selisih/rasio set H2H → selisih/rasio poin H2H)
  3. Total Menang → Selisih & Rasio Set keseluruhan → Selisih & Rasio Poin keseluruhan → Poin Masuk.

### 4. Generator Jadwal Round Robin & Laporan PDF
- **Wizard Generate Jadwal Round Robin**: Membuat jadwal pertandingan otomatis (*Single* atau *Double Round Robin*) secara terpisah untuk masing-masing kelas (`Grade A+ & A`, `Grade B`, `Grade C`).
- **Laporan Klasemen PDF (QWeb)**: Mencetak tabel klasemen rapi yang terpisah untuk setiap kelas langsung dari form Turnamen.

### 5. Ekstensibilitas Multi-Cabor
Untuk menambahkan cabang olahraga lain (tanpa perlu menulis kode, atau dengan modul turunan):
- **Via UI (`Mini Cup → Konfigurasi → Cabang Olahraga`)**:
  - **Badminton**: Sistem Set, `2` set menang (Best of 3), `21` poin/set, Deuce aktif, selisih `2`, batas maksimal `30`.
  - **Voli**: Sistem Set, `3` set menang (Best of 5), `25` poin/set, Deuce aktif, selisih `2`, batas maksimal `0`.
  - **Futsal / Sepak Bola / Basket**: Sistem Skor / Gol, izinkan seri, `Menang = 3, Seri = 1, Kalah = 0`.
- **Via Modul Turunan Odoo (`_inherit`)**:
  - Override `mini_cup.sport.evaluate_set_score()` / `get_walkover_result()` untuk aturan skor khusus.
  - Override `mini_cup.tournament._accumulate_match_stats()` atau `_rank_division_participants()` untuk aturan klasemen/tiebreaker khusus cabor.

---

## Cara Instalasi di Odoo 16

1. Salin folder `mini_cup` ke direktori `addons` Odoo 16 Anda (misal `/mnt/extra-addons/mini_cup` atau `addons_path`).
2. Restart service Odoo 16.
3. Aktifkan **Developer Mode** → buka menu **Apps** → klik **Update Apps List**.
4. Cari **Mini Cup**, lalu klik **Install**.
5. Menu aplikasi **Mini Cup** akan langsung muncul untuk user grup `Mini Cup / Manager` (Admin sudah otomatis tergabung).

## Alur Penggunaan Singkat

1. Buka **Mini Cup → Turnamen → New**, beri nama turnamen (misal *Mini Cup Tenis Meja 2026*). Cabang olahraga **Tenis Meja** beserta 3 kelas (**Grade A+ & A**, **Grade B**, **Grade C**) dan aturan **Best of 5, 11 poin, Deuce** otomatis terisi.
2. Klik **Import Peserta dari Registrasi** untuk menarik otomatis seluruh peserta Tenis Meja dari `tournament_registration` (beserta Employee, Departemen, dan Grade A+/A/B/C), atau tambah manual pada tab **Peserta** dengan memilih dari **Registrasi Turnamen** / **Karyawan (Employee)**.
3. Klik **Mulai Turnamen**, lalu klik **Generate Jadwal Round Robin** untuk membuat jadwal pertandingan otomatis per kelas.
4. Buka menu **Pertandingan**, input skor per set (Set 1–5) pada setiap pertandingan, lalu klik **Selesai & Update Klasemen**.
5. Pantau klasemen terpisah per kelas melalui menu **Klasemen → Grade A+ & A / Grade B / Grade C**, atau cetak via tombol **Cetak Klasemen (PDF)** di form Turnamen.
