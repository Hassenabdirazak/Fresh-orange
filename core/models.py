from decimal import Decimal
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models import Sum
from django.utils import timezone

MONEY = dict(max_digits=14, decimal_places=2)
QTY = dict(max_digits=12, decimal_places=2)
ZERO = Decimal('0.00')

class TimeStamped(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    class Meta:
        abstract = True

class EmployeeProfile(TimeStamped):
    ROLE_CHOICES = [('admin', 'Admin'), ('employee', 'Employee')]
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='employee_profile')
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='employee')
    phone = models.CharField(max_length=30, blank=True)
    is_active_employee = models.BooleanField(default=True)
    can_manage_farmers = models.BooleanField(default=True)
    can_manage_loans = models.BooleanField(default=True)
    can_manage_repayments = models.BooleanField(default=True)
    can_manage_sales = models.BooleanField(default=False)
    can_manage_trucks = models.BooleanField(default=False)          # Gawaadhida Liinta
    can_manage_truck_payments = models.BooleanField(default=False)  # Lacagaha La Helay
    can_manage_inventory = models.BooleanField(default=False)
    can_manage_finance = models.BooleanField(default=False)   # expenses / income
    can_view_reports = models.BooleanField(default=False)
    def __str__(self): return f"{self.user.get_full_name() or self.user.username} ({self.get_role_display()})"
    @property
    def is_admin(self): return self.role == 'admin' or self.user.is_superuser

def user_is_admin(user):
    return bool(user and user.is_authenticated and (user.is_superuser or user.is_staff and getattr(getattr(user, 'employee_profile', None), 'role', '') == 'admin' or getattr(getattr(user, 'employee_profile', None), 'is_admin', False)))

def user_can(user, module):
    if not user or not user.is_authenticated:
        return False
    if user.is_superuser:
        return True
    profile = getattr(user, 'employee_profile', None)
    if not profile or not profile.is_active_employee or not user.is_active:
        return False
    if profile.role == 'admin':
        return True
    return bool(getattr(profile, f'can_manage_{module}', getattr(profile, f'can_view_{module}', False)))

class Farmer(TimeStamped):
    code = models.CharField(max_length=20, unique=True, blank=True, editable=False)
    full_name = models.CharField(max_length=150)
    phone = models.CharField(max_length=30, blank=True)
    address = models.CharField(max_length=255, blank=True, verbose_name='Address / Village')
    registration_date = models.DateField(default=timezone.localdate)
    notes = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='farmers_created')
    class Meta:
        ordering = ['full_name']
        indexes = [models.Index(fields=['full_name']), models.Index(fields=['phone']), models.Index(fields=['code'])]
    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if not self.code:
            self.code = f'FO-F-{self.pk:04d}'
            super().save(update_fields=['code'])
    def __str__(self): return f'{self.full_name} ({self.code or "new"})'
    @property
    def status(self): return 'Active' if self.is_active else 'Inactive'
    @property
    def total_borrowed(self): return self.loans.aggregate(v=Sum('amount'))['v'] or ZERO
    @property
    def total_repaid(self): return Repayment.objects.filter(loan__farmer=self).aggregate(v=Sum('amount'))['v'] or ZERO
    @property
    def total_cash_repaid(self): return Repayment.objects.filter(loan__farmer=self, repayment_type='cash').aggregate(v=Sum('amount'))['v'] or ZERO
    @property
    def total_orange_repaid_value(self): return Repayment.objects.filter(loan__farmer=self, repayment_type='orange').aggregate(v=Sum('amount'))['v'] or ZERO
    @property
    def outstanding_debt(self): return self.total_borrowed - self.total_repaid

