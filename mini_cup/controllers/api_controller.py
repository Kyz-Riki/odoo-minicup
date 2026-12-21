import json

from odoo import fields, http
from odoo.http import Response, request


CORS_HEADERS = {
    'Access-Control-Allow-Origin': '*',
    'Access-Control-Allow-Methods': 'GET, OPTIONS',
    'Access-Control-Allow-Headers': 'Content-Type, Authorization',
    'Access-Control-Max-Age': '86400',
}

GRADE_LABELS = {
    'a_plus': 'A+',
    'a': 'A',
    'b_plus': 'B+',
    'b': 'B',
    'c': 'C',
    'other': 'Lainnya',
}

KO_ROUND_LABELS = {
    'r32': '32 Besar',
    'r16': '16 Besar',
    'qf': '8 Besar',
    'sf': 'Semifinal',
    'third_place': 'Perebutan Juara 3',
    'final': 'Final',
}


class MiniCupApiController(http.Controller):
    """Public read-only REST JSON API for external frontends (React, Next.js, Vue, TV Live Board)."""

    def _json_response(self, payload, status=200):
        headers = dict(CORS_HEADERS)
        headers['Content-Type'] = 'application/json; charset=utf-8'
        headers['Cache-Control'] = 'no-cache'
        return Response(
            json.dumps(payload, ensure_ascii=False, default=str),
            status=status,
            headers=headers,
        )

    def _preflight(self):
        return Response(status=204, headers=CORS_HEADERS)

    def _safe_int(self, val):
        try:
            return int(val)
        except (TypeError, ValueError):
            return None

    def _format_dt_iso(self, dt):
        if not dt:
            return None
        tz = request.env.user.tz or 'Asia/Jakarta'
        local_dt = fields.Datetime.context_timestamp(
            request.env.user.sudo().with_context(tz=tz),
            dt,
        )
        return local_dt.strftime('%Y-%m-%d %H:%M')

    def _resolve_sport_and_tournament(self, sport=None, tournament_id=None):
        Sport = request.env['mini_cup.sport'].sudo()
        Tournament = request.env['mini_cup.tournament'].sudo()

        sports = Sport.search([('active', '=', True)], order='sequence asc, name asc')
        current_sport = False
        if sport:
            current_sport = sports.filtered(lambda s: s.code == sport)[:1]
        if not current_sport:
            current_sport = (
                sports.filtered(lambda s: s.code == 'table_tennis')[:1]
                or sports[:1]
            )

        current_tournament = False
        if current_sport:
            tournaments = Tournament.search([
                ('sport_id', '=', current_sport.id),
                ('state', '!=', 'cancelled'),
            ], order='date_start desc, id desc')
            tid = self._safe_int(tournament_id)
            if tid:
                current_tournament = tournaments.filtered(lambda t: t.id == tid)[:1]
            if not current_tournament and tournaments:
                current_tournament = (
                    tournaments.filtered(lambda t: t.state == 'ongoing')[:1]
                    or tournaments.filtered(lambda t: t.state == 'done')[:1]
                    or tournaments[:1]
                )
        return current_sport, current_tournament

    def _serialize_participant_mini(self, p):
        if not p:
            return None
        return {
            'id': p.id,
            'name': p.name,
            'department': p.department or '',
            'grade_code': p.player_grade or '',
            'grade': GRADE_LABELS.get(p.player_grade, ''),
            'pool_id': p.pool_id.id if p.pool_id else None,
            'pool_name': p.pool_id.name if p.pool_id else None,
        }

    def _serialize_standing_row(self, s):
        return {
            'rank': s.rank,
            'participant_id': s.participant_id.id,
            'name': s.participant_id.name,
            'department': s.department or '',
            'grade_code': s.player_grade or '',
            'grade': GRADE_LABELS.get(s.player_grade, ''),
            'pool_id': s.pool_id.id if s.pool_id else None,
            'pool_name': s.pool_id.name if s.pool_id else None,
            'matches_played': s.matches_played,
            'wins': s.wins,
            'draws': s.draws,
            'losses': s.losses,
            'walkover_losses': s.walkover_losses,
            'sets_won': s.sets_won,
            'sets_lost': s.sets_lost,
            'set_diff': s.set_diff,
            'set_ratio': s.set_ratio,
            'points_scored': s.points_scored,
            'points_conceded': s.points_conceded,
            'point_diff': s.point_diff,
            'point_ratio': s.point_ratio,
            'standing_points': s.standing_points,
            'is_qualified': bool(s.is_qualified),
        }

    def _serialize_match(self, m):
        sets_data = []
        if m.scoring_type == 'set_based' and not m.is_walkover and not m.is_bye:
            for s in m.set_ids.sorted('set_number'):
                sets_data.append({
                    'set_number': s.set_number,
                    'score_a': s.score_a,
                    'score_b': s.score_b,
                    'is_deuce': bool(s.is_deuce),
                    'is_valid': bool(s.is_valid),
                    'winner_side': s.winner_side,
                    'winner_id': s.winner_id.id if s.winner_id else None,
                })

        return {
            'id': m.id,
            'reference': m.reference,
            'name': m.name,
            'division_id': m.division_id.id,
            'division_code': m.division_id.code,
            'division_name': m.division_id.name,
            'stage': m.stage,
            'pool_id': m.pool_id.id if m.pool_id else None,
            'pool_name': m.pool_id.name if m.pool_id else None,
            'knockout_round': m.knockout_round or None,
            'knockout_round_label': KO_ROUND_LABELS.get(m.knockout_round, None),
            'bracket_side': m.bracket_side or None,
            'bracket_position': m.bracket_position,
            'next_match_id': m.next_match_id.id if m.next_match_id else None,
            'next_match_slot': m.next_match_slot or None,
            'round_number': m.round_number,
            'match_date': self._format_dt_iso(m.match_date),
            'table_number': m.table_number or '',
            'slot_a_label': m.slot_a_label or '',
            'slot_b_label': m.slot_b_label or '',
            'participant_a': self._serialize_participant_mini(m.participant_a_id),
            'participant_b': self._serialize_participant_mini(m.participant_b_id),
            'state': m.state,
            'is_bye': bool(m.is_bye),
            'is_walkover': bool(m.is_walkover),
            'has_deuce_set': bool(m.has_deuce_set),
            'scoring_type': m.scoring_type,
            'sets_won_a': m.sets_won_a,
            'sets_won_b': m.sets_won_b,
            'total_points_a': m.total_points_a,
            'total_points_b': m.total_points_b,
            'score_display': m.score_display,
            'set_score_summary': m.set_score_summary or '',
            'sets': sets_data,
            'winner_id': m.winner_id.id if m.winner_id else None,
            'winner_name': m.winner_id.name if m.winner_id else None,
            'is_draw': bool(m.is_draw),
            'notes': m.notes or '',
        }

    def _serialize_tournament_meta(self, t):
        if not t:
            return None
        return {
            'id': t.id,
            'code': t.code,
            'name': t.name,
            'sport_code': t.sport_id.code,
            'sport_name': t.sport_id.name,
            'scoring_type': t.scoring_type,
            'format': t.tournament_format,
            'third_place_mode': t.third_place_mode,
            'state': t.state,
            'best_of_label': t.best_of_label,
            'sets_to_win': t.sets_to_win,
            'max_sets': t.max_sets,
            'points_per_set': t.points_per_set,
            'use_deuce': bool(t.use_deuce),
            'allow_draw': bool(t.allow_draw),
            'win_points': t.win_points,
            'draw_points': t.draw_points,
            'loss_points': t.loss_points,
            'forfeit_loss_points': t.forfeit_loss_points,
            'date_start': str(t.date_start) if t.date_start else None,
            'date_end': str(t.date_end) if t.date_end else None,
            'location': t.location or '',
            'divisions': [
                {'id': d.id, 'code': d.code, 'name': d.name, 'sequence': d.sequence}
                for d in t.division_ids.sorted(key=lambda x: (x.sequence, x.name))
            ],
        }

    # ------------------------------------------------------------------
    # REST JSON Endpoints
    # ------------------------------------------------------------------

    @http.route(
        '/api/minicup/sports',
        type='http',
        auth='public',
        methods=['GET', 'OPTIONS'],
        csrf=False,
    )
    def api_sports(self, **kw):
        if request.httprequest.method == 'OPTIONS':
            return self._preflight()
        Sport = request.env['mini_cup.sport'].sudo()
        Tournament = request.env['mini_cup.tournament'].sudo()
        sports = Sport.search([('active', '=', True)], order='sequence asc, name asc')
        data = []
        for sp in sports:
            tournaments = Tournament.search([
                ('sport_id', '=', sp.id),
                ('state', '!=', 'cancelled'),
            ], order='date_start desc, id desc')
            data.append({
                'id': sp.id,
                'code': sp.code,
                'name': sp.name,
                'scoring_type': sp.scoring_type,
                'best_of_label': sp.best_of_label,
                'tournaments': [self._serialize_tournament_meta(t) for t in tournaments],
            })
        return self._json_response({'ok': True, 'sports': data})

    @http.route(
        '/api/minicup/standings',
        type='http',
        auth='public',
        methods=['GET', 'OPTIONS'],
        csrf=False,
    )
    def api_standings(self, sport=None, tournament_id=None, division='all', pool_id=None, **kw):
        if request.httprequest.method == 'OPTIONS':
            return self._preflight()
        current_sport, current_tournament = self._resolve_sport_and_tournament(
            sport=sport, tournament_id=tournament_id
        )
        if not current_tournament:
            return self._json_response({
                'ok': True,
                'tournament': None,
                'divisions': [],
            })

        Standing = request.env['mini_cup.standing'].sudo()
        Pool = request.env['mini_cup.pool'].sudo()
        divisions = (
            current_tournament.division_ids | current_tournament.standing_ids.mapped('division_id')
        ).sorted(key=lambda d: (d.sequence, d.name))
        if division and division != 'all':
            divisions = divisions.filtered(lambda d: d.code == division)

        pid_filter = self._safe_int(pool_id)
        div_payload = []
        for div in divisions:
            domain = [
                ('tournament_id', '=', current_tournament.id),
                ('division_id', '=', div.id),
            ]
            if pid_filter:
                domain.append(('pool_id', '=', pid_filter))
            standings = Standing.search(domain, order='pool_sequence asc, pool_id asc, rank asc, id asc')

            pools = Pool.search([
                ('tournament_id', '=', current_tournament.id),
                ('division_id', '=', div.id),
            ], order='sequence asc, id asc')
            if pid_filter:
                pools = pools.filtered(lambda p: p.id == pid_filter)

            pools_data = []
            for p in pools:
                p_rows = standings.filtered(lambda s, _p=p: s.pool_id == _p)
                pools_data.append({
                    'id': p.id,
                    'code': p.code,
                    'name': p.name,
                    'bracket_side': p.bracket_side,
                    'table_number': p.table_number or '',
                    'schedule': self._format_dt_iso(p.schedule_datetime),
                    'qualifiers_count': p.qualifiers_count,
                    'is_completed': bool(p.is_completed),
                    'standings': [self._serialize_standing_row(s) for s in p_rows],
                })

            div_payload.append({
                'id': div.id,
                'code': div.code,
                'name': div.name,
                'has_pools': bool(pools),
                'pools': pools_data,
                'standings': [self._serialize_standing_row(s) for s in standings],
            })

        return self._json_response({
            'ok': True,
            'tournament': self._serialize_tournament_meta(current_tournament),
            'divisions': div_payload,
        })

    @http.route(
        '/api/minicup/matches',
        type='http',
        auth='public',
        methods=['GET', 'OPTIONS'],
        csrf=False,
    )
    def api_matches(
        self,
        sport=None,
        tournament_id=None,
        division='all',
        stage='all',
        pool_id=None,
        state='all',
        **kw,
    ):
        if request.httprequest.method == 'OPTIONS':
            return self._preflight()
        current_sport, current_tournament = self._resolve_sport_and_tournament(
            sport=sport, tournament_id=tournament_id
        )
        if not current_tournament:
            return self._json_response({
                'ok': True,
                'tournament': None,
                'matches': [],
            })

        domain = [('tournament_id', '=', current_tournament.id)]
        if division and division != 'all':
            domain.append(('division_id.code', '=', division))
        if stage in ('group', 'knockout'):
            domain.append(('stage', '=', stage))
        pid_filter = self._safe_int(pool_id)
        if pid_filter:
            domain.append(('pool_id', '=', pid_filter))
        if state in ('draft', 'in_progress', 'done'):
            domain.append(('state', '=', state))
        else:
            domain.append(('state', '!=', 'cancelled'))

        matches = request.env['mini_cup.match'].sudo().search(
            domain,
            order='division_sequence asc, stage asc, round_number asc, bracket_position asc, match_date asc, id asc',
        )
        return self._json_response({
            'ok': True,
            'tournament': self._serialize_tournament_meta(current_tournament),
            'count': len(matches),
            'matches': [self._serialize_match(m) for m in matches],
        })

    @http.route(
        '/api/minicup/bracket',
        type='http',
        auth='public',
        methods=['GET', 'OPTIONS'],
        csrf=False,
    )
    def api_bracket(self, sport=None, tournament_id=None, division=None, **kw):
        if request.httprequest.method == 'OPTIONS':
            return self._preflight()
        current_sport, current_tournament = self._resolve_sport_and_tournament(
            sport=sport, tournament_id=tournament_id
        )
        if not current_tournament:
            return self._json_response({'ok': True, 'tournament': None, 'brackets': []})

        divisions = current_tournament.division_ids.sorted(key=lambda d: (d.sequence, d.name))
        if division and division != 'all':
            divisions = divisions.filtered(lambda d: d.code == division)

        brackets = []
        for div in divisions:
            bdata = current_tournament.get_bracket_data(div)
            podium = bdata['podium']

            def _ser_pool_block(entry):
                p = entry['pool']
                return {
                    'id': p.id,
                    'code': p.code,
                    'name': p.name,
                    'sequence': p.sequence,
                    'bracket_side': p.bracket_side,
                    'table_number': p.table_number or '',
                    'schedule': self._format_dt_iso(p.schedule_datetime),
                    'qualifiers_count': p.qualifiers_count,
                    'is_completed': bool(p.is_completed),
                    'standings': [self._serialize_standing_row(s) for s in entry['standings']],
                }

            rounds_payload = {}
            for rcode, rmatches in bdata['rounds'].items():
                rounds_payload[rcode] = [self._serialize_match(m) for m in rmatches]

            brackets.append({
                'division': {'id': div.id, 'code': div.code, 'name': div.name},
                'pools_left': [_ser_pool_block(e) for e in bdata['pools_left']],
                'pools_right': [_ser_pool_block(e) for e in bdata['pools_right']],
                'knockout_rounds': rounds_payload,
                'has_knockout': bdata['has_knockout'],
                'podium': {
                    'champion': self._serialize_participant_mini(podium['champion']),
                    'runner_up': self._serialize_participant_mini(podium['runner_up']),
                    'third_places': [
                        self._serialize_participant_mini(tp) for tp in podium['third_places']
                    ],
                },
            })

        return self._json_response({
            'ok': True,
            'tournament': self._serialize_tournament_meta(current_tournament),
            'brackets': brackets,
        })

    @http.route(
        '/api/minicup/match/<int:match_id>',
        type='http',
        auth='public',
        methods=['GET', 'OPTIONS'],
        csrf=False,
    )
    def api_match_detail(self, match_id, **kw):
        if request.httprequest.method == 'OPTIONS':
            return self._preflight()
        match = request.env['mini_cup.match'].sudo().browse(match_id)
        if not match.exists() or match.state == 'cancelled':
            return self._json_response({'ok': False, 'error': 'Match not found'}, status=404)
        return self._json_response({
            'ok': True,
            'tournament': self._serialize_tournament_meta(match.tournament_id),
            'match': self._serialize_match(match),
        })
