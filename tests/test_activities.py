from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestManpowerActivities(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env["res.company"].create({"name": "Manpower Activity Test Co"})
        cls.other_company = cls.env["res.company"].create({"name": "Other Activity Test Co"})
        cls.department = cls.env["hr.department"].create({
            "name": "People Operations",
            "company_id": cls.company.id,
        })
        cls.group_requester = cls.env.ref("hr_manpower_requisition.group_manpower_requester")
        cls.group_hrmd = cls.env.ref("hr_manpower_requisition.group_manpower_hrmd")
        cls.group_gm = cls.env.ref("hr_manpower_requisition.group_manpower_gm")
        cls.group_recruitment = cls.env.ref("hr_recruitment.group_hr_recruitment_user")
        cls.requester = cls._make_user("manpower-requester", cls.group_requester)
        cls.hrmd = cls._make_user("manpower-hrmd", cls.group_hrmd)
        cls.other_company_hrmd = cls._make_user(
            "other-company-hrmd", cls.group_hrmd, company=cls.other_company
        )
        cls.gm = cls._make_user("manpower-gm", cls.group_gm)
        cls.recruiter = cls._make_user("manpower-recruiter", cls.group_recruitment)
        cls.job = cls.env["hr.job"].sudo().create({
            "name": "Activity Test Position",
            "company_id": cls.company.id,
            "department_id": cls.department.id,
            "user_id": cls.recruiter.id,
        })
        cls.env["hr.employee"].sudo().create({
            "name": "Manpower Requester Employee",
            "company_id": cls.company.id,
            "department_id": cls.department.id,
            "job_id": cls.job.id,
            "user_id": cls.requester.id,
        })

    @classmethod
    def _make_user(cls, login, group, company=None):
        base_user = cls.env.ref("base.group_user")
        company = company or cls.company
        return cls.env["res.users"].sudo().create({
            "name": login,
            "login": login,
            "email": login + "@example.invalid",
            "company_id": company.id,
            "company_ids": [(6, 0, [company.id])],
            "group_ids": [(6, 0, [base_user.id, group.id])],
        })

    def _activities(self, request, summary):
        return self.env["mail.activity"].sudo().search([
            ("res_model", "=", "hr.manpower.requisition"),
            ("res_id", "=", request.id),
            ("summary", "=", summary),
        ])

    def test_activity_routing_and_deduplication(self):
        Request = self.env["hr.manpower.requisition"].with_company(self.company).with_user(self.requester)
        request = Request.create({
            "job_position_id": self.job.id,
            "headcount": 1,
            "reason": "additional",
            "start_date": "2027-01-01",
        })
        hr_summary = "Review manpower requisition"
        hr_activities = self._activities(request, hr_summary)
        self.assertEqual(hr_activities.mapped("user_id"), self.hrmd)
        self.assertNotIn(self.other_company_hrmd, hr_activities.mapped("user_id"))
        self.assertEqual(hr_activities.mapped("res_id"), [request.id])
        request._schedule_role_activity(
            "hr_manpower_requisition.group_manpower_hrmd",
            hr_summary,
            "Duplicate check",
        )
        self.assertEqual(len(self._activities(request, hr_summary)), 1)

        request.with_user(self.hrmd).write({
            "reporting_line": "People Operations Manager",
            "job_summary": "Test summary",
            "duties": "Test duties",
            "qualifications": "Test qualifications",
            "experience": "Test experience",
            "skills": "Test skills",
        })
        request.with_user(self.hrmd).action_check()
        self.assertFalse(self._activities(request, hr_summary))
        gm_summary = "Approve manpower requisition"
        gm_activities = self._activities(request, gm_summary)
        self.assertEqual(gm_activities.mapped("user_id"), self.gm)

        request.with_user(self.gm).action_approve()
        self.assertFalse(self._activities(request, gm_summary))
        recruitment_summary = "Create recruitment job from manpower requisition"
        recruitment_activities = self._activities(request, recruitment_summary)
        self.assertEqual(recruitment_activities.mapped("user_id"), self.recruiter)
        request._schedule_role_activity(
            "hr_recruitment.group_hr_recruitment_user",
            recruitment_summary,
            "Duplicate check",
            users=self.recruiter,
        )
        self.assertEqual(len(self._activities(request, recruitment_summary)), 1)

    def test_position_summary_and_optional_description(self):
        department = self.env["hr.department"].create({
            "name": "Other Department", "company_id": self.company.id,
        })
        job = self.env["hr.job"].create({
            "name": "Other Position", "company_id": self.company.id,
            "department_id": department.id, "description": "<p>Review &amp; report</p>",
        })
        Request = self.env["hr.manpower.requisition"].with_company(self.company).with_user(self.requester)
        self.assertIn(job, Request.env["hr.job"].search([("company_id", "=", self.company.id)]))
        draft = Request.new({"job_position_id": job.id})
        draft._onchange_job_position_id()
        self.assertEqual(draft.job_summary, "Review & report")
        request = Request.create({
            "job_position_id": job.id, "reason": "additional", "start_date": "2027-01-01",
        })
        self.assertEqual(request.job_summary, draft.job_summary)
        request.with_user(self.hrmd).write({"job_summary": "HR revision"})
        request.write({"headcount": 2, "job_position_id": job.id})
        self.assertEqual(request.job_summary, "HR revision")
        self.assertEqual(job.description, "<p>Review &amp; report</p>")
        request.write({"job_position_id": self.job.id})
        self.assertFalse(request.job_summary)
        request.with_user(self.hrmd).action_check()
        request.with_user(self.gm).action_approve()
        self.assertEqual(request.state, "approved")
