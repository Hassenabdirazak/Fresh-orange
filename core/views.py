import csv, json
from datetime import date, timedelta
from decimal import Decimal
from functools import wraps
from io import BytesIO

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, Q, Sum
from django.db.models.functions import TruncMonth
from django.http import HttpResponse, HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone

from .forms import (CustomerForm, EmployeeForm, ExpenseForm, FarmerForm, IncomeForm,
                    InventoryForm, LoanForm, RepaymentForm, SaleForm, SettingsForm,
                    TruckLoadForm, TruckPaymentForm)
from .models import (ActivityLog, Customer, EmployeeProfile, Expense, Farmer, Income,
                     InventoryMovement, Loan, Repayment, Sale, SystemSetting,
                     TruckLoad, TruckPayment,
                     current_stock_kg, log_activity, user_can, user_is_admin)

User = get_user_model()
ZERO = Decimal('0.00')

def module_required(module):
    def decorator(view):
        @wraps(view)
        @login_required
        def wrapper(request, *args, **kwargs):
            if not user_can(request.user, module):
                return HttpResponseForbidden('You do not have permission to access this module. Ask the administrator.')
            return view(request, *args, **kwargs)
        return wrapper
    return decorator

def admin_required(view):
    @wraps(view)
    @login_required
    def wrapper(request, *args, **kwargs):
        if not user_is_admin(request.user):
            return HttpResponseForbidden('Administrator access required.')
        return view(request, *args, **kwargs)
    return wrapper

def money(qs, field='amount'):
    return qs.aggregate(v=Sum(field))['v'] or ZERO

def healthz(request):
    """Unauthenticated liveness check for the hosting provider.

    Deliberately returns no business data; it only confirms the web
    process is up so Render can route traffic to it.
    """
    return JsonResponse({'status': 'ok', 'service': 'fresh-orange'})

