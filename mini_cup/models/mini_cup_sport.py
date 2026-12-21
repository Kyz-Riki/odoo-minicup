from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class MiniCupSport(models.Model):
    _name = 'mini_cup.sport'
    _description = 'Cabang Olahraga Mini Cup'
    _order = 'sequence asc, name asc'

    name = fields.Char(
        string='Nama Cabang Olahraga',
        required=True,
        translate=True,
    )
    code = fields.Char(
        string='Kode Cabor',
        required=True,
        copy=False,
        help='Kode unik cabang olahraga (contoh: table_tennis, badminton, futsal). '
             'Digunakan sebagai referensi ekstensi modul cabor lain.',
    )
    active = fields.Boolean(default=True)
    sequence = fields.Integer(string='Urutan', default=10)
    description = fields.Text(string='Deskripsi / Ringkasan Aturan')

    scoring_type = fields.Selection(
        selection=[
            ('set_based', 'Sistem Set / Game (Tenis Meja, Badminton, Voli)'),
            ('score_based', 'Sistem Skor / Gol (Futsal, Basket, Sepak Bola)'),
        ],
        string='Sistem Penilaian',
        required=True,
        default='set_based',
    )

    # Set-based rules (Table Tennis default: Best of 5, 11 points, Deuce min diff 2)
    sets_to_win = fields.Integer(
        string='Set untuk Menang',
        default=3,
        help='Jumlah set kemenangan untuk memenangkan pertandingan. '
             'Contoh: 3 untuk Best of 5 (maksimal 5 set), 2 untuk Best of 3.',
    )
    max_sets = fields.Integer(
        string='Maksimal Set (Best of)',
        compute='_compute_max_sets',
        store=True,
    )
    best_of_label = fields.Char(
        string='Format Set',
        compute='_compute_max_sets',
    )
    points_per_set = fields.Integer(
        string='Poin per Set',
        default=11,
        help='Target poin kemenangan tiap set (contoh: 11 untuk Tenis Meja, 21 untuk Badminton).',
    )
    use_deuce = fields.Boolean(
        string='Berlaku Sistem Deuce (Jus)',
        default=True,
        help='Jika aktif, saat skor imbang (Target-1 vs Target-1, misal 10-10), '
             'permainan berlanjut hingga salah satu unggul sesuai Selisih Minimal Deuce.',
    )
    deuce_min_diff = fields.Integer(
        string='Selisih Minimal Deuce',
        default=2,
        help='Selisih poin minimal untuk memenangkan set saat terjadi deuce (jus).',
    )
    max_point_cap = fields.Integer(
        string='Batas Maksimal Poin Deuce',
        default=0,
        help='Isi 0 jika tidak ada batas atas saat deuce (contoh: Tenis Meja). '
             'Isi angka tertentu jika ada batas maksimal (contoh: 30 untuk Badminton).',
    )

    # Standings point rules (ITTF Table Tennis standard default: Win 2, Loss 1, WO Loss 0)
    allow_draw = fields.Boolean(
        string='Izinkan Hasil Seri',
        default=False,
    )
    win_points = fields.Integer(
        string='Poin Menang',
        default=2,
        help='Poin klasemen untuk pemenang pertandingan (standar ITTF Tenis Meja: 2).',
    )
    draw_points = fields.Integer(
        string='Poin Seri',
        default=1,
        help='Poin klasemen jika pertandingan berakhir seri (untuk cabor yang mengizinkan seri).',
    )
    loss_points = fields.Integer(
        string='Poin Kalah (Main)',
        default=1,
        help='Poin klasemen untuk peserta yang kalah tetapi bertanding (standar ITTF Tenis Meja: 1).',
    )
    forfeit_loss_points = fields.Integer(
        string='Poin Kalah WO',
        default=0,
        help='Poin klasemen untuk peserta yang kalah Walkover (WO) (standar ITTF: 0).',
    )
    walkover_direct_score = fields.Integer(
        string='Skor WO (Sistem Skor)',
        default=3,
        help='Skor kemenangan otomatis saat WO untuk cabang olahraga berbasis skor/gol.',
    )

    division_ids = fields.One2many(
        comodel_name='mini_cup.division',
        inverse_name='sport_id',
        string='Daftar Kelas / Grade',
    )
    tournament_ids = fields.One2many(
        comodel_name='mini_cup.tournament',
        inverse_name='sport_id',
        string='Turnamen',
    )
    division_count = fields.Integer(
        string='Jumlah Kelas',
        compute='_compute_counts',
    )
    tournament_count = fields.Integer(
        string='Jumlah Turnamen',
        compute='_compute_counts',
    )

    _sql_constraints = [
        ('code_unique', 'UNIQUE(code)', 'Kode cabang olahraga harus unik!'),
    ]

    @api.depends('sets_to_win', 'scoring_type')
    def _compute_max_sets(self):
        for sport in self:
            sets_to_win = max(sport.sets_to_win or 0, 0)
            sport.max_sets = (sets_to_win * 2 - 1) if sets_to_win else 0
            if sport.scoring_type == 'set_based' and sets_to_win:
                sport.best_of_label = _('Best of %s (%s Set Kemenangan)') % (
                    sport.max_sets,
                    sets_to_win,
                )
            elif sport.scoring_type == 'score_based':
                sport.best_of_label = _('Sistem Skor Langsung')
            else:
                sport.best_of_label = '-'

    def _compute_counts(self):
        for sport in self:
            sport.division_count = len(sport.division_ids)
            sport.tournament_count = len(sport.tournament_ids)

    @api.constrains(
        'scoring_type', 'sets_to_win', 'points_per_set', 'use_deuce',
        'deuce_min_diff', 'max_point_cap', 'win_points', 'draw_points',
        'loss_points', 'forfeit_loss_points', 'walkover_direct_score',
    )
    def _check_rules(self):
        for sport in self:
            if sport.scoring_type == 'set_based':
                if sport.sets_to_win < 1:
                    raise ValidationError(_('Set untuk menang minimal harus 1.'))
                if sport.points_per_set < 1:
                    raise ValidationError(_('Poin per set minimal harus 1.'))
                if sport.use_deuce and sport.deuce_min_diff < 1:
                    raise ValidationError(_('Selisih minimal deuce harus minimal 1.'))
                if sport.max_point_cap < 0:
                    raise ValidationError(_('Batas maksimal poin deuce tidak boleh negatif.'))
                if sport.max_point_cap > 0 and sport.max_point_cap <= sport.points_per_set:
                    raise ValidationError(
                        _('Batas maksimal poin deuce harus lebih besar dari Poin per Set (%s), atau isi 0 untuk tanpa batas.')
                        % sport.points_per_set
                    )
            if any(
                val < 0
                for val in (
                    sport.win_points,
                    sport.draw_points,
                    sport.loss_points,
                    sport.forfeit_loss_points,
                    sport.walkover_direct_score,
                )
            ):
                raise ValidationError(_('Nilai poin klasemen dan skor WO tidak boleh negatif.'))

    # ------------------------------------------------------------------
    # Extensible scoring hooks (overrideable by future sport add-ons)
    # ------------------------------------------------------------------

    def get_rule_dict(self):
        """Return a normalized dictionary of scoring and standings rules."""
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

    def evaluate_set_score(self, score_a, score_b, rules=None):
        """Evaluate a single set score under this sport's rules.

        Returns tuple: (is_valid: bool, is_deuce: bool, winner_side: str, message: str)
        where winner_side is 'a', 'b', or 'none'.
        """
        self.ensure_one()
        cfg = rules or self.get_rule_dict()
        target = cfg['points_per_set']
        use_deuce = cfg['use_deuce']
        min_diff = cfg['deuce_min_diff']
        cap = cfg['max_point_cap']

        if score_a < 0 or score_b < 0:
            return (False, False, 'none', _('Skor tidak boleh negatif.'))

        hi = max(score_a, score_b)
        lo = min(score_a, score_b)

        if score_a == score_b:
            if score_a == 0:
                return (False, False, 'none', _('Skor belum diisi.'))
            if use_deuce and score_a >= target - 1:
                return (
                    False,
                    True,
                    'none',
                    _('Deuce (Jus) %s-%s — belum selesai, butuh selisih %s poin.')
                    % (score_a, score_b, min_diff),
                )
            return (
                False,
                False,
                'none',
                _('Skor set tidak boleh seri (%s-%s).') % (score_a, score_b),
            )

        winner_side = 'a' if score_a > score_b else 'b'

        if not use_deuce:
            if hi < target:
                return (
                    False,
                    False,
                    'none',
                    _('Skor belum mencapai target %s poin.') % target,
                )
            if hi > target:
                return (
                    False,
                    False,
                    'none',
                    _('Skor melebihi batas %s poin (deuce tidak aktif).') % target,
                )
            return (True, False, winner_side, _('Valid'))

        # Deuce enabled
        deuce_threshold = target - 1
        if lo < deuce_threshold:
            if hi < target:
                return (
                    False,
                    False,
                    'none',
                    _('Skor belum mencapai %s poin.') % target,
                )
            if hi > target:
                return (
                    False,
                    False,
                    'none',
                    _('Skor tidak valid (%s-%s): tanpa deuce, set berakhir tepat di %s poin.')
                    % (score_a, score_b, target),
                )
            return (True, False, winner_side, _('Valid'))

        # Deuce occurred (lo >= target - 1)
        if cap > 0:
            if hi > cap:
                return (
                    False,
                    True,
                    'none',
                    _('Skor melebihi batas maksimal deuce (%s poin).') % cap,
                )
            if hi == cap:
                if hi - lo > min_diff:
                    return (
                        False,
                        True,
                        'none',
                        _('Skor deuce tidak valid (%s-%s): set seharusnya sudah berakhir saat selisih mencapai %s poin.')
                        % (score_a, score_b, min_diff),
                    )
                return (True, True, winner_side, _('Valid (Deuce/Jus - Batas Maksimal)'))

        diff = hi - lo
        if diff < min_diff:
            return (
                False,
                True,
                'none',
                _('Deuce (Jus): selisih poin harus %s (saat ini %s-%s).')
                % (min_diff, score_a, score_b),
            )
        if diff > min_diff:
            return (
                False,
                True,
                'none',
                _('Skor deuce tidak valid (%s-%s): set berakhir tepat saat selisih mencapai %s poin.')
                % (score_a, score_b, min_diff),
            )
        return (True, True, winner_side, _('Valid (Deuce/Jus)'))

    def validate_set_score(self, score_a, score_b, rules=None):
        """Raise ValidationError if set score is invalid."""
        self.ensure_one()
        is_valid, _is_deuce, _winner_side, message = self.evaluate_set_score(
            score_a, score_b, rules=rules
        )
        if not is_valid:
            raise ValidationError(message)
        return True

    def get_walkover_result(self, rules=None):
        """Return (sets_won, sets_lost, points_won, points_lost) for a Walkover winner."""
        self.ensure_one()
        cfg = rules or self.get_rule_dict()
        if cfg['scoring_type'] == 'set_based':
            sets_won = cfg['sets_to_win']
            points_won = sets_won * cfg['points_per_set']
            return (sets_won, 0, points_won, 0)
        wo_score = cfg.get('walkover_direct_score', 3)
        return (0, 0, wo_score, 0)

    def get_registration_mapping(self):
        """Map this sport to (bool_field, grade_field) on `tournament.registration`.

        Matches by `code` first, then falls back to normalized `name` keywords so
        custom sport codes (e.g. 'TM') still map cleanly.
        """
        self.ensure_one()
        code = (self.code or '').strip().lower()
        name = (self.name or '').strip().lower()
        mapping = {
            'table_tennis': ('tenis_meja', 'grade_tenis_meja'),
            'tenis_meja': ('tenis_meja', 'grade_tenis_meja'),
            'tenis-meja': ('tenis_meja', 'grade_tenis_meja'),
            'pingpong': ('tenis_meja', 'grade_tenis_meja'),
            'tm': ('tenis_meja', 'grade_tenis_meja'),
            'badminton': ('badminton', 'grade_badminton'),
            'bulutangkis': ('badminton', 'grade_badminton'),
            'futsal': ('futsal', 'grade_futsal'),
        }
        if code in mapping:
            return mapping[code]
        if 'tenis meja' in name or 'table tennis' in name or 'ping' in name:
            return ('tenis_meja', 'grade_tenis_meja')
        if 'badminton' in name or 'bulu tangkis' in name or 'bulutangkis' in name:
            return ('badminton', 'grade_badminton')
        if 'futsal' in name:
            return ('futsal', 'grade_futsal')
        return (None, None)

    def action_view_divisions(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Kelas / Grade - %s') % self.name,
            'res_model': 'mini_cup.division',
            'view_mode': 'tree,form',
            'domain': [('sport_id', '=', self.id)],
            'context': {'default_sport_id': self.id},
        }

    def action_view_tournaments(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Turnamen - %s') % self.name,
            'res_model': 'mini_cup.tournament',
            'view_mode': 'tree,form',
            'domain': [('sport_id', '=', self.id)],
            'context': {'default_sport_id': self.id},
        }
