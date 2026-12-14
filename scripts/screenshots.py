"""Capture screenshots of Library Plus running on Odoo 19 with demo data.

Usage: python scripts/screenshots.py http://localhost:8069 demo screenshots/
Logs in as admin/admin (demo database), enrols the admin contact as a member with one loan
so the member portal has content, then saves PNG screenshots of the main screens.
"""

import sys
import time
import xmlrpc.client
from pathlib import Path

from playwright.sync_api import sync_playwright

URL, DB, OUT = sys.argv[1], sys.argv[2], Path(sys.argv[3])
OUT.mkdir(parents=True, exist_ok=True)

common = xmlrpc.client.ServerProxy(f"{URL}/xmlrpc/2/common")
uid = common.authenticate(DB, "admin", "admin", {})
models = xmlrpc.client.ServerProxy(f"{URL}/xmlrpc/2/object", allow_none=True)


def call(model, method, *args, **kw):
    return models.execute_kw(DB, uid, "admin", model, method, list(args), kw)


def ref(name):
    rows = call("ir.model.data", "search_read", [("module", "=", "library_plus"), ("name", "=", name)], fields=["res_id"])
    return rows[0]["res_id"]


# A Moroccan library: name and currency (dirham) of the demo company.
mad = call("res.currency", "search_read", [("name", "=", "MAD")], fields=["id"], context={"active_test": False})[0]["id"]
call("res.currency", "write", [mad], {"active": True})
company = call("res.company", "search", [], limit=1)
call("res.company", "write", company, {"name": "Médiathèque Al Qalam (demo)", "currency_id": mad, "city": "Casablanca"})
call("library.membership.type", "write", call("library.membership.type", "search", []), {"currency_id": mad})

# Loan history over the last months, returned on time, so the analysis has data.
from datetime import date, timedelta

today = date.today()
history = [
    ("demo_copy_passe_2", "demo_member_salma", 95, 12),
    ("demo_copy_miserables_2", "demo_member_nadia", 88, 20),
    ("demo_copy_muqaddima_1", "demo_member_nadia", 70, 25),
    ("demo_copy_passe_2", "demo_member_youssef", 62, 10),
    ("demo_copy_miserables_2", "demo_member_salma", 50, 14),
    ("demo_copy_muqaddima_1", "demo_member_salma", 41, 18),
    ("demo_copy_passe_2", "demo_member_nadia", 33, 9),
    ("demo_copy_miserables_2", "demo_member_youssef", 30, 11),
]
for copy_xmlid, member_xmlid, days_ago, kept in history:
    start = today - timedelta(days=days_ago)
    loan = call("library.loan", "create", {"member_id": ref(member_xmlid), "copy_id": ref(copy_xmlid), "date_loan": str(start)})
    call("library.loan", "action_checkout", [loan])
    call("library.loan", "write", [loan], {"state": "returned", "date_return": str(start + timedelta(days=kept))})
    call("library.book.copy", "write", [ref(copy_xmlid)], {"state": "available"})

# Admin becomes a member with one loan, for the portal screenshot.
admin_partner = call("res.users", "read", [uid], fields=["partner_id"])[0]["partner_id"][0]
call("res.partner", "action_library_enrol", [admin_partner])
python_copy = ref("demo_copy_python_1")
loan_id = call("library.loan", "create", {"member_id": admin_partner, "copy_id": python_copy})
call("library.loan", "action_checkout", [loan_id])

SHOTS = [
    ("01-catalogue", "/odoo/action-library_plus.library_book_action"),
    ("02-book", f"/odoo/action-library_plus.library_book_action/{ref('demo_book_harem')}"),
    ("03-loans", "/odoo/action-library_plus.library_loan_action"),
    ("04-late-loan", f"/odoo/action-library_plus.library_loan_action/{ref('demo_loan_late')}"),
    ("05-returned-loan", f"/odoo/action-library_plus.library_loan_action/{ref('demo_loan_returned')}"),
    ("06-member", f"/odoo/action-library_plus.library_member_action/{ref('demo_member_youssef')}"),
    ("07-members", "/odoo/action-library_plus.library_member_action"),
    ("08-reservations", "/odoo/action-library_plus.library_reservation_action"),
    ("09-analysis", "/odoo/action-library_plus.library_loan_action_analysis"),
    ("10-policies", "/odoo/action-library_plus.library_membership_type_action"),
    ("11-portal", "/my/library"),
]

with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=1)
    page.goto(f"{URL}/web/login?db={DB}")
    page.fill("input[name=login]", "admin")
    page.fill("input[name=password]", "admin")
    page.click("button[type=submit]")
    page.wait_for_url("**/odoo**", timeout=60000)
    for name, path in SHOTS:
        page.goto(f"{URL}{path}")
        page.wait_for_load_state("load")
        if not path.startswith("/my"):
            page.wait_for_selector(".o_action_manager .o_view_controller, .o_form_view", timeout=60000)
        else:
            page.wait_for_selector(".o_library_portal", timeout=60000)
        if name == "06-member":
            tab = page.locator("a.nav-link", has_text="Library")
            if tab.count():
                tab.first.click()
        time.sleep(1.5)
        page.screenshot(path=str(OUT / f"{name}.png"))
        print("saved", name)
    browser.close()
