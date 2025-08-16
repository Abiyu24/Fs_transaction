# -*- coding: utf-8 -*-
from odoo import http
from odoo.http import request
import logging

_logger = logging.getLogger(__name__)


class FiscalPrinterController(http.Controller):

    # -------------------------------------------------------
    # Get invoice payload (for POS to send to fiscal printer)
    # -------------------------------------------------------
    @http.route('/fiscal_printer/get_invoice_data', type='json', auth='user')
    def get_invoice_data(self, invoice_id):
        """Return invoice payload for client-side use."""
        invoice = request.env['account.move'].browse(int(invoice_id)).sudo()
        if not invoice.exists():
            return {'error': 'Invoice not found'}
        return {'payload': invoice._prepare_invoice_payload()}

    # -------------------------------------------------------
    # Update FS fields after printer response
    # -------------------------------------------------------
    @http.route('/fiscal_printer/update_fs_fields', type='json', auth='user')
    def update_fs_fields(self, invoice_id, response_content):
        """Update fiscal fields on the invoice with printer response."""
        invoice = request.env['account.move'].browse(int(invoice_id)).sudo()
        if not invoice.exists():
            return {'error': 'Invoice not found'}
        try:
            invoice._update_fs_fields(response_content)
            return {'success': True}
        except Exception as e:
            _logger.error("Failed to update FS fields: %s", e, exc_info=True)
            return {'error': str(e)}

    # -------------------------------------------------------
    # Force/Assign Transaction ID manually (if failed)
    # -------------------------------------------------------
    @http.route('/fiscal_printer/set_transaction_id', type='json', auth='user')
    def set_transaction_id(self, invoice_id, transaction_id):
        """Set transaction ID on invoice manually (used on fallback)."""
        invoice = request.env['account.move'].browse(int(invoice_id)).sudo()
        if invoice.exists() and transaction_id:
            invoice.write({'fs_transaction_id': transaction_id})
            _logger.info("Manually set transaction ID %s on invoice %s",
                         transaction_id, invoice.name)
        return {'success': True}

    # -------------------------------------------------------
    # Increment sequence (for transaction IDs, not FS number!)
    # -------------------------------------------------------
    @http.route('/fiscal_printer/increment_sequence', type='json', auth='user')
    def increment_sequence(self, invoice_id):
        """Increment FS transaction sequence and assign to invoice."""
        invoice = request.env['account.move'].browse(int(invoice_id)).sudo()
        if not invoice.exists():
            return {'error': 'Invoice not found'}

        # Get or create sequence
        sequence = request.env['ir.sequence'].search(
            [('code', '=', 'account.move.fs.transaction')], limit=1
        )
        if not sequence:
            sequence = request.env['ir.sequence'].create({
                'name': 'FS Transaction Sequence',
                'code': 'account.move.fs.transaction',
                'prefix': 'TXN',
                'padding': 6,
                'company_id': request.env.company.id,
            })

        # Generate next internal transaction ID
        next_number = sequence.next_by_id()
        invoice.write({'fs_transaction_id': next_number})

        _logger.info("Assigned new fs_transaction_id %s to invoice %s",
                     next_number, invoice.name)

        return {'success': True, 'fs_transaction_id': next_number}

    # -------------------------------------------------------
    # Get printer config from system parameters
    # -------------------------------------------------------
    @http.route('/fiscal_printer/get_config', type='json', auth='user')
    def get_config(self):
        """Return fiscal printer configuration (API key, machine ID, host)."""
        get_param = request.env['ir.config_parameter'].sudo().get_param
        config = {
            'api_key': get_param('fiscal_printer.api_key', default=''),
            'machine_id': get_param('fiscal_printer.machine_id', default=''),
            'host_address': get_param('fiscal_printer.host_address', default=''),
        }
        _logger.debug("Fiscal Printer Config fetched: %s", config)
        return config
