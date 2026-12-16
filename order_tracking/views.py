from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET

from .models import Order
from .services import build_suggested_reply, get_dashboard_data, search_customer_orders


def index(request):
    """Render the Order Tracking dashboard and customer search page."""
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
    return render(
        request,
        'order_tracking/index.html',
        {
            'dashboard': dashboard,
            'query': query,
            'search_type': search_type,
            'search_result': search_result,
            'error_message': error_message,
        },
    )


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
