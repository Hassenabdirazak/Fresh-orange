from django.contrib import admin
from .models import (ActivityLog, Customer, EmployeeProfile, Expense, Farmer, Income,
                     InventoryMovement, Loan, Repayment, Sale, SystemSetting,
                     TruckLoad, TruckPayment)
for model in [EmployeeProfile, Farmer, Loan, Repayment, Customer, Sale, InventoryMovement,
              Expense, Income, SystemSetting, TruckLoad, TruckPayment]:
    admin.site.register(model)
@admin.register(ActivityLog)
class ActivityLogAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'username', 'action', 'module', 'object_repr')
    readonly_fields = [f.name for f in ActivityLog._meta.fields]
