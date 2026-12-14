from datetime import timedelta

from odoo import fields
from odoo.tests.common import TransactionCase


class LibraryCase(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.today = fields.Date.context_today(cls.env["library.loan"])
        cls.policy = cls.env["library.membership.type"].create(
            {
                "name": "Test policy",
                "loan_days": 14,
                "max_loans": 2,
                "max_renewals": 1,
                "grace_days": 2,
                "fine_per_day": 3.0,
                "max_unpaid_fines": 20.0,
                "hold_days": 3,
            }
        )
        cls.member = cls._make_member("Member One", "one@example.com")
        cls.member_two = cls._make_member("Member Two", "two@example.com")
        cls.book = cls.env["library.book"].create({"name": "Test book", "replacement_cost": 100.0})
        cls.copy_a = cls.env["library.book.copy"].create({"book_id": cls.book.id})
        cls.copy_b = cls.env["library.book.copy"].create({"book_id": cls.book.id})

    @classmethod
    def _make_member(cls, name, email):
        partner = cls.env["res.partner"].create(
            {"name": name, "email": email, "library_membership_type_id": cls.policy.id}
        )
        partner.action_library_enrol()
        return partner

    def lend(self, member, copy, days_ago=0):
        loan = self.env["library.loan"].create(
            {
                "member_id": member.id,
                "copy_id": copy.id,
                "date_loan": self.today - timedelta(days=days_ago),
            }
        )
        loan.action_checkout()
        return loan