class Loan(TimeStamped):
    LOAN_TYPES = [('advance', 'Advance before supply'), ('cash', 'Cash loan'), ('input', 'Input / other support'), ('other', 'Other')]
    code = models.CharField(max_length=20, unique=True, blank=True, editable=False)
    farmer = models.ForeignKey(Farmer, on_delete=models.PROTECT, related_name='loans')
    loan_date = models.DateField(default=timezone.localdate)
    due_date = models.DateField(null=True, blank=True, verbose_name='Due date / Taariikhda bixinta')
    amount = models.DecimalField(**MONEY)
    description = models.TextField(blank=True)
    loan_type = models.CharField(max_length=20, choices=LOAN_TYPES, default='advance')
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='loans_recorded')
    class Meta:
        ordering = ['-loan_date', '-id']
        constraints = [models.CheckConstraint(condition=models.Q(amount__gt=0), name='loan_amount_positive')]
        indexes = [models.Index(fields=['loan_date']), models.Index(fields=['farmer', 'loan_date'])]
    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if not self.code:
            self.code = f'FO-L-{self.pk:04d}'
            super().save(update_fields=['code'])
    def __str__(self): return f'{self.code or "Loan"} — {self.farmer.full_name} — {self.amount}'
    @property
    def total_repaid(self): return self.repayments.aggregate(v=Sum('amount'))['v'] or ZERO
    @property
    def outstanding_balance(self): return self.amount - self.total_repaid
    @property
    def status(self):
        repaid = self.total_repaid
        if repaid <= 0: return 'Pending'
        if repaid < self.amount: return 'Partially Paid'
        return 'Paid'
    def clean(self):
        if self.amount is not None and self.amount <= 0:
            raise ValidationError({'amount': 'Loan amount must be greater than zero.'})
        if self.pk and self.amount is not None and self.amount < self.total_repaid:
            raise ValidationError({'amount': 'Loan amount cannot be reduced below the amount already repaid.'})

class Repayment(TimeStamped):
    TYPES = [('cash', 'Cash repayment'), ('orange', 'Orange repayment')]
    METHODS = [('cash', 'Cash'), ('bank', 'Bank transfer'), ('mobile', 'Mobile money'), ('oranges', 'Fresh oranges'), ('other', 'Other')]
    code = models.CharField(max_length=20, unique=True, blank=True, editable=False)
    loan = models.ForeignKey(Loan, on_delete=models.PROTECT, related_name='repayments')
    repayment_type = models.CharField(max_length=10, choices=TYPES, default='cash')
    payment_date = models.DateField(default=timezone.localdate, verbose_name='Payment / Delivery date')
    amount = models.DecimalField(**MONEY, blank=True, null=True, help_text='For cash. Orange value is calculated automatically.')
    quantity_kg = models.DecimalField(**QTY, blank=True, null=True, verbose_name='Orange quantity (kg)')
    price_per_kg = models.DecimalField(**MONEY, blank=True, null=True)
    payment_method = models.CharField(max_length=20, choices=METHODS, default='cash')
    received_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='repayments_received')
    notes = models.TextField(blank=True)
    class Meta:
        ordering = ['-payment_date', '-id']
        constraints = [models.CheckConstraint(condition=models.Q(amount__gt=0), name='repayment_amount_positive')]
        indexes = [models.Index(fields=['payment_date']), models.Index(fields=['repayment_type'])]
    def __str__(self): return f'{self.code or "Repayment"} — {self.loan.farmer.full_name} — {self.amount}'
    @property
    def farmer(self): return self.loan.farmer
    def clean(self):
        if self.repayment_type == 'orange':
            if not self.quantity_kg or self.quantity_kg <= 0:
                raise ValidationError({'quantity_kg': 'Enter the orange quantity in kg.'})
            if not self.price_per_kg or self.price_per_kg <= 0:
                raise ValidationError({'price_per_kg': 'Enter the price per kg.'})
            self.amount = (self.quantity_kg * self.price_per_kg).quantize(Decimal('0.01'))
            self.payment_method = 'oranges'
        else:
            self.quantity_kg = None; self.price_per_kg = None
            if not self.amount or self.amount <= 0:
                raise ValidationError({'amount': 'Enter a cash amount greater than zero.'})
        if self.loan_id and self.amount:
            others = self.loan.repayments.exclude(pk=self.pk).aggregate(v=Sum('amount'))['v'] or ZERO
            outstanding = self.loan.amount - others
            if self.amount > outstanding:
                raise ValidationError({'amount': f'Repayment exceeds the outstanding balance ({outstanding}). An authorized adjustment is required for any excess.'})
    def save(self, *args, **kwargs):
        self.full_clean()
        with transaction.atomic():
            super().save(*args, **kwargs)
            if not self.code:
                self.code = f'FO-R-{self.pk:04d}'
                super().save(update_fields=['code'])
            # Keep inventory in sync for orange repayments.
            if self.repayment_type == 'orange':
                InventoryMovement.objects.update_or_create(
                    repayment=self,
                    defaults=dict(movement_type='orange_repayment', direction='in', quantity_kg=self.quantity_kg,
                                  movement_date=self.payment_date, farmer=self.loan.farmer,
                                  unit_price=self.price_per_kg, recorded_by=self.received_by,
                                  notes=f'Orange repayment {self.code} for loan {self.loan.code}'))
            else:
                InventoryMovement.objects.filter(repayment=self).delete()