# ---------------------------------------------------------------- dashboard
@login_required
def dashboard(request):
    today = timezone.localdate()
    can_finance = user_can(request.user, 'finance') or user_is_admin(request.user)
    can_sales = user_can(request.user, 'sales') or can_finance
    can_credit = user_can(request.user, 'loans') or user_can(request.user, 'repayments') or user_is_admin(request.user)
    can_trucks = user_can(request.user, 'trucks') or user_can(request.user, 'truck_payments')
    total_lent = money(Loan.objects.all())
    total_repaid = money(Repayment.objects.all())
    total_sales = money(Sale.objects.all(), 'total_amount')
    total_expenses = money(Expense.objects.all())
    other_income = money(Income.objects.all())
    cards = []
    if user_can(request.user, 'farmers'):
        cards.append(('Total Farmers', Farmer.objects.count(), 'bi-people', 'count'))
    if can_credit:
        cards += [
            ('Total Money Lent', total_lent, 'bi-cash-coin', 'money'),
            ('Outstanding Farmer Debts', total_lent - total_repaid, 'bi-exclamation-circle', 'money'),
            ('Total Repaid Amount', total_repaid, 'bi-check-circle', 'money'),
            ('Orange Repayments (value)', money(Repayment.objects.filter(repayment_type='orange')), 'bi-basket', 'money'),
        ]
    if user_can(request.user, 'inventory') or can_sales:
        cards.append(('Current Orange Stock (kg)', current_stock_kg(), 'bi-box-seam', 'kg'))
    if can_sales:
        cards.append(('Total Sales', total_sales, 'bi-cart-check', 'money'))
    if can_trucks:
        trucks = list(TruckLoad.objects.all())
        cards.append(('Lacagaha Maanta La Helay',
                      money(TruckPayment.objects.filter(payment_date=today)), 'bi-cash-stack', 'money'))
        cards.append(("Faa'iidada Gawaadhida (Erer–Addis)",
                      sum((t.profit for t in trucks if t.profit is not None), ZERO), 'bi-truck', 'money'))
        cards.append(('Lacagta Gawaadhida ee Maqan',
                      sum((t.remaining_balance for t in trucks if t.remaining_balance is not None), ZERO),
                      'bi-hourglass-split', 'money'))
    if can_finance:
        cards += [('Total Business Expenses', total_expenses, 'bi-receipt', 'money'),
                  ('Total Business Income', total_sales + other_income, 'bi-graph-up-arrow', 'money')]
    if user_is_admin(request.user):
        cards.append(('Active Employees', EmployeeProfile.objects.filter(is_active_employee=True, user__is_active=True).count(), 'bi-person-badge', 'count'))

    # Last 6 months charts
    start = (today.replace(day=1) - timedelta(days=150)).replace(day=1)
    months, labels = [], []
    cursor = start
    while cursor <= today.replace(day=1):
        months.append(cursor); labels.append(cursor.strftime('%b %Y'))
        cursor = (cursor.replace(day=28) + timedelta(days=4)).replace(day=1)
    def monthly(qs, date_field, field='amount'):
        rows = {r['m'].date() if hasattr(r['m'], 'date') else r['m']: r['v'] or ZERO
                for r in qs.filter(**{f'{date_field}__gte': start}).annotate(m=TruncMonth(date_field)).values('m').annotate(v=Sum(field))}
        return [float(rows.get(m, ZERO)) for m in months]
    income_series = [a + b for a, b in zip(monthly(Sale.objects.all(), 'sale_date', 'total_amount'),
                                           monthly(Income.objects.all(), 'income_date'))]
    chart = {
        'labels': labels,
        'income': income_series if can_finance else [],
        'expenses': monthly(Expense.objects.all(), 'expense_date') if can_finance else [],
        'loans': monthly(Loan.objects.all(), 'loan_date') if can_credit else [],
        'repayments': monthly(Repayment.objects.all(), 'payment_date') if can_credit else [],
    }
    outstanding = [f for f in Farmer.objects.filter(is_active=True) if f.outstanding_debt > 0]
    outstanding.sort(key=lambda f: f.outstanding_debt, reverse=True)
    context = {
        'cards': cards, 'chart_json': json.dumps(chart), 'can_finance': can_finance, 'can_credit': can_credit,
        'recent_loans': Loan.objects.select_related('farmer')[:6] if can_credit else [],
        'recent_repayments': Repayment.objects.select_related('loan__farmer')[:6] if can_credit else [],
        'recent_sales': Sale.objects.all()[:6] if can_sales else [],
        'recent_expenses': Expense.objects.all()[:6] if can_finance else [],
        'outstanding_farmers': outstanding[:8] if can_credit else [],
        'recent_activity': ActivityLog.objects.all()[:8] if user_is_admin(request.user) else [],
        'today_sales': money(Sale.objects.filter(sale_date=today), 'total_amount') if can_sales else None,
        'month_expenses': money(Expense.objects.filter(expense_date__year=today.year, expense_date__month=today.month)) if can_finance else None,
    }
    return render(request, 'core/dashboard.html', context)

