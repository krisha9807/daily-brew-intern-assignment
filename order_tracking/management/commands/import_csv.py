import csv
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from order_tracking.models import Order, Ticket
from order_tracking.services import normalize_phone

DATA_DIR = Path(__file__).resolve().parent.parent.parent / 'data'
VALID_ORDER_STATUSES = {choice[0] for choice in Order.STATUS_CHOICES}
VALID_TICKET_STATUSES = {choice[0] for choice in Ticket.STATUS_CHOICES}


def _parse_optional_date(raw: str, row_label: str, field_name: str, required: bool = False) -> date | None:
    value = (raw or '').strip()
    if not value:
        if required:
            raise ValueError(f'{row_label}: missing required date {field_name}')
        return None
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f'{row_label}: invalid date for {field_name}: {value!r}') from exc


def _parse_datetime(raw: str, row_label: str) -> datetime:
    value = (raw or '').strip()
    if not value:
        raise ValueError(f'{row_label}: missing created_at')
    try:
        dt = datetime.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f'{row_label}: invalid created_at datetime: {value!r}') from exc
    if timezone.is_naive(dt):
        dt = timezone.make_aware(dt, timezone.get_current_timezone())
    return dt


def import_orders_csv(csv_path: Path) -> dict:
    """Import orders from CSV, skipping duplicate order_ids and invalid rows safely."""
    if not csv_path.exists():
        raise FileNotFoundError(f'Orders CSV not found: {csv_path}')

    existing_ids = set(Order.objects.values_list('order_id', flat=True))
    seen_in_file = set()
    to_create = []
    duplicates_skipped = 0
    invalid_skipped = 0
    errors = []

    with csv_path.open('r', encoding='utf-8', newline='') as handle:
        reader = csv.DictReader(handle)
        required_cols = {'order_id', 'customer_name', 'customer_phone', 'items_summary', 'total_amount', 'status', 'order_date'}
        if not reader.fieldnames or not required_cols.issubset(set(reader.fieldnames)):
            missing = sorted(required_cols - set(reader.fieldnames or []))
            raise ValueError(f'Orders CSV missing required columns: {", ".join(missing)}')

        for row_num, row in enumerate(reader, start=2):
            row_label = f'{csv_path.name} row {row_num}'
            try:
                order_id = (row.get('order_id') or '').strip()
                customer_name = (row.get('customer_name') or '').strip()
                phone = normalize_phone(row.get('customer_phone') or '')
                items_summary = (row.get('items_summary') or '').strip()
                status = (row.get('status') or '').strip().lower()
                raw_amount = (row.get('total_amount') or '').strip()

                if not order_id or not customer_name or not phone or not items_summary:
                    raise ValueError(f'{row_label}: missing required text field')
                if status not in VALID_ORDER_STATUSES:
                    raise ValueError(f'{row_label}: invalid status {status!r}')
                try:
                    total_amount = Decimal(raw_amount)
                except (InvalidOperation, ValueError) as exc:
                    raise ValueError(f'{row_label}: invalid total_amount {raw_amount!r}') from exc
                if total_amount < 0:
                    raise ValueError(f'{row_label}: negative total_amount {total_amount}')

                order_date = _parse_optional_date(row.get('order_date', ''), row_label, 'order_date', required=True)
                shipped_date = _parse_optional_date(row.get('shipped_date', ''), row_label, 'shipped_date')
                delivered_date = _parse_optional_date(row.get('delivered_date', ''), row_label, 'delivered_date')

                if order_id in existing_ids or order_id in seen_in_file:
                    duplicates_skipped += 1
                    continue

                seen_in_file.add(order_id)
                to_create.append(
                    Order(
                        order_id=order_id,
                        customer_name=customer_name,
                        customer_phone=phone,
                        customer_email=(row.get('customer_email') or '').strip(),
                        items_summary=items_summary,
                        total_amount=total_amount,
                        status=status,
                        courier=(row.get('courier') or '').strip(),
                        awb=(row.get('awb') or '').strip(),
                        order_date=order_date,
                        shipped_date=shipped_date,
                        delivered_date=delivered_date,
                    )
                )
            except ValueError as exc:
                invalid_skipped += 1
                errors.append(str(exc))

    if to_create:
        Order.objects.bulk_create(to_create, batch_size=500)

    return {
        'created': len(to_create),
        'duplicates_skipped': duplicates_skipped,
        'invalid_skipped': invalid_skipped,
        'errors': errors,
    }


