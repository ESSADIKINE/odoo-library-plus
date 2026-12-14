from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

ACTIVE_STATES = ("ongoing", "late")


class LibraryLoan(models.Model):
    _name = "library.loan"
    _description = "Loan"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "date_loan desc, id desc"

    name = fields.Char(string="Reference", default="/", copy=False, readonly=True, index=True)
    member_id = fields.Many2one(
        "res.partner",
        string="Member",
        required=True,
        tracking=True,
        index=True,
        domain="[('is_library_member', '=', True)]",
    )
    copy_id = fields.Many2one(
        "library.book.copy",
        string="Copy",
        required=True,
        tracking=True,
        index=True,
        domain="[('state', 'in', ('available', 'reserved'))]",
    )
    book_id = fields.Many2one(related="copy_id.book_id", store=True, index=True)
    membership_type_id = fields.Many2one(
        "library.membership.type",
        compute="_compute_membership_type",
        store=True,
        readonly=False,
        help="Loan policy applied to this loan (copied from the member at checkout).",
    )
    company_id = fields.Many2one("res.company", default=lambda self: self.env.company)
    currency_id = fields.Many2one(related="company_id.currency_id")

    date_loan = fields.Date(string="Loan date", default=fields.Date.context_today, required=True, tracking=True)
    date_due = fields.Date(
        string="Due date", compute="_compute_date_due", store=True, readonly=False, tracking=True, index=True
    )
    date_return = fields.Date(string="Returned on", copy=False, tracking=True)
    renew_count = fields.Integer(string="Renewals", copy=False, readonly=True)
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("ongoing", "On loan"),
            ("late", "Late"),
            ("returned", "Returned"),
            ("lost", "Lost"),
            ("cancelled", "Cancelled"),
        ],
        default="draft",
        required=True,
        tracking=True,
        index=True,
        copy=False,
    )
    late_days = fields.Integer(compute="_compute_fines", string="Days late")
    fine_running = fields.Monetary(compute="_compute_fines", string="Current fine")
    fine_charged = fields.Monetary(string="Fine charged", copy=False, readonly=True, tracking=True)
    fine_paid = fields.Boolean(copy=False, tracking=True)
    fine_paid_date = fields.Date(copy=False, readonly=True)
    fine_due = fields.Monetary(compute="_compute_fines", string="Fine to pay")
    due_soon_notified = fields.Boolean(copy=False, readonly=True)
    overdue_notified = fields.Boolean(copy=False, readonly=True)

    # Computes -----------------------------------------------------------

    @api.depends("member_id")
    def _compute_membership_type(self):
        # The policy is frozen once the loan started: changing the member's type later
        # must not change the rules of a loan already in progress.
        for loan in self:
            if loan.state in ("draft", False) or not loan.membership_type_id:
                loan.membership_type_id = loan.member_id._library_policy() if loan.member_id else False
            else:
                loan.membership_type_id = loan.membership_type_id

    @api.depends("date_loan", "membership_type_id")
    def _compute_date_due(self):
        for loan in self:
            if loan.date_loan and loan.membership_type_id:
                loan.date_due = loan.date_loan + timedelta(days=loan.membership_type_id.loan_days)
            else:
                loan.date_due = loan.date_due or loan.date_loan

    @api.depends("state", "date_due", "date_return", "fine_charged", "fine_paid", "membership_type_id")
    def _compute_fines(self):
        today = fields.Date.context_today(self)
        for loan in self:
            end = loan.date_return or today
            late = (end - loan.date_due).days if loan.date_due and end > loan.date_due else 0
            loan.late_days = late if loan.state in ("ongoing", "late", "returned", "lost") else 0
            loan.fine_running = loan._fine_for_days(loan.late_days) if loan.state in ACTIVE_STATES else 0.0
            if loan.fine_paid:
                loan.fine_due = 0.0
            elif loan.state in ("returned", "lost"):
                loan.fine_due = loan.fine_charged
            else:
                loan.fine_due = loan.fine_running

    def _fine_for_days(self, late_days):
        policy = self.membership_type_id
        if not policy:
            return 0.0
        billable = max(0, late_days - policy.grace_days)
        return billable * policy.fine_per_day

    @api.depends("name", "book_id.name")
    def _compute_display_name(self):
        for loan in self:
            loan.display_name = f"{loan.name} - {loan.book_id.name}" if loan.book_id else loan.name

    # Constraints --------------------------------------------------------

    @api.constrains("copy_id", "state")
    def _check_single_active_loan(self):
        for loan in self.filtered(lambda l: l.state in ACTIVE_STATES):
            others = self.search_count(
                [("copy_id", "=", loan.copy_id.id), ("state", "in", ACTIVE_STATES), ("id", "!=", loan.id)]
            )
            if others:
                raise ValidationError(
                    self.env._("Copy %(copy)s is already on loan.", copy=loan.copy_id.display_name)
                )

    @api.constrains("date_loan", "date_due")
    def _check_dates(self):
        for loan in self:
            if loan.date_due and loan.date_loan and loan.date_due < loan.date_loan:
                raise ValidationError(self.env._("The due date cannot be before the loan date."))

    # Workflow -----------------------------------------------------------

    def _check_can_checkout(self):
        """Business rules of the library, checked before any copy leaves the desk."""
        self.ensure_one()
        member = self.member_id
        policy = self.membership_type_id or member._library_policy()
        if not member.is_library_member:
            raise UserError(self.env._("%(name)s is not a library member.", name=member.name))
        if member.library_membership_state == "expired":
            raise UserError(
                self.env._("The membership of %(name)s expired. Renew it before lending.", name=member.name)
            )
        if member.library_active_loan_count >= policy.max_loans:
            raise UserError(
                self.env._(
                    "%(name)s already has %(count)s loans (limit %(limit)s for %(type)s).",
                    name=member.name,
                    count=member.library_active_loan_count,
                    limit=policy.max_loans,
                    type=policy.name,
                )
            )
        if policy.max_unpaid_fines and member.library_unpaid_fines >= policy.max_unpaid_fines:
            raise UserError(
                self.env._(
                    "%(name)s has %(amount).2f in unpaid fines. Borrowing is blocked until payment.",
                    name=member.name,
                    amount=member.library_unpaid_fines,
                )
            )
        copy = self.copy_id
        if copy.state == "reserved" and copy.reserved_for_id != member:
            raise UserError(
                self.env._(
                    "Copy %(copy)s is on hold for %(other)s.",
                    copy=copy.barcode,
                    other=copy.reserved_for_id.name,
                )
            )
        if copy.state not in ("available", "reserved"):
            raise UserError(
                self.env._(
                    "Copy %(copy)s cannot be lent (status: %(state)s).",
                    copy=copy.barcode,
                    state=dict(copy._fields["state"].selection).get(copy.state),
                )
            )

    def action_checkout(self):
        for loan in self:
            if loan.state != "draft":
                raise UserError(self.env._("Only draft loans can be checked out."))
            loan._check_can_checkout()
            reservation = self.env["library.reservation"].search(
                [
                    ("member_id", "=", loan.member_id.id),
                    ("book_id", "=", loan.book_id.id),
                    ("state", "in", ("waiting", "available")),
                ],
                limit=1,
            )
            if reservation:
                reservation.write({"state": "done", "copy_id": loan.copy_id.id})
            loan.copy_id.write({"state": "borrowed", "reserved_for_id": False})
            vals = {"state": "ongoing"}
            if loan.name == "/":
                vals["name"] = self.env["ir.sequence"].next_by_code("library.loan") or "/"
            loan.write(vals)
        return True

    def action_return(self):
        today = fields.Date.context_today(self)
        for loan in self:
            if loan.state not in ACTIVE_STATES:
                raise UserError(self.env._("Only loans in progress can be returned."))
            loan.date_return = today
            loan.write(
                {
                    "state": "returned",
                    "fine_charged": loan._fine_for_days(loan.late_days),
                }
            )
            reservation = loan.book_id._assign_returned_copy(loan.copy_id)
            if reservation:
                loan.message_post(
                    body=self.env._("Copy put on hold for %(name)s.", name=reservation.member_id.name)
                )
        return True

    def action_renew(self):
        for loan in self:
            policy = loan.membership_type_id
            if loan.state != "ongoing":
                raise UserError(self.env._("Only loans on time can be renewed. Return late books first."))
            if loan.renew_count >= policy.max_renewals:
                raise UserError(
                    self.env._("This loan was already renewed %(count)s time(s).", count=loan.renew_count)
                )
            if loan.book_id.waiting_count:
                raise UserError(self.env._("Other members are waiting for this book: it cannot be renewed."))
            loan.write(
                {
                    "date_due": loan.date_due + timedelta(days=policy.loan_days),
                    "renew_count": loan.renew_count + 1,
                    "due_soon_notified": False,
                }
            )
        return True

    def action_mark_lost(self):
        today = fields.Date.context_today(self)
        for loan in self:
            if loan.state not in ACTIVE_STATES:
                raise UserError(self.env._("Only loans in progress can be declared lost."))
            fine = loan._fine_for_days(loan.late_days) + loan.book_id.replacement_cost
            loan.write({"state": "lost", "date_return": today, "fine_charged": fine})
            loan.copy_id.state = "lost"
        return True

    def action_pay_fine(self):
        today = fields.Date.context_today(self)
        for loan in self:
            if loan.state not in ("returned", "lost"):
                raise UserError(self.env._("Fines are paid when the book is returned or declared lost."))
            loan.write({"fine_paid": True, "fine_paid_date": today})
        return True

    def action_cancel(self):
        for loan in self:
            if loan.state != "draft":
                raise UserError(self.env._("Only draft loans can be cancelled."))
        self.write({"state": "cancelled"})
        return True

    def unlink(self):
        if any(loan.state not in ("draft", "cancelled") for loan in self):
            raise UserError(self.env._("Loans that started are kept for history: cancel or return them."))
        return super().unlink()

    # Automation (daily cron) ------------------------------------------

    @api.model
    def _cron_library_daily(self):
        """Mark overdue loans, send due-soon and overdue e-mails, expire unclaimed holds."""
        today = fields.Date.context_today(self)
        overdue = self.search([("state", "=", "ongoing"), ("date_due", "<", today)])
        overdue.write({"state": "late"})

        late_template = self.env.ref("library_plus.mail_template_loan_overdue", raise_if_not_found=False)
        for loan in self.search([("state", "=", "late"), ("overdue_notified", "=", False)]):
            if late_template and loan.member_id.email:
                late_template.send_mail(loan.id)
            loan.overdue_notified = True

        soon_template = self.env.ref("library_plus.mail_template_loan_due_soon", raise_if_not_found=False)
        due_soon = self.search(
            [
                ("state", "=", "ongoing"),
                ("due_soon_notified", "=", False),
                ("date_due", ">=", today),
                ("date_due", "<=", today + timedelta(days=2)),
            ]
        )
        for loan in due_soon:
            if soon_template and loan.member_id.email:
                soon_template.send_mail(loan.id)
            loan.due_soon_notified = True

        self.env["library.reservation"]._expire_holds()
        return True
