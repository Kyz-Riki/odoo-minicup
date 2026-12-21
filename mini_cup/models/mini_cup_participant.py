from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class MiniCupParticipant(models.Model):
    _name = 'mini_cup.participant'
    _description = 'Peserta / Tim Mini Cup'
    _order = 'tournament_id desc, division_sequence asc, division_id asc, name asc'

    name = fields.Char(
        string='Nama Peserta / Tim',
        required=True,
    )
    registration_id = fields.Many2one(
        comodel_name='tournament.registration',
        string='Registrasi Turnamen',
        ondelete='set null',
        help='Pilih dari data Tournament Registration agar Karyawan, Departemen, Grade Asal, '
             'dan Kelas/Klasemen terisi otomatis.',
    )
    available_registration_ids = fields.Many2many(
        comodel_name='tournament.registration',
        compute='_compute_available_registration_ids',
        string='Registrasi Tersedia',
    )
    employee_id = fields.Many2one(
        comodel_name='hr.employee',
        string='Karyawan (Employee)',
        ondelete='set null',
        help='Data karyawan peserta (otomatis terisi dari Tournament Registration atau dipilih langsung dari Employee).',
    )
    gender = fields.Selection(
        related='employee_id.gender',
        string='Gender',
        store=True,
        readonly=True,
    )
    participant_type = fields.Selection(
        selection=[
            ('individual', 'Individu / Tunggal'),
            ('team', 'Tim / Ganda'),
        ],
        string='Tipe Peserta',
        default='individual',
        required=True,
    )
    department = fields.Char(
        string='Departemen / Unit',
        help='Otomatis terisi dari departemen Karyawan (Employee).',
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
    player_grade = fields.Selection(
        selection=[
            ('a_plus', 'Grade A+'),
            ('a', 'Grade A'),
            ('b_plus', 'Grade B+'),
            ('b', 'Grade B'),
            ('c', 'Grade C'),
            ('other', 'Lainnya'),
        ],
        string='Grade Asal',
        help='Grade kemampuan peserta (otomatis diambil dari Tournament Registration). '
             'Untuk Tenis Meja: Grade A+ & A digabung ke kelas Grade A+ & A, '
             'sedangkan Grade B dan Grade C berada di kelas masing-masing yang terpisah.',
    )
    division_id = fields.Many2one(
        comodel_name='mini_cup.division',
        string='Kelas / Klasemen',
        required=True,
        domain="[('sport_id', '=', sport_id)]",
        help='Kelas pertandingan peserta. Setiap kelas memiliki jadwal dan klasemen terpisah.',
    )
    division_sequence = fields.Integer(
        related='division_id.sequence',
        store=True,
        readonly=True,
    )
    pool_id = fields.Many2one(
        comodel_name='mini_cup.pool',
        string='Pool / Grup',
        domain="[('tournament_id', '=', tournament_id), ('division_id', '=', division_id)]",
        ondelete='set null',
        help='Pool penyisihan peserta (diisi jika turnamen menggunakan format Pool + Knockout).',
    )
    active = fields.Boolean(default=True)
    notes = fields.Text(string='Catatan')

    match_count = fields.Integer(
        string='Jumlah Pertandingan',
        compute='_compute_match_count',
    )

    _sql_constraints = [
        (
            'tournament_division_name_unique',
            'UNIQUE(tournament_id, division_id, name)',
            'Nama peserta sudah terdaftar pada kelas ini di turnamen tersebut!',
        ),
    ]

    @api.depends('sport_id', 'tournament_id.sport_id')
    def _compute_available_registration_ids(self):
        Registration = self.env['tournament.registration']
        for rec in self:
            domain = [('active', '=', True), ('state', '=', 'registered')]
            sport = rec.sport_id or rec.tournament_id.sport_id
            if sport:
                bool_field, _grade_field = sport.get_registration_mapping()
                if bool_field and bool_field in Registration._fields:
                    domain.append((bool_field, '=', True))
            rec.available_registration_ids = Registration.search(domain)

    def _compute_match_count(self):
        Match = self.env['mini_cup.match']
        for participant in self:
            participant.match_count = Match.search_count([
                '|',
                ('participant_a_id', '=', participant.id),
                ('participant_b_id', '=', participant.id),
            ])

    def _extract_grade_from_registration(self, registration, sport):
        """Read and normalize matching sport grade from a `tournament.registration` record."""
        if not registration or not sport:
            return False
        _bool_field, grade_field = sport.get_registration_mapping()
        if grade_field and grade_field in registration._fields:
            raw_val = getattr(registration, grade_field, False)
            grade_val = self.env['mini_cup.division'].normalize_grade_key(raw_val)
            valid_keys = {k for k, _lbl in self._fields['player_grade'].selection}
            if grade_val in valid_keys:
                return grade_val
        return False

    def _find_matching_registration(self, employee, sport):
        """Find an active `tournament.registration` record for `employee` & `sport`."""
        if not employee:
            return self.env['tournament.registration']
        Registration = self.env['tournament.registration']
        base_domain = [
            ('employee_id', '=', employee.id),
            ('active', '=', True),
            ('state', '!=', 'cancelled'),
        ]
        if sport:
            bool_field, _grade_field = sport.get_registration_mapping()
            if bool_field and bool_field in Registration._fields:
                base_domain.append((bool_field, '=', True))
        # Prefer registered over draft
        reg = Registration.search(base_domain + [('state', '=', 'registered')], limit=1)
        if not reg:
            reg = Registration.search(base_domain, limit=1)
        return reg

    @api.onchange('registration_id')
    def _onchange_registration_id(self):
        """Auto-fill Employee, Name, Department, Grade, and Class from Tournament Registration."""
        if not self.registration_id:
            return
        reg = self.registration_id
        if reg.employee_id:
            self.employee_id = reg.employee_id
            self.name = reg.employee_id.name
            self.department = reg.employee_id.department_id.name or ''
        sport = self.sport_id or self.tournament_id.sport_id
        grade = self._extract_grade_from_registration(reg, sport)
        if grade:
            self.player_grade = grade
            self._onchange_player_grade()

    @api.onchange('employee_id')
    def _onchange_employee_id(self):
        """Auto-fill Name, Department, and matching Tournament Registration from Employee."""
        if not self.employee_id:
            return
        self.name = self.employee_id.name
        self.department = self.employee_id.department_id.name or ''

        sport = self.sport_id or self.tournament_id.sport_id
        if not self.registration_id or self.registration_id.employee_id != self.employee_id:
            reg = self._find_matching_registration(self.employee_id, sport)
            if reg:
                self.registration_id = reg
                grade = self._extract_grade_from_registration(reg, sport)
                if grade:
                    self.player_grade = grade
                    self._onchange_player_grade()
            elif self.registration_id and self.registration_id.employee_id != self.employee_id:
                self.registration_id = False

    @api.onchange('player_grade', 'tournament_id')
    def _onchange_player_grade(self):
        """Auto-map player_grade (A+/A -> Grade A+ & A, B -> Grade B, C -> Grade C)."""
        if not self.player_grade or self.player_grade == 'other' or not self.tournament_id:
            return
        division = self.tournament_id.resolve_division_for_grade(self.player_grade)
        if division:
            self.division_id = division

    @api.constrains('tournament_id', 'division_id', 'player_grade', 'employee_id', 'pool_id')
    def _check_division_and_grade(self):
        for rec in self:
            if rec.division_id.sport_id != rec.tournament_id.sport_id:
                raise ValidationError(
                    _('Kelas "%s" bukan milik cabang olahraga "%s".')
                    % (rec.division_id.name, rec.tournament_id.sport_id.name)
                )
            if (
                rec.tournament_id.division_ids
                and rec.division_id not in rec.tournament_id.division_ids
            ):
                raise ValidationError(
                    _('Kelas "%s" belum diaktifkan pada turnamen "%s".')
                    % (rec.division_id.name, rec.tournament_id.name)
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
            if rec.employee_id:
                dup = self.search([
                    ('id', '!=', rec.id),
                    ('tournament_id', '=', rec.tournament_id.id),
                    ('division_id', '=', rec.division_id.id),
                    ('employee_id', '=', rec.employee_id.id),
                    ('active', '=', True),
                ], limit=1)
                if dup:
                    raise ValidationError(
                        _('Karyawan "%s" sudah terdaftar pada kelas "%s" di turnamen ini!')
                        % (rec.employee_id.name, rec.division_id.name)
                    )
            allowed_grades = rec.division_id.get_allowed_grade_set()
            if (
                allowed_grades
                and rec.player_grade
                and rec.player_grade != 'other'
                and rec.player_grade not in allowed_grades
            ):
                grade_label = dict(self._fields['player_grade'].selection).get(
                    rec.player_grade, rec.player_grade
                )
                expected_div = rec.tournament_id.resolve_division_for_grade(rec.player_grade)
                if expected_div:
                    raise ValidationError(
                        _('Peserta "%s" dengan %s tidak sesuai dengan kelas "%s". '
                          'Pada turnamen ini, %s seharusnya masuk ke kelas "%s".')
                        % (rec.name, grade_label, rec.division_id.name, grade_label, expected_div.name)
                    )
                raise ValidationError(
                    _('Peserta "%s" dengan %s tidak sesuai dengan kelas "%s".')
                    % (rec.name, grade_label, rec.division_id.name)
                )

    def _sync_affected_standings(self, pairs):
        """Recompute standings for unique (tournament, division) pairs."""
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
        Registration = self.env['tournament.registration']
        Employee = self.env['hr.employee']
        Tournament = self.env['mini_cup.tournament']

        for vals in vals_list:
            tournament = (
                Tournament.browse(vals['tournament_id'])
                if vals.get('tournament_id')
                else Tournament
            )
            sport = tournament.sport_id if tournament else self.env['mini_cup.sport']

            reg = (
                Registration.browse(vals['registration_id'])
                if vals.get('registration_id')
                else Registration
            )
            emp = (
                Employee.browse(vals['employee_id'])
                if vals.get('employee_id')
                else Employee
            )

            # Link employee from registration or vice versa
            if reg and not emp and reg.employee_id:
                emp = reg.employee_id
                vals['employee_id'] = emp.id
            elif emp and not reg:
                matched_reg = self._find_matching_registration(emp, sport)
                if matched_reg:
                    reg = matched_reg
                    vals['registration_id'] = reg.id

            if emp:
                if not vals.get('name'):
                    vals['name'] = emp.name
                if not vals.get('department') and emp.department_id:
                    vals['department'] = emp.department_id.name

            if reg and not vals.get('player_grade') and sport:
                grade = self._extract_grade_from_registration(reg, sport)
                if grade:
                    vals['player_grade'] = grade

            if not vals.get('division_id') and vals.get('player_grade') and tournament:
                div = tournament.resolve_division_for_grade(vals['player_grade'])
                if div:
                    vals['division_id'] = div.id

        records = super().create(vals_list)
        if not self.env.context.get('skip_standing_recompute'):
            pairs = {(rec.tournament_id, rec.division_id) for rec in records}
            records._sync_affected_standings(pairs)
        return records

    def write(self, vals):
        if 'division_id' in vals or 'tournament_id' in vals or 'pool_id' in vals:
            Match = self.env['mini_cup.match']
            for rec in self:
                target_div_id = vals.get('division_id', rec.division_id.id)
                target_tourn_id = vals.get('tournament_id', rec.tournament_id.id)
                if (
                    target_div_id != rec.division_id.id
                    or target_tourn_id != rec.tournament_id.id
                ):
                    existing_matches = Match.search_count([
                        '|',
                        ('participant_a_id', '=', rec.id),
                        ('participant_b_id', '=', rec.id),
                    ])
                    if existing_matches:
                        raise ValidationError(
                            _('Peserta "%s" tidak dapat dipindahkan kelas/turnamen karena sudah memiliki %s pertandingan. '
                              'Hapus pertandingan terkait terlebih dahulu agar kelas tetap terpisah.')
                            % (rec.name, existing_matches)
                        )
                if 'pool_id' in vals and rec.pool_id and vals.get('pool_id') != rec.pool_id.id:
                    pool_done = Match.search_count([
                        ('pool_id', '=', rec.pool_id.id),
                        ('state', '=', 'done'),
                        '|',
                        ('participant_a_id', '=', rec.id),
                        ('participant_b_id', '=', rec.id),
                    ])
                    if pool_done:
                        raise ValidationError(
                            _('Peserta "%s" tidak dapat dipindahkan dari %s karena sudah memiliki pertandingan selesai di pool tersebut.')
                            % (rec.name, rec.pool_id.name)
                        )

        old_pairs = {(rec.tournament_id, rec.division_id) for rec in self}
        res = super().write(vals)
        if not self.env.context.get('skip_standing_recompute'):
            new_pairs = {(rec.tournament_id, rec.division_id) for rec in self}
            self._sync_affected_standings(old_pairs | new_pairs)
        return res

    def unlink(self):
        pairs = {(rec.tournament_id, rec.division_id) for rec in self}
        res = super().unlink()
        if not self.env.context.get('skip_standing_recompute'):
            self._sync_affected_standings(pairs)
        return res

    def action_view_matches(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Pertandingan - %s') % self.name,
            'res_model': 'mini_cup.match',
            'view_mode': 'tree,form',
            'domain': [
                '|',
                ('participant_a_id', '=', self.id),
                ('participant_b_id', '=', self.id),
            ],
            'context': {
                'default_tournament_id': self.tournament_id.id,
                'default_division_id': self.division_id.id,
            },
        }
