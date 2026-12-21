# Planning Pengembangan: Sistem Pool + Knockout Bracket & REST JSON API (`mini_cup`)

Dokumen rencana teknis untuk menambahkan fitur **Penyisihan Pool → Sistem Gugur (Knockout Bracket)** *(mengacu pada format bagan BCM Cup)* serta **REST JSON API publik** untuk kebutuhan frontend eksternal, tanpa merusak fitur yang sudah berjalan di `mini_cup` dan `mini_cup_website`.

---

## 1. Tujuan Pengembangan

1. **Mendukung 3 Format Turnamen** (dapat dipilih per Turnamen, tetap terpisah untuk 3 kelas: *Grade A+ & A*, *Grade B*, *Grade C* — dan tetap multi-cabor):
   - **Liga (Full Round Robin)** — mode yang sudah ada sekarang.
   - **Penyisihan Pool + Knockout** — peserta dibagi ke Pool kecil (3–4 orang/pool), klasemen per pool, lalu juara/top-2 pool masuk ke bagan sistem gugur (*16 Besar → 8 Besar → Semifinal → Final*) dengan podium **Juara 1, Juara 2, Juara 3 Bersama**.
   - **Knockout Langsung** — langsung sistem gugur tanpa penyisihan pool.
2. **Otomatisasi Penuh**:
   - Pembagian Pool otomatis (opsi *Seeding Grade A+ merata* atau *Acak Bebas*) + auto-generate jadwal Round Robin per Pool.
   - Generate bagan Knockout otomatis lengkap dengan penanganan **BYE** jika jumlah peserta tidak pas pangkat 2 (`4, 8, 16, 32`).
   - **Auto-Progression**: begitu pertandingan Knockout selesai, pemenang otomatis mengisi slot babak berikutnya sampai Final & Podium Juara.
3. **Kesiapan Frontend Eksternal (REST JSON API)**:
   - Menyediakan endpoint JSON read-only (`/api/minicup/*`) + CORS langsung dari modul `mini_cup` sehingga frontend terpisah (React / Next.js / Vue / Live Board TV) cukup melakukan `fetch()`.

---

## 2. Alur Kerja Target (Pool + Knockout)

```mermaid
flowchart TD
    A["1. Buat Turnamen<br/>Format: Penyisihan Pool + Knockout"] --> B["2. Import Peserta dari Tournament Registration<br/>(Otomatis pisah ke Grade A+ &amp; A, Grade B, Grade C)"]
    B --> C["3. Wizard: Generate Pool &amp; Jadwal Penyisihan<br/>(Misal: 3 orang/pool, Seeding A+ merata)"]
    C --> D["4. Mainkan Pertandingan Pool<br/>(Best of 5, 11 poin, Deuce/Jus, WO)"]
    D --> E["5. Klasemen per Pool Otomatis<br/>(Highlight peserta yang lolos: Pos 1 / Top 2)"]
    E --> F["6. Wizard: Generate / Sync Bagan Knockout<br/>(Pool 1 vs Pool 2, Pool 3 vs Pool 4, ... + BYE otomatis)"]
    F --> G["7. Mainkan Babak Knockout<br/>(16 Besar -> 8 Besar -> Semifinal -> Final)"]
    G -->|"Auto-Progression"| G
    G --> H["8. Podium Otomatis<br/>(Juara 1, Juara 2, Juara 3 Bersama)"]
    H --> I["Tampil di Backend Odoo, PDF, Website Odoo &amp; REST JSON API"]
```

---

## 3. Rancangan Perubahan Model Data (`mini_cup`)

### 3.1. Model Baru: `mini_cup.pool` (Pool / Grup Penyisihan)
Menyimpan grup kecil penyisihan di dalam `(tournament_id, division_id)`:

