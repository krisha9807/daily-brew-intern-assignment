import json
import re
from urllib.parse import urlencode

from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from .models import Order, Ticket
from .services import (
    _ticket_display_status,
    build_suggested_reply,
    get_dashboard_data,
    normalize_phone,
    search_customer_orders,
)


def _get_ticket_counts() -> dict:
    return {
        'open': Ticket.objects.filter(status=Ticket.STATUS_OPEN).count(),
        'pending': Ticket.objects.filter(status=Ticket.STATUS_IN_PROGRESS).count(),
        'resolved': Ticket.objects.filter(
            status__in=[Ticket.STATUS_RESOLVED, Ticket.STATUS_CLOSED]
        ).count(),
    }


def index(request):
    """Render the Order Tracking module (search, order history, shipment delays)."""
    query = request.GET.get('q', '').strip()
    search_type = request.GET.get('type', 'auto').strip() or 'auto'
    search_result = None
    error_message = None

    if 'q' in request.GET:
        try:
            search_result = search_customer_orders(query=query, search_type=search_type)
        except ValueError as exc:
            error_message = str(exc)

    dashboard = get_dashboard_data()
    order_counts = {
        'total': dashboard['total_orders'],
        'delivered': Order.objects.filter(status=Order.STATUS_DELIVERED).count(),
        'pending': Order.objects.filter(
            status__in=[Order.STATUS_PACKED, Order.STATUS_SHIPPED]
        ).count(),
        'delayed': dashboard['delayed_orders_count'],
    }

    return render(
        request,
        'order_tracking/index.html',
        {
            'dashboard': dashboard,
            'order_counts': order_counts,
            'query': query,
            'search_type': search_type,
            'search_result': search_result,
            'error_message': error_message,
        },
    )


def customer_support(request):
    """Render the separate Customer Support module (tickets, status updates, multi-ticket alerts, reply drafts)."""
    query = request.GET.get('q', '').strip()
    status_filter = request.GET.get('status', 'all').strip().lower() or 'all'
    if status_filter not in ('all', 'open', 'pending', 'resolved'):
        status_filter = 'all'
    selected_order_id = request.GET.get('order_id', '').strip()
    ticket_error = request.GET.get('ticket_error', '').strip()

    tickets_qs = Ticket.objects.select_related('order').order_by('-created_at', '-id')
    if status_filter == 'open':
        tickets_qs = tickets_qs.filter(status=Ticket.STATUS_OPEN)
    elif status_filter == 'pending':
        tickets_qs = tickets_qs.filter(status=Ticket.STATUS_IN_PROGRESS)
    elif status_filter == 'resolved':
        tickets_qs = tickets_qs.filter(status__in=[Ticket.STATUS_RESOLVED, Ticket.STATUS_CLOSED])

    if query:
        normalized_q = normalize_phone(query)
        q_filter = (
            Q(ticket_id__icontains=query)
            | Q(customer_phone__icontains=query)
            | Q(subject__icontains=query)
            | Q(order__order_id__icontains=query)
        )
        if normalized_q:
            q_filter |= Q(customer_phone__icontains=normalized_q)
        tickets_qs = tickets_qs.filter(q_filter)

    tickets = list(tickets_qs[:50])
    dashboard = get_dashboard_data()
    ticket_counts = _get_ticket_counts()
    multi_open_customers = dashboard['customers_multiple_open_tickets']
    multi_open_phones = {item['customer_phone'] for item in multi_open_customers}

    selected_order = None
    if selected_order_id:
        selected_order = Order.objects.filter(order_id__iexact=selected_order_id).first()
    if not selected_order:
        for ticket in tickets:
            if ticket.order:
                selected_order = ticket.order
                break

    initial_reply = None
    if selected_order:
        try:
            initial_reply = build_suggested_reply(selected_order)
        except ValueError:
            initial_reply = None

    recent_orders = list(Order.objects.order_by('-order_date', '-id')[:25])
    if selected_order and all(o.order_id != selected_order.order_id for o in recent_orders):
        recent_orders.insert(0, selected_order)

    return render(
        request,
        'order_tracking/customer_support.html',
        {
            'dashboard': dashboard,
            'ticket_counts': ticket_counts,
            'tickets': tickets,
            'multi_open_customers': multi_open_customers,
            'multi_open_phones': multi_open_phones,
            'query': query,
            'status_filter': status_filter,
            'initial_reply': initial_reply,
            'selected_order': selected_order,
            'recent_orders': recent_orders,
            'ticket_error': ticket_error,
        },
    )


def _next_ticket_id() -> str:
    max_num = 2000
    for tid in Ticket.objects.values_list('ticket_id', flat=True):
        m = re.fullmatch(r'TKT-(\d+)', tid)
        if m:
            max_num = max(max_num, int(m.group(1)))
    return f'TKT-{max_num + 1}'


