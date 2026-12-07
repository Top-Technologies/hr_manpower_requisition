/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { HrRecruitmentForm } from "@website_hr_recruitment/interactions/hr_recruitment_form";

// LinkedIn is optional. A resume is always required.
patch(HrRecruitmentForm.prototype, {
    setup() {
        super.setup(...arguments);
        // Stock Odoo makes LinkedIn required when the form is incomplete.
        delete this.dynamicContent["#recruitment4"]["t-att-required"];
        // Require the resume from page load.
        this.dynamicContent["#recruitment6"]["t-att-required"] = () => true;
    },
});