| Field | Tipe | Keterangan |
|---|---|---|
| `name` | `Char` | Nama pool (contoh: `Pool 1`, `Pool 2`, ..., `Pool 16`) |
| `code` | `Char` | Kode unik dalam kelas (contoh: `P1`, `P2`, ..., `P16`) |
| `sequence` | `Integer` | Urutan pool (`1, 2, 3, ...`) |
| `tournament_id` | `Many2one(mini_cup.tournament)` | Turnamen induk |
| `division_id` | `Many2one(mini_cup.division)` | Kelas/Grade (wajib milik cabor turnamen) |
| `bracket_side` | `Selection` | `left` (Sisi Kiri bagan) / `right` (Sisi Kanan bagan) |
| `qualifiers_count` | `Integer` | Jumlah lolos ke Knockout (`1` = Juara Pool seperti BCM Cup, atau `2` = Top 2) |
| `schedule_datetime` | `Datetime` | Jadwal mulai pool (contoh: *Sabtu 09:00*) |
| `table_number` | `Char` | Meja/Lapangan default pool (contoh: *Meja 1*) |
| `participant_ids` | `One2many(mini_cup.participant)` | Anggota pool (3–4 peserta) |
| `match_ids` | `One2many(mini_cup.match)` | Daftar pertandingan penyisihan di pool ini |
| `standing_ids` | `One2many(mini_cup.standing)` | Klasemen mini pool ini |

### 3.2. Perubahan pada `mini_cup.tournament`
- `tournament_format`: `Selection`
  - `'league'` — *Liga (Full Round Robin)* *(default backward-compatible)*
  - `'pool_knockout'` — *Penyisihan Pool + Knockout*
  - `'knockout_only'` — *Knockout Langsung*
- `third_place_mode`: `Selection`
  - `'shared'` — *Juara 3 Bersama (2 Kalah Semifinal)* *(default, sesuai bagan BCM Cup)*
  - `'playoff'` — *Pertandingan Perebutan Juara 3*
- `pool_ids`: `One2many('mini_cup.pool', 'tournament_id')` + smart button counter `pool_count`.
- Helper method `get_division_podium(division)`: mengembalikan `champion`, `runner_up`, dan `third_places` (1 atau 2 peserta) dari hasil Final & Semifinal/Perebutan Juara 3.

### 3.3. Perubahan pada `mini_cup.participant` & `mini_cup.standing`
- Tambah `pool_id = Many2one('mini_cup.pool', domain="[('tournament_id', '=', tournament_id), ('division_id', '=', division_id)]")` di `mini_cup.participant` (opsional, hanya dipakai pada format `pool_knockout`).
- Pada `mini_cup.standing`:
  - Tambah `pool_id = Many2one('mini_cup.pool', related='participant_id.pool_id', store=True)`.
  - Tambah `is_qualified = Boolean` (otomatis `True` untuk peringkat `1..pool_id.qualifiers_count` yang sudah bermain).
  - **Engine `recompute_standings()`**:
    - Hanya menghitung pertandingan `stage == 'group'` untuk tabel klasemen (pertandingan Knockout tidak mencampuri poin klasemen Pool!).
    - Jika kelas memiliki `pool_id`, ranking (`Pos 1, 2, 3...`) dan tiebreaker **Head-to-Head** dihitung **terpisah untuk masing-masing Pool**!
    - Jika format Liga (tanpa Pool), ranking tetap dihitung per `(tournament_id, division_id)` seperti sekarang.

### 3.4. Perubahan pada `mini_cup.match`
- `stage`: `Selection([('group', 'Penyisihan / Liga'), ('knockout', 'Babak Gugur (Knockout)')], default='group')`
- `pool_id`: `Many2one('mini_cup.pool')` *(diisi saat `stage == 'group'` pada format Pool)*
- `knockout_round`: `Selection`:
  - `'r32'` — *32 Besar*
  - `'r16'` — *16 Besar*
  - `'qf'` — *8 Besar (Perempat Final)*
  - `'sf'` — *Semifinal*
  - `'third_place'` — *Perebutan Juara 3*
  - `'final'` — *Final*
