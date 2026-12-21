# Dokumentasi Flow Modul Mini Cup (Odoo 16)

Dokumen ini menjelaskan alur kerja (*end-to-end flow*), aturan bisnis, validasi skor, pemisahan kelas, perhitungan klasemen, serta integrasi antar modul untuk sistem **Mini Cup** di Odoo 16.

---

## 1. Arsitektur & Relasi Antar Modul

Sistem Mini Cup terdiri dari 2 modul baru yang berdiri rapi dan membaca data pendaftaran/karyawan dari modul existing tanpa memodifikasi modul lama:

```mermaid
flowchart LR
    HR["hr (Employees)<br/>Data Karyawan &amp; Departemen"] --> TR["tournament_registration<br/>Pendaftaran &amp; Grade Karyawan"]
    HR --> MC["mini_cup<br/>Turnamen, Jadwal, Skor, Klasemen &amp; PDF"]
    TR -->|"Import 1-Klik / Lookup"| MC
    MC --> MCW["mini_cup_website<br/>Halaman Publik Klasemen &amp; Jadwal"]
```

| Modul | Peran | Dependensi |
|---|---|---|
| `tournament_registration` *(existing)* | Pendaftaran karyawan (`hr.employee`), pilihan cabor, dan grade (`A+`, `A`, `B`, `C`) | `base`, `hr` |
| `mini_cup` | Engine utama turnamen multi-cabor, manajemen peserta, generator jadwal Round Robin, input & validasi skor, perhitungan klasemen otomatis, dan laporan PDF | `base`, `mail`, `hr`, `tournament_registration` |
| `mini_cup_website` | Halaman website publik tanpa login (`/minicup/standings`, `/minicup/matches`, `/minicup/match/<id>`) | `base`, `website`, `mini_cup` |

---

## 2. Alur Kerja End-to-End

```mermaid
flowchart TD
    S0["1. Registrasi Karyawan<br/>(Menu: Tournament Registration)"] --> S1["2. Buat Turnamen Mini Cup<br/>(Menu: Mini Cup -> Turnamen -> New)"]
    S1 --> S2["3. Import / Tambah Peserta<br/>(Tombol: Import Peserta dari Registrasi)"]
    S2 --> C1["Kelas: Grade A+ &amp; A<br/>(Gabungan A+ dan A)"]
    S2 --> C2["Kelas: Grade B<br/>(Terpisah)"]
    S2 --> C3["Kelas: Grade C<br/>(Terpisah)"]
    C1 --> S3["4. Mulai Turnamen &amp; Generate Jadwal<br/>(Round Robin terpisah per kelas)"]
    C2 --> S3
    C3 --> S3
    S3 --> S4["5. Input Skor Per Set / Walkover<br/>(Menu: Pertandingan)"]
    S4 --> V{"Validasi Aturan<br/>Best of 5, 11 Poin, Deuce?"}
    V -->|"Tidak Valid"| S4
    V -->|"Valid -> Selesai &amp; Update Klasemen"| S5["6. Klasemen Otomatis Diperbarui<br/>(Poin + Tiebreaker Head-to-Head)"]
    S5 --> O1["Backend Odoo<br/>(Menu Klasemen per Kelas)"]
    S5 --> O2["Laporan PDF<br/>(Cetak Klasemen)"]
    S5 --> O3["Website Publik<br/>(/minicup/standings &amp; /minicup/matches)"]
    S5 --> S6["7. Selesaikan Turnamen<br/>(Status: Selesai / Kunci Data)"]
```

---

## 3. Penjelasan Detail Tiap Tahap

### Tahap 1 — Konfigurasi Cabang Olahraga & Kelas *(Sudah Siap Pakai)*
Dikelola oleh **Manager** melalui **Mini Cup → Konfigurasi**:

1. **Cabang Olahraga (`mini_cup.sport`)**:
   - Data default **Tenis Meja** (`table_tennis`) sudah terpasang otomatis saat instalasi:
     - Tipe Penilaian: **Sistem Set / Game** (`set_based`)
     - Format: **3 Set Kemenangan (Best of 5, maksimal 5 set)**
     - Target Poin: **11 poin per set**
     - Deuce (Jus): **Aktif**, selisih minimal **2 poin**, batas maksimal **0** *(tanpa batas atas)*
     - Poin Klasemen default (standar ITTF): **Menang = 2**, **Kalah Main = 1**, **Kalah WO = 0**
   - **Menambah Cabor Lain (Multi-Cabor)**: cukup klik **New** pada menu **Cabang Olahraga**, misalnya:
     - *Badminton*: Sistem Set, `2` set menang (Best of 3), `21` poin/set, Deuce aktif, selisih `2`, batas maksimal `30`.
     - *Voli*: Sistem Set, `3` set menang (Best of 5), `25` poin/set, Deuce aktif, selisih `2`, batas maksimal `0`.
     - *Futsal / Basket*: Sistem Skor/Gol (`score_based`), izinkan seri, Menang `3` / Seri `1` / Kalah `0`.

