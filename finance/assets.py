"""Fixed-asset depreciation.

Depreciation is charged monthly, starting the month after the asset was
bought (or added to the register), and never takes the book value below the
residual value.

  straight line:     (cost - residual) / (life in years x 12) each month
  reducing balance:  book value x yearly rate / 12 each month
"""
import calendar
from datetime import date
from decimal import Decimal

from django.db import transaction
from django.db.models import Sum

Z = Decimal('0')
CENT = Decimal('0.01')


def month_end(d):
    return date(d.year, d.month, calendar.monthrange(d.year, d.month)[1])


def accumulated(asset, upto=None):
    """Depreciation built up on `asset` (including what it came with), up to the `upto` month end."""
    qs = asset.depreciations.all()
    if upto:
        qs = qs.filter(period__lte=upto)
    return (asset.opening_depreciation or Z) + (qs.aggregate(s=Sum('amount'))['s'] or Z)


def book_value(asset, upto=None):
    return asset.cost - accumulated(asset, upto)


def monthly_charge(asset, period):
    """What to charge `asset` for the month ending `period` (0 when nothing is due)."""
    if asset.purchase_date >= date(period.year, period.month, 1):
        return Z  # starts the month after it was bought
    if asset.status != 'active' and asset.disposal_date and asset.disposal_date <= period:
        return Z
    already = accumulated(asset, period)
    room = asset.cost - (asset.residual_value or Z) - already
    if room <= 0:
        return Z
    if asset.dep_method == 'reducing_balance':
        amount = (asset.cost - already) * Decimal(asset.rate or 0) / Decimal('100') / 12
    else:
        months = Decimal(asset.life_years or 0) * 12
        if months <= 0:
            return Z
        amount = (asset.cost - (asset.residual_value or Z) - (asset.opening_depreciation or Z)) / months
        if asset.opening_depreciation:
            # already-owned asset: spread what is left over the life still to run
            used = _months_between(asset.purchase_date, period)
            left = max(Decimal('1'), months - used)
            amount = room / left if used < months else room
    return min(room, amount.quantize(CENT))


def _months_between(d1, d2):
    return Decimal((d2.year - d1.year) * 12 + (d2.month - d1.month))


def preview(period):
    from finance.models import Depreciation, FixedAsset
    period = month_end(period)
    done = set(Depreciation.objects.filter(period=period).values_list('asset_id', flat=True))
    rows = []
    for a in FixedAsset.objects.filter(status='active', purchase_date__lte=period).select_related('category'):
        if a.id in done:
            continue
        amt = monthly_charge(a, period)
        if amt > 0:
            rows.append({'asset': a, 'amount': amt})
    return rows


@transaction.atomic
def run(period, user=None):
    """Charge depreciation for the month ending `period`. Returns the run (or None if nothing was due)."""
    from finance.models import Depreciation, DepreciationRun
    period = month_end(period)
    if DepreciationRun.objects.filter(period=period).exists():
        raise ValueError(f'Depreciation for {period:%B %Y} has already been run.')
    if DepreciationRun.objects.filter(period__gt=period).exists():
        raise ValueError('A later month has already been charged. Months must be charged in order.')
    rows = preview(period)
    if not rows:
        return None
    r = DepreciationRun.objects.create(period=period, run_by=user, total=sum((x['amount'] for x in rows), Z))
    Depreciation.objects.bulk_create([Depreciation(run=r, asset=x['asset'], period=period, amount=x['amount'])
                                      for x in rows])
    from finance import gl
    gl.post_depreciation_run(r)
    return r


def next_month(d):
    return month_end(date(d.year + (d.month == 12), d.month % 12 + 1, 1))


def months_behind(period):
    """Month ends before `period` that are not charged yet but could be (oldest first)."""
    from finance.models import DepreciationRun, FixedAsset
    period = month_end(period)
    last = DepreciationRun.objects.order_by('-period').values_list('period', flat=True).first()
    first_buy = FixedAsset.objects.filter(status='active').order_by('purchase_date').values_list('purchase_date', flat=True).first()
    if not first_buy:
        return []
    start = next_month(month_end(first_buy))
    if last:
        start = max(start, next_month(last))
    out, m = [], start
    while m < period:
        out.append(m)
        m = next_month(m)
    return out


@transaction.atomic
def catch_up(period, user=None):
    """Charge every month not yet charged, oldest first, up to and including `period`."""
    from finance.models import DepreciationRun
    done = []
    for m in months_behind(period) + [month_end(period)]:
        if DepreciationRun.objects.filter(period=m).exists():
            continue
        r = run(m, user)
        if r:
            done.append(r)
    return done


def register_rows(upto=None):
    from finance.models import FixedAsset
    out = []
    for a in FixedAsset.objects.select_related('category', 'supplier').order_by('tag'):
        acc = accumulated(a, upto)
        out.append({'asset': a, 'accumulated': acc,
                    'book_value': Z if a.status != 'active' else a.cost - acc})
    return out