- `bracket_side`: `Selection([('left', 'Kiri'), ('right', 'Kanan'), ('center', 'Tengah / Final')])`
- `bracket_position`: `Integer` *(urutan slot match dari atas ke bawah dalam 1 babak)*
- `slot_a_label` / `slot_b_label`: `Char` *(contoh: `"Juara Pool 1"`, `"Juara Pool 2"`, `"Pemenang 16B #1"` — tampil sebelum peserta terisi)*
- `next_match_id`: `Many2one('mini_cup.match')` + `next_match_slot`: `Selection([('a', 'Peserta A'), ('b', 'Peserta B')])`
- `loser_next_match_id` + `loser_next_match_slot` *(dipakai jika `third_place_mode == 'playoff'`)*
- `is_bye`: `Boolean` *(menandai slot BYE otomatis di babak awal)*
- **Relaksasi `participant_a_id` / `participant_b_id`**:
  - Di level ORM diubah `required=False` agar kerangka match Knockout babak lanjut (8 Besar, Semifinal, Final) bisa dibuat dulu dengan status menunggu pemenang (*TBD*).
  - Validasi `@api.constrains`:
    - Untuk `stage == 'group'`: `participant_a_id` & `participant_b_id` **wajib terisi** dan harus berada di `pool_id` & `division_id` yang sama.
    - Untuk `stage == 'knockout'`: sebelum `action_done()`, kedua peserta wajib terisi (kecuali `is_bye = True`).

---

## 4. Rancangan Wizard Baru

### 4.1. Wizard `Generate Pool & Jadwal Penyisihan` (`mini_cup.generate.pool.wizard`)
- **Input**:
  - `tournament_id` *(otomatis)*
  - `division_ids` *(pilih kelas tertentu atau semua kelas aktif)*
  - `split_mode`:
    - `by_size` — **Target Peserta per Pool** (default `3`, bisa diisi `3` atau `4`)
    - `by_count` — **Jumlah Pool Tetap** (contoh: `4`, `8`, `16`)
  - `qualifiers_per_pool`: `1` *(Juara Pool saja, seperti BCM Cup)* atau `2` *(Juara & Runner-up Pool)*
  - `distribution_mode`:
    - `seeded` — **Seeding Merata (Snake Draft)**: mengurutkan peserta berdasarkan `player_grade` (`A+` → `A` → `B` → `C`), lalu membagi pola ular (`P1..PN`, lalu `PN..P1`) sehingga pemain `Grade A+` tidak menumpuk di satu pool!
    - `random` — **Acak Bebas**
  - `auto_generate_matches`: `Boolean` *(default `True` — langsung generate jadwal Round Robin di tiap pool)*
  - `reset_existing_pools`: `Boolean` *(hanya izinkan reset jika belum ada match `done` di kelas tersebut)*
- **Output**:
  - Pool bernomor `Pool 1..N` (separuh pertama `bracket_side = 'left'`, separuh kedua `bracket_side = 'right'`).
  - Seluruh peserta kelas otomatis terbagi ke `pool_id`, jadwal Round Robin per pool terbuat, dan klasemen per pool langsung muncul.

### 4.2. Wizard `Generate Bagan Knockout` (`mini_cup.generate.knockout.wizard`)
- **Input**:
  - `tournament_id`, `division_id` *(1 kelas per bagan agar bersih dan terkontrol)*
  - `source_mode`:
    - `from_pools_now` — **Ambil Peserta Lolos dari Klasemen Pool Saat Ini** *(mengisi langsung nama Juara Pool / Top 2 ke slot babak awal)*
    - `from_pools_skeleton` — **Buat Kerangka Bagan Kosong Dulu (TBD)** *(slot berisi label `"Juara Pool 1"`, `"Juara Pool 2"`, dst.; nanti tinggal klik tombol **`Sync Lolos Pool ke Bagan`** begitu pool selesai!)*
    - `all_participants` — **Langsung Semua Peserta Kelas** *(untuk format `knockout_only`)*
  - `qualifiers_per_pool`: `1` *(Pool 1 vs Pool 2, Pool 3 vs Pool 4, ... seperti gambar BCM Cup)* atau `2` *(Cross-Seeding: Juara Pool 1 vs Runner-up Pool 2, Juara Pool 2 vs Runner-up Pool 1 di sisi berseberangan agar sesama pool baru bisa bertemu lagi di Final!)*
  - `third_place_mode`: ikut default turnamen (`Juara 3 Bersama` atau `Perebutan Juara 3`).