# ---------------------------------------------------------------- generic CRUD
MODULES = {
    'farmers': dict(model=Farmer, form=FarmerForm, title='Farmers', icon='bi-people',
                    columns=[('ID', 'code'), ('Name', 'full_name'), ('Phone', 'phone'), ('Address / Village', 'address'),
                             ('Outstanding debt', 'outstanding_debt'), ('Status', 'status')],
                    search=['full_name', 'phone', 'code', 'address'], detail=True),
    'loans': dict(model=Loan, form=LoanForm, title='Farmer Loans', icon='bi-cash-coin',
                  columns=[('Loan ID', 'code'), ('Farmer', 'farmer'), ('Date', 'loan_date'), ('Amount', 'amount'),
                           ('Repaid', 'total_repaid'), ('Outstanding', 'outstanding_balance'), ('Status', 'status'), ('Recorded by', 'recorded_by')],
                  search=['code', 'farmer__full_name', 'farmer__phone', 'description'], detail=True,
                  filters={'status': ['Pending', 'Partially Paid', 'Paid'], 'loan_type': [c[0] for c in Loan.LOAN_TYPES]}),
    'repayments': dict(model=Repayment, form=RepaymentForm, title='Repayments', icon='bi-arrow-return-left',
                       columns=[('ID', 'code'), ('Farmer', 'farmer'), ('Loan', 'loan'), ('Type', 'get_repayment_type_display'),
                                ('Date', 'payment_date'), ('Qty (kg)', 'quantity_kg'), ('Value / Amount', 'amount'), ('Method', 'get_payment_method_display')],
                       search=['code', 'loan__farmer__full_name', 'loan__code', 'notes'],
                       filters={'repayment_type': ['cash', 'orange']}),
    'customers': dict(model=Customer, form=CustomerForm, title='Customers', icon='bi-person-lines-fill',
                      columns=[('Name', 'name'), ('Phone', 'phone'), ('Address', 'address')],
                      search=['name', 'phone', 'address'], module='sales'),
    'sales': dict(model=Sale, form=SaleForm, title='Orange Sales', icon='bi-cart-check',
                  columns=[('Sale ID', 'code'), ('Customer', 'display_customer'), ('Date', 'sale_date'), ('Qty (kg)', 'quantity_kg'),
                           ('Price/kg', 'price_per_kg'), ('Total', 'total_amount'), ('Paid', 'amount_paid'),
                           ('Status', 'get_payment_status_display'), ('By', 'recorded_by')],
                  search=['code', 'customer_name', 'customer_phone', 'customer__name'],
                  filters={'payment_status': ['paid', 'partial', 'unpaid']}),
    'trucks': dict(model=TruckLoad, form=TruckLoadForm,
                   title='Diiwaanka Gawaadhida Liinta (Erer - Addis Ababa)', icon='bi-truck',
                   columns=[('Taariikh', 'date'), ('Gaadhi No.', 'truck_number'), ('Beerta', 'farm_name'),
                            ('Targada / Darawal', 'plate_driver'), ('Caadi (kg)', 'regular_kg'),
                            ('Yaryar (kg)', 'small_kg'), ('Iibsi: caadi', 'buying_regular_price'),
                            ('Iibsi: yaryar', 'buying_small_price'), ('Wadarta iibsiga', 'total_buying'),
                            ('Iib: caadi', 'selling_regular_price'), ('Iib: yaryar', 'selling_small_price'),
                            ('Wadarta iibka', 'total_selling'), ("Faa'iido", 'profit'),
                            ('Lacagta la helay', 'amount_received'), ('Haraaga maqan', 'remaining_balance'),
                            ('Xaaladda', 'payment_status')],
                   search=['truck_number', 'farm_name', 'plate_number', 'driver_name', 'code'], module='trucks'),
    'truck-payments': dict(model=TruckPayment, form=TruckPaymentForm,
                           title='Lacagaha La Helay (qayb qayb)', icon='bi-cash-stack',
                           columns=[('Taariikh', 'payment_date'), ('Gaadhi No.', 'truck_number'),
                                    ('Habka lacagta', 'get_payment_method_display'),
                                    ('Lacagta la helay', 'amount'), ('Haraaga maqan', 'remaining_after'),
                                    ('Qofka qoray', 'recorded_by_display'), ('Faallo', 'notes')],
                           search=['truck__truck_number', 'truck__farm_name', 'notes', 'code'], module='truck_payments',
                           filters={'payment_method': [c[0] for c in TruckPayment.METHODS]}),
    'inventory': dict(model=InventoryMovement, form=InventoryForm, title='Inventory & Orange Purchases', icon='bi-box-seam',
                      columns=[('Date', 'movement_date'), ('Type', 'get_movement_type_display'), ('Direction', 'direction'),
                               ('Qty (kg)', 'quantity_kg'), ('Price/kg', 'unit_price'), ('Farmer / Supplier', 'farmer'),
                               ('Notes', 'notes')],
                      search=['supplier_name', 'farmer__full_name', 'notes'],
                      filters={'movement_type': [c[0] for c in InventoryMovement.TYPES], 'direction': ['in', 'out']}),
    'expenses': dict(model=Expense, form=ExpenseForm, title='Business Expenses', icon='bi-receipt',
                     columns=[('ID', 'code'), ('Category', 'get_category_display'), ('Amount', 'amount'),
                              ('Date', 'expense_date'), ('Description', 'description'), ('Recorded by', 'recorded_by')],
                     search=['code', 'description', 'category'], module='finance',
                     filters={'category': [c[0] for c in Expense.CATEGORIES]}),
    'income': dict(model=Income, form=IncomeForm, title='Other Business Income', icon='bi-graph-up-arrow',
                   columns=[('ID', 'code'), ('Category', 'get_category_display'), ('Amount', 'amount'),
                            ('Date', 'income_date'), ('Description', 'description'), ('Recorded by', 'recorded_by')],
                   search=['code', 'description', 'category'], module='finance',
                   filters={'category': [c[0] for c in Income.CATEGORIES]}),
}
DATE_FIELDS = {'loans': 'loan_date', 'repayments': 'payment_date', 'sales': 'sale_date',
               'inventory': 'movement_date', 'expenses': 'expense_date', 'income': 'income_date',
               'farmers': 'registration_date', 'trucks': 'date', 'truck-payments': 'payment_date'}