class Customer(TimeStamped):
    name = models.CharField(max_length=150)
    phone = models.CharField(max_length=30, blank=True)
    address = models.CharField(max_length=255, blank=True)
    notes = models.TextField(blank=True)
    class Meta: ordering = ['name']
    def __str__(self): return self.name

class Sale(TimeStamped):
    PAYMENT_STATUS = [('paid', 'Paid'), ('partial', 'Partially paid'), ('unpaid', 'Unpaid')]
    METHODS = [('cash', 'Cash'), ('bank', 'Bank transfer'), ('mobile', 'Mobile money'), ('credit', 'Credit'), ('other', 'Other')]
    code = models.CharField(max_length=20, unique=True, blank=True, editable=False)
    customer = models.ForeignKey(Customer, null=True, blank=True, on_delete=models.SET_NULL, related_name='sales')
    customer_name = models.CharField(max_length=150, blank=True)
    customer_phone = models.CharField(max_length=30, blank=True)
    sale_date = models.DateField(default=timezone.localdate)
    quantity_kg = models.DecimalField(**QTY)
    price_per_kg = models.DecimalField(**MONEY)
    total_amount = models.DecimalField(**MONEY, blank=True, null=True, editable=False)
    amount_paid = models.DecimalField(**MONEY, default=ZERO)
    payment_status = models.CharField(max_length=10, choices=PAYMENT_STATUS, default='paid')
    payment_method = models.CharField(max_length=20, choices=METHODS, default='cash')
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='sales_recorded')
    notes = models.TextField(blank=True)
    class Meta:
        ordering = ['-sale_date', '-id']
        constraints = [models.CheckConstraint(condition=models.Q(quantity_kg__gt=0, price_per_kg__gt=0), name='sale_positive')]
    def __str__(self): return f'{self.code or "Sale"} — {self.display_customer} — {self.total_amount}'
    @property
    def display_customer(self): return self.customer.name if self.customer else (self.customer_name or 'Walk-in customer')
    @property
    def balance_due(self): return (self.total_amount or ZERO) - self.amount_paid
    def clean(self):
        if self.quantity_kg and self.price_per_kg:
            self.total_amount = (self.quantity_kg * self.price_per_kg).quantize(Decimal('0.01'))
        if self.amount_paid is not None and self.total_amount is not None and self.amount_paid > self.total_amount:
            raise ValidationError({'amount_paid': 'Amount paid cannot exceed the total sale amount.'})
        # Stock check (excluding this sale's existing movement when editing)
        if self.quantity_kg:
            available = current_stock_kg(exclude_sale_id=self.pk)
            if self.quantity_kg > available:
                raise ValidationError({'quantity_kg': f'Not enough stock. Available: {available} kg.'})
    def save(self, *args, **kwargs):
        if self.payment_status == 'paid' and self.quantity_kg and self.price_per_kg:
            self.amount_paid = (self.quantity_kg * self.price_per_kg).quantize(Decimal('0.01'))
        if self.payment_status == 'unpaid':
            self.amount_paid = ZERO
        self.full_clean()
        with transaction.atomic():
            super().save(*args, **kwargs)
            if not self.code:
                self.code = f'FO-S-{self.pk:04d}'
                super().save(update_fields=['code'])
            InventoryMovement.objects.update_or_create(
                sale=self,
                defaults=dict(movement_type='sale', direction='out', quantity_kg=self.quantity_kg,
                              movement_date=self.sale_date, unit_price=self.price_per_kg,
                              recorded_by=self.recorded_by, notes=f'Sale {self.code} to {self.display_customer}'))