- **Logika Bracket Size & BYE**:
  - Hitung `bracket_size` = pangkat 2 terkecil $\ge$ jumlah peserta lolos (`4`, `8`, `16`, `32`).
  - Contoh:
    - 16 peserta lolos → `16 Besar` (8 match) → `8 Besar` (4 match) → `Semifinal` (2 match) → `Final` (1 match).
    - 12 peserta lolos → `16 Besar` dengan 4 slot **BYE** untuk 4 unggulan teratas → ke-4 unggulan otomatis langsung mengisi slot di `8 Besar`!
    - 8 peserta lolos → langsung mulai di `8 Besar` (4 match) → `Semifinal` (2 match) → `Final` (1 match).
- **Logika Auto-Progression**:
  - Saat `match.action_done()` pada `stage == 'knockout'`:
    - Jika `next_match_id` ada → tulis `winner_id` ke `participant_a_id` atau `participant_b_id` pada `next_match_id` sesuai `next_match_slot`.
    - Jika `loser_next_match_id` ada (mode Perebutan Juara 3) → tulis `loser_id` ke `loser_next_match_id`.
  - Saat `match.action_reset_draft()` pada `stage == 'knockout'`:
    - Jika `next_match_id` sudah `done`, tampilkan peringatan agar `next_match_id` dikembalikan ke Draft terlebih dahulu.
    - Jika `next_match_id` masih `draft`/`in_progress`, otomatis kosongkan slot peserta lama di `next_match_id`.

---

## 5. Rancangan REST JSON API Publik (`mini_cup/controllers/api_controller.py`)

Ditempatkan langsung di dalam modul `mini_cup` sehingga **otomatis aktif** begitu folder `mini_cup` disalin dan container `erp16` di-restart (tidak wajib install `website`).

### Daftar Endpoint (`auth='public'`, Read-Only, CORS `*`)

| Method & Endpoint | Parameter Query | Isi Respons JSON |
|---|---|---|
| `GET /api/minicup/sports` | — | Daftar cabor aktif + daftar turnamen tiap cabor + kelas aktifnya |
| `GET /api/minicup/standings` | `sport`, `tournament_id`, `division`, `pool_id` | Klasemen lengkap per kelas (dan terkelompok per Pool jika format `pool_knockout`), termasuk `is_qualified`, `rank`, `player_grade`, set & poin |
| `GET /api/minicup/matches` | `sport`, `tournament_id`, `division`, `stage` (`group`/`knockout`), `pool_id`, `state` | Daftar pertandingan lengkap dengan rincian array `sets` (`set_number`, `score_a`, `score_b`, `is_deuce`), `is_walkover`, `score_display`, jadwal WIB |
| `GET /api/minicup/bracket` | `sport`, `tournament_id`, `division` | **JSON Bagan Lengkap** untuk render visual ala BCM Cup: `pools_left`, `pools_right`, `rounds` (`r16`, `qf`, `sf`, `final`, `third_place`) lengkap dengan `bracket_side`, `bracket_position`, `next_match_id`, `slot_labels`, dan `podium` (`champion`, `runner_up`, `third_places`) |
| `GET /api/minicup/match/<int:match_id>` | — | Detail lengkap 1 pertandingan + seluruh set & catatan |

### Contoh Struktur JSON `/api/minicup/bracket`
```json
{
  "ok": true,
  "tournament": {
    "id": 1,
    "name": "Mini Cup Tenis Meja 2026",
    "sport": "Tenis Meja",
    "format": "pool_knockout",
    "third_place_mode": "shared"
  },
  "division": { "id": 1, "code": "A_PLUS_A", "name": "Grade A+ & A" },
  "pools_left": [
    {
      "id": 1, "name": "Pool 1", "table_number": "Meja 3", "schedule": "2026-12-19 13:00",
      "standings": [
        { "rank": 1, "name": "Alan", "grade": "A+", "points": 4, "is_qualified": true }
      ]
    }
  ],
  "pools_right": [],
  "knockout_rounds": {
    "r16": [
      {
        "id": 49, "side": "left", "position": 1,
        "slot_a_label": "Juara Pool 1", "slot_b_label": "Juara Pool 2",
        "participant_a": { "id": 10, "name": "Alan", "grade": "A+" },
        "participant_b": { "id": 14, "name": "Budi", "grade": "A" },
        "score_display": "3 - 1", "state": "done", "winner_id": 10,
        "next_match_id": 57, "next_match_slot": "a"
      }
    ],
    "qf": [],
    "sf": [],
    "final": []
  },
  "podium": {
    "champion": { "name": "Alan", "grade": "A+" },
    "runner_up": { "name": "Dodi", "grade": "A+" },
    "third_places": [
      { "name": "Citra", "grade": "A" },
      { "name": "Eko", "grade": "A+" }
    ]
  }
}
```

