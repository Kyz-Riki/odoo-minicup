from odoo import _, api, fields, models


class MiniCupStanding(models.Model):
    _name = 'mini_cup.standing'
    _description = 'Klasemen Mini Cup'
    _order = 'tournament_id desc, division_sequence asc, division_id asc, pool_sequence asc, pool_id asc, rank asc, id asc'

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
    scoring_type = fields.Selection(
        related='tournament_id.scoring_type',
        store=True,
        readonly=True,
    )
    allow_draw = fields.Boolean(
        related='tournament_id.allow_draw',
        store=True,
        readonly=True,
    )
    division_id = fields.Many2one(
        comodel_name='mini_cup.division',
        string='Kelas / Grade',
        required=True,
        ondelete='cascade',
    )
    division_sequence = fields.Integer(
        related='division_id.sequence',
        store=True,
        readonly=True,
    )
    division_code = fields.Char(
        related='division_id.code',
        store=True,
        readonly=True,
    )
    pool_id = fields.Many2one(
        comodel_name='mini_cup.pool',
        related='participant_id.pool_id',
        string='Pool / Grup',
        store=True,
        readonly=True,
    )
    pool_sequence = fields.Integer(
        related='pool_id.sequence',
        store=True,
        readonly=True,
    )
    participant_id = fields.Many2one(
        comodel_name='mini_cup.participant',
        string='Peserta / Tim',
        required=True,
        ondelete='cascade',
    )
    employee_id = fields.Many2one(
        comodel_name='hr.employee',
        related='participant_id.employee_id',
        string='Karyawan',
        store=True,
        readonly=True,
    )
    player_grade = fields.Selection(
        related='participant_id.player_grade',
        string='Grade Asal',
        store=True,
        readonly=True,
    )
    department = fields.Char(
        related='participant_id.department',
        string='Departemen / Unit',
        store=True,
        readonly=True,
    )

    rank = fields.Integer(string='Pos', default=0, readonly=True)
    matches_played = fields.Integer(string='Main', default=0, readonly=True)
    wins = fields.Integer(string='Menang', default=0, readonly=True)
    draws = fields.Integer(string='Seri', default=0, readonly=True)
    losses = fields.Integer(string='Kalah', default=0, readonly=True)
    walkover_losses = fields.Integer(string='WO', default=0, readonly=True)

    sets_won = fields.Integer(string='Set (+)', default=0, readonly=True)
    sets_lost = fields.Integer(string='Set (-)', default=0, readonly=True)
    set_diff = fields.Integer(string='Selisih Set', default=0, readonly=True)
    set_ratio = fields.Float(string='Rasio Set', digits=(10, 3), default=0.0, readonly=True)

    points_scored = fields.Integer(string='Poin (+)', default=0, readonly=True)
    points_conceded = fields.Integer(string='Poin (-)', default=0, readonly=True)
    point_diff = fields.Integer(string='Selisih Poin', default=0, readonly=True)
    point_ratio = fields.Float(string='Rasio Poin', digits=(10, 3), default=0.0, readonly=True)

    standing_points = fields.Integer(string='Poin Klasemen', default=0, readonly=True)
    is_qualified = fields.Boolean(string='Lolos Knockout', default=False, readonly=True)
    last_updated = fields.Datetime(string='Diperbarui', readonly=True)

    _sql_constraints = [
        (
            'tournament_division_participant_unique',
            'UNIQUE(tournament_id, division_id, participant_id)',
            'Setiap peserta hanya boleh memiliki satu baris klasemen per kelas dan turnamen!',
        ),
    ]

    def action_view_participant_matches(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Pertandingan - %s (%s)') % (self.participant_id.name, self.division_id.name),
            'res_model': 'mini_cup.match',
            'view_mode': 'tree,form',
            'domain': [
                ('tournament_id', '=', self.tournament_id.id),
                ('division_id', '=', self.division_id.id),
                '|',
                ('participant_a_id', '=', self.participant_id.id),
                ('participant_b_id', '=', self.participant_id.id),
            ],
        }