class TruckLoad(TimeStamped):
    """One orange truck in the Erer - Addis Ababa register (Buugga Diiwaanka Liinta).

    Buying/selling columns are prices per kg. The system calculates:
      Wadarta iibsiga = (Caadi kg x iibsi caadi) + (Yaryar kg x iibsi yaryar)
      Wadarta iibka   = (Caadi kg x iib caadi)   + (Yaryar kg x iib yaryar)
      Faa'iido        = Wadarta iibka - Wadarta iibsiga
    Selling prices may be left blank until the truck is sold in Addis Ababa;
    profit and the money still owed only appear once they are entered.
    """
    code = models.CharField(max_length=20, unique=True, blank=True, editable=False)
    date = models.DateField(default=timezone.localdate, verbose_name='Taariikh')
    truck_number = models.CharField(max_length=50, verbose_name='Gaadhi No.')
    farm_name = models.CharField(max_length=150, blank=True, verbose_name='Beerta')
    plate_number = models.CharField(max_length=50, blank=True, verbose_name='Targada')
    driver_name = models.CharField(max_length=150, blank=True, verbose_name='Darawal')
    origin = models.CharField(max_length=100, default='Erer', verbose_name='Ka soo baxay')
    destination = models.CharField(max_length=100, default='Addis Ababa', verbose_name='U socda')
    regular_kg = models.DecimalField(**QTY, default=Decimal('0'), blank=True, verbose_name='Caadi (kg)')
    small_kg = models.DecimalField(**QTY, default=Decimal('0'), blank=True, verbose_name='Yaryar (kg)')
    buying_regular_price = models.DecimalField(**MONEY, default=ZERO, blank=True,
                                               verbose_name='Iibsi (Buying): caadi — qiimaha kg')
    buying_small_price = models.DecimalField(**MONEY, default=ZERO, blank=True,
                                             verbose_name='Iibsi (Buying): yaryar — qiimaha kg')
    selling_regular_price = models.DecimalField(**MONEY, blank=True, null=True,
                                                verbose_name='Iib (Selling): caadi — qiimaha kg')
    selling_small_price = models.DecimalField(**MONEY, blank=True, null=True,
                                              verbose_name='Iib (Selling): yaryar — qiimaha kg')
    notes = models.TextField(blank=True, verbose_name='Faallo')
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                    on_delete=models.SET_NULL, related_name='truck_loads_recorded',
                                    verbose_name='Qofka qoray')
    class Meta:
        ordering = ['-date', '-id']
        verbose_name = 'Gaadhi liin ah'
        verbose_name_plural = 'Gawaadhida liinta'
        constraints = [
            models.CheckConstraint(condition=models.Q(regular_kg__gte=0, small_kg__gte=0), name='truck_kg_nonnegative'),
            models.CheckConstraint(condition=models.Q(buying_regular_price__gte=0, buying_small_price__gte=0), name='truck_buying_nonnegative'),
        ]
        indexes = [models.Index(fields=['date']), models.Index(fields=['truck_number'])]
    def __str__(self): return f'{self.truck_number} — {self.date} — {self.farm_name or self.route}'
    @property
    def route(self): return f'{self.origin} - {self.destination}'
    @property
    def plate_driver(self):
        return ' / '.join(x for x in [self.plate_number, self.driver_name] if x) or '—'
    @property
    def total_kg(self): return (self.regular_kg or Decimal('0')) + (self.small_kg or Decimal('0'))
    @property
    def total_buying(self):
        return ((self.regular_kg or Decimal('0')) * (self.buying_regular_price or ZERO)
                + (self.small_kg or Decimal('0')) * (self.buying_small_price or ZERO)).quantize(Decimal('0.01'))
    @property
    def has_selling_price(self):
        return bool((self.regular_kg and self.selling_regular_price)
                    or (self.small_kg and self.selling_small_price))
    @property
    def total_selling(self):
        return ((self.regular_kg or Decimal('0')) * (self.selling_regular_price or ZERO)
                + (self.small_kg or Decimal('0')) * (self.selling_small_price or ZERO)).quantize(Decimal('0.01'))
    @property
    def profit(self):
        return (self.total_selling - self.total_buying).quantize(Decimal('0.01')) if self.has_selling_price else None
    @property
    def amount_received(self):
        if not self.pk: return ZERO
        return self.payments.aggregate(v=Sum('amount'))['v'] or ZERO
    @property
    def remaining_balance(self):
        return (self.total_selling - self.amount_received).quantize(Decimal('0.01')) if self.has_selling_price else None
    @property
    def payment_status(self):
        if not self.has_selling_price: return 'Iibka weli lama gelin'
        if self.remaining_balance <= 0: return 'Waa la bixiyay'
        if self.amount_received > 0: return 'Qayb waa la bixiyay'
        return 'Weli lama bixin'
    @property
    def recorded_by_display(self):
        if not self.recorded_by: return ''
        return self.recorded_by.get_full_name() or self.recorded_by.username
    def clean(self):
        for field in ('regular_kg', 'small_kg', 'buying_regular_price', 'buying_small_price'):
            if getattr(self, field) is None: setattr(self, field, Decimal('0'))
        if self.regular_kg < 0 or self.small_kg < 0:
            raise ValidationError('Kg-gu ma noqon karo tiro taban (negative).')
        if self.total_kg <= 0:
            raise ValidationError('Geli ugu yaraan Caadi (kg) ama Yaryar (kg).')
        if self.regular_kg > 0 and (not self.buying_regular_price or self.buying_regular_price <= 0):
            raise ValidationError({'buying_regular_price': 'Geli qiimaha iibsiga caadi ee halkii kg.'})
        if self.small_kg > 0 and (not self.buying_small_price or self.buying_small_price <= 0):
            raise ValidationError({'buying_small_price': 'Geli qiimaha iibsiga yaryar ee halkii kg.'})
        selling = [bool(self.selling_regular_price), bool(self.selling_small_price)]
        needed = [self.regular_kg > 0, self.small_kg > 0]
        if any(selling) and not all(s or not n for s, n in zip(selling, needed)):
            raise ValidationError('Geli qiimaha iibka ee caadi iyo yaryar labadaba, ama labadaba madhan ka tag ilaa gaadhiga la iibiyo.')
        if self.pk and self.has_selling_price and self.total_selling < self.amount_received:
            raise ValidationError('Wadarta iibku kama yaraan karto lacagta hore loo helay.')
    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)
        if not self.code:
            self.code = f'FO-T-{self.pk:04d}'
            super().save(update_fields=['code'])

