from django import forms
from django.contrib.auth import get_user_model
from .models import (Customer, EmployeeProfile, Expense, Farmer, Income, InventoryMovement,
                     Loan, Repayment, Sale, SystemSetting, TruckLoad, TruckPayment)

User = get_user_model()

class BootstrapForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs.setdefault('class', 'form-check-input')
            elif isinstance(field.widget, forms.Select):
                field.widget.attrs.setdefault('class', 'form-select')
            else:
                field.widget.attrs.setdefault('class', 'form-control')
            if isinstance(field.widget, forms.DateInput):
                field.widget.input_type = 'date'

class FarmerForm(BootstrapForm):
    class Meta:
        model = Farmer
        fields = ['full_name', 'phone', 'address', 'registration_date', 'notes', 'is_active']
        widgets = {'notes': forms.Textarea(attrs={'rows': 3})}

class LoanForm(BootstrapForm):
    class Meta:
        model = Loan
        fields = ['farmer', 'loan_date', 'due_date', 'amount', 'loan_type', 'description']
        widgets = {'description': forms.Textarea(attrs={'rows': 3})}

class RepaymentForm(BootstrapForm):
    class Meta:
        model = Repayment
        fields = ['loan', 'repayment_type', 'payment_date', 'amount', 'quantity_kg', 'price_per_kg', 'payment_method', 'notes']
        widgets = {'notes': forms.Textarea(attrs={'rows': 3})}
        help_texts = {'amount': 'Cash only. For oranges, fill quantity and price per kg — value is calculated.'}

class CustomerForm(BootstrapForm):
    class Meta:
        model = Customer
        fields = ['name', 'phone', 'address', 'notes']
        widgets = {'notes': forms.Textarea(attrs={'rows': 2})}

class SaleForm(BootstrapForm):
    class Meta:
        model = Sale
        fields = ['customer', 'customer_name', 'customer_phone', 'sale_date', 'quantity_kg', 'price_per_kg',
                  'payment_status', 'amount_paid', 'payment_method', 'notes']
        widgets = {'notes': forms.Textarea(attrs={'rows': 2})}
        help_texts = {'amount_paid': 'Only needed for partially paid sales. Paid = full total, Unpaid = 0.'}

class TruckLoadForm(BootstrapForm):
    class Meta:
        model = TruckLoad
        fields = ['date', 'truck_number', 'farm_name', 'plate_number', 'driver_name',
                  'origin', 'destination', 'regular_kg', 'small_kg',
                  'buying_regular_price', 'buying_small_price',
                  'selling_regular_price', 'selling_small_price', 'notes']
        widgets = {'notes': forms.Textarea(attrs={'rows': 2})}
        help_texts = {
            'buying_regular_price': 'Qiimaha halkii kg (ETB/kg). System-ku wuxuu xisaabinayaa kg × qiimaha.',
            'buying_small_price': 'Qiimaha halkii kg (ETB/kg).',
            'selling_regular_price': 'Qiimaha halkii kg (ETB/kg). Madhan ka tag haddii gaadhiga weli aan la iibin.',
            'selling_small_price': 'Qiimaha halkii kg (ETB/kg). Madhan ka tag haddii gaadhiga weli aan la iibin.',
        }

class TruckPaymentForm(BootstrapForm):
    class Meta:
        model = TruckPayment
        fields = ['payment_date', 'truck', 'payment_method', 'amount', 'notes']
        widgets = {'notes': forms.Textarea(attrs={'rows': 2})}
        help_texts = {'amount': 'Lacagta qaybta ah ee maanta la helay. Haraaga maqan system-ku wuu xisaabinayaa.'}
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Only trucks whose selling price is known can receive money.
        self.fields['truck'].queryset = TruckLoad.objects.all()
        self.fields['truck'].label_from_instance = lambda t: (
            f'{t.truck_number} — {t.date} — {t.farm_name or t.route}'
            + (f' — haraaga: {t.remaining_balance}' if t.remaining_balance is not None else ' — iibka weli lama gelin'))