2. **Kelas / Grade (`mini_cup.division`)**:
   - Untuk Tenis Meja, 3 kelas terpisah sudah tersedia otomatis:
     - **Grade A+ & A** (`A_PLUS_A`, `allowed_grades = a_plus,a`)
     - **Grade B** (`B`, `allowed_grades = b`)
     - **Grade C** (`C`, `allowed_grades = c`)

---

### Tahap 2 — Membuat Turnamen (`mini_cup.tournament`)
Buka **Mini Cup → Turnamen → New**:
1. Isi **Nama Turnamen** (contoh: *Mini Cup Tenis Meja 2026*), tanggal, dan lokasi.
2. Cabor **Tenis Meja**, 3 kelas aktif (**Grade A+ & A**, **Grade B**, **Grade C**), serta seluruh aturan pertandingan otomatis terisi dari konfigurasi cabor.
3. Aturan poin klasemen dapat disesuaikan per turnamen pada tab **Aturan Pertandingan & Poin** (jika diubah saat pertandingan sudah berjalan, klasemen otomatis dihitung ulang).

#### Lifecycle & Hak Aksi Status Turnamen

```mermaid
stateDiagram-v2
    [*] --> Draft
    Draft --> Berlangsung : Mulai Turnamen
    Draft --> Dibatalkan : Batalkan
    Berlangsung --> Selesai : Selesaikan Turnamen
    Berlangsung --> Dibatalkan : Batalkan
    Berlangsung --> Draft : Kembalikan ke Draft
    Selesai --> Draft : Kembalikan ke Draft
    Dibatalkan --> Draft : Kembalikan ke Draft
```

| Aksi | `Draft` | `Berlangsung` | `Selesai` | `Dibatalkan` |
|---|:---:|:---:|:---:|:---:|
| Ubah Cabor & Aturan Set/Deuce | ✅ | 🔒 | 🔒 | 🔒 |
| Ubah Poin Klasemen (Menang/Kalah/WO) | ✅ | ✅ | ✅ | ✅ |
| Import / Tambah / Edit Peserta | ✅ | ✅ | 🔒 | 🔒 |
| Generate Jadwal Round Robin | ✅ | ✅ | ❌ | ❌ |
| Input Skor & Update Klasemen | ✅ | ✅ | ✅ *(via menu Match)* | ❌ |
| Cetak Klasemen (PDF) | ❌ | ✅ | ✅ | ❌ |
| Tampil di Website Publik | ✅ *(Persiapan)* | ✅ *(Berlangsung)* | ✅ *(Selesai)* | ❌ *(Disembunyikan)* |

---

### Tahap 3 — Pendaftaran & Import Peserta (`mini_cup.participant`)

Peserta terhubung langsung ke **Karyawan (`hr.employee`)** dan **`tournament.registration`** (tidak memakai Contacts/`res.partner`).

#### Cara A — Import 1-Klik dari `Tournament Registration` *(Direkomendasikan)*
1. Pastikan karyawan sudah terdaftar di app **Tournament Registration** dengan checkbox cabor aktif (misal **Tenis Meja**), kolom **Grade Tenis Meja** terisi (`A+`, `A`, `B`, atau `C`), dan status **`Registered`**.
2. Di form Turnamen, klik tombol **`Import Peserta dari Registrasi`**.
3. Wizard menampilkan ringkasan otomatis:
   - *Total Ditemukan di Registrasi*
   - *Siap Diimport (Baru)*
   - *Sudah Terdaftar di Turnamen* *(otomatis dilewati agar tidak duplikat)*
   - *Belum Ada Grade / Kelas* *(dapat dilewati atau diarahkan ke Kelas Default)*
4. Klik **`Import Peserta Sekarang`**.

#### Cara B — Input Manual per Peserta
Di tab **Peserta** (atau menu **Mini Cup → Peserta**):
- Pilih kolom **Registrasi Turnamen** → otomatis mengisi **Employee**, **Nama**, **Departemen**, **Grade Asal**, dan **Kelas/Klasemen**; **atau**
- Pilih langsung dari **Karyawan (Employee)** → otomatis mengisi **Nama**, **Departemen**, dan mencari data `tournament.registration` milik karyawan tersebut jika ada.

