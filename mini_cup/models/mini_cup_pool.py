from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class MiniCupPool(models.Model):
    _name = 'mini_cup.pool'
    _description = 'Pool / Grup Penyisihan Mini Cup'
    _order = 'tournament_id desc, division_sequence asc, sequence asc, id asc'

    name = fields.Char(
        string='Nama Pool',
        required=True,
    )
    code = fields.Char(
        string='Kode Pool',
        required=True,
    )
    sequence = fields.Integer(
        string='Urutan',
        default=1,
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
    division_id = fields.Many2one(
        comodel_name='mini_cup.division',
        string='Kelas / Grade',
        required=True,
        domain="[('sport_id', '=', sport_id)]",
    )
    division_sequence = fields.Integer(
        related='division_id.sequence',
        store=True,
        readonly=True,
    )
    bracket_side = fields.Selection(
        selection=[
            ('left', 'Sisi Kiri Bagan'),
            ('right', 'Sisi Kanan Bagan'),
        ],
        string='Posisi Bagan',
        default='left',
        required=True,
    )
    qualifiers_count = fields.Integer(
        string='Jumlah Lolos Knockout',
        default=1,
        required=True,
        help='Jumlah peringkat teratas dari pool ini yang lolos ke babak Knockout (1 = Juara Pool, 2 = Juara & Runner-up).',
    )
    schedule_datetime = fields.Datetime(
        string='Jadwal Mulai Pool',
    )
    table_number = fields.Char(
        string='Meja / Lapangan',
    )

    participant_ids = fields.One2many(
        comodel_name='mini_cup.participant',
        inverse_name='pool_id',
        string='Peserta Pool',
    )
    match_ids = fields.One2many(
        comodel_name='mini_cup.match',
        inverse_name='pool_id',
        string='Pertandingan Pool',
    )
    standing_ids = fields.One2many(
        comodel_name='mini_cup.standing',
        inverse_name='pool_id',
        string='Klasemen Pool',
    )

    participant_count = fields.Integer(
        string='Peserta',
        compute='_compute_counts',
    )
    match_count = fields.Integer(
        string='Total Match',
        compute='_compute_counts',
    )
    match_done_count = fields.Integer(
        string='Match Selesai',
        compute='_compute_counts',
    )
    is_completed = fields.Boolean(
        string='Pool Selesai',
        compute='_compute_counts',
    )

    _sql_constraints = [
        (
            'tournament_division_code_unique',
            'UNIQUE(tournament_id, division_id, code)',
            'Kode pool harus unik untuk setiap kelas dalam turnamen!',
        ),
    ]

    def _compute_counts(self):
        for rec in self:
            rec.participant_count = len(rec.participant_ids.filtered('active'))
            active_matches = rec.match_ids.filtered(
                lambda m: m.stage == 'group' and m.state != 'cancelled'
            )
            done_matches = active_matches.filtered(lambda m: m.state == 'done')
            rec.match_count = len(active_matches)
            rec.match_done_count = len(done_matches)
            rec.is_completed = bool(active_matches and len(done_matches) == len(active_matches))

    @api.constrains('tournament_id', 'division_id', 'qualifiers_count')
    def _check_pool_rules(self):
        for rec in self:
            if rec.division_id.sport_id != rec.tournament_id.sport_id:
                raise ValidationError(
                    _('Kelas "%s" bukan milik cabang olahraga "%s".')
                    % (rec.division_id.name, rec.tournament_id.sport_id.name)
                )
            if rec.qualifiers_count < 1:
                raise ValidationError(_('Jumlah lolos ke Knockout minimal harus 1.'))

    def get_qualified_participants(self, limit=None):
        """Return participants ranked 1..N in this pool based on standings."""
        self.ensure_one()
        count = limit or self.qualifiers_count or 1
        standings = self.env['mini_cup.standing'].search([
            ('tournament_id', '=', self.tournament_id.id),
            ('division_id', '=', self.division_id.id),
            ('pool_id', '=', self.id),
        ], order='rank asc, id asc', limit=count)
        return standings.mapped('participant_id')

    def action_view_matches(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Pertandingan - %s (%s)') % (self.name, self.division_id.name),
            'res_model': 'mini_cup.match',
            'view_mode': 'tree,kanban,form',
            'domain': [('pool_id', '=', self.id), ('stage', '=', 'group')],
            'context': {
                'default_tournament_id': self.tournament_id.id,
                'default_division_id': self.division_id.id,
                'default_pool_id': self.id,
                'default_stage': 'group',
            },
        }

    def action_view_standings(self):
        self.ensure_one()
        self.tournament_id.recompute_standings(division_ids=self.division_id)
        return {
            'type': 'ir.actions.act_window',
            'name': _('Klasemen - %s (%s)') % (self.name, self.division_id.name),
            'res_model': 'mini_cup.standing',
            'view_mode': 'tree',
            'domain': [('pool_id', '=', self.id)],
        }

    def action_generate_pool_matches(self):
        """Generate single Round-Robin matches strictly inside this pool."""
        ScheduleWizard = self.env['mini_cup.generate.schedule.wizard']
        Match = self.env['mini_cup.match']
        created = Match
        for pool in self:
            participants = pool.participant_ids.filtered('active').sorted('id')
            if len(participants) < 2:
                continue
            pairings = ScheduleWizard._build_round_robin_rounds(participants.ids, double=False)
            existing_matches = Match.search([
                ('tournament_id', '=', pool.tournament_id.id),
                ('division_id', '=', pool.division_id.id),
                ('pool_id', '=', pool.id),
                ('stage', '=', 'group'),
                ('state', '!=', 'cancelled'),
            ])
            existing_pairs = {
                frozenset((m.participant_a_id.id, m.participant_b_id.id))
                for m in existing_matches
                if m.participant_a_id and m.participant_b_id
            }
            vals_list = []
            for round_num, pa_id, pb_id in pairings:
                if frozenset((pa_id, pb_id)) in existing_pairs:
                    continue
                vals = {
                    'tournament_id': pool.tournament_id.id,
                    'division_id': pool.division_id.id,
                    'pool_id': pool.id,
                    'stage': 'group',
                    'round_number': round_num,
                    'participant_a_id': pa_id,
                    'participant_b_id': pb_id,
                    'table_number': pool.table_number or False,
                    'match_date': pool.schedule_datetime or False,
                }
                vals_list.append(vals)
                existing_pairs.add(frozenset((pa_id, pb_id)))
            if vals_list:
                created |= Match.create(vals_list)
        if not created:
            raise UserError(
                _('Tidak ada pertandingan pool baru yang dibuat (pastikan minimal 2 peserta per pool dan jadwal belum terbentuk).')
            )
        self.mapped('tournament_id').recompute_standings(division_ids=self.mapped('division_id'))
        return created
