"""Keep the double-entry ledger in step with the records it is posted from."""
import logging

from django.db import transaction
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from billing.models import CreditEntry, Invoice, LateFeeCharge, Payment, Refund
from finance import gl
from finance.models import (
    AssetCategory, CanteenCollection, DepreciationRun, Expense, ExpenseType, FinanceAccount, FinanceSettings,
    FixedAsset, Income, IncomeType, Transfer,
)
from hr.models import PayrollRun

log = logging.getLogger(__name__)


def _live():
    """Post only once the ledger has been built; until then a rebuild covers everything."""
    return FinanceSettings.objects.filter(pk=1, gl_built_at__isnull=False).exists()


def _safely(fn, *args):
    if not _live():
        return
    try:
        with transaction.atomic():
            fn(*args)
    except Exception:  # never stop a payment or expense from saving; rebuild later instead
        log.exception('Ledger posting failed; the ledger will be rebuilt when next opened')
        gl.mark_dirty()


POSTERS = {
    Invoice: ('invoice', gl.post_invoice),
    LateFeeCharge: ('late_fee', gl.post_late_fee),
    Payment: ('payment', gl.post_payment),
    Refund: ('refund', gl.post_refund),
    CreditEntry: ('credit', gl.post_credit_entry),
    Income: ('income', gl.post_income),
    CanteenCollection: ('canteen', gl.post_canteen),
    Expense: ('expense', gl.post_expense),
    Transfer: ('transfer', gl.post_transfer),
    PayrollRun: ('payroll', gl.post_payroll),
    FixedAsset: ('asset', gl.post_asset),
}


def _saved(sender, instance, raw=False, **kwargs):
    if raw:
        return
    _safely(POSTERS[sender][1], instance)


def _deleted(sender, instance, **kwargs):
    _safely(gl.unpost, POSTERS[sender][0], instance.pk)


for _model in POSTERS:
    post_save.connect(_saved, sender=_model, dispatch_uid=f'gl_save_{_model.__name__}')
    post_delete.connect(_deleted, sender=_model, dispatch_uid=f'gl_delete_{_model.__name__}')


@receiver(post_delete, sender=DepreciationRun, dispatch_uid='gl_delete_deprun')
def _dep_deleted(sender, instance, **kwargs):
    _safely(gl.unpost, 'depreciation', instance.pk)


@receiver(post_save, sender=FinanceAccount, dispatch_uid='gl_save_finacct')
@receiver(post_delete, sender=FinanceAccount, dispatch_uid='gl_delete_finacct')
@receiver(post_save, sender=IncomeType, dispatch_uid='gl_save_inctype')
@receiver(post_save, sender=ExpenseType, dispatch_uid='gl_save_exptype')
@receiver(post_save, sender=AssetCategory, dispatch_uid='gl_save_assetcat')
def _structure_changed(sender, instance, raw=False, created=False, **kwargs):
    """Account set-up changed (payment methods, opening balance, mapping): re-post when the ledger is next opened."""
    if raw or (created and sender is not FinanceAccount):
        return
    gl.mark_dirty()
