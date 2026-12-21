from odoo import _, api, fields, models
from odoo.exceptions import UserError


class MiniCupImportRegistrationWizard(models.TransientModel):
    _name = 'mini_cup.import.registration.wizard'
    _description = 'Wizard Import Peserta dari Tournament Registration'

    tournament_id = fields.Many2one(
        comodel_name='mini_cup.tournament',
        string='Turnamen',
        required=True,
    )
    sport_id = fields.Many2one(
        related='tournament_id.sport_id',
        readonly=True,
    )
    registered_only = fields.Boolean(
        string='Hanya Status Registered',
        default=True,
        help='Jika dicentang, hanya mengambil peserta dari Tournament Registration yang berstatus Registered. '
             'Jika tidak dicentang, peserta yang masih Draft juga ikut diambil (Cancelled tetap diabaikan).',
    )
    skip_without_grade = fields.Boolean(
        string='Lewati Peserta yang Belum Punya Grade',
        default=True,
        help='Jika dicentang, peserta yang kolom grade cabor-nya masih kosong tidak akan diimport.',
    )
    default_division_id = fields.Many2one(
        comodel_name='mini_cup.division',
        string='Kelas Default (Jika Tanpa Grade)',
        domain="[('sport_id', '=', sport_id)]",
        help='Kelas tujuan untuk peserta yang belum memiliki grade (jika opsi lewati tidak dicentang).',
    )

    total_found_count = fields.Integer(
        string='Total Ditemukan di Registrasi',
        compute='_compute_preview_counts',
    )
    ready_to_import_count = fields.Integer(
        string='Siap Diimport (Baru)',
        compute='_compute_preview_counts',
    )
    already_exists_count = fields.Integer(
        string='Sudah Terdaftar di Turnamen',
        compute='_compute_preview_counts',
    )
    no_grade_count = fields.Integer(
        string='Belum Ada Grade / Kelas',
        compute='_compute_preview_counts',
    )
    preview_notes = fields.Text(
        string='Detail / Catatan',
        compute='_compute_preview_counts',
    )

    @api.depends('tournament_id', 'registered_only', 'skip_without_grade', 'default_division_id')
    def _compute_preview_counts(self):
        Registration = self.env['tournament.registration']
        Participant = self.env['mini_cup.participant']
        Division = self.env['mini_cup.division']

        for rec in self:
            if not rec.tournament_id:
                rec.total_found_count = 0
                rec.ready_to_import_count = 0
                rec.already_exists_count = 0
                rec.no_grade_count = 0
                rec.preview_notes = ''
                continue

            domain = [('active', '=', True)]
            if rec.registered_only:
                domain.append(('state', '=', 'registered'))
            else:
                domain.append(('state', '!=', 'cancelled'))

            bool_field, grade_field = rec.tournament_id.sport_id.get_registration_mapping()
            if bool_field and bool_field in Registration._fields:
                domain.append((bool_field, '=', True))

            regs = Registration.search(domain)
            existing = Participant.search([
                ('tournament_id', '=', rec.tournament_id.id),
                ('active', '=', True),
            ])
            existing_emp_ids = set(existing.mapped('employee_id').ids)
            existing_reg_ids = set(existing.mapped('registration_id').ids)

            ready = 0
            exists = 0
            no_grade = 0
            notes = []
            for reg in regs:
                if not reg.employee_id:
                    continue
                if reg.id in existing_reg_ids or reg.employee_id.id in existing_emp_ids:
                    exists += 1
                    continue
                raw_grade = (
                    getattr(reg, grade_field, False)
                    if (grade_field and grade_field in reg._fields)
                    else False
                )
                grade_val = Division.normalize_grade_key(raw_grade)
                div = rec.tournament_id.resolve_division_for_grade(grade_val) if grade_val else False
                if not div:
                    if rec.skip_without_grade or not rec.default_division_id:
                        no_grade += 1
                        notes.append(
                            _('- %s: grade=%s (tidak cocok dengan kelas aktif turnamen)')
                            % (reg.employee_id.name, raw_grade or 'kosong')
                        )
                        continue
                ready += 1

            rec.total_found_count = len(regs)
            rec.ready_to_import_count = ready
            rec.already_exists_count = exists
            rec.no_grade_count = no_grade
            rec.preview_notes = '\n'.join(notes[:10]) if notes else ''

    def action_import_participants(self):
        self.ensure_one()
        if not self.skip_without_grade and not self.default_division_id and self.no_grade_count:
            raise UserError(
                _('Pilih "Kelas Default" terlebih dahulu atau centang "Lewati Peserta yang Belum Punya Grade".')
            )

        result = self.tournament_id.import_participants_from_registration(
            registered_only=self.registered_only,
            default_division=self.default_division_id,
            skip_without_grade=self.skip_without_grade,
        )
        created_count = len(result['created'])
        skipped_existing = result['skipped_existing']
        skipped_no_div = result['skipped_no_division']
        skipped_details = result.get('skipped_details') or []

        if created_count == 0:
            detail_msg = ('\nDetail: ' + ', '.join(skipped_details[:5])) if skipped_details else ''
            raise UserError(
                _('Tidak ada peserta baru yang diimport (Sudah ada: %s, Belum ada grade/kelas: %s).%s')
                % (skipped_existing, skipped_no_div, detail_msg)
            )

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Import Peserta Berhasil'),
                'message': _(
                    '%s peserta berhasil diimport otomatis dari Tournament Registration '
                    '(Dilewati sudah ada: %s, tanpa grade/kelas: %s).'
                ) % (created_count, skipped_existing, skipped_no_div),
                'type': 'success',
                'sticky': False,
                'next': {'type': 'ir.actions.act_window_close'},
            },
        }