class InventoryForm(BootstrapForm):
    class Meta:
        model = InventoryMovement
        fields = ['movement_type', 'movement_date', 'quantity_kg', 'unit_price', 'farmer', 'supplier_name', 'notes']
        widgets = {'notes': forms.Textarea(attrs={'rows': 2})}

class ExpenseForm(BootstrapForm):
    class Meta:
        model = Expense
        fields = ['category', 'amount', 'expense_date', 'description']
        widgets = {'description': forms.Textarea(attrs={'rows': 3})}

class IncomeForm(BootstrapForm):
    class Meta:
        model = Income
        fields = ['category', 'amount', 'income_date', 'description']
        widgets = {'description': forms.Textarea(attrs={'rows': 3})}

class SettingsForm(BootstrapForm):
    class Meta:
        model = SystemSetting
        fields = ['business_name', 'currency', 'low_stock_threshold_kg', 'phone', 'address']

class EmployeeForm(forms.Form):
    username = forms.CharField(max_length=150)
    first_name = forms.CharField(max_length=80, required=False)
    last_name = forms.CharField(max_length=80, required=False)
    email = forms.EmailField(required=False)
    phone = forms.CharField(max_length=30, required=False)
    role = forms.ChoiceField(choices=EmployeeProfile.ROLE_CHOICES)
    password = forms.CharField(widget=forms.PasswordInput, required=False, help_text='Required for a new employee. Leave blank to keep the current password.')
    is_active = forms.BooleanField(required=False, initial=True, label='Account active')
    can_manage_farmers = forms.BooleanField(required=False, label='Farmers')
    can_manage_loans = forms.BooleanField(required=False, label='Loans')
    can_manage_repayments = forms.BooleanField(required=False, label='Repayments')
    can_manage_sales = forms.BooleanField(required=False, label='Sales & customers')
    can_manage_trucks = forms.BooleanField(required=False, label='Gawaadhida Liinta (orange trucks)')
    can_manage_truck_payments = forms.BooleanField(required=False, label='Lacagaha La Helay (truck payments received)')
    can_manage_inventory = forms.BooleanField(required=False, label='Inventory')
    can_manage_finance = forms.BooleanField(required=False, label='Expenses & income')
    can_view_reports = forms.BooleanField(required=False, label='Reports')
    def __init__(self, *args, instance=None, **kwargs):
        self.instance = instance
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs.setdefault('class', 'form-check-input')
            elif isinstance(field.widget, forms.Select):
                field.widget.attrs.setdefault('class', 'form-select')
            else:
                field.widget.attrs.setdefault('class', 'form-control')
    def clean_username(self):
        username = self.cleaned_data['username'].strip()
        qs = User.objects.filter(username__iexact=username)
        if self.instance: qs = qs.exclude(pk=self.instance.pk)
        if qs.exists(): raise forms.ValidationError('That username is already taken.')
        return username
    def clean_password(self):
        pw = self.cleaned_data.get('password') or ''
        if not self.instance and len(pw) < 8:
            raise forms.ValidationError('Set a password of at least 8 characters for a new employee.')
        if pw and len(pw) < 8:
            raise forms.ValidationError('Password must be at least 8 characters.')
        return pw
    def save(self):
        d = self.cleaned_data
        user = self.instance or User()
        user.username = d['username']; user.first_name = d['first_name']; user.last_name = d['last_name']
        user.email = d['email']; user.is_active = d['is_active']
        user.is_staff = d['role'] == 'admin'
        if d['password']: user.set_password(d['password'])
        user.save()
        profile, _ = EmployeeProfile.objects.get_or_create(user=user)
        profile.role = d['role']; profile.phone = d['phone']; profile.is_active_employee = d['is_active']
        for f in ['can_manage_farmers','can_manage_loans','can_manage_repayments','can_manage_sales',
                  'can_manage_trucks','can_manage_truck_payments','can_manage_inventory','can_manage_finance','can_view_reports']:
            setattr(profile, f, d[f])
        profile.save()
        return user