def _module_or_404(module):
    return MODULES.get(module)

def _check(request, module, cfg):
    return user_can(request.user, cfg.get('module', module))

@login_required
def module_list(request, module):
    cfg = _module_or_404(module)
    if not cfg: return HttpResponseForbidden('Unknown module.')
    if not _check(request, module, cfg):
        return HttpResponseForbidden('You do not have permission to access this module.')
    qs = cfg['model'].objects.all()
    # select_related where useful
    if module == 'loans': qs = qs.select_related('farmer', 'recorded_by')
    if module == 'repayments': qs = qs.select_related('loan__farmer', 'received_by')
    if module == 'trucks': qs = qs.select_related('recorded_by').prefetch_related('payments')
    if module == 'truck-payments': qs = qs.select_related('truck', 'recorded_by')
    q = request.GET.get('q', '').strip()
    if q:
        cond = Q()
        for f in cfg.get('search', []): cond |= Q(**{f'{f}__icontains': q})
        qs = qs.filter(cond)
    date_field = DATE_FIELDS.get(module)
    if date_field:
        if request.GET.get('date_from'): qs = qs.filter(**{f'{date_field}__gte': request.GET['date_from']})
        if request.GET.get('date_to'): qs = qs.filter(**{f'{date_field}__lte': request.GET['date_to']})
    farmer_id = request.GET.get('farmer')
    if farmer_id:
        if module == 'loans': qs = qs.filter(farmer_id=farmer_id)
        elif module == 'repayments': qs = qs.filter(loan__farmer_id=farmer_id)
        elif module == 'inventory': qs = qs.filter(farmer_id=farmer_id)
    active_filters = {}
    for field, options in cfg.get('filters', {}).items():
        value = request.GET.get(field, '')
        active_filters[field] = value
        if value and field != 'status':
            qs = qs.filter(**{field: value})
    items = list(qs)
    if module == 'loans' and active_filters.get('status'):
        items = [i for i in items if i.status == active_filters['status']]
    # Summary strip
    summary = None
    if module == 'loans': summary = [('Total lent (filtered)', sum((i.amount for i in items), ZERO)),
                                    ('Outstanding (filtered)', sum((i.outstanding_balance for i in items), ZERO))]
    elif module == 'repayments': summary = [('Total repaid (filtered)', sum((i.amount or ZERO for i in items), ZERO))]
    elif module == 'sales': summary = [('Total sales (filtered)', sum((i.total_amount or ZERO for i in items), ZERO)),
                                       ('Quantity sold (kg)', sum((i.quantity_kg for i in items), Decimal('0')))]
    elif module in ('expenses', 'income'): summary = [('Total (filtered)', sum((i.amount for i in items), ZERO))]
    elif module == 'trucks': summary = [
        ('Wadarta iibsiga', sum((i.total_buying for i in items), ZERO)),
        ('Wadarta iibka', sum((i.total_selling for i in items if i.has_selling_price), ZERO)),
        ("Wadarta faa'iidada", sum((i.profit for i in items if i.profit is not None), ZERO)),
        ('Lacagta la helay', sum((i.amount_received for i in items), ZERO)),
        ('Haraaga maqan', sum((i.remaining_balance for i in items if i.remaining_balance is not None), ZERO)),
        ('Wadarta kg', sum((i.total_kg for i in items), Decimal('0')))]
    elif module == 'truck-payments': summary = [
        ('Lacagaha maanta la helay', money(TruckPayment.objects.filter(payment_date=timezone.localdate()))),
        ('Wadarta lacagta la helay (shaandhada)', sum((i.amount for i in items), ZERO))]
    elif module == 'inventory': summary = [('Current stock (kg)', current_stock_kg())]
    elif module == 'farmers': summary = [('Farmers shown', len(items)),
                                         ('Total outstanding debt', sum((i.outstanding_debt for i in items), ZERO))]
    paginator = Paginator(items, 20)
    page = paginator.get_page(request.GET.get('page'))
    rows = []
    for obj in page:
        cells = []
        for label, attr in cfg['columns']:
            val = getattr(obj, attr, '')
            if callable(val): val = val()
            cells.append(val)
        rows.append((obj, cells))
    return render(request, 'core/module_list.html', {
        'module': module, 'cfg': cfg, 'page': page, 'rows': rows, 'q': q,
        'farmers': Farmer.objects.all() if module in ('loans', 'repayments', 'inventory') else [],
        'active_filters': active_filters, 'summary': summary,
        'date_from': request.GET.get('date_from', ''), 'date_to': request.GET.get('date_to', ''),
        'farmer_id': farmer_id or '', 'is_admin_user': user_is_admin(request.user)})