---

## 6. Rencana Tahapan Implementasi (Roadmap)

| Fase | Ruang Lingkup | Deliverable |
|---|---|---|
| **Fase 1 — Model & Engine Pool** | Tambah model `mini_cup.pool`, field `pool_id` di Participant/Standing/Match, update `recompute_standings()` agar otomatis hitung ranking per Pool + `is_qualified` | `mini_cup_pool.py`, update `mini_cup_tournament.py`, `mini_cup_participant.py`, `mini_cup_standing.py`, `ir.model.access.csv` |
| **Fase 2 — Engine Knockout & Auto-Progression** | Tambah field stage/knockout/bracket/next_match/BYE di `mini_cup.match`, auto-advance pemenang saat `action_done`, auto-rollback aman saat `action_reset_draft`, podium otomatis | Update `mini_cup_match.py`, `mini_cup_tournament.py` |
| **Fase 3 — Wizard Pool & Wizard Knockout** | Buat `mini_cup.generate.pool.wizard` (Seeding A+ / Acak + Round Robin per Pool) dan `mini_cup.generate.knockout.wizard` (Lolos 1 atau 2 per Pool, BYE, Kerangka TBD + tombol Sync) | `wizard/generate_pool_wizard.py`, `wizard/generate_knockout_wizard.py` + views |
| **Fase 4 — Views Backend & Laporan PDF** | Menu & views **Pool Penyisihan**, tab **Pool** & **Knockout** di form Turnamen, filter Stage/Pool di Match & Klasemen, update Laporan PDF (tampilkan per Pool + Podium) | Update `views/*.xml` & `report/mini_cup_standing_report.xml` |
| **Fase 5 — REST JSON API & Update Website + Tests** | Tambah `mini_cup/controllers/api_controller.py` (`/api/minicup/*` + CORS), update `mini_cup_website` tambah halaman `/minicup/bracket` (bagan visual kiri-kanan), perluas unit tests & validasi menyeluruh | `controllers/api_controller.py`, `mini_cup_website` bracket view, update `tests/test_mini_cup.py` & `FLOW_MINI_CUP.md` |

---

## 7. Checklist Konfirmasi Sebelum Mulai Coding

Silakan review dan konfirmasi 4 poin berikut (jika sudah cocok semua dengan nilai *default*, tinggal bilang **"oke gas"**):

- [ ] **Format fleksibel**: Pertahankan mode **Liga (Full Round Robin)** + tambah mode **Pool + Knockout** & **Knockout Langsung**. *(Default direkomendasikan: Ya)*
- [ ] **Ukuran Pool & Lolos**: Fleksibel **3–4 orang/pool** dengan pilihan **Lolos 1 per Pool** *(seperti BCM Cup)* atau **Lolos 2 per Pool** *(cross-pairing A1 vs B2)*. *(Default: 3 orang/pool, Lolos 1 per Pool)*
- [ ] **Seeding Kelas `Grade A+ & A`**: Default **Seeding Merata** *(pemain `A+` disebar agar tidak langsung menumpuk di 1 pool)* dengan opsi ubah ke *Acak Bebas*. *(Default: Seeding Merata)*
- [ ] **Juara 3 & API**: Default **Juara 3 Bersama** *(2 kalah Semifinal, seperti BCM Cup)* + opsi Perebutan Juara 3, dan langsung sertakan **REST JSON API `/api/minicup/*`** di dalam modul `mini_cup` untuk frontend eksternal. *(Default: Ya)*
