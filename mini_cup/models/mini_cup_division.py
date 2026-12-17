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

    def get_allowed_grade_set(self):
        """Return a set of normalized grade keys accepted by this division."""
        self.ensure_one()
        if not self.allowed_grades:
            return set()
        return {
            grade.strip().lower()
            for grade in self.allowed_grades.split(',')
            if grade.strip()
        }

    def name_get(self):
        if self.env.context.get('show_sport_in_name'):
            return [
                (rec.id, '%s (%s)' % (rec.name, rec.sport_id.name))
                for rec in self
            ]
        return [(rec.id, rec.name) for rec in self]
