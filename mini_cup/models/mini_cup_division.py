from odoo import _, api, fields, models


class MiniCupDivision(models.Model):
    _name = 'mini_cup.division'
    _description = 'Kelas / Grade Mini Cup'
    _order = 'sport_id asc, sequence asc, name asc'

    name = fields.Char(
        string='Nama Kelas / Grade',
        required=True,
        translate=True,
    )
    code = fields.Char(
        string='Kode Kelas',
        required=True,
        help='Kode unik kelas dalam cabang olahraga (contoh: A_PLUS_A, B, C).',
    )
    sport_id = fields.Many2one(
        comodel_name='mini_cup.sport',
        string='Cabang Olahraga',
        required=True,
        ondelete='cascade',
    )
    sequence = fields.Integer(string='Urutan', default=10)
    active = fields.Boolean(default=True)
    color = fields.Integer(string='Warna Tag', default=0)
    default_in_tournament = fields.Boolean(
        string='Aktif Default di Turnamen Baru',
        default=True,
        help='Jika dicentang, kelas ini otomatis masuk ke Kelas / Grade Aktif saat membuat '
             'turnamen baru. Matikan untuk kelas opsional/varian (misal: Grade B & C gabungan).',
    )
    allowed_grades = fields.Char(
        string='Grade Asal yang Tergabung',
        help='Daftar kode grade asal yang masuk ke kelas ini, dipisahkan koma '
             '(contoh untuk Grade A+ & A: a_plus,a; untuk Grade B: b; untuk Grade C: c). '
             'Kosongkan jika cabang olahraga tidak membatasi grade asal.',
    )
    description = fields.Text(string='Keterangan')

    _sql_constraints = [
        (
            'sport_code_unique',
            'UNIQUE(sport_id, code)',
            'Kode kelas harus unik untuk setiap cabang olahraga!',
        ),
    ]

    @api.model
    def normalize_grade_key(self, raw_grade):
        """Normalize grade strings/keys (e.g. 'A+', 'a+', 'Grade A+', 'a_plus') to canonical keys."""
        if not raw_grade:
            return False
        token = str(raw_grade).strip().lower()
        if token.startswith('grade '):
            token = token[6:].strip()
        aliases = {
            'a+': 'a_plus',
            'a plus': 'a_plus',
            'aplus': 'a_plus',
            'a_plus': 'a_plus',
            'a': 'a',
            'b+': 'b_plus',
            'b plus': 'b_plus',
            'bplus': 'b_plus',
            'b_plus': 'b_plus',
            'b': 'b',
            'c': 'c',
            'other': 'other',
        }
        return aliases.get(token, token)

    def get_allowed_grade_set(self):
        """Return a set of normalized grade keys accepted by this division.

        Falls back to standard Tenis Meja division codes/names if `allowed_grades`
        is left blank so default classes always match cleanly.
        """
        self.ensure_one()
        if self.allowed_grades:
            result = set()
            for raw in self.allowed_grades.replace(';', ',').replace('&', ',').split(','):
                norm = self.normalize_grade_key(raw)
                if norm:
                    result.add(norm)
            if result:
                return result

        # Fallback inference from code / name for standard classes
        code = (self.code or '').strip().upper()
        name = (self.name or '').strip().lower()
        if code in ('A_PLUS_A', 'A+A', 'A_PLUS_AND_A') or ('a+' in name and 'a' in name):
            return {'a_plus', 'a'}
        if code in ('B_C', 'B&C', 'B_AND_C') or 'b & c' in name or 'b&c' in name or 'b dan c' in name:
            return {'b', 'c'}
        if code == 'A_PLUS' or name in ('a+', 'grade a+', 'kelas a+'):
            return {'a_plus'}
        if code == 'A' or name in ('a', 'grade a', 'kelas a'):
            return {'a'}
        if code == 'B_PLUS' or name in ('b+', 'grade b+', 'kelas b+'):
            return {'b_plus'}
        if code == 'B' or name in ('b', 'grade b', 'kelas b'):
            return {'b'}
        if code == 'C' or name in ('c', 'grade c', 'kelas c'):
            return {'c'}
        return set()

    def name_get(self):
        if self.env.context.get('show_sport_in_name'):
            return [
                (rec.id, '%s (%s)' % (rec.name, rec.sport_id.name))
                for rec in self
            ]
        return [(rec.id, rec.name) for rec in self]