#### Aturan Pemisahan 3 Kelas (Ketat)
- `Grade A+` dan `Grade A` → otomatis masuk kelas **Grade A+ & A** *(digabung dalam 1 klasemen, badge grade asal tetap ditampilkan)*.
- `Grade B` → otomatis masuk kelas **Grade B** *(terpisah)*.
- `Grade C` → otomatis masuk kelas **Grade C** *(terpisah)*.
- **Proteksi Sistem**:
  - Karyawan yang sama tidak dapat masuk 2x pada kelas yang sama.
  - Peserta tidak boleh dipindahkan ke kelas lain jika sudah memiliki pertandingan.
  - Pertandingan antar kelas berbeda otomatis ditolak oleh validasi sistem.
- Begitu peserta tersimpan, baris klasemen awal (`Main = 0`) langsung terbentuk otomatis.

---

### Tahap 4 — Generate Jadwal Pertandingan *(Pool + Knockout atau Liga)*

#### Opsi A — Format Penyisihan Pool + Knockout *(Default — ala Bagan BCM Cup)*
1. Klik **`Generate Pool & Jadwal`** di form Turnamen:
   - Pilih basis ukuran: **Target Peserta per Pool** (`3` atau `4` orang/pool) atau **Jumlah Pool Tetap** (`4`, `8`, `16`).
   - Pilih jumlah lolos per pool: **`1`** *(Juara Pool saja, Pool 1 vs Pool 2)* atau **`2`** *(Juara & Runner-up dengan cross-seeding sisi kiri–kanan)*.
   - Mode distribusi default **Seeding Grade Merata (Snake Draft)** otomatis menyebar pemain `Grade A+` ke pool berbeda.
   - Centang **Langsung Generate Jadwal Round Robin per Pool** agar seluruh pertandingan penyisihan langsung terbuat.
2. Klik **`Generate Bagan Knockout`** untuk tiap kelas:
   - Bisa dibuat **Kerangka Bagan Kosong (TBD)** dari awal *(nanti otomatis terisi begitu Pool selesai atau lewat tombol **`Sync Lolos Pool ke Bagan`**)*, atau langsung dari klasemen Pool saat ini, atau **Knockout Langsung**.
   - Mendukung **BYE otomatis** jika jumlah peserta tidak pas pangkat 2 (`4, 8, 16, 32`).
   - Setiap kali match Knockout diklik **`Selesai & Update Klasemen`**, pemenang **otomatis maju** ke babak berikutnya (*16 Besar → 8 Besar → Semifinal → Final*) hingga otomatis menentukan **Juara 1, Juara 2, dan Juara 3 Bersama** *(atau match Perebutan Juara 3)*.

#### Opsi B — Format Liga (Full Round Robin)
1. Ubah **Format Turnamen** ke `Liga (Full Round Robin)` saat status `Draft`.
2. Klik **`Generate Jadwal Round Robin`** (Single atau Double Round Robin) — jadwal otomatis dibuat terpisah per kelas.

---

### Tahap 5 — Pelaksanaan Pertandingan & Validasi Skor (`mini_cup.match` & `mini_cup.match.set`)

```mermaid
stateDiagram-v2
    [*] --> Terjadwal
    Terjadwal --> Berlangsung : Mulai Pertandingan (auto buat Set 1-3)
    Terjadwal --> Selesai : Selesai & Update Klasemen (langsung / WO)
    Terjadwal --> Dibatalkan : Batalkan
    Berlangsung --> Selesai : Selesai & Update Klasemen
    Berlangsung --> Dibatalkan : Batalkan
    Berlangsung --> Terjadwal : Kembalikan ke Draft
    Selesai --> Terjadwal : Kembalikan ke Draft (recompute klasemen)
    Dibatalkan --> Terjadwal : Kembalikan ke Draft
```

#### Alur Input Skor oleh Panitia / Wasit
1. Buka **Mini Cup → Pertandingan** → pilih match.
2. Klik **`Mulai Pertandingan`** → otomatis menyiapkan baris Set 1, Set 2, Set 3 (klik **`Tambah Set`** jika pertandingan berlanjut ke Set 4 atau Set 5).
3. Input **Skor A** dan **Skor B** per set. Kolom **Status Set** memberikan umpan balik real-time (*Valid*, *Valid (Deuce/Jus)*, atau alasan tidak valid).
4. Jika salah satu peserta tidak hadir, centang **`Menang WO (Walkover)`** dan pilih **Pemenang WO** (skor otomatis `3 - 0`, poin `33 - 0`, lawan mendapat poin kalah WO = `0`).
5. Klik **`Selesai & Update Klasemen`** → validasi final dijalankan, skor dikunci agar tidak berubah tanpa prosedur, dan klasemen kelas terkait langsung dihitung ulang.

