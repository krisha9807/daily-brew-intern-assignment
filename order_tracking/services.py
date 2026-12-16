import re
from datetime import date, timedelta

from django.db.models import Count
from django.db.models.functions import Coalesce
from django.utils import timezone

from .models import Order, Ticket

DELAY_THRESHOLD_DAYS = 7
VALID_SEARCH_TYPES = frozenset({'auto', 'phone', 'order_id', 'awb'})


def normalize_phone(raw_phone: str) -> str:
    """Normalize phone numbers by stripping formatting and optional +91 country prefix."""
    cleaned = re.sub(r'[\s\-()+]', '', (raw_phone or '').strip())
    if len(cleaned) == 12 and cleaned.startswith('91'):
        cleaned = cleaned[2:]
    return cleaned


def _resolve_reference_date(as_of_date: date | None = None) -> date:
    return as_of_date if as_of_date is not None else timezone.localdate()


def calculate_order_delay(order: Order, as_of_date: date | None = None) -> tuple[bool, int | None]:
    """Calculate dynamically from dates whether a shipped order is delayed (>7 days undelivered)."""
    if order.status != Order.STATUS_SHIPPED or order.delivered_date is not None:
        return False, None

    reference = _resolve_reference_date(as_of_date)
    effective_ship_date = order.shipped_date or order.order_date
    days_elapsed = (reference - effective_ship_date).days
    return days_elapsed > DELAY_THRESHOLD_DAYS, max(days_elapsed, 0)


def build_suggested_reply(order: Order, as_of_date: date | None = None) -> dict:
    """Build an editable suggested reply draft for packed, shipped, delivered, or returned orders."""
    customer = order.customer_name or 'Customer'
    courier = (order.courier or '').strip()
    awb = (order.awb or '').strip()

    if courier and awb:
        tracking_phrase = f' via {courier} (AWB: {awb})'
    elif courier:
        tracking_phrase = f' via {courier}'
    elif awb:
        tracking_phrase = f' (AWB: {awb})'
    else:
        tracking_phrase = ''

    delayed, days_elapsed = calculate_order_delay(order, as_of_date=as_of_date)

    if order.status == Order.STATUS_PACKED:
        message = (
            f'Hi {customer}, your Daily Brew order {order.order_id} ({order.items_summary}) is packed '
            f'and ready for dispatch{tracking_phrase}. Tracking updates will appear once picked up by the courier.'
        )
    elif order.status == Order.STATUS_SHIPPED:
        delay_note = (
            f' We noticed your shipment has been in transit for {days_elapsed} days, which is longer than usual—'
            'we are following up with the courier partner on priority.'
            if delayed
            else ''
        )
        message = (
            f'Hi {customer}, your Daily Brew order {order.order_id} ({order.items_summary}) has been shipped'
            f'{tracking_phrase}.{delay_note} You can use these tracking details to check live delivery progress.'
        )
    elif order.status == Order.STATUS_DELIVERED:
        delivered_str = f' on {order.delivered_date.isoformat()}' if order.delivered_date else ''
        message = (
            f'Hi {customer}, your Daily Brew order {order.order_id} ({order.items_summary}) was marked '
            f'delivered{delivered_str}{tracking_phrase}. If anything arrived damaged or missing, please reply '
            'with a photo within 24 hours so we can help.'
        )
    elif order.status == Order.STATUS_RETURNED:
        message = (
            f'Hi {customer}, your Daily Brew order {order.order_id} ({order.items_summary}) shows status '
            f'returned{tracking_phrase}. Eligible refunds are processed to the original payment method within '
            '5 to 7 business days once the return is received.'
        )
    else:
        raise ValueError(f'Unsupported order status for suggested reply: {order.status}')

    return {
        'order_id': order.order_id,
        'status': order.status,
        'courier': courier,
        'awb': awb,
        'is_delayed': delayed,
        'draft_message': message,
        'disclaimer': 'Suggested reply draft only — review or edit before copying. No message has been sent.',
    }


