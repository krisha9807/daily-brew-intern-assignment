import argparse
import csv
import random
from datetime import date, datetime, time, timedelta
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent / 'data'
DEFAULT_BASE_ORDERS = DATA_DIR / 'orders.csv'
DEFAULT_BASE_TICKETS = DATA_DIR / 'tickets.csv'
DEFAULT_OUT_ORDERS = DATA_DIR / 'generated_orders.csv'
DEFAULT_OUT_TICKETS = DATA_DIR / 'generated_tickets.csv'

FIRST_NAMES = (
    'Aarav', 'Aditi', 'Ananya', 'Arjun', 'Diya', 'Ishaan', 'Kabir', 'Kavya',
    'Meera', 'Neha', 'Pranav', 'Priya', 'Riya', 'Rohan', 'Sanya', 'Siddharth',
    'Sneha', 'Tanvi', 'Varun', 'Vikram',
)
LAST_NAMES = (
    'Agarwal', 'Bhat', 'Desai', 'Gupta', 'Iyer', 'Joshi', 'Kapoor', 'Kulkarni',
    'Mehta', 'Menon', 'Nair', 'Patel', 'Rao', 'Reddy', 'Sharma', 'Singh', 'Verma',
)
ITEMS = (
    ('Chikmagalur Arabica Medium 250g', 480.00),
    ('Chikmagalur Arabica Dark 250g', 490.00),
    ('Chikmagalur Arabica Light 250g', 480.00),
    ('Swiss Water Decaf Espresso 250g', 540.00),
    ('Classic Cold Brew Bottle', 240.00),
    ('Vanilla Sweet Cream Cold Brew', 270.00),
    ('Cafe Latte + Almond Milk', 290.00),
    ('Dark Chocolate Mocha', 270.00),
    ('Iced Matcha Latte', 290.00),
)
COURIERS = (
    ('BlueDart', 'BD'),
    ('Delhivery', 'DL'),
    ('DTDC', 'DT'),
    ('XpressBees', 'XB'),
)
TICKET_SUBJECTS = (
    'Delivery status inquiry',
    'Grind customization request',
    'Courier AWB update needed',
    'Damaged cup replacement request',
    'Invoice copy request',
    'Refund processing question',
)


def _read_csv_rows(path: Path) -> tuple[list[str], list[dict]]:
    with path.open('r', encoding='utf-8', newline='') as handle:
        reader = csv.DictReader(handle)
        return list(reader.fieldnames or []), list(reader)