class TruckPayment(TimeStamped):
    """Partial money received for one truck load (Lacagaha la helay, qayb qayb)."""
    METHODS = [('cash', 'Kaash (Cash)'), ('bank', 'Baanka (Bank transfer)'),
               ('telebirr', 'Telebirr'), ('cbe_birr', 'CBE Birr'),
               ('mobile', 'Mobile money kale'), ('other', 'Hab kale')]
    code = models.CharField(max_length=20, unique=True, blank=True, editable=False)
    truck = models.ForeignKey(TruckLoad, on_delete=models.PROTECT, related_name='payments',
                              verbose_name='Gaadhi No.')
    payment_date = models.DateField(default=timezone.localdate, verbose_name='Taariikh')
    payment_method = models.CharField(max_length=20, choices=METHODS, default='cash',
                                      verbose_name='Habka lacagta')
    amount = models.DecimalField(**MONEY, verbose_name='Lacagta la helay')
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                    on_delete=models.SET_NULL, related_name='truck_payments_recorded',
                                    verbose_name='Qofka qoray')
    notes = models.TextField(blank=True, verbose_name='Faallo')
    class Meta:
        ordering = ['-payment_date', '-id']
        verbose_name = 'Lacag gaadhi laga helay'
        verbose_name_plural = 'Lacagaha la helay'
        constraints = [models.CheckConstraint(condition=models.Q(amount__gt=0), name='truck_payment_positive')]
        indexes = [models.Index(fields=['payment_date'])]
    def __str__(self): return f'{self.truck.truck_number} — {self.amount} — {self.payment_date}'
    @property
    def truck_number(self): return self.truck.truck_number
    @property
    def recorded_by_display(self):
        if not self.recorded_by: return ''
        return self.recorded_by.get_full_name() or self.recorded_by.username
    @property
    def remaining_after(self):
        """Haraaga maqan after this payment (in date order)."""
        if not self.truck.has_selling_price: return None
        if not self.pk:
            return (self.truck.total_selling - self.truck.amount_received - (self.amount or ZERO)).quantize(Decimal('0.01'))
        paid = self.truck.payments.filter(
            models.Q(payment_date__lt=self.payment_date)
            | models.Q(payment_date=self.payment_date, id__lte=self.pk)).aggregate(v=Sum('amount'))['v'] or ZERO
        return (self.truck.total_selling - paid).quantize(Decimal('0.01'))
    def clean(self):
        if not self.amount or self.amount <= 0:
            raise ValidationError({'amount': 'Geli lacag ka badan eber.'})
        if self.truck_id:
            if not self.truck.has_selling_price:
                raise ValidationError({'truck': 'Marka hore geli qiimaha iibka gaadhigan, kadibna lacagta la helay qor.'})
            others = self.truck.payments.exclude(pk=self.pk).aggregate(v=Sum('amount'))['v'] or ZERO
            remaining = self.truck.total_selling - others
            if self.amount > remaining:
                raise ValidationError({'amount': f'Lacagtu waxay ka badan tahay haraaga maqan ({remaining}).'})
    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)
        if not self.code:
            self.code = f'FO-TP-{self.pk:04d}'
            super().save(update_fields=['code'])