@login_required
def module_form(request, module, pk=None):
    cfg = _module_or_404(module)
    if not cfg or not _check(request, module, cfg):
        return HttpResponseForbidden('You do not have permission to access this module.')
    obj = get_object_or_404(cfg['model'], pk=pk) if pk else None
    # Financial records: editing is admin-only (employees create new entries).
    if obj is not None and module in ('loans', 'repayments', 'sales', 'expenses', 'income', 'inventory',
                                      'trucks', 'truck-payments') \
            and not user_is_admin(request.user):
        return HttpResponseForbidden('Only an administrator can edit financial records. Record a new entry or ask the admin.')
    if request.method == 'POST':
        form = cfg['form'](request.POST, instance=obj)
        if form.is_valid():
            instance = form.save(commit=False)
            if hasattr(instance, 'recorded_by') and not instance.recorded_by_id:
                instance.recorded_by = request.user
            if hasattr(instance, 'received_by') and not instance.received_by_id:
                instance.received_by = request.user
            if hasattr(instance, 'created_by') and not instance.created_by_id:
                instance.created_by = request.user
            try:
                instance.save()
            except Exception as exc:
                form.add_error(None, str(exc))
            else:
                log_activity(request.user, f"{'Updated' if obj else 'Created'} {cfg['title'][:-1] if cfg['title'].endswith('s') else cfg['title']}",
                             module, instance, request)
                messages.success(request, f"{cfg['title']} record saved successfully.")
                if module == 'farmers' and not obj:
                    return redirect('farmer_detail', pk=instance.pk)
                return redirect('module_list', module=module)
    else:
        initial = {}
        if module == 'loans' and request.GET.get('farmer'): initial['farmer'] = request.GET['farmer']
        if module == 'repayments' and request.GET.get('loan'): initial['loan'] = request.GET['loan']
        if module == 'repayments' and request.GET.get('type'): initial['repayment_type'] = request.GET['type']
        if module == 'truck-payments' and request.GET.get('truck'): initial['truck'] = request.GET['truck']
        form = cfg['form'](instance=obj, initial=initial)
    return render(request, 'core/module_form.html',
                  {'module': module, 'cfg': cfg, 'form': form, 'obj': obj,
                   'title': f"{'Edit' if obj else 'Add'} — {cfg['title']}"})

@admin_required
def module_delete(request, module, pk):
    cfg = _module_or_404(module)
    if not cfg: return HttpResponseForbidden('Unknown module.')
    obj = get_object_or_404(cfg['model'], pk=pk)
    if request.method == 'POST':
        label = str(obj)
        try:
            obj.delete()
        except Exception as exc:
            messages.error(request, f'Cannot delete: {exc}')
            return redirect('module_list', module=module)
        log_activity(request.user, f"Deleted {module} record", module, label, request)
        messages.success(request, 'Record deleted. The deletion was written to the activity log.')
        return redirect('module_list', module=module)
    return render(request, 'core/confirm_delete.html', {'cfg': cfg, 'obj': obj, 'module': module})

@module_required('farmers')
def farmer_detail(request, pk):
    farmer = get_object_or_404(Farmer, pk=pk)
    return render(request, 'core/farmer_detail.html', {
        'farmer': farmer,
        'loans': farmer.loans.all(),
        'repayments': Repayment.objects.filter(loan__farmer=farmer).select_related('loan')})

@module_required('loans')
def loan_detail(request, pk):
    loan = get_object_or_404(Loan.objects.select_related('farmer'), pk=pk)
    return render(request, 'core/loan_detail.html', {'loan': loan, 'repayments': loan.repayments.all()})

# ---------------------------------------------------------------- employees / admin
@admin_required
def employee_list(request):
    users = User.objects.select_related('employee_profile').order_by('username')
    q = request.GET.get('q', '').strip()
    if q: users = users.filter(Q(username__icontains=q) | Q(first_name__icontains=q) | Q(last_name__icontains=q))
    return render(request, 'core/employees.html', {'users': users, 'q': q})

