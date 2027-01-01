"""Sync API between the FRESH ORANGE system (master) and the dashboard.

Protected by a shared secret the owner sets as SYNC_API_TOKEN in the host
environment and pastes into the dashboard's sync settings. No token in the
environment means the API is closed. Records created from the dashboard carry
a [dashboard:<external_id>] marker in their notes/description so a repeated
push never creates duplicates.
"""
import hmac
import json
import os
from decimal import Decimal, InvalidOperation
from functools import wraps

from django.db import transaction
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt

from .models import Farmer, Loan, Repayment, Sale, TruckLoad, TruckPayment


def _authorized(request):
    token = os.environ.get('SYNC_API_TOKEN', '')
    if not token:
        return False
    supplied = request.headers.get('X-Sync-Token', '')
    return hmac.compare_digest(supplied, token)


def sync_api(view):
    @wraps(view)
    @csrf_exempt
    def wrapper(request, *args, **kwargs):
        if not _authorized(request):
            return JsonResponse({'error': 'unauthorized'}, status=401)
        return view(request, *args, **kwargs)
    return wrapper


def _money(value):
    return str(value) if value is not None else None


def _date(value):
    return value.isoformat() if value else None


@sync_api
def sync_pull(request):
    """Everything the dashboard needs, in one response."""
    today = timezone.localdate()
    farmers = [{
        'id': f.id, 'code': f.code, 'full_name': f.full_name, 'phone': f.phone,
        'address': f.address, 'outstanding_debt': _money(f.outstanding_debt),
        'total_borrowed': _money(f.total_borrowed), 'total_repaid': _money(f.total_repaid),
    } for f in Farmer.objects.filter(is_active=True)]
    loans = [{
        'id': l.id, 'code': l.code, 'farmer_id': l.farmer_id,
        'farmer_name': l.farmer.full_name, 'loan_date': _date(l.loan_date),
        'due_date': _date(l.due_date), 'amount': _money(l.amount),
        'total_repaid': _money(l.total_repaid),
        'outstanding_balance': _money(l.outstanding_balance), 'status': l.status,
        'description': l.description,
    } for l in Loan.objects.select_related('farmer').all()]
    repayments = [{
        'id': r.id, 'code': r.code, 'loan_id': r.loan_id,
        'farmer_name': r.loan.farmer.full_name, 'type': r.repayment_type,
        'payment_date': _date(r.payment_date), 'amount': _money(r.amount),
        'quantity_kg': _money(r.quantity_kg), 'price_per_kg': _money(r.price_per_kg),
        'method': r.payment_method,
    } for r in Repayment.objects.select_related('loan__farmer').all()]
    sales = [{
        'id': s.id, 'code': s.code, 'customer_name': s.display_customer,
        'sale_date': _date(s.sale_date), 'quantity_kg': _money(s.quantity_kg),
        'price_per_kg': _money(s.price_per_kg), 'total_amount': _money(s.total_amount),
        'amount_paid': _money(s.amount_paid), 'payment_status': s.payment_status,
    } for s in Sale.objects.all()]
    trucks = [{
        'id': t.id, 'code': t.code, 'date': _date(t.date),
        'truck_number': t.truck_number, 'farm_name': t.farm_name,
        'total_kg': _money(t.total_kg), 'total_buying': _money(t.total_buying),
        'total_selling': _money(t.total_selling), 'profit': _money(t.profit),
        'amount_received': _money(t.amount_received),
        'remaining_balance': _money(t.remaining_balance),
    } for t in TruckLoad.objects.all()]
    truck_payments = [{
        'id': p.id, 'code': p.code, 'truck_id': p.truck_id,
        'truck_number': p.truck.truck_number, 'payment_date': _date(p.payment_date),
        'method': p.payment_method, 'amount': _money(p.amount),
    } for p in TruckPayment.objects.select_related('truck').all()]
    return JsonResponse({
        'service': 'fresh-orange', 'synced_at': timezone.now().isoformat(),
        'today': today.isoformat(),
        'today_truck_received': _money(
            sum((p.amount for p in TruckPayment.objects.filter(payment_date=today)), Decimal('0'))),
        'farmers': farmers, 'loans': loans, 'repayments': repayments,
        'sales': sales, 'trucks': trucks, 'truck_payments': truck_payments,
    })


def _body(request):
    try:
        return json.loads(request.body or b'{}')
    except json.JSONDecodeError:
        return None


