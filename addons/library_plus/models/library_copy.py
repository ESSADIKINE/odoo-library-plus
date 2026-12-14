from odoo import api, fields, models


class LibraryBookCopy(models.Model):
    """A physical item on the shelf. The catalogue record (library.book) can have many."""

    _name = "library.book.copy"
    _description = "Book copy"
    _rec_name = "barcode"
    _order = "book_id, barcode"

    book_id = fields.Many2one("library.book", required=True, ondelete="cascade", index=True)
    barcode = fields.Char(
        required=True,
        copy=False,
        index=True,
        default=lambda self: self.env["ir.sequence"].next_by_code("library.book.copy") or "/",
    )
    shelf = fields.Char(string="Shelf / location")
    acquisition_date = fields.Date(default=fields.Date.context_today)
    condition = fields.Selection(
        [("new", "New"), ("good", "Good"), ("worn", "Worn"), ("damaged", "Damaged")], default="new"
    )
    state = fields.Selection(
        [
            ("available", "Available"),
            ("borrowed", "On loan"),
            ("reserved", "On hold"),
            ("repair", "In repair"),
            ("lost", "Lost"),
        ],
        default="available",
        required=True,
        index=True,
    )
    reserved_for_id = fields.Many2one("res.partner", string="On hold for", readonly=True)
    loan_ids = fields.One2many("library.loan", "copy_id", string="Loans")
    current_loan_id = fields.Many2one("library.loan", compute="_compute_current_loan")
    current_member_id = fields.Many2one("res.partner", compute="_compute_current_loan", string="Borrowed by")
    date_due = fields.Date(compute="_compute_current_loan", string="Due on")

    _barcode_unique = models.Constraint("UNIQUE(barcode)", "This barcode is already used by another copy.")

    @api.depends("loan_ids.state")
    def _compute_current_loan(self):
        for copy in self:
            loan = copy.loan_ids.filtered(lambda l: l.state in ("ongoing", "late"))[:1]
            copy.current_loan_id = loan
            copy.current_member_id = loan.member_id
            copy.date_due = loan.date_due

    @api.depends("barcode", "book_id.name")
    def _compute_display_name(self):
        for copy in self:
            copy.display_name = f"{copy.barcode} - {copy.book_id.name}" if copy.book_id else copy.barcode

    @api.model
    def _search_display_name(self, operator, value):
        if operator in ("ilike", "like", "=", "=ilike") and value:
            return ["|", ("barcode", operator, value), ("book_id.name", operator, value)]
        return super()._search_display_name(operator, value)

    def action_send_to_repair(self):
        self.filtered(lambda c: c.state == "available").write({"state": "repair"})

    def action_back_from_repair(self):
        for copy in self.filtered(lambda c: c.state == "repair"):
            copy.book_id._assign_returned_copy(copy)
