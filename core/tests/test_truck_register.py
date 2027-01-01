from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from core.models import TruckLoad, TruckPayment


class TruckRegisterTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.admin = User.objects.create_superuser('admin', password='adminpass123')
        self.truck = TruckLoad.objects.create(
            truck_number='1', farm_name='Beerta Erer', plate_number='ET-12345',
            driver_name='Darawal Test', regular_kg=Decimal('1000'), small_kg=Decimal('500'),
            buying_regular_price=Decimal('30'), buying_small_price=Decimal('20'),
            selling_regular_price=Decimal('50'), selling_small_price=Decimal('35'),
            recorded_by=self.admin)

    def test_totals_and_profit_match_the_book(self):
        # (1000 x 30) + (500 x 20) = 40000 buying
        # (1000 x 50) + (500 x 35) = 67500 selling; profit 27500
        self.assertEqual(self.truck.total_buying, Decimal('40000.00'))
        self.assertEqual(self.truck.total_selling, Decimal('67500.00'))
        self.assertEqual(self.truck.profit, Decimal('27500.00'))
        self.assertEqual(self.truck.remaining_balance, Decimal('67500.00'))
        self.assertEqual(self.truck.payment_status, 'Weli lama bixin')

    def test_partial_payments_reduce_remaining_balance(self):
        first = TruckPayment.objects.create(
            truck=self.truck, payment_method='telebirr', amount=Decimal('20000'),
            recorded_by=self.admin)
        self.assertEqual(first.remaining_after, Decimal('47500.00'))
        second = TruckPayment.objects.create(
            truck=self.truck, payment_method='bank', amount=Decimal('47500'),
            recorded_by=self.admin)
        self.assertEqual(second.remaining_after, Decimal('0.00'))
        self.assertEqual(self.truck.remaining_balance, Decimal('0.00'))
        self.assertEqual(self.truck.payment_status, 'Waa la bixiyay')

    def test_payment_cannot_exceed_remaining_balance(self):
        with self.assertRaises(ValidationError):
            TruckPayment.objects.create(truck=self.truck, amount=Decimal('67501'))

    def test_unsold_truck_has_no_profit_yet_and_cannot_receive_money(self):
        unsold = TruckLoad.objects.create(
            truck_number='2', regular_kg=Decimal('800'), small_kg=Decimal('0'),
            buying_regular_price=Decimal('30'))
        self.assertIsNone(unsold.profit)
        self.assertIsNone(unsold.remaining_balance)
        self.assertEqual(unsold.payment_status, 'Iibka weli lama gelin')
        with self.assertRaises(ValidationError):
            TruckPayment.objects.create(truck=unsold, amount=Decimal('1000'))

    def test_create_truck_and_payment_through_forms(self):
        self.client.login(username='admin', password='adminpass123')
        response = self.client.post(reverse('module_add', args=['trucks']), {
            'date': '2027-01-01', 'truck_number': '7', 'farm_name': 'Beerta Tijaabo',
            'plate_number': 'ET-999', 'driver_name': 'Darawal', 'origin': 'Erer',
            'destination': 'Addis Ababa', 'regular_kg': '100', 'small_kg': '50',
            'buying_regular_price': '30', 'buying_small_price': '20',
            'selling_regular_price': '50', 'selling_small_price': '40', 'notes': ''})
        self.assertEqual(response.status_code, 302)
        truck = TruckLoad.objects.get(truck_number='7')
        self.assertEqual(truck.profit, Decimal('3000.00'))
        self.assertEqual(truck.recorded_by, self.admin)
        response = self.client.post(reverse('module_add', args=['truck-payments']), {
            'payment_date': '2027-01-01', 'truck': str(truck.pk),
            'payment_method': 'cash', 'amount': '2500', 'notes': 'Qaybtii koowaad'})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(truck.remaining_balance, Decimal('4500.00'))

    def test_pages_and_reports_load_for_admin(self):
        self.client.login(username='admin', password='adminpass123')
        for url in [reverse('module_list', args=['trucks']),
                    reverse('module_add', args=['trucks']),
                    reverse('module_list', args=['truck-payments']),
                    reverse('module_add', args=['truck-payments']),
                    reverse('report_detail', args=['truck-loads']),
                    reverse('report_detail', args=['truck-payments'])]:
            self.assertEqual(self.client.get(url).status_code, 200, url)
        response = self.client.get(reverse('module_list', args=['trucks']))
        self.assertContains(response, 'Diiwaanka Gawaadhida Liinta')
        self.assertContains(response, '27500')
