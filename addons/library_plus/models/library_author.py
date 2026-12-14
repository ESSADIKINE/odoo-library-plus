from odoo import api, fields, models


class LibraryAuthor(models.Model):
    _name = "library.author"
    _description = "Author"
    _inherit = ["image.mixin"]
    _order = "name"

    name = fields.Char(required=True, index="trigram")
    country_id = fields.Many2one("res.country", string="Nationality")
    birth_year = fields.Integer()
    biography = fields.Html(translate=True)
    openlibrary_key = fields.Char(string="Open Library key", copy=False, help="For example /authors/OL123A")
    book_ids = fields.Many2many("library.book", "library_book_author_rel", "author_id", "book_id", string="Books")
    book_count = fields.Integer(compute="_compute_book_count")

    @api.depends("book_ids")
    def _compute_book_count(self):
        for author in self:
            author.book_count = len(author.book_ids)

    def action_view_books(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.name,
            "res_model": "library.book",
            "view_mode": "kanban,list,form",
            "domain": [("author_ids", "in", self.ids)],
        }
