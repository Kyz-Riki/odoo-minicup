from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class MiniCupGenerateScheduleWizard(models.TransientModel):
    _name = 'mini_cup.generate.schedule.wizard'
    _description = 'Wizard Generate Jadwal Round Robin Mini Cup'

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
        help='Pilih kelas tertentu, atau kosongkan untuk membuat jadwal terpisah bagi semua kelas aktif di turnamen ini.',
    )
    schedule_type = fields.Selection(
        selection=[
            ('single', 'Single Round Robin (1x Pertemuan)'),
            ('double', 'Double Round Robin (2x Pertemuan)'),
        ],
        string='Sistem Jadwal',
        default='single',
        required=True,
    )
    skip_existing = fields.Boolean(
        string='Lewati Pertandingan yang Sudah Ada',
        default=True,
        help='Jika aktif, pasangan peserta yang sudah memiliki jadwal (selain Dibatalkan) tidak akan dibuat ulang.',
    )
    start_datetime = fields.Datetime(
        string='Waktu Mulai (Opsional)',
        help='Jika diisi, jadwal pertandingan akan diberi waktu otomatis berurutan.',
    )
    match_interval_minutes = fields.Integer(
        string='Interval Antar Pertandingan (Menit)',
        default=30,
    )

    @api.onchange('tournament_id')
    def _onchange_tournament_id(self):
        if self.tournament_id:
            self.division_ids = [(6, 0, self.tournament_id.division_ids.ids)]

    @staticmethod
    def _build_round_robin_rounds(participant_ids, double=False):
        """Generate balanced Round-Robin pairings using the Circle Method.

        Returns list of (round_number, participant_a_id, participant_b_id).
        """
        players = list(participant_ids)
        if len(players) < 2:
            return []
        if len(players) % 2 == 1:
            players.append(None)

        n = len(players)
        half = n // 2
        first_leg = []

        rotation = list(players)
        for round_idx in range(1, n):
            for i in range(half):
                pa = rotation[i]
                pb = rotation[n - 1 - i]
                if pa is not None and pb is not None:
                    # Alternate home/away for balanced first-player ordering
                    if round_idx % 2 == 0 and i == 0:
                        pa, pb = pb, pa
                    first_leg.append((round_idx, pa, pb))
            rotation = [rotation[0]] + [rotation[-1]] + rotation[1:-1]

        if not double:
            return first_leg

        num_rounds = n - 1
        second_leg = [
            (round_idx + num_rounds, pb, pa)
            for (round_idx, pa, pb) in first_leg
        ]
        return first_leg + second_leg

    def action_generate_schedule(self):
        self.ensure_one()
        tournament = self.tournament_id
        divisions = self.division_ids or tournament.division_ids
        if not divisions:
            raise UserError(_('Tidak ada kelas/grade yang dipilih untuk dibuatkan jadwal.'))

        if self.match_interval_minutes < 0:
            raise UserError(_('Interval antar pertandingan tidak boleh negatif.'))

        Participant = self.env['mini_cup.participant']
        Match = self.env['mini_cup.match']

        is_double = self.schedule_type == 'double'
        created_matches = Match
        current_dt = self.start_datetime
        interval = timedelta(minutes=self.match_interval_minutes or 0)

        for division in divisions.sorted(key=lambda d: (d.sequence, d.name)):
            participants = Participant.search([
                ('tournament_id', '=', tournament.id),
                ('division_id', '=', division.id),
                ('active', '=', True),
            ], order='id asc')

            if len(participants) < 2:
                continue

            pairings = self._build_round_robin_rounds(participants.ids, double=is_double)

            existing_matches = Match.search([
                ('tournament_id', '=', tournament.id),
                ('division_id', '=', division.id),
                ('stage', '=', 'group'),
                ('state', '!=', 'cancelled'),
            ])
            existing_unordered = {
                frozenset((m.participant_a_id.id, m.participant_b_id.id))
                for m in existing_matches
                if m.participant_a_id and m.participant_b_id
            }
            existing_ordered = {
                (m.participant_a_id.id, m.participant_b_id.id)
                for m in existing_matches
                if m.participant_a_id and m.participant_b_id
            }

            vals_list = []
            for round_num, pa_id, pb_id in pairings:
                if self.skip_existing:
                    if not is_double and frozenset((pa_id, pb_id)) in existing_unordered:
                        continue
                    if is_double and (pa_id, pb_id) in existing_ordered:
                        continue

                vals = {
                    'tournament_id': tournament.id,
                    'division_id': division.id,
                    'stage': 'group',
                    'round_number': round_num,
                    'participant_a_id': pa_id,
                    'participant_b_id': pb_id,
                }
                if current_dt:
                    vals['match_date'] = current_dt
                    current_dt = current_dt + interval
                vals_list.append(vals)

                existing_unordered.add(frozenset((pa_id, pb_id)))
                existing_ordered.add((pa_id, pb_id))

            if vals_list:
                created_matches |= Match.create(vals_list)

        if not created_matches:
            raise UserError(
                _('Tidak ada pertandingan baru yang dibuat. Pastikan minimal ada 2 peserta per kelas '
                  'dan jadwal belum seluruhnya terbentuk.')
            )

        tournament.recompute_standings(division_ids=divisions)

        return {
            'type': 'ir.actions.act_window',
            'name': _('Jadwal Pertandingan - %s') % tournament.name,
            'res_model': 'mini_cup.match',
            'view_mode': 'tree,kanban,form,calendar',
            'domain': [('tournament_id', '=', tournament.id)],
            'context': {
                'default_tournament_id': tournament.id,
                'search_default_group_by_division': 1,
            },
        }