@require_POST
def create_ticket(request):
    """Create a new support ticket in SQLite linked to an optional existing order."""
    is_json = bool(request.content_type and 'application/json' in request.content_type)
    if is_json:
        try:
            payload = json.loads(request.body.decode('utf-8') or '{}')
        except json.JSONDecodeError:
            return JsonResponse({'error': 'Invalid JSON payload.'}, status=400)
        raw_phone = str(payload.get('customer_phone', '')).strip()
        subject = str(payload.get('subject', '')).strip()
        description = str(payload.get('description', '')).strip()
        order_id = str(payload.get('order_id', '')).strip()
    else:
        raw_phone = request.POST.get('customer_phone', '').strip()
        subject = request.POST.get('subject', '').strip()
        description = request.POST.get('description', '').strip()
        order_id = request.POST.get('order_id', '').strip()

    phone = normalize_phone(raw_phone)
    if not phone or not re.fullmatch(r'\d{7,15}', phone):
        msg = 'Please enter a valid 7 to 15 digit customer phone number.'
        if is_json:
            return JsonResponse({'error': msg}, status=400)
        return redirect(f"/customer-support/?{urlencode({'ticket_error': msg})}")

    if not subject:
        msg = 'Ticket subject is required.'
        if is_json:
            return JsonResponse({'error': msg}, status=400)
        return redirect(f"/customer-support/?{urlencode({'ticket_error': msg})}")

    linked_order = None
    if order_id:
        linked_order = Order.objects.filter(order_id__iexact=order_id).first()
        if not linked_order:
            msg = f"Order '{order_id}' was not found."
            if is_json:
                return JsonResponse({'error': msg}, status=404)
            return redirect(f"/customer-support/?{urlencode({'ticket_error': msg})}")

    ticket = Ticket.objects.create(
        ticket_id=_next_ticket_id(),
        order=linked_order,
        customer_phone=phone,
        subject=subject[:200],
        description=description,
        status=Ticket.STATUS_OPEN,
        created_at=timezone.now(),
    )

    if is_json:
        return JsonResponse(
            {
                'ticket_id': ticket.ticket_id,
                'customer_phone': ticket.customer_phone,
                'order_id': linked_order.order_id if linked_order else None,
                'subject': ticket.subject,
                'status': ticket.status,
                'status_label': _ticket_display_status(ticket.status),
            },
            status=201,
        )
    return redirect(f'/customer-support/?q={ticket.customer_phone}')


@require_POST
def update_ticket_status(request, ticket_id: str):
    """Update a support ticket's status (Open, Pending/In Progress, Resolved)."""
    ticket = Ticket.objects.filter(ticket_id__iexact=ticket_id).first()
    if not ticket:
        return JsonResponse({'error': f"Ticket '{ticket_id}' not found."}, status=404)

    if request.content_type and 'application/json' in request.content_type:
        try:
            payload = json.loads(request.body.decode('utf-8') or '{}')
        except json.JSONDecodeError:
            return JsonResponse({'error': 'Invalid JSON payload.'}, status=400)
        raw_status = str(payload.get('status', '')).strip().lower()
    else:
        raw_status = request.POST.get('status', '').strip().lower()

    status_map = {
        'open': Ticket.STATUS_OPEN,
        'pending': Ticket.STATUS_IN_PROGRESS,
        'in_progress': Ticket.STATUS_IN_PROGRESS,
        'resolved': Ticket.STATUS_RESOLVED,
        'closed': Ticket.STATUS_CLOSED,
    }
    new_status = status_map.get(raw_status)
    if not new_status:
        return JsonResponse(
            {'error': "Invalid ticket status. Choose 'open', 'pending', or 'resolved'."},
            status=400,
        )

    ticket.status = new_status
    ticket.save(update_fields=['status'])

    if request.content_type and 'application/json' in request.content_type:
        dashboard = get_dashboard_data()
        counts = _get_ticket_counts()
        return JsonResponse({
            'ticket_id': ticket.ticket_id,
            'status': ticket.status,
            'status_label': _ticket_display_status(ticket.status),
            'ticket_counts': counts,
            'multi_open_count': dashboard['customers_multiple_open_tickets_count'],
        })

    return redirect('customer_support')


@require_GET
def search_api(request):
    """JSON endpoint to search orders by phone, order ID, or AWB."""
    query = request.GET.get('q', '')
    search_type = request.GET.get('type', 'auto')
    try:
        result = search_customer_orders(query=query, search_type=search_type)
    except ValueError as exc:
        return JsonResponse({'error': str(exc)}, status=400)
    return JsonResponse(result)


@require_GET
def dashboard_api(request):
    """JSON endpoint returning live database dashboard metrics and alerts."""
    return JsonResponse(get_dashboard_data())


@require_GET
def suggest_reply_api(request):
    """JSON endpoint returning an editable suggested reply draft for an order."""
    order_id = request.GET.get('order_id', '').strip()
    if not order_id:
        return JsonResponse({'error': 'order_id query parameter is required.'}, status=400)

    order = Order.objects.filter(order_id__iexact=order_id).first()
    if not order:
        return JsonResponse({'error': f"Order '{order_id}' not found."}, status=404)

    try:
        suggestion = build_suggested_reply(order)
    except ValueError as exc:
        return JsonResponse({'error': str(exc)}, status=400)
    return JsonResponse(suggestion)