def generate_dataset(
    total_orders: int = 1000,
    total_tickets: int = 160,
    seed: int = 42,
    reference_date: date = date(2026, 12, 16),
    base_orders_path: Path = DEFAULT_BASE_ORDERS,
    base_tickets_path: Path = DEFAULT_BASE_TICKETS,
    out_orders_path: Path = DEFAULT_OUT_ORDERS,
    out_tickets_path: Path = DEFAULT_OUT_TICKETS,
) -> tuple[int, int]:
    """Generate reproducible orders and tickets while preserving all base sample rows."""
    rng = random.Random(seed)
    order_fields, base_orders = _read_csv_rows(base_orders_path)
    ticket_fields, base_tickets = _read_csv_rows(base_tickets_path)

    existing_order_ids = {row['order_id'] for row in base_orders}
    existing_ticket_ids = {row['ticket_id'] for row in base_tickets}

    # Build a pool of ~320 repeat customers so multiple orders & tickets naturally cluster
    customer_pool = []
    for idx in range(320):
        fname = rng.choice(FIRST_NAMES)
        lname = rng.choice(LAST_NAMES)
        phone = f'9{rng.randint(100000000, 999999999)}'
        email = f'{fname.lower()}.{lname.lower()}{idx}@example.com'
        customer_pool.append((f'{fname} {lname}', phone, email))

    orders = list(base_orders)
    next_order_num = 1001 + len(base_orders)
    while len(orders) < total_orders:
        order_id = f'ORD-{next_order_num}'
        next_order_num += 1
        if order_id in existing_order_ids:
            continue
        existing_order_ids.add(order_id)

        name, phone, email = rng.choice(customer_pool)
        item_name, unit_price = rng.choice(ITEMS)
        qty = rng.choices([1, 2, 3], weights=[0.65, 0.25, 0.10])[0]
        total_amount = f'{unit_price * qty:.2f}'
        items_summary = f'{item_name} x{qty}' if qty > 1 else item_name

        status = rng.choices(
            ['delivered', 'shipped', 'packed', 'returned'],
            weights=[0.55, 0.22, 0.15, 0.08],
        )[0]
        days_ago = rng.randint(0, 45)
        order_dt = reference_date - timedelta(days=days_ago)

        courier = ''
        awb = ''
        shipped_str = ''
        delivered_str = ''

        if status in ('shipped', 'delivered', 'returned'):
            courier_name, awb_prefix = rng.choice(COURIERS)
            courier = courier_name
            awb = f'{awb_prefix}{rng.randint(100000000, 999999999)}'
            ship_dt = min(reference_date, order_dt + timedelta(days=rng.randint(0, 2)))
            shipped_str = ship_dt.isoformat()
            if status in ('delivered', 'returned'):
                deliv_dt = min(reference_date, ship_dt + timedelta(days=rng.randint(1, 5)))
                delivered_str = deliv_dt.isoformat()
        elif rng.random() < 0.4:
            courier_name, awb_prefix = rng.choice(COURIERS)
            courier = courier_name
            awb = f'{awb_prefix}{rng.randint(100000000, 999999999)}'

        orders.append({
            'order_id': order_id,
            'customer_name': name,
            'customer_phone': phone,
            'customer_email': email,
            'items_summary': items_summary,
            'total_amount': total_amount,
            'status': status,
            'courier': courier,
            'awb': awb,
            'order_date': order_dt.isoformat(),
            'shipped_date': shipped_str,
            'delivered_date': delivered_str,
        })

    tickets = list(base_tickets)
    next_ticket_num = 2001 + len(base_tickets)
    synthetic_orders = orders[len(base_orders):] or orders
    while len(tickets) < total_tickets:
        ticket_id = f'TKT-{next_ticket_num}'
        next_ticket_num += 1
        if ticket_id in existing_ticket_ids:
            continue
        existing_ticket_ids.add(ticket_id)

        linked_order = rng.choice(synthetic_orders)
        order_dt = date.fromisoformat(linked_order['order_date'])
        created_dt = datetime.combine(
            min(reference_date, order_dt + timedelta(days=rng.randint(0, 5))),
            time(rng.randint(8, 20), rng.randint(0, 59)),
        )
        t_status = rng.choices(
            ['open', 'in_progress', 'resolved', 'closed'],
            weights=[0.40, 0.20, 0.20, 0.20],
        )[0]
        subject = rng.choice(TICKET_SUBJECTS)
        tickets.append({
            'ticket_id': ticket_id,
            'order_id': linked_order['order_id'],
            'customer_phone': linked_order['customer_phone'],
            'subject': subject,
            'description': f"Support inquiry regarding {linked_order['order_id']} ({linked_order['status']}).",
            'status': t_status,
            'created_at': created_dt.isoformat(),
        })

    out_orders_path.parent.mkdir(parents=True, exist_ok=True)
    with out_orders_path.open('w', encoding='utf-8', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=order_fields)
        writer.writeheader()
        writer.writerows(orders)

    with out_tickets_path.open('w', encoding='utf-8', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=ticket_fields)
        writer.writeheader()
        writer.writerows(tickets)

    return len(orders), len(tickets)


def main():
    parser = argparse.ArgumentParser(description='Generate reproducible Daily Brew orders and tickets CSVs.')
    parser.add_argument('--orders', type=int, default=1000, help='Total orders to output (default: 1000).')
    parser.add_argument('--tickets', type=int, default=160, help='Total tickets to output (default: 160).')
    parser.add_argument('--seed', type=int, default=42, help='Random seed (default: 42).')
    args = parser.parse_args()

    order_count, ticket_count = generate_dataset(
        total_orders=args.orders,
        total_tickets=args.tickets,
        seed=args.seed,
    )
    print(f'Generated {order_count} orders -> {DEFAULT_OUT_ORDERS}')
    print(f'Generated {ticket_count} tickets -> {DEFAULT_OUT_TICKETS}')


if __name__ == '__main__':
    main()
