from odoo.exceptions import UserError, ValidationError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install', 'mini_cup')
class TestMiniCupTableTennis(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.sport_tt = cls.env.ref('mini_cup.sport_table_tennis')
        cls.div_a = cls.env.ref('mini_cup.division_tt_a_plus_a')
        cls.div_b = cls.env.ref('mini_cup.division_tt_b')
        cls.div_c = cls.env.ref('mini_cup.division_tt_c')

        cls.tournament = cls.env['mini_cup.tournament'].create({
            'name': 'Mini Cup Tenis Meja 2026',
            'sport_id': cls.sport_tt.id,
        })

        # Class Grade A+ & A (combined A+ and A players)
        cls.p_a1 = cls.env['mini_cup.participant'].create({
            'name': 'Budi (A+)',
            'tournament_id': cls.tournament.id,
            'player_grade': 'a_plus',
            'division_id': cls.div_a.id,
        })
        cls.p_a2 = cls.env['mini_cup.participant'].create({
            'name': 'Andi (A)',
            'tournament_id': cls.tournament.id,
            'player_grade': 'a',
            'division_id': cls.div_a.id,
        })
        cls.p_a3 = cls.env['mini_cup.participant'].create({
            'name': 'Citra (A+)',
            'tournament_id': cls.tournament.id,
            'player_grade': 'a_plus',
            'division_id': cls.div_a.id,
        })

        # Class Grade B (separate)
        cls.p_b1 = cls.env['mini_cup.participant'].create({
            'name': 'Doni (B)',
            'tournament_id': cls.tournament.id,
            'player_grade': 'b',
            'division_id': cls.div_b.id,
        })
        cls.p_b2 = cls.env['mini_cup.participant'].create({
            'name': 'Eka (B)',
            'tournament_id': cls.tournament.id,
            'player_grade': 'b',
            'division_id': cls.div_b.id,
        })

        # Class Grade C (separate)
        cls.p_c1 = cls.env['mini_cup.participant'].create({
            'name': 'Fajar (C)',
            'tournament_id': cls.tournament.id,
            'player_grade': 'c',
            'division_id': cls.div_c.id,
        })
        cls.p_c2 = cls.env['mini_cup.participant'].create({
            'name': 'Gina (C)',
            'tournament_id': cls.tournament.id,
            'player_grade': 'c',
            'division_id': cls.div_c.id,
        })

    def test_01_default_table_tennis_rules_and_divisions(self):
        """Verify Tenis Meja Best of 5, 11 pts, Deuce, and 3 separate divisions."""
        self.assertEqual(self.sport_tt.sets_to_win, 3)
        self.assertEqual(self.sport_tt.max_sets, 5)
        self.assertEqual(self.sport_tt.points_per_set, 11)
        self.assertTrue(self.sport_tt.use_deuce)
        self.assertEqual(self.sport_tt.deuce_min_diff, 2)
        self.assertEqual(self.sport_tt.max_point_cap, 0)
        self.assertEqual(len(self.tournament.division_ids), 3)
        self.assertIn(self.div_a, self.tournament.division_ids)
        self.assertIn(self.div_b, self.tournament.division_ids)
        self.assertIn(self.div_c, self.tournament.division_ids)

    def test_02_set_score_deuce_validation(self):
        """Verify 11-point and Deuce (jus) rules for Table Tennis."""
        # Valid non-deuce sets
        for sa, sb, expected_winner in [(11, 0, 'a'), (11, 9, 'a'), (7, 11, 'b')]:
            valid, is_deuce, winner, _msg = self.sport_tt.evaluate_set_score(sa, sb)
            self.assertTrue(valid, f'Expected {sa}-{sb} to be valid')
            self.assertFalse(is_deuce, f'Expected {sa}-{sb} NOT to be deuce')
            self.assertEqual(winner, expected_winner)

        # Valid deuce (jus) sets
        for sa, sb, expected_winner in [(12, 10, 'a'), (10, 12, 'b'), (13, 11, 'a'), (18, 16, 'a')]:
            valid, is_deuce, winner, _msg = self.sport_tt.evaluate_set_score(sa, sb)
            self.assertTrue(valid, f'Expected deuce {sa}-{sb} to be valid')
            self.assertTrue(is_deuce, f'Expected {sa}-{sb} to be flagged as deuce')
            self.assertEqual(winner, expected_winner)

        # Invalid sets
        invalid_cases = [
            (11, 10),   # Deuce not resolved (diff 1)
            (10, 10),   # Tied at deuce
            (13, 10),   # Deuce over-scored (diff 3)
            (12, 9),    # Over 11 without deuce
            (10, 8),    # Below 11
            (0, 0),     # Empty
            (-1, 11),   # Negative
        ]
        for sa, sb in invalid_cases:
            valid, _deuce, _winner, _msg = self.sport_tt.evaluate_set_score(sa, sb)
            self.assertFalse(valid, f'Expected {sa}-{sb} to be INVALID')

    def test_03_strict_class_separation(self):
        """Players from different classes CANNOT match; Grade A+ and A CAN match in Grade A+ & A."""
        # Grade B player cannot be assigned to Grade A+ & A division
        with self.assertRaises(ValidationError):
            self.env['mini_cup.participant'].create({
                'name': 'Salah Kelas',
                'tournament_id': self.tournament.id,
                'player_grade': 'b',
                'division_id': self.div_a.id,
            })

        # Cross-class match (Grade A+ & A vs Grade B) must be blocked
        with self.assertRaises(ValidationError):
            self.env['mini_cup.match'].create({
                'tournament_id': self.tournament.id,
                'division_id': self.div_a.id,
                'participant_a_id': self.p_a1.id,
                'participant_b_id': self.p_b1.id,
            })

        # Grade A+ vs Grade A inside Grade A+ & A division is ALLOWED
        match = self.env['mini_cup.match'].create({
            'tournament_id': self.tournament.id,
            'division_id': self.div_a.id,
            'participant_a_id': self.p_a1.id,
            'participant_b_id': self.p_a2.id,
        })
        self.assertEqual(match.division_id, self.div_a)

    def test_04_best_of_5_validation_and_extra_set_rejection(self):
        """Enforce 3 winning sets (Best of 5) and reject incomplete or extra sets."""
        match = self.env['mini_cup.match'].create({
            'tournament_id': self.tournament.id,
            'division_id': self.div_a.id,
            'participant_a_id': self.p_a1.id,
            'participant_b_id': self.p_a2.id,
            'set_ids': [
                (0, 0, {'set_number': 1, 'score_a': 11, 'score_b': 8}),
                (0, 0, {'set_number': 2, 'score_a': 12, 'score_b': 10}),  # Deuce!
            ],
        })
        # Only 2-0: cannot finish Best of 5 match
        with self.assertRaises(ValidationError):
            match.action_done()

        # Add 3rd set (3-0) + illegal 4th set -> must fail!
        match.write({
            'set_ids': [
                (0, 0, {'set_number': 3, 'score_a': 11, 'score_b': 9}),
                (0, 0, {'set_number': 4, 'score_a': 5, 'score_b': 11}),
            ]
        })
        with self.assertRaises(ValidationError):
            match.action_done()

        # Remove illegal 4th set -> now 3-0 is valid!
        match.set_ids.filtered(lambda s: s.set_number == 4).unlink()
        match.action_done()
        self.assertEqual(match.state, 'done')
        self.assertEqual(match.sets_won_a, 3)
        self.assertEqual(match.sets_won_b, 0)
        self.assertTrue(match.has_deuce_set)
        self.assertEqual(match.winner_id, self.p_a1)
        self.assertEqual(match.total_points_a, 34)
        self.assertEqual(match.total_points_b, 27)

        # Cannot edit sets while match is done
        with self.assertRaises(UserError):
            match.set_ids[0].write({'score_a': 11, 'score_b': 5})

    def test_05_standings_tiebreaker_and_separation(self):
        """Verify separate standings per class, WO handling, and Head-to-Head tiebreaker."""
        # Match 1 (Class A+ & A): p_a1 beats p_a2 3-2 (with deuce)
        m1 = self.env['mini_cup.match'].create({
            'tournament_id': self.tournament.id,
            'division_id': self.div_a.id,
            'participant_a_id': self.p_a1.id,
            'participant_b_id': self.p_a2.id,
            'set_ids': [
                (0, 0, {'set_number': 1, 'score_a': 11, 'score_b': 9}),
                (0, 0, {'set_number': 2, 'score_a': 9, 'score_b': 11}),
                (0, 0, {'set_number': 3, 'score_a': 12, 'score_b': 10}),
                (0, 0, {'set_number': 4, 'score_a': 8, 'score_b': 11}),
                (0, 0, {'set_number': 5, 'score_a': 13, 'score_b': 11}),
            ],
        })
        m1.action_done()

        # Match 2 (Class A+ & A): p_a2 beats p_a3 3-0
        m2 = self.env['mini_cup.match'].create({
            'tournament_id': self.tournament.id,
            'division_id': self.div_a.id,
            'participant_a_id': self.p_a2.id,
            'participant_b_id': self.p_a3.id,
            'set_ids': [
                (0, 0, {'set_number': 1, 'score_a': 11, 'score_b': 5}),
                (0, 0, {'set_number': 2, 'score_a': 11, 'score_b': 6}),
                (0, 0, {'set_number': 3, 'score_a': 11, 'score_b': 4}),
            ],
        })
        m2.action_done()

        # Match 3 (Class A+ & A): p_a3 beats p_a1 3-1
        m3 = self.env['mini_cup.match'].create({
            'tournament_id': self.tournament.id,
            'division_id': self.div_a.id,
            'participant_a_id': self.p_a3.id,
            'participant_b_id': self.p_a1.id,
            'set_ids': [
                (0, 0, {'set_number': 1, 'score_a': 11, 'score_b': 7}),
                (0, 0, {'set_number': 2, 'score_a': 9, 'score_b': 11}),
                (0, 0, {'set_number': 3, 'score_a': 11, 'score_b': 8}),
                (0, 0, {'set_number': 4, 'score_a': 11, 'score_b': 6}),
            ],
        })
        m3.action_done()

        # All 3 in Class A have 1W-1L = 3 points!
        # Set diffs:
        #   p_a2: 5-3 (+2) -> Rank 1
        #   p_a1: 4-5 (-1) -> Rank 2
        #   p_a3: 3-4 (-1) -> Wait: p_a3 beat p_a1, sets 3-4 (ratio 0.75) vs p_a1 4-5 (ratio 0.80)
        #   In 3-way tie H2H: H2H points all 3, H2H set diffs: p_a2 (+2), p_a1 (-1, ratio 4/5=0.8), p_a3 (-1, ratio 3/4=0.75)
        standings_a = self.env['mini_cup.standing'].search([
            ('tournament_id', '=', self.tournament.id),
            ('division_id', '=', self.div_a.id),
        ], order='rank asc')
        self.assertEqual(len(standings_a), 3)
        self.assertEqual(standings_a[0].participant_id, self.p_a2)
        self.assertEqual(standings_a[0].standing_points, 3)
        self.assertEqual(standings_a[0].set_diff, 2)
        self.assertEqual(standings_a[1].participant_id, self.p_a1)
        self.assertEqual(standings_a[2].participant_id, self.p_a3)

        # Class B walkover test: p_b1 wins WO over p_b2
        m_b = self.env['mini_cup.match'].create({
            'tournament_id': self.tournament.id,
            'division_id': self.div_b.id,
            'participant_a_id': self.p_b1.id,
            'participant_b_id': self.p_b2.id,
            'is_walkover': True,
            'walkover_winner': 'a',
        })
        m_b.action_done()

        standings_b = self.env['mini_cup.standing'].search([
            ('tournament_id', '=', self.tournament.id),
            ('division_id', '=', self.div_b.id),
        ], order='rank asc')
        self.assertEqual(len(standings_b), 2)
        self.assertEqual(standings_b[0].participant_id, self.p_b1)
        self.assertEqual(standings_b[0].standing_points, 2)
        self.assertEqual(standings_b[0].sets_won, 3)
        self.assertEqual(standings_b[1].participant_id, self.p_b2)
        self.assertEqual(standings_b[1].standing_points, 0)
        self.assertEqual(standings_b[1].walkover_losses, 1)

        # Class C remains untouched (0 matches played)
        standings_c = self.env['mini_cup.standing'].search([
            ('tournament_id', '=', self.tournament.id),
            ('division_id', '=', self.div_c.id),
        ], order='rank asc')
        self.assertEqual(len(standings_c), 2)
        self.assertTrue(all(s.matches_played == 0 for s in standings_c))

    def test_06_round_robin_wizard_separates_classes(self):
        """Round-robin schedule wizard generates matches strictly inside each class."""
        wizard = self.env['mini_cup.generate.schedule.wizard'].create({
            'tournament_id': self.tournament.id,
            'division_ids': [(6, 0, self.tournament.division_ids.ids)],
            'schedule_type': 'single',
        })
        wizard.action_generate_schedule()

        # Class A (3 players -> 3 matches), Class B (2 players -> 1 match), Class C (2 players -> 1 match)
        matches_a = self.env['mini_cup.match'].search([
            ('tournament_id', '=', self.tournament.id),
            ('division_id', '=', self.div_a.id),
        ])
        matches_b = self.env['mini_cup.match'].search([
            ('tournament_id', '=', self.tournament.id),
            ('division_id', '=', self.div_b.id),
        ])
        matches_c = self.env['mini_cup.match'].search([
            ('tournament_id', '=', self.tournament.id),
            ('division_id', '=', self.div_c.id),
        ])
        self.assertEqual(len(matches_a), 3)
        self.assertEqual(len(matches_b), 1)
        self.assertEqual(len(matches_c), 1)

    def test_07_extensibility_other_sports(self):
        """Verify Mini Cup seamlessly supports adding other sports (Badminton & Futsal)."""
        # 1. Badminton (Best of 3, 21 points, Deuce cap 30)
        badminton = self.env['mini_cup.sport'].create({
            'name': 'Badminton',
            'code': 'badminton',
            'scoring_type': 'set_based',
            'sets_to_win': 2,
            'points_per_set': 21,
            'use_deuce': True,
            'deuce_min_diff': 2,
            'max_point_cap': 30,
            'win_points': 2,
            'loss_points': 0,
        })
        valid, is_deuce, winner, _msg = badminton.evaluate_set_score(30, 29)
        self.assertTrue(valid)
        self.assertTrue(is_deuce)
        self.assertEqual(winner, 'a')
        valid_over, _d, _w, _m = badminton.evaluate_set_score(31, 29)
        self.assertFalse(valid_over)

        # 2. Futsal (score_based with draws allowed: Win 3, Draw 1, Loss 0)
        futsal = self.env['mini_cup.sport'].create({
            'name': 'Futsal',
            'code': 'futsal',
            'scoring_type': 'score_based',
            'allow_draw': True,
            'win_points': 3,
            'draw_points': 1,
            'loss_points': 0,
        })
        div_futsal = self.env['mini_cup.division'].create({
            'name': 'Umum',
            'code': 'OPEN',
            'sport_id': futsal.id,
        })
        t_futsal = self.env['mini_cup.tournament'].create({
            'name': 'Mini Cup Futsal 2026',
            'sport_id': futsal.id,
        })
        team1 = self.env['mini_cup.participant'].create({
            'name': 'Tim IT',
            'participant_type': 'team',
            'tournament_id': t_futsal.id,
            'division_id': div_futsal.id,
        })
        team2 = self.env['mini_cup.participant'].create({
            'name': 'Tim Finance',
            'participant_type': 'team',
            'tournament_id': t_futsal.id,
            'division_id': div_futsal.id,
        })
        m_futsal = self.env['mini_cup.match'].create({
            'tournament_id': t_futsal.id,
            'division_id': div_futsal.id,
            'participant_a_id': team1.id,
            'participant_b_id': team2.id,
            'direct_score_a': 2,
            'direct_score_b': 2,
        })
        m_futsal.action_done()
        self.assertTrue(m_futsal.is_draw)
        standings = self.env['mini_cup.standing'].search([
            ('tournament_id', '=', t_futsal.id),
        ])
        self.assertEqual(standings.mapped('standing_points'), [1, 1])

    def test_08_employee_and_tournament_registration_auto_import(self):
        """Verify auto-fill from hr.employee & bulk import from tournament.registration."""
        dept_it = self.env['hr.department'].create({'name': 'IT Infra'})
        dept_qc = self.env['hr.department'].create({'name': 'Quality Control'})

        emp_ap = self.env['hr.employee'].create({'name': 'Rudi Santoso', 'department_id': dept_it.id})
        emp_a = self.env['hr.employee'].create({'name': 'Siti Aminah', 'department_id': dept_qc.id})
        emp_b = self.env['hr.employee'].create({'name': 'Tono Wijaya', 'department_id': dept_it.id})
        emp_c = self.env['hr.employee'].create({'name': 'Wati Putri', 'department_id': dept_qc.id})
        emp_futsal = self.env['hr.employee'].create({'name': 'Bambang Futsal', 'department_id': dept_it.id})

        Registration = self.env['tournament.registration']
        reg_ap = Registration.create({
            'employee_id': emp_ap.id, 'tenis_meja': True, 'grade_tenis_meja': 'a_plus', 'state': 'registered',
        })
        Registration.create({
            'employee_id': emp_a.id, 'tenis_meja': True, 'grade_tenis_meja': 'a', 'state': 'registered',
        })
        Registration.create({
            'employee_id': emp_b.id, 'tenis_meja': True, 'grade_tenis_meja': 'b', 'state': 'registered',
        })
        Registration.create({
            'employee_id': emp_c.id, 'tenis_meja': True, 'grade_tenis_meja': 'c', 'state': 'registered',
        })
        # Futsal-only registrant should NOT be imported into Tenis Meja tournament
        Registration.create({
            'employee_id': emp_futsal.id, 'futsal': True, 'grade_futsal': 'a', 'state': 'registered',
        })

        t_import = self.env['mini_cup.tournament'].create({
            'name': 'Mini Cup Import Test 2026',
            'sport_id': self.sport_tt.id,
        })

        # 1. Single participant created directly from registration_id auto-fills everything
        p_single = self.env['mini_cup.participant'].create({
            'tournament_id': t_import.id,
            'registration_id': reg_ap.id,
        })
        self.assertEqual(p_single.employee_id, emp_ap)
        self.assertEqual(p_single.name, 'Rudi Santoso')
        self.assertEqual(p_single.department, 'IT Infra')
        self.assertEqual(p_single.player_grade, 'a_plus')
        self.assertEqual(p_single.division_id, self.div_a)

        # 2. Bulk import pulls remaining 3 Tenis Meja registrants & skips Rudi + Futsal player
        res = t_import.import_participants_from_registration(registered_only=True)
        self.assertEqual(len(res['created']), 3)
        self.assertEqual(res['skipped_existing'], 1)

        div_a_names = set(t_import.participant_ids.filtered(lambda p: p.division_id == self.div_a).mapped('name'))
        div_b_names = set(t_import.participant_ids.filtered(lambda p: p.division_id == self.div_b).mapped('name'))
        div_c_names = set(t_import.participant_ids.filtered(lambda p: p.division_id == self.div_c).mapped('name'))

        self.assertEqual(div_a_names, {'Rudi Santoso', 'Siti Aminah'})
        self.assertEqual(div_b_names, {'Tono Wijaya'})
        self.assertEqual(div_c_names, {'Wati Putri'})
        self.assertNotIn('Bambang Futsal', t_import.participant_ids.mapped('name'))

    def test_09_pool_generation_seeding_and_knockout_auto_progression(self):
        """Verify Pool creation (A+ snake-draft seeding), per-pool standings, Knockout auto-advance & podium."""
        t_pk = self.env['mini_cup.tournament'].create({
            'name': 'Mini Cup BCM Format 2026',
            'sport_id': self.sport_tt.id,
            'tournament_format': 'pool_knockout',
            'third_place_mode': 'shared',
        })

        # Create 12 players in Grade A+ & A: 4 A+ seeds + 8 A players -> 4 pools of 3
        participants = self.env['mini_cup.participant']
        for i in range(1, 5):
            participants |= self.env['mini_cup.participant'].create({
                'name': f'Seed A+ {i}',
                'tournament_id': t_pk.id,
                'player_grade': 'a_plus',
                'division_id': self.div_a.id,
            })
        for i in range(1, 9):
            participants |= self.env['mini_cup.participant'].create({
                'name': f'Player A {i}',
                'tournament_id': t_pk.id,
                'player_grade': 'a',
                'division_id': self.div_a.id,
            })

        # 1. Generate 4 Pools of 3 with Seeded A+ Snake Draft + Round Robin matches
        pool_wiz = self.env['mini_cup.generate.pool.wizard'].create({
            'tournament_id': t_pk.id,
            'division_ids': [(6, 0, [self.div_a.id])],
            'split_mode': 'by_size',
            'target_pool_size': 3,
            'qualifiers_per_pool': 1,
            'distribution_mode': 'seeded',
            'auto_generate_matches': True,
        })
        pool_wiz.action_generate_pools()

        pools = self.env['mini_cup.pool'].search([
            ('tournament_id', '=', t_pk.id),
            ('division_id', '=', self.div_a.id),
        ], order='sequence asc')
        self.assertEqual(len(pools), 4)
        # Every pool must have exactly 1 A+ seed and 3 total players, and 3 matches!
        for pool in pools:
            self.assertEqual(len(pool.participant_ids), 3)
            self.assertEqual(len(pool.participant_ids.filtered(lambda p: p.player_grade == 'a_plus')), 1)
            self.assertEqual(len(pool.match_ids), 3)

        # 2. Generate skeleton Knockout bracket (4 qualifiers -> SF + Final)
        ko_wiz = self.env['mini_cup.generate.knockout.wizard'].create({
            'tournament_id': t_pk.id,
            'division_id': self.div_a.id,
            'source_mode': 'from_pools_skeleton',
            'qualifiers_per_pool': 1,
            'third_place_mode': 'shared',
        })
        ko_wiz.action_generate_knockout()

        sf_matches = self.env['mini_cup.match'].search([
            ('tournament_id', '=', t_pk.id),
            ('division_id', '=', self.div_a.id),
            ('stage', '=', 'knockout'),
            ('knockout_round', '=', 'sf'),
        ], order='bracket_position asc')
        final_match = self.env['mini_cup.match'].search([
            ('tournament_id', '=', t_pk.id),
            ('division_id', '=', self.div_a.id),
            ('stage', '=', 'knockout'),
            ('knockout_round', '=', 'final'),
        ], limit=1)
        self.assertEqual(len(sf_matches), 2)
        self.assertTrue(final_match)

        # 3. Finish all pool matches (always let participant_a win 3-0) -> auto-sync fills SF slots!
        group_matches = self.env['mini_cup.match'].search([
            ('tournament_id', '=', t_pk.id),
            ('division_id', '=', self.div_a.id),
            ('stage', '=', 'group'),
        ])
        for gm in group_matches:
            gm.write({
                'set_ids': [
                    (0, 0, {'set_number': 1, 'score_a': 11, 'score_b': 5}),
                    (0, 0, {'set_number': 2, 'score_a': 11, 'score_b': 6}),
                    (0, 0, {'set_number': 3, 'score_a': 11, 'score_b': 7}),
                ]
            })
            gm.action_done()

        # Both SF matches must now be auto-populated from pool winners!
        self.assertTrue(sf_matches[0].participant_a_id and sf_matches[0].participant_b_id)
        self.assertTrue(sf_matches[1].participant_a_id and sf_matches[1].participant_b_id)

        # 4. Play SF1 & SF2 -> winners auto-advance to Final!
        for sf in sf_matches:
            sf.write({
                'set_ids': [
                    (0, 0, {'set_number': 1, 'score_a': 11, 'score_b': 8}),
                    (0, 0, {'set_number': 2, 'score_a': 12, 'score_b': 10}),
                    (0, 0, {'set_number': 3, 'score_a': 11, 'score_b': 9}),
                ]
            })
            sf.action_done()

        self.assertEqual(final_match.participant_a_id, sf_matches[0].winner_id)
        self.assertEqual(final_match.participant_b_id, sf_matches[1].winner_id)

        # 5. Play Final -> Podium has Champion, Runner-Up, and 2 shared 3rd-place winners!
        final_match.write({
            'set_ids': [
                (0, 0, {'set_number': 1, 'score_a': 11, 'score_b': 9}),
                (0, 0, {'set_number': 2, 'score_a': 11, 'score_b': 7}),
                (0, 0, {'set_number': 3, 'score_a': 13, 'score_b': 11}),
            ]
        })
        final_match.action_done()

        podium = t_pk.get_division_podium(self.div_a)
        self.assertEqual(podium['champion'], final_match.winner_id)
        self.assertEqual(podium['runner_up'], final_match.loser_id)
        self.assertEqual(len(podium['third_places']), 2)
        self.assertIn(sf_matches[0].loser_id, podium['third_places'])
        self.assertIn(sf_matches[1].loser_id, podium['third_places'])

        # 6. Cannot reset SF while Final is already done!
        with self.assertRaises(UserError):
            sf_matches[0].action_reset_draft()

    def test_09_merged_grade_b_and_c_mode(self):
        """Verify optional merged Grade B & C division works directly via division_ids."""
        div_bc = self.env.ref('mini_cup.division_tt_b_c')

        # Existing/default tournament keeps 3 default separate classes
        self.assertEqual(self.tournament.division_ids, self.div_a | self.div_b | self.div_c)
        self.assertNotIn(div_bc, self.tournament.division_ids)

        # Create a new tournament selecting Grade A+ & A and merged Grade B & C directly
        t_merged = self.env['mini_cup.tournament'].create({
            'name': 'Mini Cup B&C Gabungan',
            'sport_id': self.sport_tt.id,
            'division_ids': [(6, 0, [self.div_a.id, div_bc.id])],
        })
        self.assertEqual(len(t_merged.division_ids), 2)
        self.assertIn(self.div_a, t_merged.division_ids)
        self.assertIn(div_bc, t_merged.division_ids)
        self.assertNotIn(self.div_b, t_merged.division_ids)
        self.assertNotIn(self.div_c, t_merged.division_ids)

        # Grade B and Grade C resolve to Grade B & C while preserving player_grade
        self.assertEqual(t_merged.resolve_division_for_grade('b'), div_bc)
        self.assertEqual(t_merged.resolve_division_for_grade('c'), div_bc)
        self.assertEqual(t_merged.resolve_division_for_grade('a_plus'), self.div_a)

        p_b = self.env['mini_cup.participant'].create({
            'name': 'Hadi (B)',
            'tournament_id': t_merged.id,
            'player_grade': 'b',
        })
        p_c = self.env['mini_cup.participant'].create({
            'name': 'Indra (C)',
            'tournament_id': t_merged.id,
            'player_grade': 'c',
        })
        self.assertEqual(p_b.division_id, div_bc)
        self.assertEqual(p_c.division_id, div_bc)
        self.assertEqual(p_b.player_grade, 'b')
        self.assertEqual(p_c.player_grade, 'c')

        # Removing a division after participants exist must be blocked
        with self.assertRaises(ValidationError):
            t_merged.write({'division_ids': [(6, 0, [self.div_a.id, self.div_b.id, self.div_c.id])]})

        # Overlapping divisions (Grade B + Grade B & C together) must be blocked
        with self.assertRaises(ValidationError):
            self.env['mini_cup.tournament'].create({
                'name': 'Invalid Overlap',
                'sport_id': self.sport_tt.id,
                'division_ids': [(6, 0, [self.div_a.id, self.div_b.id, div_bc.id])],
            })

        # Switching divisions works freely before participants are added
        t_switch = self.env['mini_cup.tournament'].create({
            'name': 'Mini Cup Switchable',
            'sport_id': self.sport_tt.id,
        })
        self.assertEqual(len(t_switch.division_ids), 3)
        t_switch.write({'division_ids': [(6, 0, [self.div_a.id, div_bc.id])]})
        self.assertEqual(t_switch.division_ids, self.div_a | div_bc)
        t_switch.write({'division_ids': [(6, 0, [self.div_a.id, self.div_b.id, self.div_c.id])]})
        self.assertEqual(t_switch.division_ids, self.div_a | self.div_b | self.div_c)

    def test_10_merged_all_grades_mode(self):
        """Verify optional Semua Grade (Open) division works directly via division_ids."""
        div_all = self.env.ref('mini_cup.division_tt_all')
        div_bc = self.env.ref('mini_cup.division_tt_b_c')

        # Create tournament selecting Semua Grade (Open) directly
        t_all = self.env['mini_cup.tournament'].create({
            'name': 'Mini Cup Semua Grade (Open)',
            'sport_id': self.sport_tt.id,
            'division_ids': [(6, 0, [div_all.id])],
        })
        self.assertEqual(t_all.division_ids, div_all)

        # Every grade resolves to ALL_GRADES while preserving original player_grade
        for g in ('a_plus', 'a', 'b', 'c'):
            self.assertEqual(t_all.resolve_division_for_grade(g), div_all)

        p_a = self.env['mini_cup.participant'].create({
            'name': 'Alan (A+)',
            'tournament_id': t_all.id,
            'player_grade': 'a_plus',
        })
        p_b = self.env['mini_cup.participant'].create({
            'name': 'Budi (B)',
            'tournament_id': t_all.id,
            'player_grade': 'b',
        })
        p_c = self.env['mini_cup.participant'].create({
            'name': 'Citra (C)',
            'tournament_id': t_all.id,
            'player_grade': 'c',
        })
        self.assertEqual(p_a.division_id, div_all)
        self.assertEqual(p_b.division_id, div_all)
        self.assertEqual(p_c.division_id, div_all)
        self.assertEqual(p_a.player_grade, 'a_plus')
        self.assertEqual(p_b.player_grade, 'b')
        self.assertEqual(p_c.player_grade, 'c')

        # Different original grades can play each other directly in the same ALL_GRADES class
        match = self.env['mini_cup.match'].create({
            'tournament_id': t_all.id,
            'division_id': div_all.id,
            'participant_a_id': p_a.id,
            'participant_b_id': p_c.id,
            'is_walkover': True,
            'walkover_winner': 'a',
        })
        match.action_done()
        self.assertEqual(match.winner_id, p_a)

        # All participants share 1 combined standing table
        standings = self.env['mini_cup.standing'].search([
            ('tournament_id', '=', t_all.id),
            ('division_id', '=', div_all.id),
        ])
        self.assertEqual(len(standings), 3)

        # Removing ALL_GRADES after participants exist must be blocked
        with self.assertRaises(ValidationError):
            t_all.write({'division_ids': [(6, 0, [self.div_a.id, self.div_b.id, self.div_c.id])]})

        # Overlapping divisions (A+ & A + Semua Grade) must be blocked
        with self.assertRaises(ValidationError):
            self.env['mini_cup.tournament'].create({
                'name': 'Invalid Open Overlap',
                'sport_id': self.sport_tt.id,
                'division_ids': [(6, 0, [self.div_a.id, div_all.id])],
            })

        # Switching freely across division combinations works before participants exist
        t_switch = self.env['mini_cup.tournament'].create({
            'name': 'Mini Cup All Modes Switch',
            'sport_id': self.sport_tt.id,
        })
        self.assertEqual(t_switch.division_ids, self.div_a | self.div_b | self.div_c)
        t_switch.write({'division_ids': [(6, 0, [div_all.id])]})
        self.assertEqual(t_switch.division_ids, div_all)
        t_switch.write({'division_ids': [(6, 0, [self.div_a.id, self.div_b.id, self.div_c.id])]})
        self.assertEqual(t_switch.division_ids, self.div_a | self.div_b | self.div_c)
        t_switch.write({'division_ids': [(6, 0, [div_all.id])]})
        self.assertEqual(t_switch.division_ids, div_all)
        t_switch.write({'division_ids': [(6, 0, [self.div_a.id, div_bc.id])]})
        self.assertEqual(t_switch.division_ids, self.div_a | div_bc)