#### Aturan Validasi Tenis Meja (Best of 5, 11 Poin, Deuce/Jus)

| Kondisi | Contoh Skor | Status Validasi |
|---|---|---|
| Menang normal (tanpa deuce) | `11-0`, `11-7`, `11-9`, `8-11` | ✅ Valid |
| Menang lewat **Deuce (Jus)** saat `10-10` (selisih tepat 2) | `12-10`, `10-12`, `13-11`, `18-16` | ✅ Valid *(Badge Deuce/Jus aktif)* |
| Deuce belum selisih 2 / masih seri | `10-10`, `11-10`, `12-11` | ❌ Ditolak |
| Melewati batas tanpa deuce / kelebihan selisih | `12-8`, `12-9`, `13-10` | ❌ Ditolak |
| Belum mencapai 11 poin / negatif | `10-8`, `0-0`, `-1-11` | ❌ Ditolak |
| Hasil akhir set Best of 5 | `3-0`, `3-1`, `3-2` (atau `0-3`, `1-3`, `2-3`) | ✅ Valid |
| Belum ada yang mencapai 3 set menang | `2-0`, `2-1`, `2-2` | ❌ Ditolak |
| Ada set tambahan setelah skor sudah 3 set menang | Set 1–3 menang A (`3-0`), lalu ada Set 4 | ❌ Ditolak |

*(Untuk koreksi skor pertandingan yang sudah `Selesai`, klik **`Kembalikan ke Draft`** → ubah skor → klik **`Selesai & Update Klasemen`** lagi. Klasemen otomatis menyesuaikan.)*

---

### Tahap 6 — Perhitungan Klasemen Otomatis & Laporan PDF (`mini_cup.standing`)

Klasemen selalu dihitung **terpisah per `(Turnamen, Kelas/Grade)`** dan otomatis ter-update saat peserta ditambah/diubah, pertandingan diselesaikan/dibatalkan/di-reset/dihapus, atau aturan poin turnamen diubah.

#### Statistik yang Dihitung
- **Main**, **Menang (M)**, **Seri (S)** *(untuk cabor yang mengizinkan seri)*, **Kalah (K)**, **WO**
- **Set (+)**, **Set (-)**, **Selisih Set**, **Rasio Set**
- **Poin (+)**, **Poin (-)**, **Selisih Poin**, **Rasio Poin**
- **Poin Klasemen**

#### Urutan Tiebreaker Peringkat (`Pos`)
1. **Total Poin Klasemen** *(tertinggi)*
2. **Head-to-Head (Mini-Table)** khusus antar peserta dengan Poin Klasemen sama:
   - Poin H2H → Selisih Set H2H → Rasio Set H2H → Selisih Poin H2H → Rasio Poin H2H
3. **Total Menang keseluruhan**
4. **Selisih Set** & **Rasio Set** keseluruhan
5. **Selisih Poin** & **Rasio Poin** keseluruhan
6. **Total Poin Masuk (`Poin +`)** keseluruhan → urutan alfabet nama *(fallback deterministik)*

#### Akses Klasemen & Cetak PDF
- **Menu Klasemen**: **Mini Cup → Klasemen** memiliki sub-menu langsung untuk **Semua Kelas**, **Grade A+ & A**, **Grade B**, dan **Grade C** (tersedia tampilan *List*, *Graph*, dan *Pivot*).
- **Laporan PDF**: klik **`Cetak Klasemen (PDF)`** pada form Turnamen (status `Berlangsung` / `Selesai`) untuk mencetak tabel klasemen yang terpisah rapi bagi masing-masing kelas.

---

### Tahap 7 — Publikasi di Website Publik (`mini_cup_website`)

Peserta dan penonton dapat memantau klasemen & jadwal **tanpa login Odoo** lewat menu **Mini Cup** di navbar Website atau langsung melalui URL berikut:

