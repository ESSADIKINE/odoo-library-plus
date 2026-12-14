from odoo import api, fields, models
from odoo.exceptions import ValidationError


class LibraryCategory(models.Model):
    _name = "library.category"
    _description = "Book category"
    _parent_name = "parent_id"
    _parent_store = True
    _rec_name = "complete_name"
    _order = "complete_name"

    name = fields.Char(required=True, translate=True)
    parent_id = fields.Many2one("library.category", string="Parent category", index=True, ondelete="cascade")
    parent_path = fields.Char(index=True)
    child_ids = fields.One2many("library.category", "parent_id", string="Sub-categories")
    complete_name = fields.Char(compute="_compute_complete_name", recursive=True, store=True)
    book_ids = fields.One2many("library.book", "category_id", string="Books")
    book_count = fields.Integer(compute="_compute_book_count")

    @api.depends("name", "parent_id.complete_name")
    def _compute_complete_name(self):
        for category in self:
            if category.parent_id:
                category.complete_name = f"{category.parent_id.complete_name} / {category.name}"
            else:
                category.complete_name = category.name

    def _compute_book_count(self):
        # Counts the books of the category and of all its sub-categories.
        Book = self.env["library.book"]
        for category in self:
            category.book_count = Book.search_count([("category_id", "child_of", category.id)]) if category.id else 0

    def action_view_books(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.complete_name,
            "res_model": "library.book",
            "view_mode": "kanban,list,form",
            "domain": [("category_id", "child_of", self.id)],
        }

    @api.constrains("parent_id")
    def _check_parent(self):
        if self._has_cycle():
            raise ValidationError(self.env._("A category cannot be its own parent."))
