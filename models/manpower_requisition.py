from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import SQL
from odoo.tools.mail import html2plaintext


REQUESTER_GROUP = "hr_manpower_requisition.group_manpower_requester"
HRMD_GROUP = "hr_manpower_requisition.group_manpower_hrmd"
GM_GROUP = "hr_manpower_requisition.group_manpower_gm"

REQUEST_FIELDS = {"job_position_id", "position", "headcount", "reason", "start_date"}
DESCRIPTION_TEXT_FIELDS = (
    "reporting_line",
    "job_summary",
    "duties",
    "qualifications",
    "experience",
    "skills",
)
DESCRIPTION_FIELDS = {
    *DESCRIPTION_TEXT_FIELDS,
    "job_description_file",
    "job_description_filename",
}
SYSTEM_FIELDS = {
    "company_id", "department_id", "requested_by_id", "request_date",
    "state", "reference", "checked_by_id", "checked_on", "approved_by_id", "approved_on",
}


class HrManpowerRequisition(models.Model):
    _name = "hr.manpower.requisition"
    _description = "Manpower Requisition"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _rec_name = "reference"
    _rec_names_search = ["reference", "position"]
    _order = "request_date desc, id desc"
    _check_company_auto = True

    reference = fields.Char(readonly=True, copy=False, tracking=True, index=True)
    state = fields.Selection(
        [("requested", "Requested"), ("checked", "Checked"), ("approved", "Approved")],
        required=True, default="requested", readonly=True, tracking=True, copy=False, index=True,
    )
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company,
        readonly=True, index=True, ondelete="restrict",
    )
    department_id = fields.Many2one(
        "hr.department", required=True, default=lambda self: self._requester_department(),
        readonly=True, check_company=True, index=True, ondelete="restrict",
    )
    requested_by_id = fields.Many2one(
        "res.users", string="Requested By", required=True, readonly=True,
        default=lambda self: self.env.user, index=True, ondelete="restrict",
    )
    request_date = fields.Date(
        required=True, default=fields.Date.context_today, readonly=True,
    )
    position = fields.Char(string="Position", required=True, tracking=True)
    job_position_id = fields.Many2one(
        "hr.job", string="Job Position", tracking=True, check_company=True,
        default=lambda self: self._requester_job_position(), ondelete="restrict",
    )
    headcount = fields.Integer(string="Number of Staff Required", required=True, default=1, tracking=True)
    reason = fields.Selection(
        [("additional", "Additional"), ("replacement", "Replacement")],
        required=True, tracking=True,
    )
    start_date = fields.Date(string="Requested Start Date", required=True, tracking=True)

    reporting_line = fields.Char()
    job_summary = fields.Text(string="Summary")
    duties = fields.Text()
    qualifications = fields.Text()
    experience = fields.Text()
    skills = fields.Text()
    job_description_file = fields.Binary(
        string="Job Description File", attachment=False, copy=False,
    )
    job_description_filename = fields.Char(copy=False)
    checked_by_id = fields.Many2one("res.users", string="Checked By", readonly=True, copy=False)
    checked_on = fields.Datetime(readonly=True, copy=False)
    approved_by_id = fields.Many2one("res.users", string="Approved By", readonly=True, copy=False)
    approved_on = fields.Datetime(readonly=True, copy=False)
    can_edit_request = fields.Boolean(compute="_compute_edit_permissions")
    can_edit_description = fields.Boolean(compute="_compute_edit_permissions")

    _positive_headcount = models.Constraint(
        "CHECK(headcount > 0)", "The number of staff required must be greater than zero.",
    )
    _unique_reference = models.Constraint(
        "UNIQUE(reference)", "The requisition reference must be unique.",
    )

    @api.depends("reference", "position")
    def _compute_display_name(self):
        for request in self:
            request.display_name = request.reference or request.position

    @api.depends("state", "requested_by_id")
    @api.depends_context("uid")
    def _compute_edit_permissions(self):
        is_requester = self.env.user.has_group(REQUESTER_GROUP)
        is_hrmd = self.env.user.has_group(HRMD_GROUP)
        for request in self:
            is_requested = request.state == "requested"
            request.can_edit_request = (
                is_requested and is_requester and request.requested_by_id.id == self.env.uid
            )
            request.can_edit_description = is_requested and is_hrmd

    @api.model
    def _requester_department(self):
        return self.env.user.sudo().employee_id.department_id

    @api.model
    def _requester_job_position(self):
        return self.env.user.sudo().employee_id.job_id

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.user.has_group(REQUESTER_GROUP):
            raise AccessError(_("Only a Manpower Requisition Department Head can raise a request."))
        department = self._requester_department()
        if not department:
            raise UserError(_("Your employee record in the current company must have a department."))
        initial_values = dict.fromkeys(SYSTEM_FIELDS | DESCRIPTION_FIELDS, False)
        initial_values.update(
            company_id=self.env.company.id,
            department_id=department.id,
            requested_by_id=self.env.uid,
            request_date=fields.Date.context_today(self),
            state="requested",
        )
        default_job = self._requester_job_position()
        prepared_values = []
        for vals in vals_list:
            values = dict(vals, **initial_values)
            job = self.env["hr.job"].browse(values.get("job_position_id")) or default_job
            if not job:
                raise ValidationError(_("Select a job position."))
            values.update(job_position_id=job.id, position=job.name)
            values["job_summary"] = (vals["job_summary"] if "job_summary" in vals
                                     and self.env.user.has_group(HRMD_GROUP) else self._job_summary(job))
            prepared_values.append(values)
        requests = super().create(prepared_values)
        for request in requests:
            request._schedule_role_activity(
                HRMD_GROUP,
                "Review manpower requisition",
                _("Review and complete the job description for this manpower request."),
            )
        return requests

    @api.model
    def _job_summary(self, job):
        return html2plaintext(job.description or "").strip() or False

    @api.onchange("job_position_id")
    def _onchange_job_position_id(self):
        if self.job_position_id:
            self.position = self.job_position_id.name
        self.job_summary = self._job_summary(self.job_position_id) if self.job_position_id else False

    @api.constrains("position")
    def _check_position(self):
        for request in self:
            if not (request.position or "").strip():
                raise ValidationError(_("Enter a position title."))

    def write(self, vals):
        if SYSTEM_FIELDS.intersection(vals):
            raise AccessError(_("Use the requisition workflow buttons to update approval information."))
        changes_request = bool(REQUEST_FIELDS.intersection(vals))
        changes_description = bool(DESCRIPTION_FIELDS.intersection(vals))
        if self and (changes_request or changes_description):
            self._lock_for_workflow()
            if any(request.state != "requested" for request in self):
                raise UserError(_("A checked or approved requisition is locked."))
            if changes_request and (
                not self.env.user.has_group(REQUESTER_GROUP)
                or any(request.requested_by_id.id != self.env.uid for request in self)
            ):
                raise AccessError(_("Only the requesting Department Head can edit the request details."))
            if changes_description and not self.env.user.has_group(HRMD_GROUP):
                raise AccessError(_("Only HRMD can edit the job description."))
        if vals.get("job_position_id"):
            job = self.env["hr.job"].browse(vals["job_position_id"])
            vals = dict(vals, position=job.name)
            if "job_summary" not in vals:
                changed = self.filtered(lambda request: request.job_position_id != job)
                if changed:
                    super(HrManpowerRequisition, changed).write(dict(vals, job_summary=self._job_summary(job)))
                    self = self - changed
        return super().write(vals)

    def _lock_for_workflow(self):
        self.check_access("write")
        self.env.cr.execute(SQL(
            "SELECT id FROM %s WHERE id IN %s ORDER BY id FOR NO KEY UPDATE",
            SQL.identifier(self._table),
            tuple(self.ids),
        ))
        self.invalidate_recordset(["state"])

    def _check_transition(self, group, expected_state):
        self.ensure_one()
        if not self.env.user.has_group(group):
            raise AccessError(_("Your Manpower Requisition role cannot perform this action."))
        self._lock_for_workflow()
        if self.state != expected_state:
            raise UserError(_("This action is unavailable in the current requisition state."))

    def _schedule_role_activity(self, group_xmlid, summary, note, users=None):
        """Schedule one linked activity per eligible internal user, without duplicates."""
        self.ensure_one()
        group = self.env.ref(group_xmlid)
        company_users = self.env["res.users"].sudo().search([
            ("all_group_ids", "in", group.id),
            ("active", "=", True),
            ("share", "=", False),
            ("company_ids", "in", self.company_id.id),
        ])
        if users is not None:
            company_users &= users
        if not company_users:
            return self.env["mail.activity"]

        activity_model_id = self.env["ir.model"]._get_id(self._name)
        activity_type = self.env.ref("mail.mail_activity_data_todo")
        Activity = self.env["mail.activity"].sudo()
        created = Activity
        for user in company_users:
            duplicate = Activity.search([
                ("res_model_id", "=", activity_model_id),
                ("res_id", "=", self.id),
                ("activity_type_id", "=", activity_type.id),
                ("user_id", "=", user.id),
                ("summary", "=", summary),
            ], limit=1)
            if duplicate:
                continue
            created |= Activity.create({
                "res_model_id": activity_model_id,
                "res_id": self.id,
                "activity_type_id": activity_type.id,
                "user_id": user.id,
                "summary": summary,
                "note": note,
                "date_deadline": fields.Date.context_today(self),
            })
        return created

    def _complete_role_activities(self, summary):
        self.ensure_one()
        activities = self.env["mail.activity"].sudo().search([
            ("res_model", "=", self._name),
            ("res_id", "=", self.id),
            ("summary", "=", summary),
        ])
        if activities:
            activities.action_done()
        return activities

    def action_check(self):
        self._check_transition(HRMD_GROUP, "requested")
        if not self.job_position_id:
            raise UserError(_("Select a job position before checking the requisition."))
        result = super().write({
            "state": "checked",
            "checked_by_id": self.env.uid,
            "checked_on": fields.Datetime.now(),
        })
        for request in self:
            request._complete_role_activities("Review manpower requisition")
            request._schedule_role_activity(
                GM_GROUP,
                "Approve manpower requisition",
                _("Review the checked manpower requisition and approve or follow up."),
            )
        return result

    def action_approve(self):
        self._check_transition(GM_GROUP, "checked")
        approval_date = fields.Date.context_today(self)
        reference = self.env.ref(
            "hr_manpower_requisition.seq_manpower_requisition"
        ).sudo().with_context(ir_sequence_date=approval_date).next_by_id(sequence_date=approval_date)
        result = super().write({
            "state": "approved",
            "reference": reference,
            "approved_by_id": self.env.uid,
            "approved_on": fields.Datetime.now(),
        })
        for request in self:
            request._complete_role_activities("Approve manpower requisition")
            job_recruiter = request.job_position_id.sudo().user_id
            recruiters = self.env["res.users"].sudo().search([
                ("all_group_ids", "in", self.env.ref(
                    "hr_recruitment.group_hr_recruitment_user"
                ).id),
                ("active", "=", True),
                ("share", "=", False),
                ("company_ids", "in", request.company_id.id),
            ])
            responsible = job_recruiter & recruiters if job_recruiter else recruiters
            request._schedule_role_activity(
                "hr_recruitment.group_hr_recruitment_user",
                "Create recruitment job from manpower requisition",
                _("Create or update the recruitment job using this approved manpower request."),
                users=responsible,
            )
        return result
