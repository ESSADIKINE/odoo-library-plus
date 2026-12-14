from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

OPEN_STATES = ("waiting", "available")


class LibraryReservation(models.Model):
    """Waiting list: when every copy is on loan, members queue for the next one returned."""

    _name = "library.reservation"
    _description = "Reservation"
    _inherit = ["mail.thread"]
    _order = "date_request, id"

    member_id = fields.Many2one(
        "res.partner",
        string="Member",
        required=True,
        index=True,
        tracking=True,
        domain="[('is_library_member', '=', True)]",
    )
    book_id = fields.Many2one("library.book", required=True, index=True, tracking=True, ondelete="cascade")
    date_request = fields.Datetime(string="Requested on", default=fields.Datetime.now, required=True)
    state = fields.Selection(
        [
            ("waiting", "Waiting"),
            ("available", "Ready for pickup"),
            ("done", "Picked up"),
            ("cancelled", "Cancelled"),
            ("expired", "Expired"),
        ],
        default="waiting",
        required=True,
        tracking=True,
        index=True,
    )
    copy_id = fields.Many2one("library.book.copy", string="Held copy", readonly=True)
    hold_until = fields.Date(readonly=True, tracking=True)
    queue_position = fields.Integer(compute="_compute_queue_position", string="Position in queue")

    @api.depends("state", "date_request", "book_id", "book_id.reservation_ids.state")
    def _compute_queue_position(self):
        for reservation in self:
            if reservation.state != "waiting" or not reservation.book_id:
                reservation.queue_position = 0
                continue
            waiting = reservation.book_id.reservation_ids.filtered(lambda r: r.state == "waiting").sorted(
                lambda r: (r.date_request, r.id)
            )
            reservation.queue_position = list(waiting.ids).index(reservation.id) + 1 if reservation.id in waiting.ids else 0

    @api.depends("member_id.name", "book_id.name")
    def _compute_display_name(self):
        for reservation in self:
            reservation.display_name = f"{reservation.book_id.name} ({reservation.member_id.name})"

    @api.model_create_multi
    def create(self, vals_list):
        reservations = super().create(vals_list)
        for reservation in reservations:
            reservation._check_can_reserve()
        return reservations

    def _check_can_reserve(self):
        self.ensure_one()
        if not self.member_id.is_library_member or self.member_id.library_membership_state != "active":
            raise ValidationError(self.env._("Only members with an active membership can reserve."))
        if self.book_id.available_count:
            raise ValidationError(
                self.env._("A copy of %(book)s is on the shelf: borrow it directly.", book=self.book_id.name)
            )
        duplicate = self.search_count(
            [
                ("member_id", "=", self.member_id.id),
                ("book_id", "=", self.book_id.id),
                ("state", "in", OPEN_STATES),
                ("id", "!=", self.id),
            ]
        )
        if duplicate:
            raise ValidationError(self.env._("This member already reserved this book."))

    def _hold_copy(self, copy):
        """Keep a returned copy for this member for the number of hold days of their policy."""
        self.ensure_one()
        hold_days = self.member_id._library_policy().hold_days
        today = fields.Date.context_today(self)
        copy.write({"state": "reserved", "reserved_for_id": self.member_id.id})
        self.write({"state": "available", "copy_id": copy.id, "hold_until": today + timedelta(days=hold_days)})
        template = self.env.ref("library_plus.mail_template_reservation_ready", raise_if_not_found=False)
        if template and self.member_id.email:
            template.send_mail(self.id)

    def action_cancel(self):
        for reservation in self:
            if reservation.state not in OPEN_STATES:
                raise UserError(self.env._("Only open reservations can be cancelled."))
            copy = reservation.copy_id if reservation.state == "available" else False
            reservation.write({"state": "cancelled"})
            if copy:
                reservation.book_id._assign_returned_copy(copy)
        return True

    @api.model
    def _expire_holds(self):
        """Holds not picked up in time: free the copy for the next member in the queue."""
        today = fields.Date.context_today(self)
        for reservation in self.search([("state", "=", "available"), ("hold_until", "<", today)]):
            copy = reservation.copy_id
            reservation.write({"state": "expired"})
            if copy and copy.state == "reserved":
                reservation.book_id._assign_returned_copy(copy)