class InventoryMovement(TimeStamped):
    TYPES = [('purchase', 'Orange purchase'), ('incoming', 'Incoming stock'), ('orange_repayment', 'Orange repayment'),
             ('sale', 'Sale (outgoing)'), ('adjustment_in', 'Adjustment in'), ('adjustment_out', 'Adjustment out'), ('spoilage', 'Spoilage / loss')]
    DIRECTIONS = [('in', 'In'), ('out', 'Out')]
    movement_type = models.CharField(max_length=25, choices=TYPES, default='purchase')
    direction = models.CharField(max_length=3, choices=DIRECTIONS, default='in')
    movement_date = models.DateField(default=timezone.localdate)
    quantity_kg = models.DecimalField(**QTY)
    unit_price = models.DecimalField(**MONEY, blank=True, null=True, verbose_name='Price / cost per kg')
    farmer = models.ForeignKey(Farmer, null=True, blank=True, on_delete=models.SET_NULL, related_name='inventory_movements')
    supplier_name = models.CharField(max_length=150, blank=True)
    repayment = models.OneToOneField(Repayment, null=True, blank=True, on_delete=models.CASCADE, related_name='inventory_movement')
    sale = models.OneToOneField(Sale, null=True, blank=True, on_delete=models.CASCADE, related_name='inventory_movement')
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='inventory_recorded')
    notes = models.TextField(blank=True)
    class Meta:
        ordering = ['-movement_date', '-id']
        constraints = [models.CheckConstraint(condition=models.Q(quantity_kg__gt=0), name='stock_qty_positive')]
    def __str__(self): return f'{self.get_movement_type_display()} {self.direction} {self.quantity_kg}kg'
    @property
    def total_value(self):
        return (self.quantity_kg * self.unit_price).quantize(Decimal('0.01')) if self.unit_price else ZERO
    def clean(self):
        # Direction is derived for the common types to prevent mistakes.
        if self.movement_type in ('purchase', 'incoming', 'orange_repayment', 'adjustment_in'):
            self.direction = 'in'
        elif self.movement_type in ('sale', 'adjustment_out', 'spoilage'):
            self.direction = 'out'
        if self.direction == 'out' and self.quantity_kg and not self.sale_id:
            available = current_stock_kg(exclude_movement_id=self.pk)
            if self.quantity_kg > available:
                raise ValidationError({'quantity_kg': f'Not enough stock. Available: {available} kg.'})

