import tempfile
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from django.core.management import call_command
from django.test import Client, RequestFactory, TestCase
from django.urls import reverse
from django.utils import timezone

from . import views
from .generate_data import generate_dataset
from .management.commands.import_csv import import_orders_csv, import_tickets_csv
from .models import Order, Ticket
from .services import (
    build_suggested_reply,
    calculate_order_delay,
    get_customers_with_multiple_open_tickets,
    get_dashboard_data,
    get_delayed_orders,
    search_customer_orders,
)


class OrderTrackingDataProcessingTests(TestCase):
    def test_generate_dataset_preserves_original_sample_rows(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            out_orders = tmp / 'gen_orders.csv'
            out_tickets = tmp / 'gen_tickets.csv'
            o_count, t_count = generate_dataset(
                total_orders=50,
                total_tickets=20,
                seed=42,
                out_orders_path=out_orders,
                out_tickets_path=out_tickets,
            )
            self.assertEqual(o_count, 50)
            self.assertEqual(t_count, 20)
            content = out_orders.read_text(encoding='utf-8')
            self.assertIn('ORD-1001,Aarav Sharma,9876543210', content)
            self.assertIn('ORD-1010,Aarav Sharma,9876543210', content)

    def test_csv_importer_handles_duplicates_and_invalid_rows(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            orders_csv = tmp / 'orders.csv'
            orders_csv.write_text(
                'order_id,customer_name,customer_phone,customer_email,items_summary,total_amount,status,courier,awb,order_date,shipped_date,delivered_date\n'
                'ORD-1,Test User,9876543210,t@example.com,Espresso,160.00,packed,BlueDart,BD111,2026-12-10,,\n'
                'ORD-1,Test User,9876543210,t@example.com,Espresso,160.00,packed,BlueDart,BD111,2026-12-10,,\n'
                'ORD-BAD1,Bad Status,9876543210,t@example.com,Espresso,160.00,unknown_status,,,2026-12-10,,\n'
                'ORD-BAD2,Bad Amount,9876543210,t@example.com,Espresso,not_a_number,packed,,,2026-12-10,,\n'
                'ORD-BAD3,Bad Date,9876543210,t@example.com,Espresso,160.00,packed,,,not-a-date,,\n',
                encoding='utf-8',
            )
            stats = import_orders_csv(orders_csv)
            self.assertEqual(stats['created'], 1)
            self.assertEqual(stats['duplicates_skipped'], 1)
            self.assertEqual(stats['invalid_skipped'], 3)
            self.assertEqual(Order.objects.count(), 1)

            tickets_csv = tmp / 'tickets.csv'
            tickets_csv.write_text(
                'ticket_id,order_id,customer_phone,subject,description,status,created_at\n'
                'TKT-1,ORD-1,9876543210,Help,Need update,open,2026-12-11T10:00:00\n'
                'TKT-1,ORD-1,9876543210,Help,Need update,open,2026-12-11T10:00:00\n'
                'TKT-BAD,ORD-1,9876543210,Help,Bad status,invalid_status,2026-12-11T10:00:00\n',
                encoding='utf-8',
            )
            t_stats = import_tickets_csv(tickets_csv)
            self.assertEqual(t_stats['created'], 1)
            self.assertEqual(t_stats['duplicates_skipped'], 1)
            self.assertEqual(t_stats['invalid_skipped'], 1)
            self.assertEqual(Ticket.objects.count(), 1)


class OrderTrackingBackendTests(TestCase):
    def setUp(self):
        self.ref_date = date(2026, 12, 16)
        self.client = Client()
        self.factory = RequestFactory()

        # Customer A: 3 orders (newest first test + 1 delayed shipped order) + 2 open tickets
        self.ord_a_old = Order.objects.create(
            order_id='ORD-A1',
            customer_name='Aarav Sharma',
            customer_phone='9876543210',
            items_summary='Arabica 250g',
            total_amount=Decimal('480.00'),
            status=Order.STATUS_SHIPPED,
            courier='BlueDart',
            awb='BD100001',
            order_date=date(2026, 12, 5),
            shipped_date=date(2026, 12, 6),  # 10 days before 2026-12-16 -> delayed
        )
        self.ord_a_mid = Order.objects.create(
            order_id='ORD-A2',
            customer_name='Aarav Sharma',
            customer_phone='9876543210',
            items_summary='Cold Brew',
            total_amount=Decimal('240.00'),
            status=Order.STATUS_DELIVERED,
            courier='Delhivery',
            awb='DL200002',
            order_date=date(2026, 12, 10),
            shipped_date=date(2026, 12, 11),
            delivered_date=date(2026, 12, 13),
        )
        self.ord_a_new = Order.objects.create(
            order_id='ORD-A3',
            customer_name='Aarav Sharma',
            customer_phone='9876543210',
            items_summary='Cafe Latte',
            total_amount=Decimal('240.00'),
            status=Order.STATUS_PACKED,
            courier='DTDC',
            awb='DT300003',
            order_date=date(2026, 12, 15),
        )

        # Customer B: shipped exactly 7 days ago (NOT delayed) + returned order + 1 open, 1 closed ticket
        self.ord_b_shipped = Order.objects.create(
            order_id='ORD-B1',
            customer_name='Meera Nair',
            customer_phone='9820112233',
            items_summary='Dark Roast',
            total_amount=Decimal('490.00'),
            status=Order.STATUS_SHIPPED,
            courier='XpressBees',
            awb='XB400004',
            order_date=date(2026, 12, 8),
            shipped_date=date(2026, 12, 9),  # exactly 7 days -> NOT > 7
        )
        self.ord_b_returned = Order.objects.create(
            order_id='ORD-B2',
            customer_name='Meera Nair',
            customer_phone='9820112233',
            items_summary='Light Roast',
            total_amount=Decimal('480.00'),
            status=Order.STATUS_RETURNED,
            courier='',
            awb='',
            order_date=date(2026, 11, 20),
            shipped_date=date(2026, 11, 21),
            delivered_date=date(2026, 11, 25),
        )

        now = timezone.make_aware(datetime(2026, 12, 15, 10, 0))
        Ticket.objects.create(
            ticket_id='TKT-A1',
            order=self.ord_a_old,
            customer_phone='9876543210',
            subject='Delay',
            status=Ticket.STATUS_OPEN,
            created_at=now - timedelta(days=2),
        )
        Ticket.objects.create(
            ticket_id='TKT-A2',
            order=self.ord_a_mid,
            customer_phone='9876543210',
            subject='Invoice',
            status=Ticket.STATUS_OPEN,
            created_at=now - timedelta(days=1),
        )
        Ticket.objects.create(
            ticket_id='TKT-B1',
            order=self.ord_b_shipped,
            customer_phone='9820112233',
            subject='Address note',
            status=Ticket.STATUS_OPEN,
            created_at=now,
        )
        Ticket.objects.create(
            ticket_id='TKT-B2',
            order=self.ord_b_returned,
            customer_phone='9820112233',
            subject='Closed return',
            status=Ticket.STATUS_CLOSED,
            created_at=now - timedelta(days=5),
        )

    def test_search_by_phone_returns_all_customer_orders_newest_first(self):
        result = search_customer_orders('+91 98765-43210', search_type='phone', as_of_date=self.ref_date)
        self.assertTrue(result['found'])
        self.assertEqual([o['order_id'] for o in result['orders']], ['ORD-A3', 'ORD-A2', 'ORD-A1'])
        self.assertTrue(result['alerts']['has_delayed_orders'])
        self.assertEqual(result['alerts']['delayed_order_ids'], ['ORD-A1'])
        self.assertTrue(result['alerts']['multiple_open_tickets'])
        self.assertEqual(result['alerts']['open_ticket_count'], 2)

    def test_search_by_order_id_identifies_customer_and_all_orders(self):
        result = search_customer_orders('ord-a1', search_type='order_id', as_of_date=self.ref_date)
        self.assertTrue(result['found'])
        self.assertEqual(result['customer_phone'], '9876543210')
        self.assertEqual(result['matched_order_id'], 'ORD-A1')
        self.assertEqual([o['order_id'] for o in result['orders']], ['ORD-A3', 'ORD-A2', 'ORD-A1'])

    def test_search_by_awb_identifies_customer_and_all_orders(self):
        result = search_customer_orders('dl200002', search_type='awb', as_of_date=self.ref_date)
        self.assertTrue(result['found'])
        self.assertEqual(result['customer_phone'], '9876543210')
        self.assertEqual(result['matched_order_id'], 'ORD-A2')
        self.assertEqual(len(result['orders']), 3)

    def test_search_validation_errors(self):
        with self.assertRaises(ValueError):
            search_customer_orders('', search_type='auto')
        with self.assertRaises(ValueError):
            search_customer_orders('abc', search_type='phone')
        with self.assertRaises(ValueError):
            search_customer_orders('ORD-A1', search_type='invalid_mode')

    def test_suggested_replies_cover_all_statuses_and_never_claim_sent(self):
        for order in (self.ord_a_new, self.ord_a_old, self.ord_a_mid, self.ord_b_returned):
            reply = build_suggested_reply(order, as_of_date=self.ref_date)
            self.assertIn(order.order_id, reply['draft_message'])
            self.assertIn('no message has been sent', reply['disclaimer'].lower())
            if order.courier:
                self.assertIn(order.courier, reply['draft_message'])
            if order.awb:
                self.assertIn(order.awb, reply['draft_message'])

    def test_delay_calculated_from_dates_not_hardcoded(self):
        delayed_16, days_16 = calculate_order_delay(self.ord_b_shipped, as_of_date=date(2026, 12, 16))
        self.assertFalse(delayed_16)
        self.assertEqual(days_16, 7)

        delayed_17, days_17 = calculate_order_delay(self.ord_b_shipped, as_of_date=date(2026, 12, 17))
        self.assertTrue(delayed_17)
        self.assertEqual(days_17, 8)

        delayed_list = get_delayed_orders(as_of_date=self.ref_date)
        self.assertEqual([item['order_id'] for item in delayed_list], ['ORD-A1'])

    def test_multiple_open_ticket_alert_logic(self):
        flagged = get_customers_with_multiple_open_tickets()
        self.assertEqual(len(flagged), 1)
        self.assertEqual(flagged[0]['customer_phone'], '9876543210')
        self.assertEqual(flagged[0]['open_ticket_count'], 2)

    def test_dashboard_data_uses_live_database(self):
        data = get_dashboard_data(as_of_date=self.ref_date)
        self.assertEqual(data['total_orders'], 5)
        self.assertEqual(data['open_tickets'], 3)
        self.assertEqual(data['delayed_orders_count'], 1)
        self.assertEqual(data['customers_multiple_open_tickets_count'], 1)

    def test_order_tracking_views_and_apis(self):
        dash_html = views.index(self.factory.get(reverse('order_tracking:index')))
        self.assertEqual(dash_html.status_code, 200)
        self.assertIn(b'id="stat-total-orders">5<', dash_html.content)
        self.assertIn(b'id="stat-delivered-orders">1<', dash_html.content)
        self.assertIn(b'id="stat-pending-orders">3<', dash_html.content)
        self.assertIn(b'id="stat-delayed-orders">1<', dash_html.content)
        self.assertIn(b'data-nav="order-tracking"', dash_html.content)
        self.assertIn(b'data-nav="customer-support"', dash_html.content)

        index_resp = views.index(self.factory.get(reverse('order_tracking:index'), {'q': 'ORD-A1'}))
        self.assertEqual(index_resp.status_code, 200)
        self.assertIn(b'id="orders-results-table"', index_resp.content)
        self.assertIn(b'badge-shipped', index_resp.content)
        self.assertIn(b'badge-delivered', index_resp.content)
        self.assertIn(b'badge-packed', index_resp.content)
        self.assertIn(b'Delayed Shipment Warning:', index_resp.content)
        self.assertIn(b'Support &amp; Reply', index_resp.content)

        empty_resp = views.index(self.factory.get(reverse('order_tracking:index'), {'q': '9999999999'}))
        self.assertEqual(empty_resp.status_code, 200)
        self.assertIn(b'No orders matched', empty_resp.content)

        err_resp = views.index(self.factory.get(reverse('order_tracking:index'), {'q': ''}))
        self.assertEqual(err_resp.status_code, 200)
        self.assertIn(b'Search query cannot be empty.', err_resp.content)

        search_resp = self.client.get(reverse('order_tracking:search_api'), {'q': 'BD100001'})
        self.assertEqual(search_resp.status_code, 200)
        self.assertEqual(search_resp.json()['customer_phone'], '9876543210')

        bad_resp = self.client.get(reverse('order_tracking:search_api'), {'q': ''})
        self.assertEqual(bad_resp.status_code, 400)

        dash_resp = self.client.get(reverse('order_tracking:dashboard_api'))
        self.assertEqual(dash_resp.status_code, 200)
        self.assertEqual(dash_resp.json()['total_orders'], 5)

    def test_customer_support_module_independently(self):
        support_url = reverse('customer_support')
        page_resp = views.customer_support(self.factory.get(support_url))
        self.assertEqual(page_resp.status_code, 200)
        self.assertIn(b'id="support-open-tickets">3<', page_resp.content)
        self.assertIn(b'id="support-pending-tickets">0<', page_resp.content)
        self.assertIn(b'id="support-resolved-tickets">1<', page_resp.content)
        self.assertIn(b'id="support-multi-tickets">1<', page_resp.content)
        self.assertIn(b'Multiple Open Tickets Warning:', page_resp.content)
        self.assertIn(b'TKT-A1', page_resp.content)
        self.assertIn(b'id="suggested-reply-textarea"', page_resp.content)
        self.assertIn(b'No message has been sent', page_resp.content)

        filtered = views.customer_support(
            self.factory.get(support_url, {'q': '9876543210', 'status': 'open', 'order_id': 'ORD-A1'})
        )
        self.assertEqual(filtered.status_code, 200)
        self.assertIn(b'TKT-A1', filtered.content)
        self.assertIn(b'BD100001', filtered.content)

        update_url = reverse('update_ticket_status', args=['TKT-A1'])
        update_resp = self.client.post(
            update_url,
            data='{"status": "pending"}',
            content_type='application/json',
        )
        self.assertEqual(update_resp.status_code, 200)
        payload = update_resp.json()
        self.assertEqual(payload['status'], Ticket.STATUS_IN_PROGRESS)
        self.assertEqual(payload['status_label'], 'Pending')
        self.assertEqual(payload['ticket_counts']['open'], 2)
        self.assertEqual(payload['ticket_counts']['pending'], 1)

        bad_status = self.client.post(
            update_url,
            data='{"status": "bogus"}',
            content_type='application/json',
        )
        self.assertEqual(bad_status.status_code, 400)

        reply_resp = self.client.get(reverse('order_tracking:suggest_reply_api'), {'order_id': 'ORD-A1'})
        self.assertEqual(reply_resp.status_code, 200)
        self.assertIn('BD100001', reply_resp.json()['draft_message'])

        missing_reply = self.client.get(reverse('order_tracking:suggest_reply_api'), {'order_id': 'DOES-NOT-EXIST'})
        self.assertEqual(missing_reply.status_code, 404)

        create_url = reverse('create_ticket')
        create_resp = self.client.post(
            create_url,
            data='{"customer_phone": "9820112233", "order_id": "ORD-B1", "subject": "Late delivery check", "description": "Checking shipment"}',
            content_type='application/json',
        )
        self.assertEqual(create_resp.status_code, 201)
        created = create_resp.json()
        self.assertEqual(created['status'], Ticket.STATUS_OPEN)
        self.assertEqual(created['order_id'], 'ORD-B1')

        bad_ticket = self.client.post(
            create_url,
            data='{"customer_phone": "123", "subject": "Invalid"}',
            content_type='application/json',
        )
        self.assertEqual(bad_ticket.status_code, 400)

    def test_home_dashboard_uses_live_database_and_sidebar_nav(self):
        from daily_brew.views import home as home_view

        resp = home_view(self.factory.get('/'))
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b'COFFEE. CARE. CONNECT.', resp.content)
        self.assertIn(b'Operations Dashboard', resp.content)
        self.assertIn(b'Revenue by Order Status', resp.content)
        self.assertIn(b'Customer Support Overview', resp.content)
        self.assertIn(b'id="dash-total-orders">5<', resp.content)
        self.assertIn(b'id="dash-delivered-orders">1<', resp.content)
        self.assertIn(b'id="dash-pending-orders">3<', resp.content)
        self.assertIn(b'id="dash-open-tickets">3<', resp.content)
        self.assertIn(b'id="recent-orders-table"', resp.content)
        self.assertIn(b'Brew Buddy AI', resp.content)
        self.assertIn(b'data-nav="order-tracking"', resp.content)
        self.assertIn(b'data-nav="customer-support"', resp.content)
        self.assertIn(b'data-nav="knowledge-base"', resp.content)
        self.assertIn(b'data-nav="analytics"', resp.content)
        self.assertIn(b'data-nav="products"', resp.content)
        self.assertIn(b'data-nav="settings"', resp.content)
        self.assertIn(b'ORD-A3', resp.content)
        self.assertIn(b'TKT-B1', resp.content)

    def test_management_sidebar_pages_render_real_data(self):
        from daily_brew import views as db_views

        kb_resp = db_views.knowledge_base_view(self.factory.get('/knowledge-base/'))
        self.assertEqual(kb_resp.status_code, 200)
        self.assertIn(b'Store Hours and Locations', kb_resp.content)

        an_resp = db_views.analytics_view(self.factory.get('/analytics/'))
        self.assertEqual(an_resp.status_code, 200)
        self.assertIn(b'Revenue Breakdown by Status', an_resp.content)

        pr_resp = db_views.products_view(self.factory.get('/products/'))
        self.assertEqual(pr_resp.status_code, 200)
        self.assertIn(b'Arabica 250g', pr_resp.content)

        st_resp = db_views.settings_view(self.factory.get('/settings/'))
        self.assertEqual(st_resp.status_code, 200)
        self.assertIn(b'Application Configuration', st_resp.content)

    def test_home_dashboard_empty_states(self):
        from daily_brew.views import home as home_view

        Ticket.objects.all().delete()
        Order.objects.all().delete()
        resp = home_view(self.factory.get('/'))
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b'id="dash-total-orders">0<', resp.content)
        self.assertIn(b'No orders found in the database yet.', resp.content)
        self.assertIn(b'No support tickets found in the database.', resp.content)
        self.assertIn(b'No delayed shipments right now.', resp.content)