@admin_required
def employee_form(request, pk=None):
    user = get_object_or_404(User, pk=pk) if pk else None
    if request.method == 'POST':
        form = EmployeeForm(request.POST, instance=user)
        if form.is_valid():
            saved = form.save()
            log_activity(request.user, f"{'Updated' if user else 'Created'} employee account", 'employees', saved.username, request)
            messages.success(request, 'Employee account saved.')
            return redirect('employee_list')
    else:
        initial = {}
        if user:
            p = getattr(user, 'employee_profile', None)
            initial = dict(username=user.username, first_name=user.first_name, last_name=user.last_name,
                           email=user.email, is_active=user.is_active,
                           role=getattr(p, 'role', 'employee'), phone=getattr(p, 'phone', ''),
                           **{f: getattr(p, f, False) for f in
                              ['can_manage_farmers','can_manage_loans','can_manage_repayments','can_manage_sales',
                               'can_manage_trucks','can_manage_truck_payments','can_manage_inventory','can_manage_finance','can_view_reports']})
        else:
            initial = dict(role='employee', can_manage_farmers=True, can_manage_loans=True, can_manage_repayments=True)
        form = EmployeeForm(instance=user, initial=initial)
    return render(request, 'core/employee_form.html', {'form': form, 'employee': user})

@admin_required
def activity_logs(request):
    logs = ActivityLog.objects.select_related('user')
    q = request.GET.get('q', '').strip()
    if q: logs = logs.filter(Q(username__icontains=q) | Q(action__icontains=q) | Q(module__icontains=q) | Q(object_repr__icontains=q))
    if request.GET.get('date_from'): logs = logs.filter(created_at__date__gte=request.GET['date_from'])
    if request.GET.get('date_to'): logs = logs.filter(created_at__date__lte=request.GET['date_to'])
    page = Paginator(logs, 30).get_page(request.GET.get('page'))
    return render(request, 'core/activity.html', {'page': page, 'q': q,
                  'date_from': request.GET.get('date_from', ''), 'date_to': request.GET.get('date_to', '')})

@admin_required
def settings_view(request):
    setting = SystemSetting.get_solo()
    if request.method == 'POST':
        form = SettingsForm(request.POST, instance=setting)
        if form.is_valid():
            form.save()
            log_activity(request.user, 'Updated system settings', 'settings', setting.business_name, request)
            messages.success(request, 'Settings saved.')
            return redirect('settings')
    else:
        form = SettingsForm(instance=setting)
    return render(request, 'core/settings.html', {'form': form})

# ---------------------------------------------------------------- reports
REPORTS = {
    'farmer-loans': 'Farmer Loan Report',
    'outstanding-debt': 'Outstanding Debt Report',
    'farmer-repayments': 'Farmer Repayment Report',
    'cash-repayments': 'Cash Repayment Report',
    'orange-repayments': 'Orange Repayment Report',
    'sales': 'Sales Report',
    'inventory': 'Inventory Report',
    'expenses': 'Expense Report',
    'income': 'Income Report',
    'employee-activity': 'Employee Activity Report',
    'truck-loads': 'Diiwaanka Gawaadhida Liinta (Erer - Addis Ababa)',
    'truck-payments': 'Lacagaha La Helay (qayb qayb)',
}

