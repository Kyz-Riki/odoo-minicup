from datetime import timedelta
import math
import random

from odoo import _, api, fields, models
from odoo.exceptions import UserError


GRADE_SEED_ORDER = {
    'a_plus': 1,
    'a': 2,
    'b_plus': 3,
    'b': 4,
    'c': 5,
    'other': 6,
    False: 7,
}


class MiniCupGeneratePoolWizard(models.TransientModel):
    _name = 'mini_cup.generate.pool.wizard'
    _description = 'Wizard Generate Pool & Jadwal Penyisihan Mini Cup'

    tournament_id = fields.Many2one(
        comodel_name='mini_cup.tournament',
        string='Turnamen',
        required=True,
    )
    sport_id = fields.Many2one(
        related='tournament_id.sport_id',
        readonly=True,
    )
    division_ids = fields.Many2many(
        comodel_name='mini_cup.division',
        string='Kelas / Grade',
        domain="[('sport_id', '=', sport_id)]",
        help='Pilih kelas tertentu, atau biarkan semua kelas aktif terpilih.',
    )
    split_mode = fields.Selection(
        selection=[
            ('by_size', 'Berdasarkan Jumlah Peserta per Pool (contoh: 3 orang/pool)'),
            ('by_count', 'Berdasarkan Jumlah Pool Tetap (contoh: 4, 8, atau 16 Pool)'),
        ],
        string='Metode Pembagian Pool',
        default='by_size',
        required=True,
    )
    target_pool_size = fields.Integer(
        string='Target Peserta per Pool',
        default=3,
        help='Jumlah ideal peserta dalam 1 pool (standar tenis meja: 3 atau 4 orang).',
    )
    pool_count = fields.Integer(
        string='Jumlah Pool',
        default=4,
        help='Jumlah pool yang ingin dibentuk per kelas (contoh: 4, 8, atau 16).',
    )
    qualifiers_per_pool = fields.Integer(
        string='Jumlah Lolos per Pool',
        default=1,
        required=True,
        help='1 = Juara Pool saja (seperti format BCM Cup), 2 = Juara & Runner-up Pool.',
    )
    distribution_mode = fields.Selection(
        selection=[
            ('seeded', 'Seeding Grade Merata (Snake Draft — Grade A+ disebar ke pool berbeda)'),
            ('random', 'Acak Bebas (Random)'),
        ],
        string='Distribusi Peserta',
        default='seeded',
        required=True,
    )
    auto_generate_matches = fields.Boolean(
        string='Langsung Generate Jadwal Round Robin per Pool',
        default=True,
    )
    reset_existing_pools = fields.Boolean(
        string='Hapus Pool & Jadwal Draft Lama (Reset)',
        default=False,
        help='Jika dicentang, pool dan jadwal penyisihan yang masih Draft pada kelas terpilih akan dibuat ulang.',
    )
    table_names = fields.Char(
        string='Daftar Meja (Opsional, pisahkan koma)',
        placeholder='Meja 1, Meja 2, Meja 3',
        help='Opsional: daftar meja yang dibagikan otomatis ke tiap pool (contoh: Meja 1, Meja 2, Meja 3).',
    )
    start_datetime = fields.Datetime(
        string='Waktu Mulai Pool (Opsional)',
    )
    pool_interval_minutes = fields.Integer(
        string='Interval Antar Pool (Menit)',
        default=45,
    )

    @api.onchange('tournament_id')
    def _onchange_tournament_id(self):
        if self.tournament_id:
            self.division_ids = [(6, 0, self.tournament_id.division_ids.ids)]

    @staticmethod
    def _distribute_participants(participants, num_pools, seeded=True):
        """Distribute participant records across `num_pools` buckets.

        In `seeded` mode, groups by grade priority (A+ -> A -> B+ -> B -> C),
        shuffles within the same grade, then deals using snake-draft order
        (0..k-1, k-1..0) so top grades are evenly spread across pools.
        """
        items = list(participants)
        if seeded:
            # Stable random tiebreak within the same grade
            rng = random.Random()
            items.sort(
                key=lambda p: (
                    GRADE_SEED_ORDER.get(p.player_grade, 7),
                    rng.random(),
                )
            )
        else:
            random.shuffle(items)

        buckets = [[] for _ in range(num_pools)]
        for idx, participant in enumerate(items):
            cycle = idx // num_pools
            offset = idx % num_pools
            pool_idx = offset if (cycle % 2 == 0) else (num_pools - 1 - offset)
            buckets[pool_idx].append(participant)
        return buckets

    def action_generate_pools(self):
        self.ensure_one()
        tournament = self.tournament_id
        divisions = self.division_ids or tournament.division_ids
        if not divisions:
            raise UserError(_('Pilih minimal 1 Kelas / Grade terlebih dahulu.'))

        if self.split_mode == 'by_size' and self.target_pool_size < 2:
            raise UserError(_('Target peserta per pool minimal harus 2.'))
        if self.split_mode == 'by_count' and self.pool_count < 1:
            raise UserError(_('Jumlah pool minimal harus 1.'))
        if self.qualifiers_per_pool < 1:
            raise UserError(_('Jumlah lolos per pool minimal harus 1.'))

        Pool = self.env['mini_cup.pool']
        Participant = self.env['mini_cup.participant']
        Match = self.env['mini_cup.match']

        tables = [
            t.strip() for t in (self.table_names or '').split(',') if t.strip()
        ]
        interval = timedelta(minutes=max(self.pool_interval_minutes or 0, 0))

        all_created_pools = Pool
        skipped_divisions = []

        for division in divisions.sorted(key=lambda d: (d.sequence, d.name)):
            participants = Participant.search([
                ('tournament_id', '=', tournament.id),
                ('division_id', '=', division.id),
                ('active', '=', True),
            ], order='id asc')

            if len(participants) < 2:
                skipped_divisions.append(division.name)
                continue

            existing_pools = Pool.search([
                ('tournament_id', '=', tournament.id),
                ('division_id', '=', division.id),
            ])
            if existing_pools:
                if not self.reset_existing_pools:
                    raise UserError(
                        _('Kelas "%s" sudah memiliki %s Pool. Centang "Hapus Pool & Jadwal Draft Lama" '
                          'jika ingin membuat ulang pool.')
                        % (division.name, len(existing_pools))
                    )
                done_group_matches = Match.search_count([
                    ('tournament_id', '=', tournament.id),
                    ('division_id', '=', division.id),
                    ('stage', '=', 'group'),
                    ('state', '=', 'done'),
                ])
                if done_group_matches:
                    raise UserError(
                        _('Kelas "%s" tidak dapat di-reset karena sudah ada %s pertandingan penyisihan yang Selesai.')
                        % (division.name, done_group_matches)
                    )
                Match.search([
                    ('tournament_id', '=', tournament.id),
                    ('division_id', '=', division.id),
                    ('stage', '=', 'group'),
                ]).unlink()
                participants.with_context(skip_standing_recompute=True).write({'pool_id': False})
                existing_pools.unlink()

            n_players = len(participants)
            if self.split_mode == 'by_size':
                num_pools = max(1, n_players // self.target_pool_size)
            else:
                num_pools = min(self.pool_count, max(1, n_players // 2))

            left_limit = math.ceil(num_pools / 2.0)
            buckets = self._distribute_participants(
                participants,
                num_pools,
                seeded=(self.distribution_mode == 'seeded'),
            )

            created_div_pools = Pool
            for idx in range(num_pools):
                seq = idx + 1
                side = 'left' if seq <= left_limit else 'right'
                table = tables[idx % len(tables)] if tables else False
                sched = False
                if self.start_datetime:
                    slot_wave = (idx // len(tables)) if tables else idx
                    sched = self.start_datetime + (interval * slot_wave)

                pool = Pool.create({
                    'name': _('Pool %s') % seq,
                    'code': 'P%s' % seq,
                    'sequence': seq,
                    'tournament_id': tournament.id,
                    'division_id': division.id,
                    'bracket_side': side,
                    'qualifiers_count': self.qualifiers_per_pool,
                    'table_number': table,
                    'schedule_datetime': sched,
                })
                created_div_pools |= pool
                for p in buckets[idx]:
                    p.with_context(skip_standing_recompute=True).write({'pool_id': pool.id})

            all_created_pools |= created_div_pools

        if not all_created_pools:
            raise UserError(
                _('Tidak ada Pool yang dibuat. Pastikan minimal ada 2 peserta pada kelas yang dipilih.')
            )

        if tournament.tournament_format == 'league':
            tournament.tournament_format = 'pool_knockout'

        if self.auto_generate_matches:
            all_created_pools.action_generate_pool_matches()
        else:
            tournament.recompute_standings(division_ids=all_created_pools.mapped('division_id'))

        return {
            'type': 'ir.actions.act_window',
            'name': _('Pool Penyisihan - %s') % tournament.name,
            'res_model': 'mini_cup.pool',
            'view_mode': 'tree,form',
            'domain': [('tournament_id', '=', tournament.id)],
            'context': {
                'default_tournament_id': tournament.id,
                'search_default_group_by_division': 1,
            },
        }
