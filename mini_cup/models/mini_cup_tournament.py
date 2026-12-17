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
            return [(6, 0, sport.division_ids.filtered('active').ids)]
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

    participant_count = fields.Integer(
        string='Peserta',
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
            rec.match_count = len(rec.match_ids)
            rec.match_done_count = len(rec.match_ids.filtered(lambda m: m.state == 'done'))
            rec.standing_count = len(rec.standing_ids)

    @api.onchange('sport_id')
    def _onchange_sport_id(self):
        if self.sport_id:
            for field_name in self._RULE_FIELDS:
                setattr(self, field_name, getattr(self.sport_id, field_name))
            self.division_ids = [(6, 0, self.sport_id.division_ids.filtered('active').ids)]
        else:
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
                    active_divs = sport.division_ids.filtered('active')
                    if active_divs:
                        vals['division_ids'] = [(6, 0, active_divs.ids)]
        return super().create(vals_list)

    def write(self, vals):
        res = super().write(vals)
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
        """Recompute stored `mini_cup.standing` rows separately per division."""
        Standing = self.env['mini_cup.standing'].sudo()
        Participant = self.env['mini_cup.participant']
        Match = self.env['mini_cup.match']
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
                done_matches = Match.search([
                    ('tournament_id', '=', tournament.id),
                    ('division_id', '=', division.id),
                    ('state', '=', 'done'),
                ])

                existing_standings = Standing.search([
                    ('tournament_id', '=', tournament.id),
                    ('division_id', '=', division.id),
                ])
                existing_by_pid = {s.participant_id.id: s for s in existing_standings}

                ranked_pids, stats = tournament._rank_division_participants(
                    participants, done_matches
                )

                active_pid_set = set(ranked_pids)
                stale_standings = existing_standings.filtered(
                    lambda s: s.participant_id.id not in active_pid_set
                )
                if stale_standings:
                    stale_standings.unlink()

                to_create = []
                for rank_idx, pid in enumerate(ranked_pids, start=1):
                    bucket = stats[pid]
                    set_diff = bucket['sets_won'] - bucket['sets_lost']
                    point_diff = bucket['points_scored'] - bucket['points_conceded']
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
                        'last_updated': now,
                    }
                    if pid in existing_by_pid:
                        existing_by_pid[pid].write(vals)
                    else:
                        to_create.append(vals)

                if to_create:
                    Standing.create(to_create)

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
            result.append({
                'division': division,
                'standings': standings,
                'match_total': len(div_matches),
                'match_done': len(done_matches),
            })
        return result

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

    def action_print_standing_report(self):
        self.ensure_one()
        self.recompute_standings()
        return self.env.ref('mini_cup.action_report_mini_cup_standing').report_action(self)
