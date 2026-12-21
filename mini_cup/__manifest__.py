{
    'name': 'Mini Cup',
    'version': '16.0.1.0.0',
    'category': 'Sports/Events',
    'summary': 'Manajemen Turnamen & Perhitungan Klasemen Mini Cup Multi-Cabor (Tenis Meja & Lainnya)',
    'description': """
Mini Cup - Sistem Manajemen Turnamen & Klasemen Multi-Cabor
===========================================================

Modul Odoo 16 untuk pengelolaan turnamen dan perhitungan klasemen Mini Cup yang
dirancang modular agar mudah diperluas ke berbagai cabang olahraga (cabor).

Fitur Utama:
------------
* **Arsitektur Multi-Cabor**: Konfigurasi aturan per cabang olahraga (sistem set
  seperti Tenis Meja/Badminton/Voli, maupun sistem skor/gol seperti Futsal/Basket).
* **Tenis Meja (Siap Pakai)**:
  - Skema 3 set kemenangan (*Best of 5*, maksimal 5 set).
  - 11 poin per set dengan validasi sistem **Deuce (Jus)** otomatis (selisih 2 poin saat 10-10).
  - Dukungan hasil **Walkover (WO)**.
* **3 Kelas / Grade Terpisah**:
  - **Grade A+ & A** (digabung dalam 1 kelas/klasemen).
  - **Grade B** (kelas terpisah).
  - **Grade C** (kelas terpisah).
  - Validasi ketat agar pertandingan dan klasemen antar kelas tidak pernah tercampur.
* **Klasemen Otomatis & Tiebreaker**:
  - Perhitungan otomatis Main, Menang, Kalah, WO, Set Menang/Kalah, Selisih & Rasio Set,
    Poin Masuk/Kemasukan, Selisih & Rasio Poin, dan Total Poin Klasemen.
  - Tiebreaker otomatis menggunakan *Head-to-Head* (mini-table) lalu selisih/rasio set & poin.
* **Generator Jadwal Round Robin**: Buat jadwal pertandingan otomatis per kelas atau semua kelas sekaligus.
* **Laporan Klasemen PDF (QWeb)**: Cetak klasemen lengkap terpisah untuk setiap kelas.
    """,
    'author': 'Mini Cup Development Team',
    'license': 'LGPL-3',
    'depends': ['base', 'mail', 'hr', 'tournament_registration'],
    'data': [
        'security/mini_cup_security.xml',
        'security/ir.model.access.csv',
        'data/mini_cup_sequence.xml',
        'data/mini_cup_data.xml',
        'report/mini_cup_report.xml',
        'report/mini_cup_standing_report.xml',
        'wizard/generate_schedule_wizard_views.xml',
        'wizard/import_registration_wizard_views.xml',
        'wizard/generate_pool_wizard_views.xml',
        'wizard/generate_knockout_wizard_views.xml',
        'views/mini_cup_sport_views.xml',
        'views/mini_cup_division_views.xml',
        'views/mini_cup_pool_views.xml',
        'views/mini_cup_participant_views.xml',
        'views/mini_cup_match_views.xml',
        'views/mini_cup_standing_views.xml',
        'views/mini_cup_tournament_views.xml',
        'views/mini_cup_menus.xml',
    ],
    'installable': True,
    'application': True,
    'auto_install': False,
}
