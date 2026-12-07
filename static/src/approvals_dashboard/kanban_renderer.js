/** @odoo-module **/

import { onWillStart } from "@odoo/owl";
import { user } from "@web/core/user";
import { patch } from "@web/core/utils/patch";
import { useService } from "@web/core/utils/hooks";
import { KanbanRenderer } from "@web/views/kanban/kanban_renderer";

patch(KanbanRenderer.prototype, {
    setup() {
        super.setup(...arguments);
        if (this.props.list.resModel !== "approval.category") {
            return;
        }
        this.manpowerActionService = useService("action");
        onWillStart(async () => {
            const [canRequest, canCheck, canApprove] = await Promise.all([
                user.hasGroup("hr_manpower_requisition.group_manpower_requester"),
                user.hasGroup("hr_manpower_requisition.group_manpower_hrmd"),
                user.hasGroup("hr_manpower_requisition.group_manpower_gm"),
            ]);
            this.canCreateManpowerRequest = canRequest;
            this.showManpowerRequisitionCard = canRequest || canCheck || canApprove;
        });
    },

    openNewManpowerRequest() {
        return this.manpowerActionService.doAction(
            "hr_manpower_requisition.action_new_manpower_requisition"
        );
    },

    openManpowerRequests() {
        return this.manpowerActionService.doAction(
            "hr_manpower_requisition.action_manpower_requisition"
        );
    },
});