def get_delayed_orders(as_of_date: date | None = None, limit: int | None = 50) -> list[dict]:
    """Return shipped orders older than 7 days that remain undelivered, computed via dates."""
    reference = _resolve_reference_date(as_of_date)
    cutoff_date = reference - timedelta(days=DELAY_THRESHOLD_DAYS)

    qs = (
        Order.objects.filter(status=Order.STATUS_SHIPPED, delivered_date__isnull=True)
        .annotate(effective_ship_date=Coalesce('shipped_date', 'order_date'))
        .filter(effective_ship_date__lt=cutoff_date)
        .order_by('effective_ship_date', '-id')
    )
    if limit is not None:
        qs = qs[:limit]

    results = []
    for order in qs:
        days_elapsed = (reference - order.effective_ship_date).days
        results.append({
            'order_id': order.order_id,
            'customer_name': order.customer_name,
            'customer_phone': order.customer_phone,
            'courier': order.courier,
            'awb': order.awb,
            'order_date': order.order_date.isoformat(),
            'shipped_date': order.effective_ship_date.isoformat(),
            'days_in_transit': days_elapsed,
        })
    return results


def get_customers_with_multiple_open_tickets() -> list[dict]:
    """Return customers who have more than one open support ticket."""
    rows = (
        Ticket.objects.filter(status=Ticket.STATUS_OPEN)
        .values('customer_phone')
        .annotate(open_ticket_count=Count('id'))
        .filter(open_ticket_count__gt=1)
        .order_by('-open_ticket_count', 'customer_phone')
    )
    return list(rows)


def get_dashboard_data(as_of_date: date | None = None) -> dict:
    """Compute live dashboard metrics and alert lists directly from SQLite via ORM."""
    reference = _resolve_reference_date(as_of_date)
    cutoff_date = reference - timedelta(days=DELAY_THRESHOLD_DAYS)

    total_orders = Order.objects.count()
    open_tickets = Ticket.objects.filter(status=Ticket.STATUS_OPEN).count()
    delayed_count = (
        Order.objects.filter(status=Order.STATUS_SHIPPED, delivered_date__isnull=True)
        .annotate(effective_ship_date=Coalesce('shipped_date', 'order_date'))
        .filter(effective_ship_date__lt=cutoff_date)
        .count()
    )
    multi_open_customers = get_customers_with_multiple_open_tickets()

    return {
        'as_of_date': reference.isoformat(),
        'total_orders': total_orders,
        'open_tickets': open_tickets,
        'delayed_orders_count': delayed_count,
        'customers_multiple_open_tickets_count': len(multi_open_customers),
        'delayed_orders': get_delayed_orders(as_of_date=reference, limit=25),
        'customers_multiple_open_tickets': multi_open_customers,
    }


def _serialize_order(order: Order, as_of_date: date | None = None) -> dict:
    delayed, days_elapsed = calculate_order_delay(order, as_of_date=as_of_date)
    reply = build_suggested_reply(order, as_of_date=as_of_date)
    return {
        'order_id': order.order_id,
        'customer_name': order.customer_name,
        'customer_phone': order.customer_phone,
        'customer_email': order.customer_email,
        'items_summary': order.items_summary,
        'total_amount': str(order.total_amount),
        'status': order.status,
        'courier': order.courier,
        'awb': order.awb,
        'order_date': order.order_date.isoformat(),
        'shipped_date': order.shipped_date.isoformat() if order.shipped_date else None,
        'delivered_date': order.delivered_date.isoformat() if order.delivered_date else None,
        'is_delayed': delayed,
        'days_in_transit': days_elapsed,
        'suggested_reply': reply,
    }


def _ticket_display_status(status: str) -> str:
    if status == Ticket.STATUS_OPEN:
        return 'Open'
    if status == Ticket.STATUS_IN_PROGRESS:
        return 'Pending'
    return 'Resolved'


def _serialize_ticket(ticket: Ticket) -> dict:
    return {
        'ticket_id': ticket.ticket_id,
        'order_id': ticket.order.order_id if ticket.order else None,
        'order_status': ticket.order.status if ticket.order else None,
        'customer_phone': ticket.customer_phone,
        'subject': ticket.subject,
        'description': ticket.description,
        'status': ticket.status,
        'status_label': _ticket_display_status(ticket.status),
        'created_at': ticket.created_at.isoformat(),
    }


