# Library Plus: custom library management on Odoo Community 19
n![Library Plus on Odoo Community](docs/cover.png)

![Odoo tests](https://github.com/ESSADIKINE/odoo-library-plus/actions/workflows/tests.yml/badge.svg)

Tailor-made library (bibliothèque) management built as an Odoo Community module: catalogue, physical copies,
members, loans, renewals, late fines, reservations queue, ISBN lookup, automatic reminders and a member portal.

*Gestion de bibliothèque sur mesure pour Odoo Community 19 : catalogue, exemplaires, adhérents, prêts,
prolongations, pénalités de retard, file de réservations, recherche ISBN, rappels automatiques et portail adhérent.*

## What the module adds to Odoo Community

| Area | Features |
|---|---|
| Catalogue | Books, authors, hierarchical categories, covers, languages (FR, AR, EN, ES, Amazigh), ISBN-10/13 validation and normalisation |
| ISBN lookup | One click fills title, authors, publisher, year, pages and cover from Open Library; values typed by the librarian are kept |
| Copies | Barcodes from a sequence, shelf, condition, status (available, on loan, on hold, repair, lost), loan history per copy |
| Members | Any contact becomes a member: member number, membership type, start and expiry dates, renewal, printable member card with barcode |
| Loan policies | Per membership type: loan length, quota, renewals, grace days, daily fine, fine level that blocks borrowing, hold days |
| Loans | Checkout rules (membership valid, quota, unpaid fines, copy on hold for someone else), renewals (blocked if others wait), return by barcode, late fines, lost copies charged at replacement cost, loan receipt |
| Reservations | Waiting list per book with queue position; a returned copy is held for the first member, then passed on if not picked up |
| Automation | Daily job: marks overdue loans, sends due-soon and overdue e-mails once, expires unclaimed holds |
| Portal | Members see their loans, due dates, reservations, history and unpaid fines at `/my/library` |
| Reporting | Loan analysis (graph, pivot, calendar of due dates), filters for late loans and unpaid fines |
| Security | Librarian and Library manager groups; members only ever see their own records in the portal |

## Tests

`addons/library_plus/tests` covers the business rules: ISBN checksums and lookup (mocked), checkout rules, quota,
expired membership, fines with grace days, unpaid-fine blocking, renewals, lost copies, daily automation and
e-mails, return by barcode, the reservation queue, hold expiry, portal isolation between members and the member card.
They run on every push in GitHub Actions on a real Odoo 19 + PostgreSQL 16.

## Run it locally

```bash
docker compose up -d
# open http://localhost:8069, create a database with demo data, install "Library"
```

Run the tests locally:

```bash
docker compose run --rm odoo odoo -d library_test -i library_plus --with-demo \
  --test-tags /library_plus --stop-after-init --db_host db --db_user odoo --db_password odoo \
  --addons-path=/mnt/extra-addons,/usr/lib/python3/dist-packages/odoo/addons
```

## Author

Anass Essadikine, full-stack and data/AI engineer in Casablanca: [essadikine.com](https://essadikine.com)

License: LGPL-3.
