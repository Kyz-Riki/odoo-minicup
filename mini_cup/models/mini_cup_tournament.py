from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError


def _neg_ratio_key(won, lost):
    """Return a strictly ordered negated ratio tuple for ascending Python sort.

    Higher ratio sorts first (smaller tuple):
      6-0 -> (-2, -6.0)
      3-0 -> (-2, -3.0)
      3-1 -> (-1, -3.0)
      3-2 -> (-1, -1.5)
      0-0 / 0-3 -> (0, 0.0)
    """
    if won > 0 and lost == 0:
        return (-2, -float(won))
    if won > 0 and lost > 0:
        return (-1, -(float(won) / float(lost)))
    return (0, 0.0)


def _display_ratio(won, lost):
    """Return a clean finite float ratio for storing/displaying in standings."""
    if lost > 0:
        return round(float(won) / float(lost), 3)
    if won > 0:
        return round(float(won), 3)
    return 0.0


class MiniCupTournament(models.Model):
    _name = 'mini_cup.tournament'
    _description = 'Turnamen Mini Cup'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'date_start desc, id desc'

    def _default_sport_id(self):
        return self.env.ref('mini_cup.sport_table_tennis', raise_if_not_found=False)

    def _default_division_ids(self):
        sport = self._default_sport_id()
        if sport:
            return [
                (6, 0, sport.division_ids.filtered(lambda d: d.active and d.default_in_tournament).ids)
            ]
        return False

    name = fields.Char(
        string='Nama Turnamen',
        required=True,
        tracking=True,
    )
    code = fields.Char(
        string='Kode Turnamen',
        readonly=True,
        copy=False,
        default=lambda self: _('New'),
    )
    sport_id = fields.Many2one(
        comodel_name='mini_cup.sport',
        string='Cabang Olahraga',
        required=True,
        default=_default_sport_id,
        tracking=True,
    )
    scoring_type = fields.Selection(
        related='sport_id.scoring_type',
        store=True,
        readonly=True,
    )
    date_start = fields.Date(
        string='Tanggal Mulai',
        default=fields.Date.context_today,
        tracking=True,
    )
    date_end = fields.Date(
        string='Tanggal Selesai',
        tracking=True,
    )
    location = fields.Char(
        string='Lokasi / Venue',
    )
    state = fields.Selection(
        selection=[
            ('draft', 'Draft'),
            ('ongoing', 'Berlangsung'),
            ('done', 'Selesai'),
            ('cancelled', 'Dibatalkan'),
        ],
        string='Status',
        default='draft',
        required=True,
        tracking=True,
    )
    tournament_format = fields.Selection(
        selection=[
            ('league', 'Liga (Full Round Robin)'),
            ('pool_knockout', 'Penyisihan Pool + Knockout'),
            ('knockout_only', 'Knockout Langsung'),
        ],
        string='Format Turnamen',
        default='pool_knockout',
        required=True,
        tracking=True,
        help='Pilih format kompetisi: Liga penuh, Penyisihan Pool lalu Sistem Gugur (Knockout), '
             'atau langsung Knockout.',
    )
    third_place_mode = fields.Selection(
        selection=[
            ('shared', 'Juara 3 Bersama (2 Kalah Semifinal)'),
            ('playoff', 'Pertandingan Perebutan Juara 3'),
        ],
        string='Penentuan Juara 3',
        default='shared',
        required=True,
        tracking=True,
    )
    bc_division_mode = fields.Selection(
        selection=[
            ('separate', 'Pisah (Grade B & Grade C)'),
            ('merged', 'Gabung (Grade B & C)'),
        ],
        string='Mode Grade B & C',
        default='separate',
        required=True,
        tracking=True,
        help='Pilih apakah Grade B dan Grade C dipisah menjadi 2 kelas atau digabung menjadi 1 kelas '
             '(seperti konsep Grade A+ & A). Bisa diubah sebelum ada peserta terdaftar.',
    )
    has_bc_mode_options = fields.Boolean(
        string='Punya Opsi Gabung B & C',
        compute='_compute_has_bc_mode_options',
    )
    division_ids = fields.Many2many(
        comodel_name='mini_cup.division',
        relation='mini_cup_tournament_division_rel',
        column1='tournament_id',
        column2='division_id',
        string='Kelas / Grade Aktif',
        domain="[('sport_id', '=', sport_id)]",
        default=_default_division_ids,
        help='Setiap kelas/grade memiliki jadwal pertandingan dan tabel klasemen yang terpisah.',
    )

    # Tournament-level rule snapshot (copied from sport, customizable per tournament)
    sets_to_win = fields.Integer(
        string='Set untuk Menang',
        default=3,
    )
    max_sets = fields.Integer(
        string='Maksimal Set (Best of)',
        compute='_compute_max_sets',
        store=True,
    )
    best_of_label = fields.Char(
        string='Format Pertandingan',
        compute='_compute_max_sets',
    )
    points_per_set = fields.Integer(
        string='Poin per Set',
        default=11,
    )
    use_deuce = fields.Boolean(
        string='Sistem Deuce (Jus)',
        default=True,
    )
    deuce_min_diff = fields.Integer(
        string='Selisih Minimal Deuce',
        default=2,
    )
    max_point_cap = fields.Integer(
        string='Batas Maksimal Poin Deuce',
        default=0,
    )
    allow_draw = fields.Boolean(
        string='Izinkan Hasil Seri',
        default=False,
    )
    win_points = fields.Integer(
        string='Poin Menang',
        default=2,
    )
    draw_points = fields.Integer(
        string='Poin Seri',
        default=1,
    )
    loss_points = fields.Integer(
        string='Poin Kalah (Main)',
        default=1,
    )
    forfeit_loss_points = fields.Integer(
        string='Poin Kalah WO',
        default=0,
    )
    walkover_direct_score = fields.Integer(
        string='Skor WO (Sistem Skor)',
        default=3,
    )

    participant_ids = fields.One2many(
        comodel_name='mini_cup.participant',
        inverse_name='tournament_id',
        string='Peserta',
    )
    pool_ids = fields.One2many(
        comodel_name='mini_cup.pool',
        inverse_name='tournament_id',
        string='Pool Penyisihan',
    )
    match_ids = fields.One2many(
        comodel_name='mini_cup.match',
        inverse_name='tournament_id',
        string='Pertandingan',
    )
    standing_ids = fields.One2many(
        comodel_name='mini_cup.standing',
        inverse_name='tournament_id',
        string='Klasemen',
    )
    available_registration_ids = fields.Many2many(
        comodel_name='tournament.registration',
        compute='_compute_available_registration_ids',
        string='Registrasi Tersedia',
    )

    participant_count = fields.Integer(
        string='Peserta',
        compute='_compute_counts',
    )
    pool_count = fields.Integer(
        string='Pool',
        compute='_compute_counts',
    )
    match_count = fields.Integer(
        string='Pertandingan',
        compute='_compute_counts',
    )
    match_done_count = fields.Integer(
        string='Pertandingan Selesai',
        compute='_compute_counts',
    )
    knockout_match_count = fields.Integer(
        string='Match Knockout',
        compute='_compute_counts',
    )
    standing_count = fields.Integer(
        string='Baris Klasemen',
        compute='_compute_counts',
    )
    notes = fields.Text(string='Catatan Turnamen')

    _RULE_FIELDS = (
        'sets_to_win',
        'points_per_set',
        'use_deuce',
        'deuce_min_diff',
        'max_point_cap',
        'allow_draw',
        'win_points',
        'draw_points',
        'loss_points',
        'forfeit_loss_points',
        'walkover_direct_score',
    )

    @api.depends('sets_to_win', 'scoring_type', 'points_per_set', 'use_deuce')
    def _compute_max_sets(self):
        for rec in self:
            sets_to_win = max(rec.sets_to_win or 0, 0)
            rec.max_sets = (sets_to_win * 2 - 1) if sets_to_win else 0
            if rec.scoring_type == 'set_based' and sets_to_win:
                deuce_txt = _('Deuce/Jus') if rec.use_deuce else _('Tanpa Deuce')
                rec.best_of_label = _('Best of %s (%s Set, %s Poin, %s)') % (
                    rec.max_sets,
                    sets_to_win,
                    rec.points_per_set,
                    deuce_txt,
                )
            elif rec.scoring_type == 'score_based':
                rec.best_of_label = _('Sistem Skor / Gol')
            else:
                rec.best_of_label = '-'

    def _compute_counts(self):
        for rec in self:
            rec.participant_count = len(rec.participant_ids)
            rec.pool_count = len(rec.pool_ids)
            rec.match_count = len(rec.match_ids)
            rec.match_done_count = len(rec.match_ids.filtered(lambda m: m.state == 'done'))
            rec.knockout_match_count = len(rec.match_ids.filtered(lambda m: m.stage == 'knockout'))
            rec.standing_count = len(rec.standing_ids)

    @api.depends('sport_id')
    def _compute_available_registration_ids(self):
        Registration = self.env['tournament.registration']
        for rec in self:
            domain = [('active', '=', True), ('state', '=', 'registered')]
            if rec.sport_id:
                bool_field, _grade_field = rec.sport_id.get_registration_mapping()
                if bool_field and bool_field in Registration._fields:
                    domain.append((bool_field, '=', True))
            rec.available_registration_ids = Registration.search(domain)

    def resolve_division_for_grade(self, grade_key):
        """Find the tournament division matching `grade_key` (e.g. a_plus/a -> Grade A+ & A)."""
        self.ensure_one()
        norm_grade = self.env['mini_cup.division'].normalize_grade_key(grade_key)
        if not norm_grade or norm_grade == 'other':
            return self.env['mini_cup.division']
        candidate_divisions = self.division_ids or self.sport_id.division_ids.filtered('active')
        for division in candidate_divisions:
            if norm_grade in division.get_allowed_grade_set():
                return division
        return self.env['mini_cup.division']

    def import_participants_from_registration(
        self,
        registered_only=True,
        default_division=False,
        skip_without_grade=False,
    ):
        """Import employees registered in `tournament.registration` into this tournament.

        Returns dict: {'created': recordset, 'skipped_existing': int, 'skipped_no_division': int}
        """
        self.ensure_one()
        Registration = self.env['tournament.registration']
        Participant = self.env['mini_cup.participant']

        domain = [('active', '=', True)]
        if registered_only:
            domain.append(('state', '=', 'registered'))
        else:
            domain.append(('state', '!=', 'cancelled'))

        bool_field, grade_field = self.sport_id.get_registration_mapping()
        if bool_field and bool_field in Registration._fields:
            domain.append((bool_field, '=', True))

        registrations = Registration.search(domain, order='id asc')

        existing_participants = Participant.search([
            ('tournament_id', '=', self.id),
            ('active', '=', True),
        ])
        existing_emp_ids = set(existing_participants.mapped('employee_id').ids)
        existing_reg_ids = set(existing_participants.mapped('registration_id').ids)
        existing_names = {
            (p.division_id.id, (p.name or '').strip().lower())
            for p in existing_participants
        }

        valid_grades = {k for k, _lbl in Participant._fields['player_grade'].selection}
        Division = self.env['mini_cup.division']
        vals_list = []
        skipped_existing = 0
        skipped_no_division = 0
        skipped_details = []

        for reg in registrations:
            emp = reg.employee_id
            if not emp:
                continue
            if reg.id in existing_reg_ids or emp.id in existing_emp_ids:
                skipped_existing += 1
                continue

            raw_grade = False
            grade_val = False
            if grade_field and grade_field in reg._fields:
                raw_grade = getattr(reg, grade_field, False)
                norm_grade = Division.normalize_grade_key(raw_grade)
                if norm_grade in valid_grades:
                    grade_val = norm_grade

            division = self.resolve_division_for_grade(grade_val) if grade_val else False
            if not division:
                if skip_without_grade or not default_division:
                    skipped_no_division += 1
                    skipped_details.append(
                        _('%s (grade=%s)') % (emp.name, raw_grade or '-')
                    )
                    continue
                division = default_division
                allowed_set = division.get_allowed_grade_set()
                if not grade_val or (allowed_set and grade_val not in allowed_set):
                    grade_val = 'other'

            key = (division.id, (emp.name or '').strip().lower())
            if key in existing_names:
                skipped_existing += 1
                continue

            vals_list.append({
                'tournament_id': self.id,
                'registration_id': reg.id,
                'employee_id': emp.id,
                'name': emp.name,
                'department': emp.department_id.name or '',
                'player_grade': grade_val or False,
                'division_id': division.id,
            })
            existing_emp_ids.add(emp.id)
            existing_reg_ids.add(reg.id)
            existing_names.add(key)

        created = Participant
        if vals_list:
            created = Participant.with_context(skip_standing_recompute=True).create(vals_list)
            self.recompute_standings(division_ids=created.mapped('division_id'))

        return {
            'created': created,
            'skipped_existing': skipped_existing,
            'skipped_no_division': skipped_no_division,
            'skipped_details': skipped_details,
        }

    @api.depends('sport_id', 'sport_id.division_ids', 'sport_id.division_ids.allowed_grades', 'sport_id.division_ids.active')
    def _compute_has_bc_mode_options(self):
        for rec in self:
            sep_b, sep_c, merged_bc = rec._get_bc_mode_divisions()
            rec.has_bc_mode_options = bool(merged_bc and (sep_b or sep_c))

    def _get_bc_mode_divisions(self, sport=None):
        """Return tuple (separate_b, separate_c, merged_bc) divisions for `sport`."""
        sport = sport or self.sport_id
        Division = self.env['mini_cup.division']
        if not sport:
            return Division, Division, Division
        divs = sport.division_ids.filtered('active')
        sep_b = divs.filtered(lambda d: d.get_allowed_grade_set() == {'b'})[:1]
        sep_c = divs.filtered(lambda d: d.get_allowed_grade_set() == {'c'})[:1]
        merged_bc = divs.filtered(lambda d: d.get_allowed_grade_set() == {'b', 'c'})[:1]
        return sep_b, sep_c, merged_bc

    def _apply_bc_mode_to_divisions(self, divisions, mode, sport=None):
        """Swap separate B/C divisions with merged B & C division according to `mode`."""
        sep_b, sep_c, merged_bc = self._get_bc_mode_divisions(sport=sport)
        if not merged_bc or not (sep_b or sep_c):
            return divisions
        if mode == 'merged':
            return (divisions - sep_b - sep_c) | merged_bc
        return (divisions - merged_bc) | sep_b | sep_c

    def _check_removed_divisions_empty(self, old_divisions, new_divisions):
        """Prevent removing divisions from a tournament that already has active participants in them."""
        removed = old_divisions - new_divisions
        if not removed:
            return
        Participant = self.env['mini_cup.participant']
        for div in removed:
            count = Participant.search_count([
                ('tournament_id', '=', self.id),
                ('division_id', '=', div.id),
                ('active', '=', True),
            ])
            if count:
                raise ValidationError(
                    _('Kelas "%s" tidak dapat dihapus/diganti karena sudah memiliki %s peserta terdaftar. '
                      'Hapus atau pindahkan peserta terkait terlebih dahulu.')
                    % (div.name, count)
                )

    @api.onchange('bc_division_mode')
    def _onchange_bc_division_mode(self):
        if not self.sport_id or not self.bc_division_mode:
            return
        new_divs = self._apply_bc_mode_to_divisions(self.division_ids, self.bc_division_mode)
        self.division_ids = [(6, 0, new_divs.ids)]

    @api.onchange('sport_id')
    def _onchange_sport_id(self):
        if self.sport_id:
            for field_name in self._RULE_FIELDS:
                setattr(self, field_name, getattr(self.sport_id, field_name))
            self.bc_division_mode = 'separate'
            default_divs = self.sport_id.division_ids.filtered(
                lambda d: d.active and d.default_in_tournament
            )
            self.division_ids = [(6, 0, default_divs.ids)]
        else:
            self.bc_division_mode = 'separate'
            self.division_ids = [(5, 0, 0)]

    @api.constrains('date_start', 'date_end')
    def _check_dates(self):
        for rec in self:
            if rec.date_start and rec.date_end and rec.date_end < rec.date_start:
                raise ValidationError(
                    _('Tanggal selesai tidak boleh lebih awal dari tanggal mulai.')
                )

    @api.constrains('division_ids', 'sport_id')
    def _check_divisions_sport(self):
        for rec in self:
            invalid_divs = rec.division_ids.filtered(lambda d: d.sport_id != rec.sport_id)
            if invalid_divs:
                raise ValidationError(
                    _('Kelas %s bukan milik cabang olahraga %s.')
                    % (', '.join(invalid_divs.mapped('name')), rec.sport_id.name)
                )
            seen_grades = {}
            for div in rec.division_ids:
                for grade_key in div.get_allowed_grade_set():
                    if grade_key in seen_grades:
                        grade_label = grade_key.upper().replace('_', '+')
                        raise ValidationError(
                            _('Kelas "%s" dan "%s" tidak boleh aktif bersamaan karena sama-sama '
                              'menampung Grade %s. Gunakan Mode Grade B & C (Pisah atau Gabung).')
                            % (seen_grades[grade_key].name, div.name, grade_label)
                        )
                    seen_grades[grade_key] = div

    @api.constrains(
        'sets_to_win', 'points_per_set', 'use_deuce', 'deuce_min_diff',
        'max_point_cap', 'win_points', 'draw_points', 'loss_points',
        'forfeit_loss_points', 'walkover_direct_score',
    )
    def _check_rule_values(self):
        for rec in self:
            if rec.scoring_type == 'set_based':
                if rec.sets_to_win < 1:
                    raise ValidationError(_('Set untuk menang minimal harus 1.'))
                if rec.points_per_set < 1:
                    raise ValidationError(_('Poin per set minimal harus 1.'))
                if rec.use_deuce and rec.deuce_min_diff < 1:
                    raise ValidationError(_('Selisih minimal deuce minimal harus 1.'))
                if rec.max_point_cap < 0:
                    raise ValidationError(_('Batas maksimal poin deuce tidak boleh negatif.'))
                if rec.max_point_cap > 0 and rec.max_point_cap <= rec.points_per_set:
                    raise ValidationError(
                        _('Batas maksimal poin deuce harus lebih besar dari Poin per Set (%s), atau isi 0 untuk tanpa batas.')
                        % rec.points_per_set
                    )
            if any(
                val < 0
                for val in (
                    rec.win_points,
                    rec.draw_points,
                    rec.loss_points,
                    rec.forfeit_loss_points,
                    rec.walkover_direct_score,
                )
            ):
                raise ValidationError(_('Nilai poin klasemen dan skor WO tidak boleh negatif.'))

    @api.model_create_multi
    def create(self, vals_list):
        Sport = self.env['mini_cup.sport']
        for vals in vals_list:
            if vals.get('code', _('New')) == _('New'):
                vals['code'] = (
                    self.env['ir.sequence'].next_by_code('mini_cup.tournament')
                    or _('New')
                )
            sport_id = vals.get('sport_id')
            if sport_id:
                sport = Sport.browse(sport_id)
                for field_name in self._RULE_FIELDS:
                    if field_name not in vals:
                        vals[field_name] = getattr(sport, field_name)
                if 'division_ids' not in vals:
                    default_divs = sport.division_ids.filtered(
                        lambda d: d.active and d.default_in_tournament
                    )
                    mode = vals.get('bc_division_mode', 'separate')
                    resolved_divs = self._apply_bc_mode_to_divisions(
                        default_divs, mode, sport=sport
                    )
                    if resolved_divs:
                        vals['division_ids'] = [(6, 0, resolved_divs.ids)]
        return super().create(vals_list)

    def write(self, vals):
        old_divisions_map = {rec.id: rec.division_ids for rec in self}
        res = super().write(vals)
        if 'bc_division_mode' in vals and 'division_ids' not in vals:
            for rec in self:
                old_divs = old_divisions_map[rec.id]
                new_divs = rec._apply_bc_mode_to_divisions(old_divs, vals['bc_division_mode'])
                if new_divs != old_divs:
                    rec._check_removed_divisions_empty(old_divs, new_divs)
                    super(MiniCupTournament, rec).write({'division_ids': [(6, 0, new_divs.ids)]})
        elif 'division_ids' in vals:
            for rec in self:
                rec._check_removed_divisions_empty(old_divisions_map[rec.id], rec.division_ids)
        point_fields = {'win_points', 'draw_points', 'loss_points', 'forfeit_loss_points'}
        if point_fields.intersection(vals.keys()):
            self.recompute_standings()
        return res

    def get_rule_dict(self):
        """Return effective rule dictionary for this tournament."""
        self.ensure_one()
        return {
            'scoring_type': self.scoring_type,
            'sets_to_win': self.sets_to_win,
            'max_sets': self.max_sets,
            'points_per_set': self.points_per_set,
            'use_deuce': self.use_deuce,
            'deuce_min_diff': self.deuce_min_diff,
            'max_point_cap': self.max_point_cap,
            'allow_draw': self.allow_draw,
            'win_points': self.win_points,
            'draw_points': self.draw_points,
            'loss_points': self.loss_points,
            'forfeit_loss_points': self.forfeit_loss_points,
            'walkover_direct_score': self.walkover_direct_score,
        }

    # ------------------------------------------------------------------
    # State actions
    # ------------------------------------------------------------------

    def action_start(self):
        for rec in self:
            if not rec.division_ids:
                raise UserError(_('Pilih minimal 1 Kelas / Grade sebelum memulai turnamen.'))
            rec.state = 'ongoing'
        self.recompute_standings()

    def action_done(self):
        self.write({'state': 'done'})
        self.recompute_standings()

    def action_cancel(self):
        self.write({'state': 'cancelled'})

    def action_reset_draft(self):
        self.write({'state': 'draft'})

    def action_recompute_standings(self):
        self.recompute_standings()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Klasemen Diperbarui'),
                'message': _('Perhitungan klasemen untuk seluruh kelas telah berhasil diperbarui.'),
                'type': 'success',
                'sticky': False,
            },
        }

    # ------------------------------------------------------------------
    # Standings Engine (strictly separated per division)
    # ------------------------------------------------------------------

    def _init_stat_bucket(self, participant):
        return {
            'participant_id': participant.id,
            'name': participant.name or '',
            'matches_played': 0,
            'wins': 0,
            'draws': 0,
            'losses': 0,
            'walkover_losses': 0,
            'sets_won': 0,
            'sets_lost': 0,
            'points_scored': 0,
            'points_conceded': 0,
            'standing_points': 0,
        }

    def _accumulate_match_stats(self, stats, match):
        """Accumulate a single completed match into `stats` dict keyed by participant_id.

        Designed to be easily overridden/extended for future sports.
        """
        self.ensure_one()
        pa = match.participant_a_id.id
        pb = match.participant_b_id.id
        if pa not in stats or pb not in stats:
            return

        stat_a = stats[pa]
        stat_b = stats[pb]

        stat_a['matches_played'] += 1
        stat_b['matches_played'] += 1

        if self.scoring_type == 'set_based':
            stat_a['sets_won'] += match.sets_won_a
            stat_a['sets_lost'] += match.sets_won_b
            stat_b['sets_won'] += match.sets_won_b
            stat_b['sets_lost'] += match.sets_won_a

        stat_a['points_scored'] += match.total_points_a
        stat_a['points_conceded'] += match.total_points_b
        stat_b['points_scored'] += match.total_points_b
        stat_b['points_conceded'] += match.total_points_a

        if match.is_draw:
            stat_a['draws'] += 1
            stat_b['draws'] += 1
            stat_a['standing_points'] += self.draw_points
            stat_b['standing_points'] += self.draw_points
        elif match.winner_id.id == pa:
            stat_a['wins'] += 1
            stat_a['standing_points'] += self.win_points
            stat_b['losses'] += 1
            if match.is_walkover:
                stat_b['walkover_losses'] += 1
                stat_b['standing_points'] += self.forfeit_loss_points
            else:
                stat_b['standing_points'] += self.loss_points
        elif match.winner_id.id == pb:
            stat_b['wins'] += 1
            stat_b['standing_points'] += self.win_points
            stat_a['losses'] += 1
            if match.is_walkover:
                stat_a['walkover_losses'] += 1
                stat_a['standing_points'] += self.forfeit_loss_points
            else:
                stat_a['standing_points'] += self.loss_points

    def _rank_division_participants(self, participants, matches):
        """Compute full stats and ranked participant IDs for ONE division.

        Ranking order:
          1. Total Standing Points (DESC)
          2. Head-to-Head mini-table among participants tied on Standing Points:
             - H2H Standing Points (DESC)
             - H2H Set Diff (DESC) & H2H Set Ratio (DESC)
             - H2H Point Diff (DESC) & H2H Point Ratio (DESC)
          3. Overall Wins (DESC)
          4. Overall Set Diff (DESC) & Set Ratio (DESC)
          5. Overall Point Diff (DESC) & Point Ratio (DESC)
          6. Overall Points Scored (DESC)
          7. Participant Name (ASC)
        """
        self.ensure_one()
        stats = {p.id: self._init_stat_bucket(p) for p in participants}
        part_by_id = {p.id: p for p in participants}
        for match in matches:
            self._accumulate_match_stats(stats, match)

        # Group by standing_points to apply Head-to-Head tiebreaker among tied participants
        by_points = {}
        for pid, bucket in stats.items():
            by_points.setdefault(bucket['standing_points'], []).append(pid)

        ranked_pids = []
        for _pts in sorted(by_points.keys(), reverse=True):
            tied_pids = by_points[_pts]
            if len(tied_pids) == 1:
                ranked_pids.extend(tied_pids)
                continue

            tied_set = set(tied_pids)
            h2h_stats = {
                pid: self._init_stat_bucket(part_by_id[pid])
                for pid in tied_pids
            }
            for match in matches:
                if (
                    match.participant_a_id.id in tied_set
                    and match.participant_b_id.id in tied_set
                ):
                    self._accumulate_match_stats(h2h_stats, match)

            def _tie_sort_key(pid):
                ov = stats[pid]
                h2h = h2h_stats[pid]
                ov_set_diff = ov['sets_won'] - ov['sets_lost']
                ov_pt_diff = ov['points_scored'] - ov['points_conceded']
                h2h_set_diff = h2h['sets_won'] - h2h['sets_lost']
                h2h_pt_diff = h2h['points_scored'] - h2h['points_conceded']
                return (
                    -h2h['standing_points'],
                    -h2h_set_diff,
                    _neg_ratio_key(h2h['sets_won'], h2h['sets_lost']),
                    -h2h_pt_diff,
                    _neg_ratio_key(h2h['points_scored'], h2h['points_conceded']),
                    -ov['wins'],
                    -ov_set_diff,
                    _neg_ratio_key(ov['sets_won'], ov['sets_lost']),
                    -ov_pt_diff,
                    _neg_ratio_key(ov['points_scored'], ov['points_conceded']),
                    -ov['points_scored'],
                    ov['name'].lower(),
                )

            ranked_pids.extend(sorted(tied_pids, key=_tie_sort_key))

        return ranked_pids, stats

    def recompute_standings(self, division_ids=None):
        """Recompute stored `mini_cup.standing` rows separately per division (and per pool if pools exist)."""
        Standing = self.env['mini_cup.standing'].sudo()
        Participant = self.env['mini_cup.participant']
        Match = self.env['mini_cup.match']
        Pool = self.env['mini_cup.pool']
        now = fields.Datetime.now()

        for tournament in self:
            if division_ids:
                divisions = division_ids
            else:
                divisions = (
                    tournament.division_ids
                    | tournament.participant_ids.mapped('division_id')
                    | tournament.standing_ids.mapped('division_id')
                )

            for division in divisions:
                participants = Participant.search([
                    ('tournament_id', '=', tournament.id),
                    ('division_id', '=', division.id),
                    ('active', '=', True),
                ])
                done_group_matches = Match.search([
                    ('tournament_id', '=', tournament.id),
                    ('division_id', '=', division.id),
                    ('stage', '=', 'group'),
                    ('state', '=', 'done'),
                ])

                existing_standings = Standing.search([
                    ('tournament_id', '=', tournament.id),
                    ('division_id', '=', division.id),
                ])
                existing_by_pid = {s.participant_id.id: s for s in existing_standings}

                active_pid_set = set(participants.ids)
                stale_standings = existing_standings.filtered(
                    lambda s: s.participant_id.id not in active_pid_set
                )
                if stale_standings:
                    stale_standings.unlink()

                # Group participants by pool_id (Pool() empty recordset for non-pool / league mode)
                buckets_by_pool = {}
                for p in participants:
                    pool_key = p.pool_id if p.pool_id else Pool
                    buckets_by_pool.setdefault(pool_key, Participant)
                    buckets_by_pool[pool_key] |= p

                to_create = []
                for pool, pool_participants in buckets_by_pool.items():
                    if pool:
                        pool_matches = done_group_matches.filtered(
                            lambda m, _p=pool: m.pool_id == _p
                        )
                    else:
                        pool_matches = done_group_matches.filtered(lambda m: not m.pool_id)

                    ranked_pids, stats = tournament._rank_division_participants(
                        pool_participants, pool_matches
                    )
                    has_played_in_pool = bool(pool_matches)

                    for rank_idx, pid in enumerate(ranked_pids, start=1):
                        bucket = stats[pid]
                        set_diff = bucket['sets_won'] - bucket['sets_lost']
                        point_diff = bucket['points_scored'] - bucket['points_conceded']
                        is_qualified = bool(
                            pool
                            and has_played_in_pool
                            and rank_idx <= (pool.qualifiers_count or 1)
                        )
                        vals = {
                            'tournament_id': tournament.id,
                            'division_id': division.id,
                            'participant_id': pid,
                            'rank': rank_idx,
                            'matches_played': bucket['matches_played'],
                            'wins': bucket['wins'],
                            'draws': bucket['draws'],
                            'losses': bucket['losses'],
                            'walkover_losses': bucket['walkover_losses'],
                            'sets_won': bucket['sets_won'],
                            'sets_lost': bucket['sets_lost'],
                            'set_diff': set_diff,
                            'set_ratio': _display_ratio(bucket['sets_won'], bucket['sets_lost']),
                            'points_scored': bucket['points_scored'],
                            'points_conceded': bucket['points_conceded'],
                            'point_diff': point_diff,
                            'point_ratio': _display_ratio(
                                bucket['points_scored'], bucket['points_conceded']
                            ),
                            'standing_points': bucket['standing_points'],
                            'is_qualified': is_qualified,
                            'last_updated': now,
                        }
                        if pid in existing_by_pid:
                            existing_by_pid[pid].write(vals)
                        else:
                            to_create.append(vals)

                if to_create:
                    Standing.create(to_create)

    def sync_pool_qualifiers_to_knockout(self, division_ids=None, only_completed_pools=True):
        """Fill skeleton knockout match slots from completed pool standings."""
        Match = self.env['mini_cup.match']
        Standing = self.env['mini_cup.standing']
        updated_count = 0

        for tournament in self:
            domain = [
                ('tournament_id', '=', tournament.id),
                ('stage', '=', 'knockout'),
                ('state', '=', 'draft'),
                '|',
                ('source_pool_a_id', '!=', False),
                ('source_pool_b_id', '!=', False),
            ]
            if division_ids:
                domain.append(('division_id', 'in', division_ids.ids))

            ko_matches = Match.search(domain)
            for match in ko_matches:
                vals = {}
                if match.source_pool_a_id:
                    pool_a = match.source_pool_a_id
                    if not only_completed_pools or pool_a.is_completed:
                        st_a = Standing.search([
                            ('tournament_id', '=', tournament.id),
                            ('division_id', '=', match.division_id.id),
                            ('pool_id', '=', pool_a.id),
                            ('rank', '=', match.source_pool_a_rank or 1),
                        ], limit=1)
                        if st_a and match.participant_a_id != st_a.participant_id:
                            vals['participant_a_id'] = st_a.participant_id.id

                if match.source_pool_b_id:
                    pool_b = match.source_pool_b_id
                    if not only_completed_pools or pool_b.is_completed:
                        st_b = Standing.search([
                            ('tournament_id', '=', tournament.id),
                            ('division_id', '=', match.division_id.id),
                            ('pool_id', '=', pool_b.id),
                            ('rank', '=', match.source_pool_b_rank or 1),
                        ], limit=1)
                        if st_b and match.participant_b_id != st_b.participant_id:
                            vals['participant_b_id'] = st_b.participant_id.id

                if vals:
                    match.write(vals)
                    updated_count += 1
                    if match.is_bye and (match.participant_a_id or match.participant_b_id):
                        match.action_done()

        return updated_count

    def action_sync_pool_qualifiers(self):
        self.recompute_standings()
        count = self.sync_pool_qualifiers_to_knockout(only_completed_pools=False)
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Sync Bagan Knockout'),
                'message': _('%s slot pertandingan Knockout berhasil diperbarui dari klasemen Pool.') % count,
                'type': 'success' if count else 'info',
                'sticky': False,
            },
        }

    def get_division_podium(self, division):
        """Return {'champion': p, 'runner_up': p, 'third_places': recordset} for a division."""
        self.ensure_one()
        Match = self.env['mini_cup.match']
        Participant = self.env['mini_cup.participant']

        final_match = Match.search([
            ('tournament_id', '=', self.id),
            ('division_id', '=', division.id),
            ('stage', '=', 'knockout'),
            ('knockout_round', '=', 'final'),
            ('state', '=', 'done'),
        ], limit=1)

        champion = final_match.winner_id if final_match else Participant
        runner_up = final_match.loser_id if final_match else Participant

        third_places = Participant
        if self.third_place_mode == 'playoff':
            third_match = Match.search([
                ('tournament_id', '=', self.id),
                ('division_id', '=', division.id),
                ('stage', '=', 'knockout'),
                ('knockout_round', '=', 'third_place'),
                ('state', '=', 'done'),
            ], limit=1)
            if third_match and third_match.winner_id:
                third_places = third_match.winner_id
        else:
            sf_matches = Match.search([
                ('tournament_id', '=', self.id),
                ('division_id', '=', division.id),
                ('stage', '=', 'knockout'),
                ('knockout_round', '=', 'sf'),
                ('state', '=', 'done'),
            ], order='bracket_position asc, id asc')
            third_places = sf_matches.mapped('loser_id')

        return {
            'champion': champion,
            'runner_up': runner_up,
            'third_places': third_places,
        }

    def get_bracket_data(self, division):
        """Return structured pools (left/right), knockout rounds, and podium for `division`."""
        self.ensure_one()
        Pool = self.env['mini_cup.pool']
        Standing = self.env['mini_cup.standing']
        Match = self.env['mini_cup.match']

        pools = Pool.search([
            ('tournament_id', '=', self.id),
            ('division_id', '=', division.id),
        ], order='sequence asc, id asc')

        pools_left = []
        pools_right = []
        for pool in pools:
            st_rows = Standing.search([
                ('tournament_id', '=', self.id),
                ('division_id', '=', division.id),
                ('pool_id', '=', pool.id),
            ], order='rank asc, id asc')
            entry = {
                'pool': pool,
                'standings': st_rows,
            }
            if pool.bracket_side == 'right':
                pools_right.append(entry)
            else:
                pools_left.append(entry)

        round_order = ['r32', 'r16', 'qf', 'sf', 'final', 'third_place']
        ko_matches = Match.search([
            ('tournament_id', '=', self.id),
            ('division_id', '=', division.id),
            ('stage', '=', 'knockout'),
            ('state', '!=', 'cancelled'),
        ], order='bracket_position asc, id asc')

        rounds = {}
        for rcode in round_order:
            r_matches = ko_matches.filtered(lambda m, _c=rcode: m.knockout_round == _c)
            if r_matches:
                rounds[rcode] = r_matches

        return {
            'division': division,
            'pools': pools,
            'pools_left': pools_left,
            'pools_right': pools_right,
            'rounds': rounds,
            'has_knockout': bool(ko_matches),
            'podium': self.get_division_podium(division),
        }

    # ------------------------------------------------------------------
    # Report & Navigation helpers
    # ------------------------------------------------------------------

    def get_standings_by_division(self):
        """Return structured per-division standings list for QWeb PDF report."""
        self.ensure_one()
        self.recompute_standings()
        divisions = (
            self.division_ids | self.standing_ids.mapped('division_id')
        ).sorted(key=lambda d: (d.sequence, d.name))
        result = []
        for division in divisions:
            standings = self.standing_ids.filtered(
                lambda s, _div=division: s.division_id == _div
            ).sorted(key=lambda s: (s.rank, s.id))
            div_matches = self.match_ids.filtered(
                lambda m, _div=division: m.division_id == _div and m.state != 'cancelled'
            )
            done_matches = div_matches.filtered(lambda m: m.state == 'done')
            pools = self.pool_ids.filtered(
                lambda p, _div=division: p.division_id == _div
            ).sorted(key=lambda p: (p.sequence, p.id))
            pool_blocks = []
            for pool in pools:
                pool_blocks.append({
                    'pool': pool,
                    'standings': standings.filtered(lambda s, _p=pool: s.pool_id == _p),
                })
            result.append({
                'division': division,
                'standings': standings,
                'pool_blocks': pool_blocks,
                'podium': self.get_division_podium(division),
                'match_total': len(div_matches),
                'match_done': len(done_matches),
            })
        return result

    def action_view_pools(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Pool Penyisihan - %s') % self.name,
            'res_model': 'mini_cup.pool',
            'view_mode': 'tree,form',
            'domain': [('tournament_id', '=', self.id)],
            'context': {
                'default_tournament_id': self.id,
                'search_default_group_by_division': 1,
            },
        }

    def action_view_knockout_matches(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Bagan Knockout - %s') % self.name,
            'res_model': 'mini_cup.match',
            'view_mode': 'tree,kanban,form',
            'domain': [('tournament_id', '=', self.id), ('stage', '=', 'knockout')],
            'context': {
                'default_tournament_id': self.id,
                'default_stage': 'knockout',
                'search_default_group_by_division': 1,
            },
        }

    def action_open_generate_pool_wizard(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Generate Pool & Jadwal Penyisihan'),
            'res_model': 'mini_cup.generate.pool.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_tournament_id': self.id,
            },
        }

    def action_open_generate_knockout_wizard(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Generate Bagan Knockout'),
            'res_model': 'mini_cup.generate.knockout.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_tournament_id': self.id,
            },
        }

    def action_view_participants(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Peserta - %s') % self.name,
            'res_model': 'mini_cup.participant',
            'view_mode': 'tree,form',
            'domain': [('tournament_id', '=', self.id)],
            'context': {
                'default_tournament_id': self.id,
                'search_default_group_by_division': 1,
            },
        }

    def action_view_matches(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Pertandingan - %s') % self.name,
            'res_model': 'mini_cup.match',
            'view_mode': 'tree,kanban,form,calendar',
            'domain': [('tournament_id', '=', self.id)],
            'context': {
                'default_tournament_id': self.id,
                'search_default_group_by_division': 1,
            },
        }

    def action_view_standings(self):
        self.ensure_one()
        self.recompute_standings()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Klasemen - %s') % self.name,
            'res_model': 'mini_cup.standing',
            'view_mode': 'tree,graph,pivot',
            'domain': [('tournament_id', '=', self.id)],
            'context': {
                'search_default_group_by_division': 1,
            },
        }

    def action_open_generate_schedule_wizard(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Generate Jadwal Pertandingan (Round Robin)'),
            'res_model': 'mini_cup.generate.schedule.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_tournament_id': self.id,
            },
        }

    def action_open_import_registration_wizard(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Import Peserta dari Tournament Registration'),
            'res_model': 'mini_cup.import.registration.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_tournament_id': self.id,
            },
        }

    def action_print_standing_report(self):
        self.ensure_one()
        self.recompute_standings()
        return self.env.ref('mini_cup.action_report_mini_cup_standing').report_action(self)
