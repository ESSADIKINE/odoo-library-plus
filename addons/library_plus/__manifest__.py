{
    "name": "Library Plus (Bibliothèque sur mesure)",
    "version": "19.0.1.0.0",
    "summary": "Library management on Odoo Community: catalogue, copies, members, loans, fines, reservations, ISBN lookup, member portal",
    "description": """
Custom library management for Odoo Community
=============================================
* Catalogue: books, authors, hierarchical categories, covers, ISBN-10/13 validation
* ISBN lookup: fill a book from Open Library (title, authors, publisher, year, pages, cover)
* Physical copies with barcodes, shelf location, condition and status
* Members: membership types (loan length, quota, renewals, daily fine, grace days),
  member numbers, expiry and renewal, printable member card
* Loans: checkout rules (membership, quota, unpaid fines, reservations), renewals,
  returns by barcode, late fines, lost copies charged at replacement cost
* Reservations: waiting queue per book, automatic hold on return, hold expiry
* Daily automation: overdue detection, due-soon and overdue e-mails, expired holds
* Member portal: current loans, history, reservations and fines at /my/library
* Reporting: loan analysis (graph, pivot), loan receipt
""",
    "author": "Anass Essadikine",
    "website": "https://essadikine.com",
    "category": "Services/Library",
    "license": "LGPL-3",
    "depends": ["base", "mail", "portal"],
    "external_dependencies": {"python": ["requests"]},
    "data": [
        "security/library_security.xml",
        "security/ir.model.access.csv",
        "data/library_sequences.xml",
        "data/library_membership_types.xml",
        "data/library_mail_templates.xml",
        "data/library_cron.xml",
        "views/library_category_views.xml",
        "views/library_author_views.xml",
        "views/library_book_views.xml",
        "views/library_copy_views.xml",
        "views/library_membership_type_views.xml",
        "views/res_partner_views.xml",
        "views/library_loan_views.xml",
        "views/library_reservation_views.xml",
        "wizard/library_return_wizard_views.xml",
        "views/library_menus.xml",
        "views/portal_templates.xml",
        "report/library_reports.xml",
        "report/library_member_card.xml",
        "report/library_loan_receipt.xml",
    ],
    "demo": ["demo/library_demo.xml"],
    "application": True,
    "installable": True,
}
