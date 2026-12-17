from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class MiniCupParticipant(models.Model):
    _name = 'mini_cup.participant'
    _description = 'Peserta / Tim Mini Cup'
    _order = 'tournament_id desc, division_sequence asc, division_id asc, name asc'

    name = fields.Char(
        string='Nama Peserta / Tim',
        required=True,
    )
    partner_id = fields.Many2one(
        comodel_name='res.partner',
        string='Kontak / Pemain',
        help='Opsional: hubungkan dengan kontak / karyawan di Odoo.',
    )
    participant_type = fields.Selection(
        selection=[
            ('individual', 'Individu / Tunggal'),
            ('team', 'Tim / Ganda'),
        ],
        string='Tipe Peserta',
        default='individual',
        required=True,
    )
    department = fields.Char(
        string='Divisi / Unit / Klub',
    )
    tournament_id = fields.Many2one(
        comodel_name='mini_cup.tournament',
        string='Turnamen',
        required=True,
        ondelete='cascade',
    )
    sport_id = fields.Many2one(
        comodel_name='mini_cup.sport',
        related='tournament_id.sport_id',
        string='Cabang Olahraga',
        store=True,
        readonly=True,
    )
    player_grade = fields.Selection(
        selection=[
            ('a_plus', 'Grade A+'),
            ('a', 'Grade A'),
            ('b', 'Grade B'),
            ('c', 'Grade C'),
            ('other', 'Lainnya'),
        ],
        string='Grade Asal',
        help='Grade kemampuan peserta. Untuk Tenis Meja: Grade A+ & A digabung ke kelas Grade A+ & A, '
             'sedangkan Grade B dan Grade C berada di kelas masing-masing yang terpisah.',
    )
    division_id = fields.Many2one(
        comodel_name='mini_cup.division',
        string='Kelas / Klasemen',
        required=True,
        domain="[('sport_id', '=', sport_id)]",
        help='Kelas pertandingan peserta. Setiap kelas memiliki jadwal dan klasemen terpisah.',
    )
    division_sequence = fields.Integer(
        related='division_id.sequence',
        store=True,
        readonly=True,
    )
    active = fields.Boolean(default=True)
    notes = fields.Text(string='Catatan')

    match_count = fields.Integer(
        string='Jumlah Pertandingan',
        compute='_compute_match_count',
    )

    _sql_constraints = [
        (
            'tournament_division_name_unique',
            'UNIQUE(tournament_id, division_id, name)',
            'Nama peserta sudah terdaftar pada kelas ini di turnamen tersebut!',
        ),
    ]

    def _compute_match_count(self):
        Match = self.env['mini_cup.match']
        for participant in self:
            participant.match_count = Match.search_count([
                '|',
                ('participant_a_id', '=', participant.id),
                ('participant_b_id', '=', participant.id),
            ])

    @api.onchange('partner_id')
    def _onchange_partner_id(self):
        if self.partner_id and not self.name:
            self.name = self.partner_id.name
        if self.partner_id and not self.department and self.partner_id.parent_id:
            self.department = self.partner_id.parent_id.name

    @api.onchange('player_grade', 'tournament_id')
    def _onchange_player_grade(self):
        """Auto-map player_grade (A+/A -> Grade A+ & A, B -> Grade B, C -> Grade C)."""
        if not self.player_grade or self.player_grade == 'other' or not self.tournament_id:
            return
        candidate_divisions = (
            self.tournament_id.division_ids
            or self.tournament_id.sport_id.division_ids
        )
        for division in candidate_divisions:
            if self.player_grade in division.get_allowed_grade_set():
                self.division_id = division
                return

    @api.constrains('tournament_id', 'division_id', 'player_grade')
    def _check_division_and_grade(self):
        for rec in self:
            if rec.division_id.sport_id != rec.tournament_id.sport_id:
                raise ValidationError(
                    _('Kelas "%s" bukan milik cabang olahraga "%s".')
                    % (rec.division_id.name, rec.tournament_id.sport_id.name)
                )
            if (
                rec.tournament_id.division_ids
                and rec.division_id not in rec.tournament_id.division_ids
            ):
                raise ValidationError(
                    _('Kelas "%s" belum diaktifkan pada turnamen "%s".')
                    % (rec.division_id.name, rec.tournament_id.name)
                )
            allowed_grades = rec.division_id.get_allowed_grade_set()
            if (
                allowed_grades
                and rec.player_grade
                and rec.player_grade != 'other'
                and rec.player_grade not in allowed_grades
            ):
                grade_label = dict(self._fields['player_grade'].selection).get(
                    rec.player_grade, rec.player_grade
                )
                raise ValidationError(
                    _('Peserta "%s" dengan %s tidak sesuai dengan kelas "%s". '
                      'Grade A+ & A masuk ke kelas Grade A+ & A, Grade B ke kelas Grade B, '
                      'dan Grade C ke kelas Grade C.')
                    % (rec.name, grade_label, rec.division_id.name)
                )

    def _sync_affected_standings(self, pairs):
        """Recompute standings for unique (tournament, division) pairs."""
        by_tournament = {}
        for tournament, division in pairs:
            if tournament and tournament.exists():
                by_tournament.setdefault(tournament, self.env['mini_cup.division'])
                if division and division.exists():
                    by_tournament[tournament] |= division
        for tournament, divisions in by_tournament.items():
            tournament.recompute_standings(division_ids=divisions)

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        if not self.env.context.get('skip_standing_recompute'):
            pairs = {(rec.tournament_id, rec.division_id) for rec in records}
            records._sync_affected_standings(pairs)
        return records

    def write(self, vals):
        if 'division_id' in vals or 'tournament_id' in vals:
            Match = self.env['mini_cup.match']
            for rec in self:
                target_div_id = vals.get('division_id', rec.division_id.id)
                target_tourn_id = vals.get('tournament_id', rec.tournament_id.id)
                if (
                    target_div_id != rec.division_id.id
                    or target_tourn_id != rec.tournament_id.id
                ):
                    existing_matches = Match.search_count([
                        '|',
                        ('participant_a_id', '=', rec.id),
                        ('participant_b_id', '=', rec.id),
                    ])
                    if existing_matches:
                        raise ValidationError(
                            _('Peserta "%s" tidak dapat dipindahkan kelas/turnamen karena sudah memiliki %s pertandingan. '
                              'Hapus pertandingan terkait terlebih dahulu agar kelas tetap terpisah.')
                            % (rec.name, existing_matches)
                        )

        old_pairs = {(rec.tournament_id, rec.division_id) for rec in self}
        res = super().write(vals)
        if not self.env.context.get('skip_standing_recompute'):
            new_pairs = {(rec.tournament_id, rec.division_id) for rec in self}
            self._sync_affected_standings(old_pairs | new_pairs)
        return res

    def unlink(self):
        pairs = {(rec.tournament_id, rec.division_id) for rec in self}
        res = super().unlink()
        if not self.env.context.get('skip_standing_recompute'):
            self._sync_affected_standings(pairs)
        return res

    def action_view_matches(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Pertandingan - %s') % self.name,
            'res_model': 'mini_cup.match',
            'view_mode': 'tree,form',
            'domain': [
                '|',
                ('participant_a_id', '=', self.id),
                ('participant_b_id', '=', self.id),
            ],
            'context': {
                'default_tournament_id': self.tournament_id.id,
                'default_division_id': self.division_id.id,
            },
        }
