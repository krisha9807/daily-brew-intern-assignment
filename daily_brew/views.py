import json
from pathlib import Path

from django.conf import settings
from django.db.models import Count, Sum
from django.shortcuts import render

from brew_buddy.kb_loader import load_kb_entries
from brew_buddy.llm_service import get_gemini_model, is_api_configured
from order_tracking.models import Order, Ticket
from order_tracking.services import get_dashboard_data


def _build_order_charts() -> dict:
    """Compute real SQLite revenue-by-status and recent daily order volume for dashboard/analytics."""
    status_rows = (
        Order.objects.values('status')
        .annotate(count=Count('id'), revenue=Sum('total_amount'))
    )
    status_map = {row['status']: row for row in status_rows}
    ordered_statuses = [
        (Order.STATUS_DELIVERED, 'Delivered'),
        (Order.STATUS_SHIPPED, 'Shipped'),
        (Order.STATUS_PACKED, 'Packed'),
        (Order.STATUS_RETURNED, 'Returned'),
    ]

    revenue_bars = []
    max_rev = 0.0
    total_revenue = 0.0
    for code, label in ordered_statuses:
        row = status_map.get(code, {})
        rev = float(row.get('revenue') or 0.0)
        cnt = int(row.get('count') or 0)
        total_revenue += rev
        max_rev = max(max_rev, rev)
        revenue_bars.append({'status': code, 'label': label, 'count': cnt, 'revenue': rev})

    for bar in revenue_bars:
        bar['pct'] = round((bar['revenue'] / max_rev) * 100, 1) if max_rev > 0 else 0.0

    daily_rows = list(
        Order.objects.values('order_date')
        .annotate(count=Count('id'), revenue=Sum('total_amount'))
        .order_by('-order_date')[:7]
    )
    daily_rows.reverse()
    max_daily_rev = max((float(r['revenue'] or 0.0) for r in daily_rows), default=0.0)
    daily_bars = []
    for r in daily_rows:
        rev = float(r['revenue'] or 0.0)
        daily_bars.append({
            'date': r['order_date'].strftime('%b %d'),
            'count': int(r['count']),
            'revenue': rev,
            'pct': round((rev / max_daily_rev) * 100, 1) if max_daily_rev > 0 else 0.0,
        })

    return {
        'total_revenue': round(total_revenue, 2),
        'revenue_bars': revenue_bars,
        'daily_bars': daily_bars,
    }


def home(request):
    """Render the Daily Brew SaaS dashboard with live SQLite metrics, charts, and support overview."""
    total_orders = Order.objects.count()
    delivered_orders = Order.objects.filter(status=Order.STATUS_DELIVERED).count()
    pending_orders = Order.objects.filter(
        status__in=[Order.STATUS_PACKED, Order.STATUS_SHIPPED]
    ).count()
    total_tickets = Ticket.objects.count()
    in_progress_tickets = Ticket.objects.filter(status=Ticket.STATUS_IN_PROGRESS).count()
    resolved_tickets = Ticket.objects.filter(
        status__in=[Ticket.STATUS_RESOLVED, Ticket.STATUS_CLOSED]
    ).count()

    dashboard_data = get_dashboard_data()
    charts = _build_order_charts()
    recent_orders = Order.objects.order_by('-order_date', '-id')[:8]
    recent_tickets = Ticket.objects.select_related('order').order_by('-created_at', '-id')[:5]

    try:
        kb_count = len(load_kb_entries())
    except (FileNotFoundError, ValueError):
        kb_count = 0

    return render(
        request,
        'home.html',
        {
            'stats': {
                'total_orders': total_orders,
                'delivered_orders': delivered_orders,
                'pending_orders': pending_orders,
                'open_tickets': dashboard_data['open_tickets'],
                'in_progress_tickets': in_progress_tickets,
                'resolved_tickets': resolved_tickets,
                'total_tickets': total_tickets,
                'delayed_orders_count': dashboard_data['delayed_orders_count'],
                'multi_open_count': dashboard_data['customers_multiple_open_tickets_count'],
                'kb_count': kb_count,
                'total_revenue': charts['total_revenue'],
            },
            'charts': charts,
            'as_of_date': dashboard_data['as_of_date'],
            'recent_orders': recent_orders,
            'recent_tickets': recent_tickets,
            'delayed_preview': dashboard_data['delayed_orders'][:5],
            'api_configured': is_api_configured(),
        },
    )


def knowledge_base_view(request):
    """Display validated Brew Buddy knowledge base articles."""
    category_filter = request.GET.get('category', 'all').strip().lower() or 'all'
    try:
        entries = load_kb_entries()
    except (FileNotFoundError, ValueError):
        entries = []

    categories = sorted({e['category'] for e in entries})
    if category_filter != 'all':
        filtered = [e for e in entries if e['category'].lower() == category_filter]
    else:
        filtered = entries

    return render(
        request,
        'pages/knowledge_base.html',
        {
            'entries': filtered,
            'total_count': len(entries),
            'categories': categories,
            'category_filter': category_filter,
        },
    )


def analytics_view(request):
    """Display live SQLite order analytics and Part B evaluation metrics."""
    charts = _build_order_charts()
    dashboard_data = get_dashboard_data()
    summary_path = Path(settings.BASE_DIR) / 'eval' / 'evaluation_summary.json'
    eval_summary = None
    if summary_path.exists():
        try:
            eval_summary = json.loads(summary_path.read_text(encoding='utf-8'))
        except (OSError, json.JSONDecodeError):
            eval_summary = None

    return render(
        request,
        'pages/analytics.html',
        {
            'charts': charts,
            'dashboard': dashboard_data,
            'eval_summary': eval_summary,
        },
    )


def products_view(request):
    """Display real Daily Brew product KB details and top ordered items from SQLite."""
    try:
        kb_entries = load_kb_entries()
    except (FileNotFoundError, ValueError):
        kb_entries = []

    product_entries = [
        e for e in kb_entries if e['category'] in ('menu', 'products', 'dietary')
    ]
    top_items = list(
        Order.objects.values('items_summary')
        .annotate(order_count=Count('id'), revenue=Sum('total_amount'))
        .order_by('-order_count', 'items_summary')[:12]
    )

    return render(
        request,
        'pages/products.html',
        {
            'product_entries': product_entries,
            'top_items': top_items,
        },
    )


def settings_view(request):
    """Display non-sensitive Django, SQLite, and Gemini configuration status."""
    try:
        kb_count = len(load_kb_entries())
    except (FileNotFoundError, ValueError):
        kb_count = 0

    return render(
        request,
        'pages/settings.html',
        {
            'config': {
                'debug': settings.DEBUG,
                'database_engine': settings.DATABASES['default']['ENGINE'],
                'api_configured': is_api_configured(),
                'gemini_model': get_gemini_model(),
                'kb_count': kb_count,
                'order_count': Order.objects.count(),
                'ticket_count': Ticket.objects.count(),
            }
        },
    )