def current_stock_kg(exclude_sale_id=None, exclude_movement_id=None):
    qs = InventoryMovement.objects.all()
    if exclude_sale_id: qs = qs.exclude(sale_id=exclude_sale_id)
    if exclude_movement_id: qs = qs.exclude(pk=exclude_movement_id)
    incoming = qs.filter(direction='in').aggregate(v=Sum('quantity_kg'))['v'] or Decimal('0')
    outgoing = qs.filter(direction='out').aggregate(v=Sum('quantity_kg'))['v'] or Decimal('0')
    return incoming - outgoing

class Expense(TimeStamped):
    CATEGORIES = [('transport', 'Transport'), ('fuel', 'Fuel'), ('labor', 'Labor'), ('rent', 'Rent'),
                  ('packaging', 'Packaging'), ('communication', 'Communication'), ('maintenance', 'Maintenance'),
                  ('orange_purchase', 'Orange purchase'), ('other', 'Other')]
    code = models.CharField(max_length=20, unique=True, blank=True, editable=False)
    category = models.CharField(max_length=30, choices=CATEGORIES, default='other')
    amount = models.DecimalField(**MONEY)
    expense_date = models.DateField(default=timezone.localdate)
    description = models.TextField(blank=True)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='expenses_recorded')
    class Meta:
        ordering = ['-expense_date', '-id']
        constraints = [models.CheckConstraint(condition=models.Q(amount__gt=0), name='expense_positive')]
    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if not self.code:
            self.code = f'FO-E-{self.pk:04d}'; super().save(update_fields=['code'])
    def __str__(self): return f'{self.code} {self.get_category_display()} {self.amount}'

class Income(TimeStamped):
    CATEGORIES = [('other_sales', 'Other sales'), ('commission', 'Commission'), ('refund', 'Refund'), ('other', 'Other income')]
    code = models.CharField(max_length=20, unique=True, blank=True, editable=False)
    category = models.CharField(max_length=30, choices=CATEGORIES, default='other')
    amount = models.DecimalField(**MONEY)
    income_date = models.DateField(default=timezone.localdate)
    description = models.TextField(blank=True)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='income_recorded')
    class Meta:
        ordering = ['-income_date', '-id']
        constraints = [models.CheckConstraint(condition=models.Q(amount__gt=0), name='income_positive')]
    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        if not self.code:
            self.code = f'FO-I-{self.pk:04d}'; super().save(update_fields=['code'])
    def __str__(self): return f'{self.code} {self.get_category_display()} {self.amount}'

class ActivityLog(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='activity_logs')
    username = models.CharField(max_length=150, blank=True)
    action = models.CharField(max_length=255)
    module = models.CharField(max_length=60, blank=True)
    object_repr = models.CharField(max_length=255, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta: ordering = ['-created_at']
    def __str__(self): return f'{self.created_at:%Y-%m-%d %H:%M} {self.username} {self.action}'

class SystemSetting(TimeStamped):
    business_name = models.CharField(max_length=120, default='FRESH ORANGE')
    currency = models.CharField(max_length=10, default='ETB')
    low_stock_threshold_kg = models.DecimalField(**QTY, default=Decimal('100'))
    phone = models.CharField(max_length=30, blank=True, default='+251-905-612-541')
    address = models.CharField(max_length=255, blank=True, default='02 ka soo horjedka hiliblaha, Jigjiga, Ethiopia')
    def __str__(self): return self.business_name
    @classmethod
    def get_solo(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

def log_activity(user, action, module='', object_repr='', request=None):
    ip = None
    if request is not None:
        ip = request.META.get('HTTP_X_FORWARDED_FOR', request.META.get('REMOTE_ADDR', '')).split(',')[0].strip() or None
    ActivityLog.objects.create(user=user if getattr(user, 'is_authenticated', False) else None,
                               username=getattr(user, 'username', '') or '', action=action,
                               module=module, object_repr=str(object_repr)[:255], ip_address=ip)
