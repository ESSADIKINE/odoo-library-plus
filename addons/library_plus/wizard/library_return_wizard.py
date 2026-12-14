from odoo import fields, models
from odoo.exceptions import UserError


class LibraryReturnWizard(models.TransientModel):
    """Front-desk return: scan the copy barcode, the loan is closed and the fine computed."""

    _name = "library.return.wizard"
    _description = "Return a copy by barcode"

    barcode = fields.Char(required=True)

    def action_return(self):
        self.ensure_one()
        copy = self.env["library.book.copy"].search([("barcode", "=", self.barcode.strip())], limit=1)
        if not copy:
            raise UserError(self.env._("No copy with barcode %(barcode)s.", barcode=self.barcode))
        loan = copy.current_loan_id
        if not loan:
            raise UserError(self.env._("Copy %(barcode)s is not on loan.", barcode=copy.barcode))
        loan.action_return()
        return {
            "type": "ir.actions.act_window",
            "res_model": "library.loan",
            "res_id": loan.id,
            "view_mode": "form",
            "target": "current",
        }
