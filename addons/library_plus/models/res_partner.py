from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import UserError


class ResPartner(models.Model):
    """Library members are contacts: they keep their address, e-mail and portal access."""

    _inherit = "res.partner"

    is_library_member = fields.Boolean(string="Library member", index=True, copy=False)
    library_member_number = fields.Char(string="Member number", copy=False, readonly=True, index=True)
    library_membership_type_id = fields.Many2one("library.membership.type", string="Membership type")
    library_member_since = fields.Date(string="Member since", copy=False)
    library_membership_expiry = fields.Date(string="Membership expiry", copy=False)
    library_membership_state = fields.Selection(
        [("none", "Not a member"), ("active", "Active"), ("expired", "Expired")],
        compute="_compute_library_membership_state",
        string="Membership",
    )
    library_loan_ids = fields.One2many("library.loan", "member_id", string="Library loans")
    library_reservation_ids = fields.One2many("library.reservation", "member_id", string="Library reservations")
    library_active_loan_count = fields.Integer(compute="_compute_library_stats", string="Current loans")
    library_loan_count = fields.Integer(compute="_compute_library_stats", string="All loans")
    library_currency_id = fields.Many2one("res.currency", compute="_compute_library_stats")
    library_unpaid_fines = fields.Monetary(
        compute="_compute_library_stats", currency_field="library_currency_id", string="Unpaid fines"
    )

    _library_member_number_unique = models.Constraint(
        "UNIQUE(library_member_number)", "This member number is already used."
    )

    @api.depends("is_library_member", "library_membership_expiry")
    def _compute_library_membership_state(self):
        today = fields.Date.context_today(self)
        for partner in self:
            if not partner.is_library_member:
                partner.library_membership_state = "none"
            elif partner.library_membership_expiry and partner.library_membership_expiry < today:
                partner.library_membership_state = "expired"
            else:
                partner.library_membership_state = "active"

    @api.depends("library_loan_ids.state", "library_loan_ids.fine_due")
    def _compute_library_stats(self):
        currency = self.env.company.currency_id
        for partner in self:
            loans = partner.library_loan_ids
            partner.library_active_loan_count = len(loans.filtered(lambda l: l.state in ("ongoing", "late")))
            partner.library_loan_count = len(loans)
            partner.library_currency_id = currency
            partner.library_unpaid_fines = sum(loans.mapped("fine_due"))

    def _library_policy(self):
        """Membership type of the member, or the default one."""
        self.ensure_one()
        return self.library_membership_type_id or self.env.ref(
            "library_plus.membership_type_standard", raise_if_not_found=False
        ) or self.env["library.membership.type"].search([], limit=1)

    def action_library_enrol(self):
        """Make the contact a member: number, start date and expiry from the membership type."""
        today = fields.Date.context_today(self)
        for partner in self:
            policy = partner._library_policy()
            if not policy:
                raise UserError(self.env._("Create a membership type first."))
            vals = {
                "is_library_member": True,
                "library_membership_type_id": policy.id,
                "library_member_since": partner.library_member_since or today,
                "library_membership_expiry": today + relativedelta(months=policy.validity_months),
            }
            if not partner.library_member_number:
                vals["library_member_number"] = self.env["ir.sequence"].next_by_code("library.member")
            partner.write(vals)
        return True

    def action_library_renew_membership(self):
        today = fields.Date.context_today(self)
        for partner in self.filtered("is_library_member"):
            start = max(today, partner.library_membership_expiry or today)
            partner.library_membership_expiry = start + relativedelta(months=partner._library_policy().validity_months)
        return True

    def action_view_library_loans(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Loans"),
            "res_model": "library.loan",
            "view_mode": "list,form",
            "domain": [("member_id", "=", self.id)],
            "context": {"default_member_id": self.id},
        }
