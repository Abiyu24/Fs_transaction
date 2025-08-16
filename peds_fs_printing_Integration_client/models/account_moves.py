# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import UserError
import logging

_logger = logging.getLogger(__name__)


class AccountMove(models.Model):
    _inherit = 'account.move'

    # Fiscal fields
    fs_number = fields.Char(string="FS Number", readonly=True)
    fs_timestamp = fields.Datetime(string="FS Timestamp", readonly=True)
    fs_machine_id = fields.Char(string="FS Machine ID", readonly=True)
    fs_ej_number = fields.Char(string="FS EJ Number", readonly=True)
    fs_transaction_id = fields.Char(string="FS Transaction ID", readonly=True)
    fs_current_user = fields.Char(string="FS Current User", readonly=True)

    # -----------------------------
    # Transaction ID Generation
    # -----------------------------
    def _assign_transaction_id(self):
        """Assign unique transaction ID from sequence."""
        for move in self:
            if not move.fs_transaction_id:
                sequence = self.env['ir.sequence'].search(
                    [('code', '=', 'account.move.fs.transaction')],
                    limit=1
                )
                if not sequence:
                    sequence = self.env['ir.sequence'].create({
                        'name': 'FS Transaction Sequence',
                        'code': 'account.move.fs.transaction',
                        'prefix': 'TXN',
                        'padding': 6,
                        'implementation': 'standard',
                        'company_id': move.company_id.id,
                    })
                move.fs_transaction_id = sequence.next_by_id()
                _logger.info("Assigned new FS Transaction ID %s to invoice %s",
                             move.fs_transaction_id, move.name)

    # -----------------------------
    # Prepare payload for printer
    # -----------------------------
    def _prepare_invoice_payload(self):
        self.ensure_one()
        # Always assign a unique transaction id before preparing payload
        self._assign_transaction_id()

        payload = {
            "TransactionID": self.fs_transaction_id,
            "InvoiceNumber": self.name,
            "Customer": self.partner_id.name,
            "AmountTotal": self.amount_total,
            "Date": str(self.invoice_date or fields.Date.today()),
        }
        _logger.debug("Prepared invoice payload for FS printer: %s", payload)
        return payload

    # -----------------------------
    # Update fields with printer response
    # -----------------------------
    def _update_fs_fields(self, response_content):
        self.ensure_one()
        if not response_content:
            raise UserError(_("No response received from Fiscal Printer."))

        vals = {
            'fs_number': response_content.get('FSInvoiceNumber'),
            'fs_timestamp': response_content.get('TimeStamp'),
            'fs_machine_id': response_content.get('FPMachineID'),
            'fs_ej_number': response_content.get('EJNumber'),
            'fs_current_user': self.env.user.name,
        }
        self.write(vals)
        _logger.info("Updated FS fields for invoice %s: %s", self.name, vals)

    # -----------------------------
    # Action: Print to POS
    # -----------------------------
    def action_print_to_pos(self):
        """Trigger client-side POS print action."""
        self.ensure_one()

        # Prevent duplicate print if already printed
        if self.fs_number and self.fs_number != 'N/A':
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Already Printed'),
                    'message': _(f'This invoice has already been printed with FS Number: {self.fs_number}'),
                    'type': 'warning',
                }
            }

        # Always generate FS Transaction ID before print
        self._assign_transaction_id()

        _logger.info("Triggering fiscal_printer_print for invoice %s (ID: %s)", self.name, self.id)
        return {
            'type': 'ir.actions.client',
            'tag': 'fiscal_printer_print',
            'params': {'invoice_id': self.id}
        }

    # -----------------------------
    # Action: Cancel Fiscal Transaction
    # -----------------------------
    def action_cancel_fiscal(self):
        """Trigger client-side cancel action."""
        self.ensure_one()
        if not self.fs_transaction_id:
            raise UserError(_("No FS Transaction ID found for this invoice."))

        _logger.info("Triggering fiscal_printer_cancel for invoice %s (TxnID: %s)",
                     self.name, self.fs_transaction_id)

        return {
            'type': 'ir.actions.client',
            'tag': 'fiscal_printer_cancel',
            'params': {
                'invoice_id': self.id,
                'transaction_id': self.fs_transaction_id
            }
        }