def search_customer_orders(
    query: str,
    search_type: str = 'auto',
    as_of_date: date | None = None,
) -> dict:
    """Search by phone, order_id, or AWB; return all customer orders (newest first), tickets, and alerts."""
    cleaned_query = (query or '').strip()
    if not cleaned_query:
        raise ValueError('Search query cannot be empty.')

    mode = (search_type or 'auto').strip().lower()
    if mode not in VALID_SEARCH_TYPES:
        raise ValueError(f"Invalid search type '{search_type}'. Must be one of: auto, phone, order_id, awb.")

    matched_order = None
    resolved_by = mode
    customer_phone = None

    if mode == 'phone':
        normalized = normalize_phone(cleaned_query)
        if not normalized or not re.fullmatch(r'\d{7,15}', normalized):
            raise ValueError('Please enter a valid customer phone number (7 to 15 digits).')
        customer_phone = normalized
    elif mode == 'order_id':
        matched_order = Order.objects.filter(order_id__iexact=cleaned_query).first()
        if matched_order:
            customer_phone = matched_order.customer_phone
    elif mode == 'awb':
        matched_order = Order.objects.exclude(awb='').filter(awb__iexact=cleaned_query).first()
        if matched_order:
            customer_phone = matched_order.customer_phone
    else:
        matched_order = Order.objects.filter(order_id__iexact=cleaned_query).first()
        if matched_order:
            resolved_by = 'order_id'
            customer_phone = matched_order.customer_phone
        else:
            matched_order = Order.objects.exclude(awb='').filter(awb__iexact=cleaned_query).first()
            if matched_order:
                resolved_by = 'awb'
                customer_phone = matched_order.customer_phone
            else:
                normalized = normalize_phone(cleaned_query)
                if normalized and re.fullmatch(r'\d{7,15}', normalized):
                    resolved_by = 'phone'
                    customer_phone = normalized

    if not customer_phone:
        return {
            'query': cleaned_query,
            'search_type': mode,
            'resolved_by': resolved_by,
            'found': False,
            'customer_phone': None,
            'customer_name': None,
            'matched_order_id': None,
            'orders': [],
            'tickets': [],
            'alerts': {
                'delayed_order_ids': [],
                'has_delayed_orders': False,
                'open_ticket_count': 0,
                'multiple_open_tickets': False,
            },
        }

    orders_qs = Order.objects.filter(customer_phone=customer_phone).order_by('-order_date', '-id')
    tickets_qs = (
        Ticket.objects.filter(customer_phone=customer_phone)
        .select_related('order')
        .order_by('-created_at', '-id')
    )

    serialized_orders = [_serialize_order(order, as_of_date=as_of_date) for order in orders_qs]
    serialized_tickets = [_serialize_ticket(ticket) for ticket in tickets_qs]

    if not serialized_orders and not serialized_tickets:
        return {
            'query': cleaned_query,
            'search_type': mode,
            'resolved_by': resolved_by,
            'found': False,
            'customer_phone': customer_phone,
            'customer_name': None,
            'matched_order_id': None,
            'orders': [],
            'tickets': [],
            'alerts': {
                'delayed_order_ids': [],
                'has_delayed_orders': False,
                'open_ticket_count': 0,
                'multiple_open_tickets': False,
            },
        }

    customer_name = (
        matched_order.customer_name
        if matched_order
        else (serialized_orders[0]['customer_name'] if serialized_orders else None)
    )
    delayed_ids = [item['order_id'] for item in serialized_orders if item['is_delayed']]
    open_ticket_count = sum(1 for t in serialized_tickets if t['status'] == Ticket.STATUS_OPEN)

    return {
        'query': cleaned_query,
        'search_type': mode,
        'resolved_by': resolved_by,
        'found': True,
        'customer_phone': customer_phone,
        'customer_name': customer_name,
        'matched_order_id': matched_order.order_id if matched_order else None,
        'orders': serialized_orders,
        'tickets': serialized_tickets,
        'alerts': {
            'delayed_order_ids': delayed_ids,
            'has_delayed_orders': bool(delayed_ids),
            'open_ticket_count': open_ticket_count,
            'multiple_open_tickets': open_ticket_count > 1,
        },
    }
