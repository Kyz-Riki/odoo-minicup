from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


class MiniCupMatch(models.Model):
    _name = 'mini_cup.match'
    _description = 'Pertandingan Mini Cup'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'tournament_id desc, division_sequence asc, round_number asc, match_date asc, id asc'

    reference = fields.Char(
        string='Kode Match',
        readonly=True,
        copy=False,
        default=lambda self: _('New'),
    )
    name = fields.Char(
        string='Pertandingan',
        compute='_compute_name',
        store=True,
    )
    tournament_id = fields.Many2one(
        comodel_name='mini_cup.tournament',
        string='Turnamen',
        required=True,
        ondelete='cascade',
        tracking=True,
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
    division_id = fields.Many2one(
        comodel_name='mini_cup.division',
        string='Kelas / Grade',
        required=True,
        domain="[('sport_id', '=', sport_id)]",
        tracking=True,
        help='Pertandingan hanya boleh mempertemukan peserta dalam kelas yang sama.',
    )
    division_sequence = fields.Integer(
        related='division_id.sequence',
        store=True,
        readonly=True,
    )
    stage = fields.Selection(
        selection=[
            ('group', 'Penyisihan Pool / Liga'),
            ('knockout', 'Babak Gugur (Knockout)'),
        ],
        string='Babak / Stage',
        default='group',
        required=True,
        tracking=True,
    )
    pool_id = fields.Many2one(
        comodel_name='mini_cup.pool',
        string='Pool / Grup',
        domain="[('tournament_id', '=', tournament_id), ('division_id', '=', division_id)]",
        ondelete='set null',
        tracking=True,
    )
    knockout_round = fields.Selection(
        selection=[
            ('r32', '32 Besar'),
            ('r16', '16 Besar'),
            ('qf', '8 Besar (Perempat Final)'),
            ('sf', 'Semifinal'),
            ('third_place', 'Perebutan Juara 3'),
            ('final', 'Final'),
        ],
        string='Babak Knockout',
        tracking=True,
    )
    bracket_side = fields.Selection(
        selection=[
            ('left', 'Sisi Kiri'),
            ('right', 'Sisi Kanan'),
            ('center', 'Tengah / Final'),
        ],
        string='Sisi Bagan',
        default='left',
    )
    bracket_position = fields.Integer(
        string='Urutan Slot Bagan',
        default=1,
    )
    slot_a_label = fields.Char(
        string='Label Slot A',
        help='Teks placeholder sebelum Peserta A terisi (contoh: Juara Pool 1).',
    )
    slot_b_label = fields.Char(
        string='Label Slot B',
        help='Teks placeholder sebelum Peserta B terisi (contoh: Juara Pool 2).',
    )
    source_pool_a_id = fields.Many2one(
        comodel_name='mini_cup.pool',
        string='Pool Asal A',
        ondelete='set null',
    )
    source_pool_a_rank = fields.Integer(string='Peringkat Asal A', default=1)
    source_pool_b_id = fields.Many2one(
        comodel_name='mini_cup.pool',
        string='Pool Asal B',
        ondelete='set null',
    )
    source_pool_b_rank = fields.Integer(string='Peringkat Asal B', default=1)
    next_match_id = fields.Many2one(
        comodel_name='mini_cup.match',
        string='Match Babak Berikutnya',
        ondelete='set null',
    )
    next_match_slot = fields.Selection(
        selection=[('a', 'Peserta A'), ('b', 'Peserta B')],
        string='Slot Babak Berikutnya',
    )
    loser_next_match_id = fields.Many2one(
        comodel_name='mini_cup.match',
        string='Match Perebutan Juara 3',
        ondelete='set null',
    )
    loser_next_match_slot = fields.Selection(
        selection=[('a', 'Peserta A'), ('b', 'Peserta B')],
        string='Slot Perebutan Juara 3',
    )
    is_bye = fields.Boolean(
        string='BYE (Lolos Otomatis)',
        default=False,
        tracking=True,
    )
    round_number = fields.Integer(
        string='Ronde',
        default=1,
        tracking=True,
    )
    match_date = fields.Datetime(
        string='Jadwal Pertandingan',
        tracking=True,
    )
    table_number = fields.Char(
        string='Meja / Lapangan',
    )

    participant_a_id = fields.Many2one(
        comodel_name='mini_cup.participant',
        string='Peserta A',
        required=False,
        domain="[('tournament_id', '=', tournament_id), ('division_id', '=', division_id)]",
        tracking=True,
    )
    participant_b_id = fields.Many2one(
        comodel_name='mini_cup.participant',
        string='Peserta B',
        required=False,
        domain="[('tournament_id', '=', tournament_id), ('division_id', '=', division_id)]",
        tracking=True,
    )
    grade_a = fields.Selection(
        related='participant_a_id.player_grade',
        string='Grade A',
        readonly=True,
    )
    grade_b = fields.Selection(
        related='participant_b_id.player_grade',
        string='Grade B',
        readonly=True,
    )

    state = fields.Selection(
        selection=[
            ('draft', 'Terjadwal'),
            ('in_progress', 'Berlangsung'),
            ('done', 'Selesai'),
            ('cancelled', 'Dibatalkan'),
        ],
        string='Status',
        default='draft',
        required=True,
        tracking=True,
    )

    # Walkover
    is_walkover = fields.Boolean(
        string='Menang WO (Walkover)',
        default=False,
        tracking=True,
    )
    walkover_winner = fields.Selection(
        selection=[
            ('a', 'Peserta A Menang WO'),
            ('b', 'Peserta B Menang WO'),
        ],
        string='Pemenang WO',
        tracking=True,
    )

    # Set-based scoring (Tenis Meja: Best of 5, 11 poin, Deuce)
    set_ids = fields.One2many(
        comodel_name='mini_cup.match.set',
        inverse_name='match_id',
        string='Skor Per Set',
        copy=False,
    )
    sets_to_win = fields.Integer(
        related='tournament_id.sets_to_win',
        readonly=True,
    )
    max_sets = fields.Integer(
        related='tournament_id.max_sets',
        readonly=True,
    )
    points_per_set = fields.Integer(
        related='tournament_id.points_per_set',
        readonly=True,
    )

    # Score-based scoring (for future sports like Futsal / Basket)
    direct_score_a = fields.Integer(
        string='Skor A',
        default=0,
    )
    direct_score_b = fields.Integer(
        string='Skor B',
        default=0,
    )

    # Computed match results
    sets_won_a = fields.Integer(
        string='Set A',
        compute='_compute_match_result',
        store=True,
    )
    sets_won_b = fields.Integer(
        string='Set B',
        compute='_compute_match_result',
        store=True,
    )
    total_points_a = fields.Integer(
        string='Total Poin A',
        compute='_compute_match_result',
        store=True,
    )
    total_points_b = fields.Integer(
        string='Total Poin B',
        compute='_compute_match_result',
        store=True,
    )
    score_display = fields.Char(
        string='Skor Akhir',
        compute='_compute_match_result',
        store=True,
    )
    set_score_summary = fields.Char(
        string='Rincian Set',
        compute='_compute_match_result',
        store=True,
    )
    has_deuce_set = fields.Boolean(
        string='Ada Deuce (Jus)',
        compute='_compute_match_result',
        store=True,
    )
    winner_id = fields.Many2one(
        comodel_name='mini_cup.participant',
        string='Pemenang',
        compute='_compute_match_result',
        store=True,
    )
    loser_id = fields.Many2one(
        comodel_name='mini_cup.participant',
        string='Kalah',
        compute='_compute_match_result',
        store=True,
    )
    is_draw = fields.Boolean(
        string='Seri',
        compute='_compute_match_result',
        store=True,
    )
    notes = fields.Text(string='Catatan Pertandingan')

    @api.depends(
        'division_id.name',
        'stage',
        'pool_id.name',
        'knockout_round',
        'bracket_position',
        'participant_a_id.name',
        'participant_b_id.name',
        'slot_a_label',
        'slot_b_label',
        'is_bye',
        'reference',
    )
    def _compute_name(self):
        ko_labels = dict(self._fields['knockout_round'].selection)
        for rec in self:
            ctx_parts = []
            if rec.division_id:
                ctx_parts.append(rec.division_id.name)
            if rec.stage == 'knockout' and rec.knockout_round:
                ko_txt = ko_labels.get(rec.knockout_round, rec.knockout_round)
                if rec.knockout_round not in ('final', 'third_place') and rec.bracket_position:
                    ko_txt = '%s #%s' % (ko_txt, rec.bracket_position)
                ctx_parts.append(ko_txt)
            elif rec.pool_id:
                ctx_parts.append(rec.pool_id.name)

            prefix = ('[%s] ' % ' - '.join(ctx_parts)) if ctx_parts else ''
            pa_name = rec.participant_a_id.name or rec.slot_a_label or ('BYE' if rec.is_bye else 'TBD')
            pb_name = rec.participant_b_id.name or rec.slot_b_label or ('BYE' if rec.is_bye else 'TBD')
            rec.name = '%s%s vs %s' % (prefix, pa_name, pb_name)

    @api.depends(
        'scoring_type',
        'state',
        'is_bye',
        'is_walkover',
        'walkover_winner',
        'participant_a_id',
        'participant_b_id',
        'direct_score_a',
        'direct_score_b',
        'tournament_id.sets_to_win',
        'tournament_id.points_per_set',
        'tournament_id.walkover_direct_score',
        'tournament_id.allow_draw',
        'set_ids.set_number',
        'set_ids.score_a',
        'set_ids.score_b',
        'set_ids.is_valid',
        'set_ids.is_deuce',
        'set_ids.winner_side',
    )
    def _compute_match_result(self):
        for rec in self:
            sets_a = 0
            sets_b = 0
            pts_a = 0
            pts_b = 0
            winner = False
            loser = False
            is_draw = False
            has_deuce = False
            score_display = '0 - 0'
            summary = ''

            if rec.is_bye:
                winner = rec.participant_a_id or rec.participant_b_id
                loser = False
                score_display = 'BYE'
                summary = _('BYE (Lolos Otomatis)')

            elif rec.is_walkover and rec.walkover_winner in ('a', 'b') and rec.sport_id:
                rules = rec.tournament_id.get_rule_dict()
                w_sets, l_sets, w_pts, l_pts = rec.sport_id.get_walkover_result(rules=rules)
                if rec.walkover_winner == 'a':
                    sets_a, sets_b = w_sets, l_sets
                    pts_a, pts_b = w_pts, l_pts
                    winner = rec.participant_a_id
                    loser = rec.participant_b_id
                else:
                    sets_a, sets_b = l_sets, w_sets
                    pts_a, pts_b = l_pts, w_pts
                    winner = rec.participant_b_id
                    loser = rec.participant_a_id

                if rec.scoring_type == 'set_based':
                    score_display = '%s - %s (WO)' % (sets_a, sets_b)
                else:
                    score_display = '%s - %s (WO)' % (pts_a, pts_b)
                summary = _('WO - %s') % (winner.name if winner else '')

            elif rec.scoring_type == 'set_based':
                ordered_sets = rec.set_ids.sorted('set_number')
                parts = []
                for s in ordered_sets:
                    pts_a += s.score_a
                    pts_b += s.score_b
                    if s.is_deuce:
                        has_deuce = True
                    if s.is_valid:
                        if s.winner_side == 'a':
                            sets_a += 1
                        elif s.winner_side == 'b':
                            sets_b += 1
                    parts.append('%s-%s' % (s.score_a, s.score_b))
                summary = ', '.join(parts)
                score_display = '%s - %s' % (sets_a, sets_b)
                target_sets = rec.tournament_id.sets_to_win or 3
                if sets_a == target_sets and sets_b < target_sets:
                    winner = rec.participant_a_id
                    loser = rec.participant_b_id
                elif sets_b == target_sets and sets_a < target_sets:
                    winner = rec.participant_b_id
                    loser = rec.participant_a_id

            else:
                # score_based (Futsal, Basket, etc.)
                pts_a = rec.direct_score_a
                pts_b = rec.direct_score_b
                score_display = '%s - %s' % (pts_a, pts_b)
                summary = score_display
                if pts_a > pts_b:
                    winner = rec.participant_a_id
                    loser = rec.participant_b_id
                elif pts_b > pts_a:
                    winner = rec.participant_b_id
                    loser = rec.participant_a_id
                elif rec.state == 'done' and rec.tournament_id.allow_draw:
                    is_draw = True

            rec.sets_won_a = sets_a
            rec.sets_won_b = sets_b
            rec.total_points_a = pts_a
            rec.total_points_b = pts_b
            rec.score_display = score_display
            rec.set_score_summary = summary
            rec.has_deuce_set = has_deuce
            rec.winner_id = winner
            rec.loser_id = loser
            rec.is_draw = is_draw

    @api.onchange('tournament_id')
    def _onchange_tournament_id(self):
        if self.tournament_id:
            if self.division_id and self.division_id not in self.tournament_id.division_ids:
                self.division_id = False
            if not self.division_id and len(self.tournament_id.division_ids) == 1:
                self.division_id = self.tournament_id.division_ids[0]
        else:
            self.division_id = False
        self.participant_a_id = False
        self.participant_b_id = False

    @api.onchange('division_id')
    def _onchange_division_id(self):
        if self.participant_a_id and self.participant_a_id.division_id != self.division_id:
            self.participant_a_id = False
        if self.participant_b_id and self.participant_b_id.division_id != self.division_id:
            self.participant_b_id = False

    @api.onchange('is_walkover')
    def _onchange_is_walkover(self):
        if not self.is_walkover:
            self.walkover_winner = False

    @api.onchange('set_ids')
    def _onchange_set_ids_assign_numbers(self):
        """Auto-assign sequential set numbers when adding lines in the form view."""
        used = set()
        next_num = 1
        for line in self.set_ids:
            if not line.set_number or line.set_number in used:
                while next_num in used:
                    next_num += 1
                line.set_number = next_num
            used.add(line.set_number)

    @api.constrains(
        'tournament_id', 'division_id', 'stage', 'pool_id',
        'participant_a_id', 'participant_b_id',
    )
    def _check_participants_and_class_separation(self):
        for rec in self:
            if rec.division_id.sport_id != rec.tournament_id.sport_id:
                raise ValidationError(
                    _('Kelas "%s" bukan milik cabang olahraga "%s".')
                    % (rec.division_id.name, rec.tournament_id.sport_id.name)
                )
            if rec.pool_id:
                if (
                    rec.pool_id.tournament_id != rec.tournament_id
                    or rec.pool_id.division_id != rec.division_id
                ):
                    raise ValidationError(
                        _('Pool "%s" bukan milik kelas "%s" pada turnamen "%s".')
                        % (rec.pool_id.name, rec.division_id.name, rec.tournament_id.name)
                    )
            if rec.stage == 'group':
                if not rec.participant_a_id or not rec.participant_b_id:
                    raise ValidationError(
                        _('Peserta A dan Peserta B wajib diisi untuk pertandingan penyisihan/liga!')
                    )
            if rec.participant_a_id and rec.participant_b_id:
                if rec.participant_a_id == rec.participant_b_id:
                    raise ValidationError(_('Peserta A dan Peserta B tidak boleh sama!'))
            for participant in (rec.participant_a_id, rec.participant_b_id):
                if not participant:
                    continue
                if participant.tournament_id != rec.tournament_id:
                    raise ValidationError(
                        _('Peserta "%s" harus terdaftar pada turnamen "%s".')
                        % (participant.name, rec.tournament_id.name)
                    )
                if participant.division_id != rec.division_id:
                    raise ValidationError(
                        _('Pertandingan hanya boleh mempertemukan peserta dalam Kelas/Grade yang sama! '
                          'Peserta "%s" berada di kelas "%s", bukan "%s".')
                        % (participant.name, participant.division_id.name, rec.division_id.name)
                    )
                if rec.stage == 'group' and rec.pool_id and participant.pool_id != rec.pool_id:
                    raise ValidationError(
                        _('Peserta "%s" bukan anggota "%s". Pertandingan pool harus sesama anggota pool.')
                        % (participant.name, rec.pool_id.name)
                    )

    @api.constrains('direct_score_a', 'direct_score_b')
    def _check_direct_scores(self):
        for rec in self:
            if rec.direct_score_a < 0 or rec.direct_score_b < 0:
                raise ValidationError(_('Skor pertandingan tidak boleh negatif.'))

    @api.constrains(
        'state', 'is_bye', 'is_walkover', 'walkover_winner', 'set_ids',
        'direct_score_a', 'direct_score_b',
    )
    def _check_completed_match(self):
        for rec in self:
            if rec.state == 'done':
                rec._validate_match_completion()

    def _validate_match_completion(self):
        """Strictly validate Best-of-N, 11-point & Deuce rules before marking match done."""
        self.ensure_one()
        if self.is_bye:
            if not (self.participant_a_id or self.participant_b_id):
                raise ValidationError(_('Slot BYE belum memiliki peserta yang lolos otomatis.'))
            return True

        if not self.participant_a_id or not self.participant_b_id:
            raise ValidationError(
                _('Peserta A dan Peserta B harus sudah terisi sebelum menyelesaikan pertandingan.')
            )

        if self.is_walkover:
            if self.walkover_winner not in ('a', 'b'):
                raise ValidationError(_('Pilih pemenang Walkover (WO) terlebih dahulu.'))
            return True

        rules = self.tournament_id.get_rule_dict()
        if rules['scoring_type'] == 'set_based':
            sets_to_win = rules['sets_to_win']
            max_sets = rules['max_sets']
            ordered_sets = self.set_ids.sorted('set_number')

            if not ordered_sets:
                raise ValidationError(
                    _('Isi skor per set terlebih dahulu sebelum menyelesaikan pertandingan.')
                )
            if len(ordered_sets) > max_sets:
                raise ValidationError(
                    _('Jumlah set (%s) melebihi batas maksimal Best of %s (%s set).')
                    % (len(ordered_sets), max_sets, max_sets)
                )

            for expected_num, set_line in enumerate(ordered_sets, start=1):
                if set_line.set_number != expected_num:
                    raise ValidationError(
                        _('Nomor set harus berurutan mulai dari 1 tanpa loncat '
                          '(ditemukan Set %s pada urutan ke-%s).')
                        % (set_line.set_number, expected_num)
                    )

            wins_a = 0
            wins_b = 0
            for set_line in ordered_sets:
                if wins_a >= sets_to_win or wins_b >= sets_to_win:
                    raise ValidationError(
                        _('Pertandingan sudah selesai sebelum Set %s karena salah satu peserta '
                          'sudah mencapai %s set kemenangan (Best of %s). '
                          'Hapus Set %s dan set setelahnya.')
                        % (set_line.set_number, sets_to_win, max_sets, set_line.set_number)
                    )
                is_valid, _is_deuce, winner_side, message = self.sport_id.evaluate_set_score(
                    set_line.score_a,
                    set_line.score_b,
                    rules=rules,
                )
                if not is_valid:
                    raise ValidationError(
                        _('Skor Set %s (%s - %s) tidak valid: %s')
                        % (set_line.set_number, set_line.score_a, set_line.score_b, message)
                    )
                if winner_side == 'a':
                    wins_a += 1
                elif winner_side == 'b':
                    wins_b += 1

            if wins_a != sets_to_win and wins_b != sets_to_win:
                raise ValidationError(
                    _('Pertandingan belum selesai! Dibutuhkan %s set kemenangan (Best of %s), '
                      'sedangkan skor set saat ini baru %s - %s.')
                    % (sets_to_win, max_sets, wins_a, wins_b)
                )
            return True

        # score_based validation
        if self.direct_score_a < 0 or self.direct_score_b < 0:
            raise ValidationError(_('Skor pertandingan tidak boleh negatif.'))
        if self.direct_score_a == self.direct_score_b and (
            self.stage == 'knockout' or not rules['allow_draw']
        ):
            if self.stage == 'knockout':
                raise ValidationError(
                    _('Pertandingan babak Knockout tidak boleh berakhir seri (harus ada pemenang).')
                )
            raise ValidationError(
                _('Cabang olahraga "%s" tidak mengizinkan hasil seri.') % self.sport_id.name
            )
        return True

    def _recompute_affected_standings(self, pairs):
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
        for vals in vals_list:
            if vals.get('reference', _('New')) == _('New'):
                vals['reference'] = (
                    self.env['ir.sequence'].next_by_code('mini_cup.match')
                    or _('New')
                )
        records = super(
            MiniCupMatch, self.with_context(allow_match_set_write=True)
        ).create(vals_list)
        if not self.env.context.get('skip_standing_recompute'):
            done_records = records.filtered(lambda r: r.state == 'done' and r.stage == 'group')
            if done_records:
                pairs = {(r.tournament_id, r.division_id) for r in done_records}
                done_records._recompute_affected_standings(pairs)
        return records

    def write(self, vals):
        was_done_pairs = {
            (r.tournament_id, r.division_id)
            for r in self
            if r.state == 'done' and r.stage == 'group'
        }
        already_locked = any(r.state in ('done', 'cancelled') for r in self)
        ctx_self = (
            self.with_context(allow_match_set_write=True)
            if ('set_ids' in vals and not already_locked)
            else self
        )
        res = super(MiniCupMatch, ctx_self).write(vals)
        if not self.env.context.get('skip_standing_recompute'):
            now_done_pairs = {
                (r.tournament_id, r.division_id)
                for r in self
                if r.state == 'done' and r.stage == 'group'
            }
            affected = was_done_pairs | now_done_pairs
            if affected:
                self._recompute_affected_standings(affected)
        return res

    def unlink(self):
        affected_pairs = {
            (r.tournament_id, r.division_id)
            for r in self
            if r.state == 'done' and r.stage == 'group'
        }
        res = super().unlink()
        if affected_pairs and not self.env.context.get('skip_standing_recompute'):
            self._recompute_affected_standings(affected_pairs)
        return res

    # ------------------------------------------------------------------
    # Workflow & Helper Buttons
    # ------------------------------------------------------------------

    def action_prepare_sets(self):
        """Auto-generate initial set lines (Set 1..sets_to_win) or add the next set up to max_sets."""
        MatchSet = self.env['mini_cup.match.set']
        for rec in self:
            if rec.state in ('done', 'cancelled'):
                raise UserError(_('Kembalikan pertandingan ke Draft terlebih dahulu untuk mengubah set.'))
            if rec.scoring_type != 'set_based':
                continue
            existing_nums = set(rec.set_ids.mapped('set_number'))
            max_sets = rec.tournament_id.max_sets or 5
            sets_to_win = rec.tournament_id.sets_to_win or 3
            if not existing_nums:
                MatchSet.create([
                    {'match_id': rec.id, 'set_number': i, 'score_a': 0, 'score_b': 0}
                    for i in range(1, sets_to_win + 1)
                ])
            else:
                next_num = max(existing_nums) + 1
                if next_num <= max_sets:
                    MatchSet.create({
                        'match_id': rec.id,
                        'set_number': next_num,
                        'score_a': 0,
                        'score_b': 0,
                    })
                else:
                    raise UserError(
                        _('Jumlah set sudah mencapai batas maksimal Best of %s (%s set).')
                        % (max_sets, max_sets)
                    )

    def action_start(self):
        for rec in self:
            if rec.state != 'draft':
                continue
            if not rec.is_bye and (not rec.participant_a_id or not rec.participant_b_id):
                raise UserError(
                    _('Peserta A dan Peserta B harus sudah terisi sebelum memulai pertandingan.')
                )
            rec.state = 'in_progress'
            if rec.scoring_type == 'set_based' and not rec.set_ids and not rec.is_walkover:
                rec.action_prepare_sets()

    def _propagate_knockout_result(self):
        """Advance winner (and loser if 3rd-place playoff exists) to next bracket match."""
        for rec in self:
            if rec.stage != 'knockout' or rec.state != 'done':
                continue
            if rec.next_match_id and rec.next_match_slot in ('a', 'b') and rec.winner_id:
                nxt = rec.next_match_id
                if nxt.state not in ('done', 'cancelled'):
                    field_name = 'participant_a_id' if rec.next_match_slot == 'a' else 'participant_b_id'
                    if getattr(nxt, field_name) != rec.winner_id:
                        nxt.write({field_name: rec.winner_id.id})
                    if nxt.is_bye and nxt.state == 'draft':
                        nxt.action_done()
            if (
                rec.loser_next_match_id
                and rec.loser_next_match_slot in ('a', 'b')
                and rec.loser_id
            ):
                nxt_l = rec.loser_next_match_id
                if nxt_l.state not in ('done', 'cancelled'):
                    field_name = (
                        'participant_a_id' if rec.loser_next_match_slot == 'a' else 'participant_b_id'
                    )
                    if getattr(nxt_l, field_name) != rec.loser_id:
                        nxt_l.write({field_name: rec.loser_id.id})

    def _rollback_knockout_result(self):
        """Clear propagated slots in downstream knockout matches before resetting to draft."""
        for rec in self:
            if rec.stage != 'knockout':
                continue
            for nxt, slot, participant in (
                (rec.next_match_id, rec.next_match_slot, rec.winner_id),
                (rec.loser_next_match_id, rec.loser_next_match_slot, rec.loser_id),
            ):
                if not nxt or slot not in ('a', 'b') or not participant:
                    continue
                field_name = 'participant_a_id' if slot == 'a' else 'participant_b_id'
                if getattr(nxt, field_name) == participant:
                    if nxt.state == 'done':
                        raise UserError(
                            _('Tidak dapat mengembalikan pertandingan "%s" ke Draft karena pertandingan '
                              'babak berikutnya ("%s") sudah Selesai. Kembalikan "%s" ke Draft terlebih dahulu.')
                            % (rec.name, nxt.name, nxt.name)
                        )
                    nxt.write({field_name: False})

    def action_done(self):
        for rec in self:
            rec._validate_match_completion()
        self.write({'state': 'done'})
        # Auto-advance knockout winners
        ko_matches = self.filtered(lambda m: m.stage == 'knockout')
        if ko_matches:
            ko_matches._propagate_knockout_result()
        # Auto-sync completed pools into skeleton knockout brackets
        pool_matches = self.filtered(lambda m: m.stage == 'group' and m.pool_id)
        if pool_matches:
            for tournament in pool_matches.mapped('tournament_id'):
                divs = pool_matches.filtered(lambda m, _t=tournament: m.tournament_id == _t).mapped('division_id')
                tournament.sync_pool_qualifiers_to_knockout(
                    division_ids=divs,
                    only_completed_pools=True,
                )

    def action_cancel(self):
        self._rollback_knockout_result()
        self.write({'state': 'cancelled'})

    def action_reset_draft(self):
        self._rollback_knockout_result()
        self.write({'state': 'draft'})


class MiniCupMatchSet(models.Model):
    _name = 'mini_cup.match.set'
    _description = 'Skor Per Set Pertandingan Mini Cup'
    _order = 'set_number asc, id asc'

    match_id = fields.Many2one(
        comodel_name='mini_cup.match',
        string='Pertandingan',
        required=True,
        ondelete='cascade',
    )
    match_state = fields.Selection(
        related='match_id.state',
        readonly=True,
    )
    set_number = fields.Integer(
        string='Set Ke-',
        required=True,
        default=1,
    )
    score_a = fields.Integer(
        string='Skor A',
        required=True,
        default=0,
    )
    score_b = fields.Integer(
        string='Skor B',
        required=True,
        default=0,
    )
    winner_side = fields.Selection(
        selection=[
            ('a', 'Peserta A'),
            ('b', 'Peserta B'),
            ('none', '-'),
        ],
        string='Pemenang Set',
        compute='_compute_set_status',
        store=True,
    )
    winner_id = fields.Many2one(
        comodel_name='mini_cup.participant',
        string='Pemenang',
        compute='_compute_set_status',
        store=True,
    )
    is_deuce = fields.Boolean(
        string='Deuce (Jus)',
        compute='_compute_set_status',
        store=True,
    )
    is_valid = fields.Boolean(
        string='Valid',
        compute='_compute_set_status',
        store=True,
    )
    validation_note = fields.Char(
        string='Status Set',
        compute='_compute_set_status',
    )

    _sql_constraints = [
        (
            'match_set_number_unique',
            'UNIQUE(match_id, set_number)',
            'Nomor set tidak boleh duplikat dalam satu pertandingan!',
        ),
    ]

    @api.depends(
        'score_a',
        'score_b',
        'match_id.sport_id',
        'match_id.participant_a_id',
        'match_id.participant_b_id',
        'match_id.tournament_id.points_per_set',
        'match_id.tournament_id.use_deuce',
        'match_id.tournament_id.deuce_min_diff',
        'match_id.tournament_id.max_point_cap',
    )
    def _compute_set_status(self):
        for rec in self:
            if not rec.match_id or not rec.match_id.sport_id:
                rec.is_valid = False
                rec.is_deuce = False
                rec.winner_side = 'none'
                rec.winner_id = False
                rec.validation_note = ''
                continue

            rules = rec.match_id.tournament_id.get_rule_dict()
            is_valid, is_deuce, winner_side, message = rec.match_id.sport_id.evaluate_set_score(
                rec.score_a,
                rec.score_b,
                rules=rules,
            )
            rec.is_valid = is_valid
            rec.is_deuce = is_deuce
            rec.winner_side = winner_side
            rec.validation_note = message
            if winner_side == 'a':
                rec.winner_id = rec.match_id.participant_a_id
            elif winner_side == 'b':
                rec.winner_id = rec.match_id.participant_b_id
            else:
                rec.winner_id = False

    @api.constrains('set_number', 'score_a', 'score_b')
    def _check_set_bounds(self):
        for rec in self:
            if rec.set_number < 1:
                raise ValidationError(_('Nomor set minimal harus 1.'))
            if rec.score_a < 0 or rec.score_b < 0:
                raise ValidationError(_('Skor set tidak boleh negatif.'))
            max_sets = rec.match_id.tournament_id.max_sets
            if max_sets and rec.set_number > max_sets:
                raise ValidationError(
                    _('Set ke-%s melebihi batas maksimal Best of %s (%s set).')
                    % (rec.set_number, max_sets, max_sets)
                )

    @api.model_create_multi
    def create(self, vals_list):
        Match = self.env['mini_cup.match']
        allow_write = self.env.context.get('allow_match_set_write')
        max_by_match = {}
        for vals in vals_list:
            match_id = vals.get('match_id')
            if match_id:
                match = Match.browse(match_id)
                if not allow_write and match.state in ('done', 'cancelled'):
                    raise UserError(
                        _('Tidak dapat menambah set pada pertandingan yang sudah Selesai/Dibatalkan. '
                          'Kembalikan ke Draft terlebih dahulu.')
                    )
                if not vals.get('set_number'):
                    if match_id not in max_by_match:
                        max_by_match[match_id] = max(match.set_ids.mapped('set_number') or [0])
                    max_by_match[match_id] += 1
                    vals['set_number'] = max_by_match[match_id]
                else:
                    current_max = max_by_match.get(
                        match_id, max(match.set_ids.mapped('set_number') or [0])
                    )
                    max_by_match[match_id] = max(current_max, vals['set_number'])
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.context.get('allow_match_set_write'):
            for rec in self:
                if rec.match_id.state in ('done', 'cancelled'):
                    raise UserError(
                        _('Tidak dapat mengubah skor set pada pertandingan yang sudah Selesai/Dibatalkan. '
                          'Kembalikan ke Draft terlebih dahulu.')
                    )
        return super().write(vals)

    def unlink(self):
        if not self.env.context.get('allow_match_set_write'):
            for rec in self:
                if rec.match_id.state in ('done', 'cancelled'):
                    raise UserError(
                        _('Tidak dapat menghapus set pada pertandingan yang sudah Selesai/Dibatalkan. '
                          'Kembalikan ke Draft terlebih dahulu.')
                    )
        return super().unlink()
