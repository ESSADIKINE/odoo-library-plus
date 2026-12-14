from odoo.tests import HttpCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestLibraryPortal(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.portal_user = new_test_user(
            cls.env, login="library_portal", password="library_portal_pwd", groups="base.group_portal"
        )
        member = cls.portal_user.partner_id
        member.write({"email": "portal@example.com"})
        member.action_library_enrol()
        book = cls.env["library.book"].create({"name": "Portal visible book"})
        copy = cls.env["library.book.copy"].create({"book_id": book.id})
        loan = cls.env["library.loan"].create({"member_id": member.id, "copy_id": copy.id})
        loan.action_checkout()

        other = cls.env["res.partner"].create({"name": "Someone else", "email": "else@example.com"})
        other.action_library_enrol()
        hidden = cls.env["library.book"].create({"name": "Hidden other member book"})
        hidden_copy = cls.env["library.book.copy"].create({"book_id": hidden.id})
        cls.env["library.loan"].create({"member_id": other.id, "copy_id": hidden_copy.id}).action_checkout()

    def test_member_sees_only_own_loans(self):
        self.authenticate("library_portal", "library_portal_pwd")
        response = self.url_open("/my/library")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Portal visible book", response.text)
        self.assertNotIn("Hidden other member book", response.text)

    def test_portal_home_renders(self):
        self.authenticate("library_portal", "library_portal_pwd")
        response = self.url_open("/my")
        self.assertEqual(response.status_code, 200)

    def test_member_card_report_renders(self):
        member = self.portal_user.partner_id
        html, _ = self.env["ir.actions.report"]._render_qweb_html(
            "library_plus.report_member_card", member.ids
        )
        self.assertIn(member.library_member_number, html.decode())
