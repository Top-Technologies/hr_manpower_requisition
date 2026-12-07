from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


RECRUITMENT_GROUP = "hr_recruitment.group_hr_recruitment_user"


class HrJob(models.Model):
    _inherit = "hr.job"

    vacancy_end_date = fields.Date(
        string="Vacancy End Date", tracking=True,
        help="Published job postings are automatically unpublished after this date.",
    )

    manpower_requisition_id = fields.Many2one(
        "hr.manpower.requisition", string="Request Reference", ondelete="restrict",
        copy=False, index=True, groups=RECRUITMENT_GROUP,
    )
    manpower_department_id = fields.Many2one(
        related="manpower_requisition_id.department_id", string="Department",
        groups=RECRUITMENT_GROUP, compute_sudo=False,
    )
    manpower_headcount = fields.Integer(
        related="manpower_requisition_id.headcount", string="Approved Headcount",
        groups=RECRUITMENT_GROUP, compute_sudo=False,
    )
    manpower_reason = fields.Selection(
        related="manpower_requisition_id.reason", groups=RECRUITMENT_GROUP, compute_sudo=False,
    )
    manpower_start_date = fields.Date(
        related="manpower_requisition_id.start_date", groups=RECRUITMENT_GROUP, compute_sudo=False,
    )
    manpower_reporting_line = fields.Char(
        related="manpower_requisition_id.reporting_line", groups=RECRUITMENT_GROUP, compute_sudo=False,
    )
    manpower_summary = fields.Text(
        related="manpower_requisition_id.job_summary", groups=RECRUITMENT_GROUP, compute_sudo=False,
    )
    manpower_duties = fields.Text(
        related="manpower_requisition_id.duties", groups=RECRUITMENT_GROUP, compute_sudo=False,
    )
    manpower_qualifications = fields.Text(
        related="manpower_requisition_id.qualifications", groups=RECRUITMENT_GROUP, compute_sudo=False,
    )
    manpower_experience = fields.Text(
        related="manpower_requisition_id.experience", groups=RECRUITMENT_GROUP, compute_sudo=False,
    )
    manpower_skills = fields.Text(
        related="manpower_requisition_id.skills", groups=RECRUITMENT_GROUP, compute_sudo=False,
    )

    _unique_manpower_requisition = models.Constraint(
        "UNIQUE(manpower_requisition_id)", "This request reference is already linked to a job position.",
    )

    def _manpower_job_values(self, requisition):
        requisition.check_access("read")
        if requisition.state != "approved":
            raise ValidationError(_("Select an approved manpower requisition."))
        return {
            "name": requisition.position,
            "department_id": requisition.department_id.id,
            "no_of_recruitment": requisition.headcount,
        }

    @api.onchange("manpower_requisition_id")
    def _onchange_manpower_requisition_id(self):
        if self.manpower_requisition_id:
            self.update(self._manpower_job_values(self.manpower_requisition_id))

    @api.model_create_multi
    def create(self, vals_list):
        if self.env.user.has_group(RECRUITMENT_GROUP):
            default_requisition = (
                self.default_get(["manpower_requisition_id"]).get("manpower_requisition_id")
                if any("manpower_requisition_id" not in vals for vals in vals_list)
                else False
            )
            prepared_vals = []
            for vals in vals_list:
                requisition_id = vals.get("manpower_requisition_id", default_requisition)
                if requisition_id:
                    requisition = self.env["hr.manpower.requisition"].browse(requisition_id)
                    vals = dict(vals, **self._manpower_job_values(requisition))
                prepared_vals.append(vals)
            vals_list = prepared_vals
        jobs = super().create(vals_list)
        jobs._unpublish_expired_vacancies()
        return jobs

    def write(self, vals):
        if self and vals.get("manpower_requisition_id"):
            requisition = self.env["hr.manpower.requisition"].browse(vals["manpower_requisition_id"])
            vals = dict(vals, **self._manpower_job_values(requisition))
        result = super().write(vals)
        if not self.env.context.get("skip_vacancy_expiry") and {
            "vacancy_end_date", "website_published"
        }.intersection(vals):
            self._unpublish_expired_vacancies()
        return result

    def _unpublish_expired_vacancies(self):
        today = fields.Date.context_today(self)
        expired = self.filtered(
            lambda job: job.website_published
            and job.vacancy_end_date
            and job.vacancy_end_date < today
        )
        if expired:
            expired.with_context(skip_vacancy_expiry=True).write({"website_published": False})
        return expired

    @api.model
    def _cron_unpublish_expired_vacancies(self):
        expired = self.search([
            ("website_published", "=", True),
            ("vacancy_end_date", "<", fields.Date.context_today(self)),
        ])
        expired.with_context(skip_vacancy_expiry=True).write({"website_published": False})

    @api.constrains("company_id", "manpower_requisition_id")
    def _check_manpower_company(self):
        for job in self.sudo():
            requisition = job.manpower_requisition_id
            if requisition and job.company_id != requisition.company_id:
                raise ValidationError(_("The job position and requisition must belong to the same company."))