def report_data(request, slug):
    date_from, date_to = request.GET.get('date_from'), request.GET.get('date_to')
    farmer_id = request.GET.get('farmer')
    def ranged(qs, field):
        if date_from: qs = qs.filter(**{f'{field}__gte': date_from})
        if date_to: qs = qs.filter(**{f'{field}__lte': date_to})
        return qs
    if slug == 'farmer-loans':
        qs = ranged(Loan.objects.select_related('farmer', 'recorded_by'), 'loan_date')
        if farmer_id: qs = qs.filter(farmer_id=farmer_id)
        headers = ['Loan ID', 'Farmer', 'Date', 'Type', 'Amount', 'Repaid', 'Outstanding', 'Status', 'Recorded by']
        rows = [[l.code, l.farmer.full_name, l.loan_date, l.get_loan_type_display(), l.amount, l.total_repaid,
                 l.outstanding_balance, l.status, str(l.recorded_by or '')] for l in qs]
    elif slug == 'outstanding-debt':
        farmers = Farmer.objects.all()
        if farmer_id: farmers = farmers.filter(pk=farmer_id)
        headers = ['Farmer ID', 'Farmer', 'Phone', 'Village', 'Total borrowed', 'Total repaid', 'Outstanding debt']
        rows = [[f.code, f.full_name, f.phone, f.address, f.total_borrowed, f.total_repaid, f.outstanding_debt]
                for f in farmers if f.outstanding_debt > 0]
    elif slug in ('farmer-repayments', 'cash-repayments', 'orange-repayments'):
        qs = ranged(Repayment.objects.select_related('loan__farmer', 'received_by'), 'payment_date')
        if slug == 'cash-repayments': qs = qs.filter(repayment_type='cash')
        if slug == 'orange-repayments': qs = qs.filter(repayment_type='orange')
        if farmer_id: qs = qs.filter(loan__farmer_id=farmer_id)
        headers = ['ID', 'Farmer', 'Loan', 'Type', 'Date', 'Qty (kg)', 'Price/kg', 'Value', 'Method', 'Received by']
        rows = [[r.code, r.loan.farmer.full_name, r.loan.code, r.get_repayment_type_display(), r.payment_date,
                 r.quantity_kg or '', r.price_per_kg or '', r.amount, r.get_payment_method_display(),
                 str(r.received_by or '')] for r in qs]
    elif slug == 'sales':
        qs = ranged(Sale.objects.all(), 'sale_date')
        headers = ['Sale ID', 'Customer', 'Phone', 'Date', 'Qty (kg)', 'Price/kg', 'Total', 'Paid', 'Balance', 'Status', 'By']
        rows = [[s.code, s.display_customer, s.customer_phone, s.sale_date, s.quantity_kg, s.price_per_kg,
                 s.total_amount, s.amount_paid, s.balance_due, s.get_payment_status_display(), str(s.recorded_by or '')] for s in qs]
    elif slug == 'inventory':
        qs = ranged(InventoryMovement.objects.select_related('farmer'), 'movement_date')
        if farmer_id: qs = qs.filter(farmer_id=farmer_id)
        headers = ['Date', 'Type', 'Direction', 'Qty (kg)', 'Price/kg', 'Value', 'Farmer/Supplier', 'Notes']
        rows = [[m.movement_date, m.get_movement_type_display(), m.direction, m.quantity_kg, m.unit_price or '',
                 m.total_value, (m.farmer.full_name if m.farmer else m.supplier_name), m.notes] for m in qs]
        rows.append(['', 'CURRENT STOCK', '', current_stock_kg(), '', '', '', ''])
    elif slug in ('expenses', 'income'):
        model, field = (Expense, 'expense_date') if slug == 'expenses' else (Income, 'income_date')
        qs = ranged(model.objects.all(), field)
        headers = ['ID', 'Category', 'Amount', 'Date', 'Description', 'Recorded by']
        rows = [[x.code, x.get_category_display(), x.amount, getattr(x, field), x.description, str(x.recorded_by or '')] for x in qs]
    elif slug == 'truck-loads':
        qs = ranged(TruckLoad.objects.select_related('recorded_by'), 'date')
        headers = ['Taariikh', 'Gaadhi No.', 'Beerta', 'Targada / Darawal', 'Caadi (kg)', 'Yaryar (kg)',
                   'Iibsi: caadi', 'Iibsi: yaryar', 'Wadarta iibsiga', 'Iib: caadi', 'Iib: yaryar',
                   'Wadarta iibka', "Faa'iido", 'Lacagta la helay', 'Haraaga maqan', 'Xaaladda']
        rows = [[t.date, t.truck_number, t.farm_name, t.plate_driver, t.regular_kg, t.small_kg,
                 t.buying_regular_price, t.buying_small_price, t.total_buying,
                 t.selling_regular_price or '', t.selling_small_price or '',
                 t.total_selling if t.has_selling_price else '', t.profit if t.profit is not None else '',
                 t.amount_received, t.remaining_balance if t.remaining_balance is not None else '',
                 t.payment_status] for t in qs]
        trucks = list(qs)
        rows.append(['', '', '', 'WADARTA', sum((t.regular_kg for t in trucks), Decimal('0')),
                     sum((t.small_kg for t in trucks), Decimal('0')), '', '',
                     sum((t.total_buying for t in trucks), ZERO), '', '',
                     sum((t.total_selling for t in trucks if t.has_selling_price), ZERO),
                     sum((t.profit for t in trucks if t.profit is not None), ZERO),
                     sum((t.amount_received for t in trucks), ZERO),
                     sum((t.remaining_balance for t in trucks if t.remaining_balance is not None), ZERO), ''])
    elif slug == 'truck-payments':
        qs = ranged(TruckPayment.objects.select_related('truck', 'recorded_by'), 'payment_date')
        headers = ['Taariikh', 'Gaadhi No.', 'Habka lacagta', 'Lacagta la helay',
                   'Haraaga maqan', 'Qofka qoray', 'Faallo']
        rows = [[p.payment_date, p.truck_number, p.get_payment_method_display(), p.amount,
                 p.remaining_after if p.remaining_after is not None else '',
                 p.recorded_by_display, p.notes] for p in qs]
        rows.append(['', '', 'WADARTA', sum((p.amount for p in qs), ZERO), '', '', ''])
    elif slug == 'employee-activity':
        qs = ActivityLog.objects.all()
        if date_from: qs = qs.filter(created_at__date__gte=date_from)
        if date_to: qs = qs.filter(created_at__date__lte=date_to)
        headers = ['Date & time', 'User', 'Action', 'Module', 'Record']
        rows = [[a.created_at.strftime('%Y-%m-%d %H:%M'), a.username, a.action, a.module, a.object_repr] for a in qs[:1000]]
    else:
        headers, rows = [], []
    return headers, rows

