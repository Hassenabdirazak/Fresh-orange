from decimal import Decimal
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from core.models import (EmployeeProfile, Farmer, InventoryMovement, Loan,
                         Repayment, Sale, current_stock_kg)

class BusinessRulesTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.admin = User.objects.create_superuser('admin', password='adminpass123')
        self.employee = User.objects.create_user('emp', password='emppass123')
        EmployeeProfile.objects.update_or_create(user=self.employee, defaults=dict(
            role='employee', can_manage_farmers=True, can_manage_loans=True,
            can_manage_repayments=True, can_manage_finance=False, can_view_reports=False))
        self.farmer = Farmer.objects.create(full_name='Test Farmer', phone='0900')
        self.loan = Loan.objects.create(farmer=self.farmer, amount=Decimal('10000'), recorded_by=self.admin)

    def test_orange_repayment_value_debt_and_stock(self):
        Repayment.objects.create(loan=self.loan, repayment_type='orange',
                                 quantity_kg=Decimal('100'), price_per_kg=Decimal('40'))
        self.assertEqual(self.farmer.outstanding_debt, Decimal('6000.00'))
        self.assertEqual(current_stock_kg(), Decimal('100.00'))
        self.assertEqual(self.loan.status, 'Partially Paid')

    def test_repayment_cannot_exceed_outstanding(self):
        with self.assertRaises(ValidationError):
            Repayment.objects.create(loan=self.loan, repayment_type='cash', amount=Decimal('10001'))

    def test_partial_then_full_payment_status(self):
        Repayment.objects.create(loan=self.loan, repayment_type='cash', amount=Decimal('4000'))
        self.assertEqual(self.loan.status, 'Partially Paid')
        Repayment.objects.create(loan=self.loan, repayment_type='cash', amount=Decimal('6000'))
        self.assertEqual(self.loan.status, 'Paid')
        self.assertEqual(self.farmer.outstanding_debt, Decimal('0.00'))

    def test_sale_reduces_stock_and_cannot_oversell(self):
        InventoryMovement.objects.create(movement_type='purchase', quantity_kg=Decimal('500'),
                                         unit_price=Decimal('35'))
        sale = Sale.objects.create(customer_name='Buyer', quantity_kg=Decimal('200'),
                                   price_per_kg=Decimal('60'), payment_status='paid')
        self.assertEqual(sale.total_amount, Decimal('12000.00'))
        self.assertEqual(current_stock_kg(), Decimal('300.00'))
        with self.assertRaises(ValidationError):
            Sale.objects.create(customer_name='Buyer', quantity_kg=Decimal('301'),
                                price_per_kg=Decimal('60'), payment_status='paid')

    def test_employee_blocked_from_finance_and_reports(self):
        self.client.login(username='emp', password='emppass123')
        self.assertEqual(self.client.get(reverse('module_list', args=['expenses'])).status_code, 403)
        self.assertEqual(self.client.get(reverse('reports')).status_code, 403)
        self.assertEqual(self.client.get(reverse('module_list', args=['farmers'])).status_code, 200)

    def test_truck_only_employee_access(self):
        User = get_user_model()
        truck_user = User.objects.create_user('truckemp', password='truckpass123')
        EmployeeProfile.objects.update_or_create(user=truck_user, defaults=dict(
            role='employee', can_manage_farmers=False, can_manage_loans=False,
            can_manage_repayments=False, can_manage_sales=False,
            can_manage_trucks=True, can_manage_truck_payments=True))
        self.client.login(username='truckemp', password='truckpass123')
        self.assertEqual(self.client.get(reverse('module_list', args=['trucks'])).status_code, 200)
        self.assertEqual(self.client.get(reverse('module_list', args=['truck-payments'])).status_code, 200)
        self.assertEqual(self.client.get(reverse('module_list', args=['farmers'])).status_code, 403)
        self.assertEqual(self.client.get(reverse('module_list', args=['sales'])).status_code, 403)
        self.assertEqual(self.client.get(reverse('module_list', args=['expenses'])).status_code, 403)
        dash = self.client.get(reverse('dashboard'))
        self.assertEqual(dash.status_code, 200)
        self.assertContains(dash, 'Lacagaha Maanta La Helay')
        self.assertNotContains(dash, 'Outstanding Farmer Debts')

    def test_sync_api_requires_token_and_round_trips(self):
        import json, os
        from unittest.mock import patch
        with patch.dict(os.environ, {'SYNC_API_TOKEN': 'test-secret'}):
            self.assertEqual(self.client.get(reverse('sync_pull')).status_code, 401)
            headers = {'HTTP_X_SYNC_TOKEN': 'test-secret'}
            created = self.client.post(reverse('sync_push'),
                data=json.dumps({'kind': 'farmer', 'external_id': 'd1', 'full_name': 'Sync Farmer'}),
                content_type='application/json', **headers)
            self.assertEqual(created.status_code, 201)
            again = self.client.post(reverse('sync_push'),
                data=json.dumps({'kind': 'farmer', 'external_id': 'd1', 'full_name': 'Sync Farmer'}),
                content_type='application/json', **headers)
            self.assertTrue(again.json()['duplicate'])
            pull = self.client.get(reverse('sync_pull'), **headers)
            self.assertEqual(pull.status_code, 200)
            names = [f['full_name'] for f in pull.json()['farmers']]
            self.assertIn('Sync Farmer', names)

    def test_login_required_and_dashboard_loads_for_admin(self):
        self.assertEqual(self.client.get(reverse('dashboard')).status_code, 302)
        self.client.login(username='admin', password='adminpass123')
        self.assertEqual(self.client.get(reverse('dashboard')).status_code, 200)