| URL | Halaman | Fitur |
|---|---|---|
| `/minicup` | Redirect | Otomatis diarahkan ke `/minicup/standings` |
| `/minicup/standings` | Klasemen Publik | Tab cabor dinamis, dropdown turnamen, filter kelas (*Semua*, *Grade A+ & A*, *Grade B*, *Grade C*), highlight Top 3, badge Grade Asal, progress bar pertandingan |
| `/minicup/standings/<kode_cabor>` | Klasemen per Cabor | Contoh: `/minicup/standings/table_tennis` |
| `/minicup/matches` | Jadwal & Hasil Publik | Pengelompokan per kelas, filter Kelas & Status (*Berlangsung*, *Selesai*, *Terjadwal*), skor tiap set, badge **DEUCE/JUS** & **WO**, konversi jam lokal WIB |
| `/minicup/matches/<kode_cabor>` | Jadwal per Cabor | Contoh: `/minicup/matches/table_tennis` |
| `/minicup/bracket` & `/minicup/bracket/<kode_cabor>` | Bagan Visual Pool & Knockout | Tampilan bagan simetris kiri–tengah–kanan (Pool Kiri → Knockout Kiri → Final & Podium Tengah ← Knockout Kanan ← Pool Kanan) |
| `/minicup/match/<id>` | Kartu Detail Match | Scoreboard lengkap + tabel skor Set 1–5 + total poin (mudah dibagikan via link WhatsApp) |

### REST JSON API Publik untuk Frontend Eksternal *(Otomatis Aktif di `mini_cup`)*

| Endpoint (`GET`, CORS `*`) | Fungsi |
|---|---|
| `/api/minicup/sports` | Daftar cabang olahraga, turnamen aktif, & kelas |
| `/api/minicup/standings?sport=table_tennis&division=all` | Data klasemen per kelas & per Pool (`is_qualified`, ranking, set, poin) |
| `/api/minicup/matches?sport=table_tennis&stage=all` | Daftar pertandingan (filter kelas, stage `group`/`knockout`, pool, status) + rincian skor tiap set |
| `/api/minicup/bracket?sport=table_tennis&division=A_PLUS_A` | JSON bagan lengkap (`pools_left`, `pools_right`, `knockout_rounds`, `podium`) siap render di React/Next.js/Vue |
| `/api/minicup/match/<id>` | Detail 1 pertandingan lengkap beserta skor Set 1–5 & status Deuce/Jus |

---

## 4. Hak Akses Pengguna

| Grup / Peran | Konfigurasi Cabor & Kelas | Turnamen & Peserta | Pertandingan & Input Skor | Klasemen | Website Publik |
|---|:---:|:---:|:---:|:---:|:---:|
| **Pengunjung Publik (Tanpa Login)** | ❌ | ❌ | ❌ | ❌ *(Backend)* | ✅ Read-only |
| **Mini Cup / User (Panitia & Wasit)** | Read | Read, Create, Write | Read, Create, Write *(Set: Full)* | Read *(auto-sync)* | ✅ |
| **Mini Cup / Manager** | Full CRUD | Full CRUD | Full CRUD | Full CRUD | ✅ |

*(User Admin otomatis tergabung dalam grup **Mini Cup / Manager** saat modul di-install.)*

---

## 5. Daftar Model Utama (`mini_cup`)

| Nama Model | Fungsi |
|---|---|
| `mini_cup.sport` | Master cabang olahraga + aturan set/deuce/poin + mapping ke `tournament.registration` |
| `mini_cup.division` | Master kelas/grade terpisah per cabor + normalisasi grade asal |
| `mini_cup.tournament` | Event turnamen + engine klasemen & tiebreaker + auto-import peserta |
| `mini_cup.participant` | Peserta per turnamen & kelas (terhubung ke `tournament.registration` & `hr.employee`) |
| `mini_cup.match` | Pertandingan antar 2 peserta dalam 1 kelas yang sama + validasi Best of N & WO |
| `mini_cup.match.set` | Rincian skor per set + validasi 11 poin & Deuce (Jus) |
| `mini_cup.standing` | Tabel klasemen tersimpan per turnamen & kelas dengan peringkat otomatis |
| `mini_cup.generate.schedule.wizard` | Wizard generate jadwal Round Robin (Single/Double) terpisah per kelas |
| `mini_cup.import.registration.wizard` | Wizard preview & import peserta 1-klik dari `tournament.registration` |

---

## 6. Prosedur Deploy / Upgrade Cepat di Server Docker (`erp16`)

1. Salin folder **`mini_cup`** dan **`mini_cup_website`** ke `D:\00.DOCKER\erp16\addons\addons\`.
2. Di Docker Desktop, klik tombol **Restart (`↻`)** pada container **`erp16`** *(jangan klik tombol hapus merah)*.
3. Login Odoo sebagai **Admin** → aktifkan **Developer Mode** (*Settings → paling bawah*).
4. Buka **Apps**:
   - **Instalasi baru**: klik **Update Apps List** → **Update** → cari **Mini Cup** & **Mini Cup Website** → klik **Install**.
   - **Setelah update kode**: cari **Mini Cup** / **Mini Cup Website** → klik titik tiga (`⋮`) → **Upgrade**.