@module_required('reports')
def reports_index(request):
    return render(request, 'core/reports.html', {'reports': REPORTS})

@module_required('reports')
def report_detail(request, slug):
    if slug not in REPORTS: return HttpResponseForbidden('Unknown report.')
    headers, rows = report_data(request, slug)
    export = request.GET.get('export')
    title = REPORTS[slug]
    if export == 'csv':
        response = HttpResponse(content_type='text/csv')
        response['Content-Disposition'] = f'attachment; filename="{slug}.csv"'
        writer = csv.writer(response); writer.writerow([title]); writer.writerow(headers); writer.writerows(rows)
        return response
    if export == 'xlsx':
        from openpyxl import Workbook
        wb = Workbook(); ws = wb.active; ws.title = title[:31]
        ws.append([title]); ws.append(headers)
        for row in rows: ws.append([str(c) if isinstance(c, (date,)) else c for c in row])
        for col in ws.columns:
            ws.column_dimensions[col[0].column_letter].width = min(38, max(12, max(len(str(c.value or '')) for c in col) + 2))
        buffer = BytesIO(); wb.save(buffer)
        response = HttpResponse(buffer.getvalue(), content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
        response['Content-Disposition'] = f'attachment; filename="{slug}.xlsx"'
        return response
    if export == 'pdf':
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4, landscape
        from reportlab.lib.units import mm
        from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
        from reportlab.lib.styles import getSampleStyleSheet
        buffer = BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=landscape(A4), leftMargin=12*mm, rightMargin=12*mm, topMargin=12*mm, bottomMargin=12*mm)
        styles = getSampleStyleSheet()
        data = [[str(c) for c in headers]] + [[str(c) for c in row] for row in rows]
        table = Table(data, repeatRows=1)
        table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#F58220')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('GRID', (0, 0), (-1, -1), 0.4, colors.HexColor('#dddddd')),
            ('FONTSIZE', (0, 0), (-1, -1), 7.5), ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#fff4e8')]),
        ]))
        setting = SystemSetting.get_solo()
        doc.build([Paragraph(f'FRESH ORANGE — {title}', styles['Title']),
                   Paragraph(f'{setting.address} · Tel: {setting.phone}', styles['Normal']),
                   Paragraph(f"Generated {timezone.localtime():%Y-%m-%d %H:%M}", styles['Normal']), Spacer(1, 6), table])
        response = HttpResponse(buffer.getvalue(), content_type='application/pdf')
        response['Content-Disposition'] = f'attachment; filename="{slug}.pdf"'
        return response
    return render(request, 'core/report_detail.html', {
        'slug': slug, 'title': title, 'headers': headers, 'rows': rows,
        'farmers': Farmer.objects.all(),
        'date_from': request.GET.get('date_from', ''), 'date_to': request.GET.get('date_to', ''),
        'farmer_id': request.GET.get('farmer', '')})
