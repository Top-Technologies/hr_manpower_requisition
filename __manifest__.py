{
    "name": "Manpower Requisition",
    "version": "19.0.1.1.1",
    "category": "Human Resources/Recruitment",
    "summary": "Department requisitions, HRMD checks, and GM approval for recruitment",
    "author": "Top Technologies",
    "depends": ["approvals", "mail", "website_hr_recruitment", "web"],
    "data": [
        "security/manpower_requisition_security.xml",
        "security/ir.model.access.csv",
        "data/manpower_requisition_sequence.xml",
        "data/hr_job_cron.xml",
        "views/manpower_requisition_views.xml",
        "views/hr_job_views.xml",
        "views/website_recruitment_templates.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "hr_manpower_requisition/static/src/approvals_dashboard/kanban_renderer.js",
            "hr_manpower_requisition/static/src/approvals_dashboard/kanban_renderer.xml",
        ],
        "web.assets_frontend": [
            "hr_manpower_requisition/static/src/recruitment_portal.js",
        ],
    },
    "installable": True,
    "license": "LGPL-3",
}