def import_tickets_csv(csv_path: Path) -> dict:
    """Import tickets from CSV, skipping duplicate ticket_ids and invalid rows safely."""
    if not csv_path.exists():
        raise FileNotFoundError(f'Tickets CSV not found: {csv_path}')

    existing_ids = set(Ticket.objects.values_list('ticket_id', flat=True))
    order_lookup = dict(Order.objects.values_list('order_id', 'id'))
    seen_in_file = set()
    to_create = []
    duplicates_skipped = 0
    invalid_skipped = 0
    errors = []

    with csv_path.open('r', encoding='utf-8', newline='') as handle:
        reader = csv.DictReader(handle)
        required_cols = {'ticket_id', 'customer_phone', 'subject', 'status', 'created_at'}
        if not reader.fieldnames or not required_cols.issubset(set(reader.fieldnames)):
            missing = sorted(required_cols - set(reader.fieldnames or []))
            raise ValueError(f'Tickets CSV missing required columns: {", ".join(missing)}')

        for row_num, row in enumerate(reader, start=2):
            row_label = f'{csv_path.name} row {row_num}'
            try:
                ticket_id = (row.get('ticket_id') or '').strip()
                phone = normalize_phone(row.get('customer_phone') or '')
                subject = (row.get('subject') or '').strip()
                status = (row.get('status') or '').strip().lower()

                if not ticket_id or not phone or not subject:
                    raise ValueError(f'{row_label}: missing required field')
                if status not in VALID_TICKET_STATUSES:
                    raise ValueError(f'{row_label}: invalid ticket status {status!r}')

                created_at = _parse_datetime(row.get('created_at', ''), row_label)

                if ticket_id in existing_ids or ticket_id in seen_in_file:
                    duplicates_skipped += 1
                    continue

                seen_in_file.add(ticket_id)
                order_code = (row.get('order_id') or '').strip()
                linked_order_id = order_lookup.get(order_code) if order_code else None
                to_create.append(
                    Ticket(
                        ticket_id=ticket_id,
                        order_id=linked_order_id,
                        customer_phone=phone,
                        subject=subject,
                        description=(row.get('description') or '').strip(),
                        status=status,
                        created_at=created_at,
                    )
                )
            except ValueError as exc:
                invalid_skipped += 1
                errors.append(str(exc))

    if to_create:
        Ticket.objects.bulk_create(to_create, batch_size=500)

    return {
        'created': len(to_create),
        'duplicates_skipped': duplicates_skipped,
        'invalid_skipped': invalid_skipped,
        'errors': errors,
    }


class Command(BaseCommand):
    help = 'Import orders and tickets from CSV files into SQLite via Django ORM.'

    def add_arguments(self, parser):
        parser.add_argument('--orders', type=str, default=None, help='Path to orders CSV file.')
        parser.add_argument('--tickets', type=str, default=None, help='Path to tickets CSV file.')

    def handle(self, *args, **options):
        default_orders = DATA_DIR / 'generated_orders.csv'
        if not default_orders.exists():
            default_orders = DATA_DIR / 'orders.csv'

        default_tickets = DATA_DIR / 'generated_tickets.csv'
        if not default_tickets.exists():
            default_tickets = DATA_DIR / 'tickets.csv'

        orders_path = Path(options['orders']) if options['orders'] else default_orders
        tickets_path = Path(options['tickets']) if options['tickets'] else default_tickets

        try:
            order_stats = import_orders_csv(orders_path)
            ticket_stats = import_tickets_csv(tickets_path)
        except (FileNotFoundError, ValueError) as exc:
            raise CommandError(str(exc)) from exc

        self.stdout.write(
            f"Orders imported: {order_stats['created']} created, "
            f"{order_stats['duplicates_skipped']} duplicates skipped, "
            f"{order_stats['invalid_skipped']} invalid rows skipped."
        )
        self.stdout.write(
            f"Tickets imported: {ticket_stats['created']} created, "
            f"{ticket_stats['duplicates_skipped']} duplicates skipped, "
            f"{ticket_stats['invalid_skipped']} invalid rows skipped."
        )
