"""Optional demo data:  python manage.py seed_demo
Creates an admin and an employee with randomly generated passwords that are
printed once, plus sample records. Never run this on the live system.
Safe to run once; it skips seeding if farmers already exist."""
import secrets
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from core.models import (Customer, EmployeeProfile, Expense, Farmer, Income,
                         InventoryMovement, Loan, Repayment, Sale)

class Command(BaseCommand):
    help = 'Seed demo users and sample FRESH ORANGE data'
    def handle(self, *args, **options):
        User = get_user_model()
        admin, created = User.objects.get_or_create(username='admin', defaults=dict(
            first_name='Business', last_name='Admin', is_staff=True, is_superuser=True))
        if created:
            password = secrets.token_urlsafe(16)
            admin.set_password(password); admin.save()
            self.stdout.write(self.style.WARNING(f'Created admin with generated password: {password} — save it now and change it after first login.'))
        EmployeeProfile.objects.update_or_create(user=admin, defaults=dict(role='admin'))
        emp, created = User.objects.get_or_create(username='employee', defaults=dict(first_name='Demo', last_name='Employee'))
        if created:
            password = secrets.token_urlsafe(16)
            emp.set_password(password); emp.save()
            self.stdout.write(self.style.WARNING(f'Created employee with generated password: {password} — save it now and change it after first login.'))
        EmployeeProfile.objects.update_or_create(user=emp, defaults=dict(
            role='employee', can_manage_farmers=True, can_manage_loans=True, can_manage_repayments=True))
        if Farmer.objects.exists():
            self.stdout.write('Farmers already exist — skipping sample business data.')
            return
        f1 = Farmer.objects.create(full_name='Abebe Kebede', phone='0911000001', address='Village A', created_by=admin)
        f2 = Farmer.objects.create(full_name='Meron Tesfaye', phone='0911000002', address='Village B', created_by=admin)
        loan = Loan.objects.create(farmer=f1, amount=Decimal('20000'), loan_type='advance',
                                   description='Advance before harvest', recorded_by=admin)
        Loan.objects.create(farmer=f2, amount=Decimal('12000'), recorded_by=emp)
        Repayment.objects.create(loan=loan, repayment_type='cash', amount=Decimal('5000'),
                                 payment_method='cash', received_by=admin)
        Repayment.objects.create(loan=loan, repayment_type='orange', quantity_kg=Decimal('200'),
                                 price_per_kg=Decimal('40'), received_by=admin,
                                 notes='First orange delivery against the advance')
        InventoryMovement.objects.create(movement_type='purchase', quantity_kg=Decimal('1000'),
                                         unit_price=Decimal('38'), farmer=f2, recorded_by=admin)
        customer = Customer.objects.create(name='City Fruit Retail', phone='0911000003')
        Sale.objects.create(customer=customer, quantity_kg=Decimal('300'), price_per_kg=Decimal('65'),
                            payment_status='paid', recorded_by=admin)
        Expense.objects.create(category='transport', amount=Decimal('3500'),
                               description='Truck fuel and transport', recorded_by=admin)
        Income.objects.create(category='commission', amount=Decimal('1000'),
                              description='Bulk buyer commission', recorded_by=admin)
        self.stdout.write(self.style.SUCCESS('Demo data created. Use the generated passwords printed above.'))
