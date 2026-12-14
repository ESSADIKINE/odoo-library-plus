import base64
import logging
import re

import requests

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

from .isbn import is_valid_isbn, normalize_isbn

_logger = logging.getLogger(__name__)

OPENLIBRARY_URL = "https://openlibrary.org"
OPENLIBRARY_COVERS_URL = "https://covers.openlibrary.org/b/isbn/{isbn}-L.jpg?default=false"
HTTP_TIMEOUT = 10

LANGUAGES = [
    ("fr", "French"),
    ("ar", "Arabic"),
    ("en", "English"),
    ("es", "Spanish"),
    ("zgh", "Amazigh"),
    ("other", "Other"),
]


class LibraryBook(models.Model):
    _name = "library.book"
    _description = "Book (catalogue record)"
    _inherit = ["mail.thread", "mail.activity.mixin", "image.mixin"]
    _order = "name"

    name = fields.Char(string="Title", required=True, tracking=True, index="trigram")
    subtitle = fields.Char()
    isbn = fields.Char(string="ISBN", copy=False, tracking=True, index=True, help="ISBN-10 or ISBN-13, hyphens allowed.")
    author_ids = fields.Many2many("library.author", "library_book_author_rel", "book_id", "author_id", string="Authors")
    category_id = fields.Many2one("library.category", string="Category", index=True)
    publisher = fields.Char()
    publication_year = fields.Integer(string="Year")
    language = fields.Selection(LANGUAGES, default="fr")
    pages = fields.Integer()
    summary = fields.Html()
    active = fields.Boolean(default=True)
    company_id = fields.Many2one("res.company", default=lambda self: self.env.company)
    currency_id = fields.Many2one(related="company_id.currency_id")
    replacement_cost = fields.Monetary(help="Charged to the member when a copy is declared lost.")

    copy_ids = fields.One2many("library.book.copy", "book_id", string="Copies")
    copy_count = fields.Integer(compute="_compute_copy_stats", string="Copies")
    available_count = fields.Integer(compute="_compute_copy_stats", string="Available")
    borrowed_count = fields.Integer(compute="_compute_copy_stats", string="On loan")
    availability = fields.Selection(
        [("available", "Available"), ("unavailable", "All on loan"), ("none", "No copy")],
        compute="_compute_copy_stats",
    )
    loan_ids = fields.One2many("library.loan", "book_id", string="Loans")
    loan_count = fields.Integer(compute="_compute_loan_count")
    reservation_ids = fields.One2many("library.reservation", "book_id", string="Reservations")
    waiting_count = fields.Integer(compute="_compute_waiting_count", string="Waiting list")

    _isbn_unique = models.Constraint("UNIQUE(isbn)", "A book with this ISBN already exists.")

    @api.depends("copy_ids.state")
    def _compute_copy_stats(self):
        for book in self:
            copies = book.copy_ids.filtered(lambda c: c.state != "lost")
            book.copy_count = len(copies)
            book.available_count = len(copies.filtered(lambda c: c.state == "available"))
            book.borrowed_count = len(copies.filtered(lambda c: c.state == "borrowed"))
            if not copies:
                book.availability = "none"
            elif book.available_count:
                book.availability = "available"
            else:
                book.availability = "unavailable"

    def _compute_loan_count(self):
        counts = {
            book.id: count
            for book, count in self.env["library.loan"]._read_group([("book_id", "in", self.ids)], ["book_id"], ["__count"])
        }
        for book in self:
            book.loan_count = counts.get(book.id, 0)

    @api.depends("reservation_ids.state")
    def _compute_waiting_count(self):
        for book in self:
            book.waiting_count = len(book.reservation_ids.filtered(lambda r: r.state == "waiting"))

    # ISBN ---------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("isbn"):
                vals["isbn"] = normalize_isbn(vals["isbn"])
        return super().create(vals_list)

    def write(self, vals):
        if vals.get("isbn"):
            vals["isbn"] = normalize_isbn(vals["isbn"])
        return super().write(vals)

    @api.constrains("isbn")
    def _check_isbn(self):
        for book in self:
            if book.isbn and not is_valid_isbn(book.isbn):
                raise ValidationError(self.env._("%(isbn)s is not a valid ISBN-10 or ISBN-13.", isbn=book.isbn))

    def _openlibrary_get(self, path):
        response = requests.get(f"{OPENLIBRARY_URL}{path}", timeout=HTTP_TIMEOUT)
        if response.status_code == 404:
            return None
        response.raise_for_status()
        return response.json()

    def action_fetch_from_isbn(self):
        """Fill the empty fields of the book from Open Library (title, authors, publisher,
        year, pages, cover). Existing values typed by the librarian are kept."""
        for book in self:
            if not book.isbn:
                raise UserError(self.env._("Enter an ISBN first."))
            try:
                data = book._openlibrary_get(f"/isbn/{book.isbn}.json")
            except requests.RequestException as error:
                _logger.warning("Open Library lookup failed for %s: %s", book.isbn, error)
                raise UserError(self.env._("Open Library could not be reached. Try again later.")) from error
            if not data:
                raise UserError(self.env._("No book found on Open Library for ISBN %(isbn)s.", isbn=book.isbn))

            vals = {}
            if not book.name or book.name == "/":
                vals["name"] = data.get("title")
            if not book.subtitle and data.get("subtitle"):
                vals["subtitle"] = data["subtitle"]
            if not book.publisher and data.get("publishers"):
                vals["publisher"] = data["publishers"][0]
            if not book.publication_year:
                year = re.search(r"(\d{4})", data.get("publish_date") or "")
                if year:
                    vals["publication_year"] = int(year.group(1))
            if not book.pages and data.get("number_of_pages"):
                vals["pages"] = data["number_of_pages"]
            if not book.author_ids:
                vals["author_ids"] = [(6, 0, book._get_or_create_authors(data.get("authors") or []).ids)]
            if not book.image_1920:
                cover = book._fetch_cover()
                if cover:
                    vals["image_1920"] = cover
            book.write(vals)
            book.message_post(body=self.env._("Details completed from Open Library."))
        return True

    def _get_or_create_authors(self, refs):
        Author = self.env["library.author"]
        authors = Author
        for ref in refs:
            key = ref.get("key")
            if not key:
                continue
            author = Author.search([("openlibrary_key", "=", key)], limit=1)
            if not author:
                try:
                    payload = self._openlibrary_get(f"{key}.json") or {}
                except requests.RequestException:
                    payload = {}
                name = payload.get("name") or payload.get("personal_name")
                if not name:
                    continue
                author = Author.search([("name", "=ilike", name)], limit=1) or Author.create({"name": name})
                author.openlibrary_key = key
            authors |= author
        return authors

    def _fetch_cover(self):
        try:
            response = requests.get(OPENLIBRARY_COVERS_URL.format(isbn=self.isbn), timeout=HTTP_TIMEOUT)
        except requests.RequestException:
            return False
        if response.status_code == 200 and response.headers.get("Content-Type", "").startswith("image/"):
            return base64.b64encode(response.content)
        return False

    # Actions ------------------------------------------------------------

    def action_add_copy(self):
        self.ensure_one()
        self.env["library.book.copy"].create({"book_id": self.id})
        return True

    def action_view_loans(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Loans"),
            "res_model": "library.loan",
            "view_mode": "list,form",
            "domain": [("book_id", "=", self.id)],
            "context": {"default_book_id": self.id},
        }

    def action_reserve(self):
        """Open a reservation for this book (used when every copy is on loan)."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Reserve"),
            "res_model": "library.reservation",
            "view_mode": "form",
            "target": "new",
            "context": {"default_book_id": self.id},
        }

    def _assign_returned_copy(self, copy):
        """A copy came back: hold it for the first member in the waiting list, if any.
        Returns the reservation that received the copy (or an empty recordset)."""
        self.ensure_one()
        reservation = self.reservation_ids.filtered(lambda r: r.state == "waiting").sorted("date_request")[:1]
        if reservation:
            reservation._hold_copy(copy)
        else:
            copy.write({"state": "available", "reserved_for_id": False})
        return reservation
