import math
import random

from odoo import _, api, fields, models
from odoo.exceptions import UserError


ROUND_SEQUENCE_MAP = {
    32: ['r32', 'r16', 'qf', 'sf', 'final'],
    16: ['r16', 'qf', 'sf', 'final'],
    8: ['qf', 'sf', 'final'],
    4: ['sf', 'final'],
    2: ['final'],
}

ROUND_LABEL_MAP = {
    'r32': '32 Besar',
    'r16': '16 Besar',
    'qf': '8 Besar',
    'sf': 'Semifinal',
    'third_place': 'Perebutan Juara 3',
    'final': 'Final',
}


class MiniCupGenerateKnockoutWizard(models.TransientModel):
    _name = 'mini_cup.generate.knockout.wizard'
    _description = 'Wizard Generate Bagan Knockout Mini Cup'

    tournament_id = fields.Many2one(
        comodel_name='mini_cup.tournament',
        string='Turnamen',
        required=True,
    )
    sport_id = fields.Many2one(
        related='tournament_id.sport_id',
        readonly=True,
    )
    division_id = fields.Many2one(
        comodel_name='mini_cup.division',
        string='Kelas / Grade',
        required=True,
        domain="[('sport_id', '=', sport_id)]",
    )
    source_mode = fields.Selection(
        selection=[
            ('from_pools_now', 'Ambil Peserta Lolos dari Klasemen Pool Saat Ini'),
            ('from_pools_skeleton', 'Buat Kerangka Bagan Kosong Dulu (TBD: Juara Pool 1 vs Pool 2)'),
            ('all_participants', 'Langsung Semua Peserta Kelas (Knockout Langsung)'),
        ],
        string='Sumber Peserta Bagan',
        default='from_pools_now',
        required=True,
    )
    qualifiers_per_pool = fields.Integer(
        string='Jumlah Lolos per Pool',
        default=1,
        help='1 = Juara Pool saja (Pool 1 vs Pool 2 seperti BCM Cup), '
             '2 = Juara & Runner-up Pool (silang sisi kiri-kanan agar sesama pool tidak langsung bertemu).',
    )
    third_place_mode = fields.Selection(
        selection=[
            ('shared', 'Juara 3 Bersama (2 Kalah Semifinal)'),
            ('playoff', 'Pertandingan Perebutan Juara 3'),
        ],
        string='Penentuan Juara 3',
        default='shared',
        required=True,
    )
    shuffle_direct = fields.Boolean(
        string='Acak Posisi Peserta',
        default=True,
        help='Berlaku untuk mode Knockout Langsung.',
    )
    reset_existing_knockout = fields.Boolean(
        string='Hapus Bagan Knockout Lama (Jika Belum Ada Match Selesai)',
        default=False,
    )

    @api.onchange('tournament_id')
    def _onchange_tournament_id(self):
        if self.tournament_id:
            self.third_place_mode = self.tournament_id.third_place_mode
            if not self.division_id and self.tournament_id.division_ids:
                self.division_id = self.tournament_id.division_ids[0]
            if self.tournament_id.tournament_format == 'knockout_only':
                self.source_mode = 'all_participants'

    @staticmethod
    def _next_power_of_two(n):
        if n <= 2:
            return 2
        return 1 << (n - 1).bit_length()

    @staticmethod
    def _build_round1_pairings(slot_entries, bracket_size):
        """Pair `slot_entries` into `bracket_size // 2` Round-1 matches cleanly with balanced BYEs.

        Guarantees NO BYE-vs-BYE match and spreads BYEs evenly across left & right halves.
        Returns list of (slot_a_dict, slot_b_dict, is_bye).
        """
        num_matches = bracket_size // 2
        num_entries = len(slot_entries)
        num_byes = bracket_size - num_entries
        half = max(1, num_matches // 2)

        # Spread BYE indices evenly across left half (0..half-1) and right half (half..num_matches-1)
        bye_indices = set()
        l_idx = 0
        r_idx = half
        toggle = True
        while len(bye_indices) < num_byes:
            if toggle and l_idx < half:
                bye_indices.add(l_idx)
                l_idx += 1
            elif r_idx < num_matches:
                bye_indices.add(r_idx)
                r_idx += 1
            elif l_idx < half:
                bye_indices.add(l_idx)
                l_idx += 1
            toggle = not toggle

        pairings = []
        cursor = 0
        for m_idx in range(num_matches):
            if m_idx in bye_indices:
                slot_a = slot_entries[cursor]
                cursor += 1
                slot_b = {
                    'participant_id': False,
                    'label': 'BYE',
                    'source_pool_id': False,
                    'source_pool_rank': 1,
                }
                pairings.append((slot_a, slot_b, True))
            else:
                slot_a = slot_entries[cursor]
                slot_b = slot_entries[cursor + 1]
                cursor += 2
                pairings.append((slot_a, slot_b, False))
        return pairings

    def _collect_slot_entries(self, tournament, division):
        Pool = self.env['mini_cup.pool']
        Participant = self.env['mini_cup.participant']
        Standing = self.env['mini_cup.standing']

        if self.source_mode == 'all_participants':
            participants = list(Participant.search([
                ('tournament_id', '=', tournament.id),
                ('division_id', '=', division.id),
                ('active', '=', True),
            ], order='id asc'))
            if self.shuffle_direct:
                random.shuffle(participants)
            return [
                {
                    'participant_id': p.id,
                    'label': p.name,
                    'source_pool_id': False,
                    'source_pool_rank': 1,
                }
                for p in participants
            ]

        pools = Pool.search([
            ('tournament_id', '=', tournament.id),
            ('division_id', '=', division.id),
        ], order='sequence asc, id asc')
        if not pools:
            raise UserError(
                _('Kelas "%s" belum memiliki Pool penyisihan. Jalankan "Generate Pool & Jadwal" '
                  'terlebih dahulu, atau pilih mode "Knockout Langsung".') % division.name
            )

        tournament.recompute_standings(division_ids=division)
        fill_now = (self.source_mode == 'from_pools_now')

        def _make_pool_slot(pool, rank_num):
            rank_txt = _('Juara') if rank_num == 1 else _('Runner-up')
            label = '%s %s' % (rank_txt, pool.name)
            pid = False
            if fill_now:
                st = Standing.search([
                    ('tournament_id', '=', tournament.id),
                    ('division_id', '=', division.id),
                    ('pool_id', '=', pool.id),
                    ('rank', '=', rank_num),
                ], limit=1)
                if st:
                    pid = st.participant_id.id
            return {
                'participant_id': pid,
                'label': label,
                'source_pool_id': pool.id,
                'source_pool_rank': rank_num,
            }

        q_per_pool = max(1, min(self.qualifiers_per_pool or 1, 2))
        if q_per_pool == 1:
            # Direct order: Pool 1 vs Pool 2, Pool 3 vs Pool 4, ... (Matches BCM Cup!)
            return [_make_pool_slot(pool, 1) for pool in pools]

        # q_per_pool == 2: Cross-seeding so poolmates land on opposite sides of the bracket!
        pool_list = list(pools)
        m = len(pool_list)
        if m == 1:
            return [_make_pool_slot(pool_list[0], 1), _make_pool_slot(pool_list[0], 2)]

        left_slots = []
        right_slots = []
        if m % 2 == 0:
            for i in range(0, m, 2):
                p1 = pool_list[i]
                p2 = pool_list[i + 1]
                # Left match: Winner P1 vs Runner-up P2
                left_slots.append(_make_pool_slot(p1, 1))
                left_slots.append(_make_pool_slot(p2, 2))
                # Right match: Winner P2 vs Runner-up P1
                right_slots.append(_make_pool_slot(p2, 1))
                right_slots.append(_make_pool_slot(p1, 2))
            return left_slots + right_slots

        # Odd number of pools (e.g. 3 pools -> 6 slots): cyclic cross-pairing so no same-pool clash
        entries = []
        for i in range(m):
            p_win = pool_list[i]
            p_run = pool_list[(i + 1) % m]
            entries.append(_make_pool_slot(p_win, 1))
            entries.append(_make_pool_slot(p_run, 2))
        return entries

    def action_generate_knockout(self):
        self.ensure_one()
        tournament = self.tournament_id
        division = self.division_id
        Match = self.env['mini_cup.match']

        existing_ko = Match.search([
            ('tournament_id', '=', tournament.id),
            ('division_id', '=', division.id),
            ('stage', '=', 'knockout'),
        ])
        if existing_ko:
            if not self.reset_existing_knockout:
                raise UserError(
                    _('Kelas "%s" sudah memiliki bagan Knockout (%s match). '
                      'Centang "Hapus Bagan Knockout Lama" untuk membuat ulang.')
                    % (division.name, len(existing_ko))
                )
            done_ko = existing_ko.filtered(lambda m: m.state == 'done' and not m.is_bye)
            if done_ko:
                raise UserError(
                    _('Bagan Knockout kelas "%s" tidak dapat di-reset karena sudah ada %s match yang Selesai.')
                    % (division.name, len(done_ko))
                )
            existing_ko.write({'state': 'draft'})
            existing_ko.unlink()

        slot_entries = self._collect_slot_entries(tournament, division)
        if len(slot_entries) < 2:
            raise UserError(
                _('Minimal dibutuhkan 2 peserta untuk membuat bagan Knockout (ditemukan: %s).')
                % len(slot_entries)
            )
        if len(slot_entries) > 32:
            raise UserError(
                _('Maksimal peserta dalam 1 bagan Knockout adalah 32 peserta (ditemukan: %s). '
                  'Gunakan sistem Penyisihan Pool terlebih dahulu untuk menyaring peserta.')
                % len(slot_entries)
            )

        tournament.third_place_mode = self.third_place_mode
        bracket_size = self._next_power_of_two(len(slot_entries))
        round_codes = ROUND_SEQUENCE_MAP[bracket_size]

        # Build bracket tree bottom-up from Final -> Round 1
        rounds_matches = {}
        final_match = Match.create({
            'tournament_id': tournament.id,
            'division_id': division.id,
            'stage': 'knockout',
            'knockout_round': 'final',
            'bracket_side': 'center',
            'bracket_position': 1,
            'round_number': len(round_codes),
            'slot_a_label': _('Pemenang Semifinal 1') if bracket_size >= 4 else '',
            'slot_b_label': _('Pemenang Semifinal 2') if bracket_size >= 4 else '',
        })
        rounds_matches['final'] = [final_match]

        third_place_match = False
        if self.third_place_mode == 'playoff' and bracket_size >= 4:
            third_place_match = Match.create({
                'tournament_id': tournament.id,
                'division_id': division.id,
                'stage': 'knockout',
                'knockout_round': 'third_place',
                'bracket_side': 'center',
                'bracket_position': 1,
                'round_number': len(round_codes),
                'slot_a_label': _('Kalah Semifinal 1'),
                'slot_b_label': _('Kalah Semifinal 2'),
            })

        # Walk backwards from second-to-last round down to Round 1
        for rev_idx in range(len(round_codes) - 2, -1, -1):
            rcode = round_codes[rev_idx]
            next_rcode = round_codes[rev_idx + 1]
            next_matches = rounds_matches[next_rcode]
            match_count = len(next_matches) * 2
            half = match_count // 2
            prev_rcode = round_codes[rev_idx - 1] if rev_idx > 0 else None
            prev_label = ROUND_LABEL_MAP.get(prev_rcode, '')

            created_list = []
            for idx in range(match_count):
                parent_match = next_matches[idx // 2]
                next_slot = 'a' if (idx % 2 == 0) else 'b'
                side = 'left' if idx < half else 'right'
                vals = {
                    'tournament_id': tournament.id,
                    'division_id': division.id,
                    'stage': 'knockout',
                    'knockout_round': rcode,
                    'bracket_side': side,
                    'bracket_position': idx + 1,
                    'round_number': rev_idx + 1,
                    'next_match_id': parent_match.id,
                    'next_match_slot': next_slot,
                }
                if prev_rcode:
                    vals['slot_a_label'] = _('Pemenang %s #%s') % (prev_label, idx * 2 + 1)
                    vals['slot_b_label'] = _('Pemenang %s #%s') % (prev_label, idx * 2 + 2)
                if rcode == 'sf' and third_place_match:
                    vals['loser_next_match_id'] = third_place_match.id
                    vals['loser_next_match_slot'] = 'a' if idx == 0 else 'b'
                created_list.append(Match.create(vals))
            rounds_matches[rcode] = created_list

        # Populate Round-1 matches with seed pairings & trigger automatic BYEs
        first_round_code = round_codes[0]
        first_round_matches = rounds_matches[first_round_code]
        pairings = self._build_round1_pairings(slot_entries, bracket_size)

        bye_matches_to_finish = Match
        for match, (slot_a, slot_b, is_bye) in zip(first_round_matches, pairings):
            vals = {
                'slot_a_label': slot_a['label'],
                'slot_b_label': slot_b['label'],
                'source_pool_a_id': slot_a['source_pool_id'],
                'source_pool_a_rank': slot_a['source_pool_rank'],
                'source_pool_b_id': slot_b['source_pool_id'],
                'source_pool_b_rank': slot_b['source_pool_rank'],
                'participant_a_id': slot_a['participant_id'],
                'participant_b_id': slot_b['participant_id'],
                'is_bye': is_bye,
            }
            match.write(vals)
            if is_bye and (match.participant_a_id or match.participant_b_id):
                bye_matches_to_finish |= match

        if bye_matches_to_finish:
            bye_matches_to_finish.action_done()

        return {
            'type': 'ir.actions.act_window',
            'name': _('Bagan Knockout - %s (%s)') % (tournament.name, division.name),
            'res_model': 'mini_cup.match',
            'view_mode': 'tree,kanban,form',
            'domain': [
                ('tournament_id', '=', tournament.id),
                ('division_id', '=', division.id),
                ('stage', '=', 'knockout'),
            ],
            'context': {
                'default_tournament_id': tournament.id,
                'default_division_id': division.id,
                'default_stage': 'knockout',
                'search_default_group_by_knockout_round': 1,
            },
        }
