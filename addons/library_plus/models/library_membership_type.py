from odoo import api, fields, models
from odoo.exceptions import ValidationError


class LibraryMembershipType(models.Model):
    """Loan policy attached to each member: the library tunes the rules per audience
    (students, adults, researchers...) instead of hard-coding them."""

    _name = "library.membership.type"
    _description = "Membership type and loan policy"
    _order = "sequence, name"

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    validity_months = fields.Integer(default=12, help="Length of a membership before it must be renewed.")
    loan_days = fields.Integer(string="Loan length (days)", default=14)
    max_loans = fields.Integer(string="Max simultaneous loans", default=3)
    max_renewals = fields.Integer(default=1)
    grace_days = fields.Integer(default=0, help="Days after the due date before fines start.")
    currency_id = fields.Many2one("res.currency", default=lambda self: self.env.company.currency_id, required=True)
    fine_per_day = fields.Monetary(default=2.0)
    max_unpaid_fines = fields.Monetary(
        string="Block borrowing from",
        default=50.0,
        help="A member whose unpaid fines reach this amount cannot borrow until they pay.",
    )
    hold_days = fields.Integer(default=3, help="Days a returned copy is kept for the member who reserved it.")
    member_count = fields.Integer(compute="_compute_member_count")

    def _compute_member_count(self):
        counts = {
            mtype.id: count
            for mtype, count in self.env["res.partner"]._read_group(
                [("library_membership_type_id", "in", self.ids)], ["library_membership_type_id"], ["__count"]
            )
        }
        for mtype in self:
            mtype.member_count = counts.get(mtype.id, 0)

    @api.constrains("loan_days", "max_loans", "max_renewals", "grace_days", "fine_per_day", "validity_months", "hold_days")
    def _check_positive(self):
        for mtype in self:
            if mtype.loan_days <= 0 or mtype.max_loans <= 0 or mtype.validity_months <= 0 or mtype.hold_days <= 0:
                raise ValidationError(self.env._("Loan length, quota, validity and hold days must be positive."))
            if mtype.max_renewals < 0 or mtype.grace_days < 0 or mtype.fine_per_day < 0:
                raise ValidationError(self.env._("Renewals, grace days and fines cannot be negative."))