def _decimal(data, field, required=True):
    raw = data.get(field)
    if raw in (None, ''):
        if required:
            raise ValueError(f'{field} is required')
        return None
    try:
        return Decimal(str(raw))
    except InvalidOperation:
        raise ValueError(f'{field} must be a number')


def _marker(external_id):
    return f'[dashboard:{external_id}]' if external_id else ''


@sync_api
def sync_push(request):
    """Create records entered on the dashboard. Idempotent per external_id."""
    if request.method != 'POST':
        return JsonResponse({'error': 'POST required'}, status=405)
    data = _body(request)
    if data is None:
        return JsonResponse({'error': 'invalid JSON'}, status=400)
    kind = data.get('kind')
    external_id = str(data.get('external_id') or '')
    marker = _marker(external_id)
    try:
        with transaction.atomic():
            if kind == 'farmer':
                existing = Farmer.objects.filter(notes__contains=marker).first() if marker else None
                if existing:
                    return JsonResponse({'id': existing.id, 'code': existing.code, 'duplicate': True})
                farmer = Farmer.objects.create(
                    full_name=str(data.get('full_name') or '').strip()[:150],
                    phone=str(data.get('phone') or '')[:30],
                    address=str(data.get('address') or '')[:255],
                    notes=marker)
                if not farmer.full_name:
                    raise ValueError('full_name is required')
                return JsonResponse({'id': farmer.id, 'code': farmer.code}, status=201)
            if kind == 'loan':
                existing = Loan.objects.filter(description__contains=marker).first() if marker else None
                if existing:
                    return JsonResponse({'id': existing.id, 'code': existing.code, 'duplicate': True})
                farmer = Farmer.objects.get(pk=data.get('farmer_id'))
                loan = Loan.objects.create(
                    farmer=farmer, amount=_decimal(data, 'amount'),
                    loan_date=data.get('loan_date') or timezone.localdate(),
                    due_date=data.get('due_date') or None,
                    description=marker)
                return JsonResponse({'id': loan.id, 'code': loan.code}, status=201)
            if kind == 'repayment':
                existing = Repayment.objects.filter(notes__contains=marker).first() if marker else None
                if existing:
                    return JsonResponse({'id': existing.id, 'code': existing.code, 'duplicate': True})
                loan = Loan.objects.get(pk=data.get('loan_id'))
                rtype = data.get('type') or 'cash'
                if rtype == 'orange':
                    qty = _decimal(data, 'quantity_kg')
                    price = _decimal(data, 'price_per_kg')
                    amount = qty * price
                else:
                    qty = price = None
                    amount = _decimal(data, 'amount')
                if amount > loan.outstanding_balance:
                    return JsonResponse(
                        {'error': 'repayment exceeds outstanding balance',
                         'outstanding_balance': _money(loan.outstanding_balance)}, status=400)
                repayment = Repayment.objects.create(
                    loan=loan, repayment_type=rtype, amount=amount,
                    quantity_kg=qty, price_per_kg=price,
                    payment_date=data.get('payment_date') or timezone.localdate(),
                    payment_method='oranges' if rtype == 'orange' else (data.get('method') or 'cash'),
                    notes=marker)
                return JsonResponse({'id': repayment.id, 'code': repayment.code}, status=201)
            if kind == 'sale':
                existing = Sale.objects.filter(notes__contains=marker).first() if marker else None
                if existing:
                    return JsonResponse({'id': existing.id, 'code': existing.code, 'duplicate': True})
                sale = Sale.objects.create(
                    customer_name=str(data.get('customer_name') or '')[:150],
                    sale_date=data.get('sale_date') or timezone.localdate(),
                    quantity_kg=_decimal(data, 'quantity_kg'),
                    price_per_kg=_decimal(data, 'price_per_kg'),
                    amount_paid=_decimal(data, 'amount_paid', required=False) or Decimal('0'),
                    payment_status=data.get('payment_status') or 'paid',
                    notes=marker)
                return JsonResponse({'id': sale.id, 'code': sale.code}, status=201)
            return JsonResponse({'error': f'unknown kind: {kind}'}, status=400)
    except Farmer.DoesNotExist:
        return JsonResponse({'error': 'farmer not found'}, status=404)
    except Loan.DoesNotExist:
        return JsonResponse({'error': 'loan not found'}, status=404)
    except ValueError as exc:
        return JsonResponse({'error': str(exc)}, status=400)
