from order_tracking.services import get_dashboard_data


def nav_alerts(request):
    """Provide live SQLite notification counts for the global top navbar."""
    try:
        data = get_dashboard_data()
        open_tickets = data['open_tickets']
        delayed_orders = data['delayed_orders_count']
        multi_ticket_customers = data['customers_multiple_open_tickets_count']
    except Exception:
        open_tickets = 0
        delayed_orders = 0
        multi_ticket_customers = 0

    return {
        'nav_alerts': {
            'open_tickets': open_tickets,
            'delayed_orders': delayed_orders,
            'multi_ticket_customers': multi_ticket_customers,
            'total_alerts': open_tickets + delayed_orders,
        }
    }
