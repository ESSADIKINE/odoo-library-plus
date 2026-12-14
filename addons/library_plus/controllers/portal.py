from odoo import http
from odoo.http import request

from odoo.addons.portal.controllers.portal import CustomerPortal


class LibraryPortal(CustomerPortal):
    """Members see their own loans, reservations and fines in the customer portal.
    Records are read with sudo() but always filtered on the logged-in member."""

    def _library_member(self):
        partner = request.env.user.partner_id
        return partner if partner.sudo().is_library_member else request.env["res.partner"]

    def _prepare_home_portal_values(self, counters):
        values = super()._prepare_home_portal_values(counters)
        if "library_loan_count" in counters:
            member = self._library_member()
            values["library_loan_count"] = (
                request.env["library.loan"]
                .sudo()
                .search_count([("member_id", "=", member.id), ("state", "in", ("ongoing", "late"))])
                if member
                else 0
            )
        return values

    @http.route(["/my/library"], type="http", auth="user", website=True)
    def portal_my_library(self, **kwargs):
        member = self._library_member()
        values = self._prepare_portal_layout_values()
        Loan = request.env["library.loan"].sudo()
        Reservation = request.env["library.reservation"].sudo()
        if member:
            current = Loan.search([("member_id", "=", member.id), ("state", "in", ("ongoing", "late"))])
            history = Loan.search(
                [("member_id", "=", member.id), ("state", "in", ("returned", "lost"))], limit=30
            )
            reservations = Reservation.search(
                [("member_id", "=", member.id), ("state", "in", ("waiting", "available"))]
            )
        else:
            current = history = Loan
            reservations = Reservation
        values.update(
            {
                "page_name": "library",
                "member": member.sudo(),
                "current_loans": current,
                "history_loans": history,
                "reservations": reservations,
            }
        )
        return request.render("library_plus.portal_my_library", values)
