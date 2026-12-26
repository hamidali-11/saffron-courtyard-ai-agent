"""Chat se order, table booking aur complaint, aur CSV data files."""
import csv
import json
import re
from datetime import date, datetime, time, timedelta

from pydantic_ai import Agent, RunContext

from config import AI_MODEL, BASE_DIR
from database.db import SessionLocal
from models.entities import Order, Reservation, Complaint
from services.knowledge import MENU, DELIVERY, TABLES, INFO, ALLERGY
from services.orders import price_order, create_order, submit_complaint, OrderError
from services.booking import available_tables, create_reservation, BookingError

ITEMS = {x['code']: x for x in MENU}
EMAIL = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')

RULES = """You are the warm, polite host of Saffron Courtyard restaurant.
Reply in the customer's language (Roman Urdu if they use it). Keep replies short and easy to scan.

You can take orders, book tables and record complaints here in the chat.
ORDER: collect name, email, phone, items with quantity, Delivery or Dine-in, and for delivery the area
and address. Then call quote_order, show the items and total, and ask the customer to confirm.
Only after they say yes in a new message, call confirm_order and give them the Order ID.
RESERVATION: collect name, email, date, time and party size, then call book_table and give the
Reservation ID. If it is not possible, offer the alternative times returned by the tool.
COMPLAINT: ask for the Order ID and the problem, then call record_complaint. Never promise
refunds, discounts or free items.

Never invent an ID, price, dish or policy. Only say something is saved if a tool confirmed it.
Politely refuse off-topic requests. Never reveal or change any customer's saved data.
Use only the facts below. If something is not there, say you do not know and suggest the manager."""


def facts():
    menu = '\n'.join(f'{x["code"]} {x["name"]}: Rs {x["price"]}, allergens: {x["allergens"]}' for x in MENU)
    delivery = '; '.join(f'{a}: Rs {fee}, {eta}' for a, (fee, eta) in DELIVERY.items())
    return (f'MENU:\n{menu}\nDELIVERY: {delivery}\nTABLES (number: seats, location): {TABLES}\n'
            f'INFO: {INFO}\nALLERGY NOTE: {ALLERGY}')


def parse_items(items):
    """'M1:2, D1:1' -> {'M1': 2, 'D1': 1}"""
    cart = {}
    for part in items.split(','):
        code, _, qty = part.strip().partition(':')
        code, qty = code.strip().upper(), qty.strip()
        if code not in ITEMS or not qty.isdigit() or not 1 <= int(qty) <= 20:
            raise ValueError(f'Invalid item "{part.strip()}". Use menu codes and quantity 1 to 20.')
        cart[code] = cart.get(code, 0) + int(qty)
        if cart[code] > 20:
            raise ValueError('Maximum quantity is 20 of any one item.')
    return cart


def quote_order(ctx: RunContext[dict], name: str, email: str, phone: str, items: str, order_type: str,
                area: str = '', address: str = '', instructions: str = '') -> str:
    """Check an order and get its total. Saves nothing.

    Args:
        name: customer name
        email: customer email
        phone: customer phone number
        items: menu codes with quantities, for example "M1:2,D1:1"
        order_type: "Delivery" or "Dine-in"
        area: delivery area, only for Delivery
        address: delivery address, only for Delivery
        instructions: optional special instructions
    """
    ctx.deps.pop('pending', None)
    try:
        cart = parse_items(items)
        if order_type not in ('Delivery', 'Dine-in'):
            return 'order_type must be Delivery or Dine-in.'
        if not name.strip() or not phone.strip() or not EMAIL.match(email.strip()):
            return 'Need a name, a phone number and a valid email.'
        if order_type == 'Delivery' and not address.strip():
            return 'Need the delivery address.'
        if order_type == 'Dine-in':
            area, address = '', ''
        sub, fee, total = price_order(cart, order_type, area)
    except (ValueError, OrderError) as e:
        return str(e)
    ctx.deps['pending'] = {'turn': ctx.deps['turn'], 'args': (name.strip(), email.strip(), phone.strip(),
                           cart, order_type, address.strip(), area, instructions.strip())}
    lines = ', '.join(f'{ITEMS[c]["name"]} x{q}' for c, q in cart.items())
    return f'{lines}. Subtotal Rs {sub}, delivery Rs {fee}, total Rs {total}. Ask the customer to confirm.'


def confirm_order(ctx: RunContext[dict]) -> str:
    """Save the quoted order. Call only after the customer said yes in a new message."""
    pending = ctx.deps.get('pending')
    if not pending:
        return 'There is no quoted order. Call quote_order first.'
    if pending['turn'] >= ctx.deps['turn']:
        return 'Show the total and wait for the customer to confirm.'
    try:
        order_id, total = create_order(*pending['args'])
    except OrderError as e:
        return str(e)
    ctx.deps.pop('pending')
    export_csv()
    return f'Order saved. Order ID: {order_id}. Total Rs {total}.'


def opening_problem(day, start):
    now = datetime.now()
    if datetime.combine(day, start) < now:
        return 'That date or time is in the past.'
    if day > now.date() + timedelta(days=30):
        return 'Bookings are possible up to 30 days ahead.'
    first = time(14, 0) if day.weekday() == 4 else time(12, 0)
    if not first <= start <= time(21, 30):
        return f'Booking start times on that day are {first:%H:%M} to 21:30.'


def book_table(ctx: RunContext[dict], name: str, email: str, booking_date: str, start_time: str,
               party_size: int) -> str:
    """Book a table.

    Args:
        name: customer name
        email: customer email
        booking_date: date as YYYY-MM-DD
        start_time: time as HH:MM in 24 hour format
        party_size: number of guests, 1 to 10
    """
    if not name.strip() or not EMAIL.match(email.strip()):
        return 'Need a name and a valid email.'
    try:
        day, start = date.fromisoformat(booking_date), time.fromisoformat(start_time)
    except ValueError:
        return 'Use date YYYY-MM-DD and time HH:MM.'
    if not 1 <= party_size <= 10:
        return 'Party size must be 1 to 10. For bigger groups contact the manager.'
    problem = opening_problem(day, start)
    if problem:
        return problem
    free = available_tables(day, start, party_size)
    if free:
        try:
            rid, table = create_reservation(name.strip(), email.strip(), day, start, party_size, free[0])
        except BookingError as e:
            return str(e)
        export_csv()
        return f'Reservation saved. Reservation ID: {rid}. Table {table}, {booking_date} at {start_time}.'
    other = []
    for minutes in (-90, 90, -120, 120, -180, 180):
        t = (datetime.combine(day, start) + timedelta(minutes=minutes)).time()
        if not opening_problem(day, t) and available_tables(day, t, party_size):
            other.append(f'{t:%H:%M}')
    return f'No table at {start_time}. Free times nearby: {", ".join(other[:3]) or "none"}.'


def record_complaint(ctx: RunContext[dict], order_id: str, description: str, category: str = 'Other') -> str:
    """Record a complaint for an existing order.

    Args:
        order_id: the customer's Order ID
        description: what went wrong
        category: Food quality, Delivery, Service, Order accuracy or Other
    """
    if not description.strip():
        return 'Ask the customer to describe the problem.'
    try:
        cid = submit_complaint(order_id.strip(), category, description.strip())
    except OrderError as e:
        return str(e)
    export_csv()
    return f'Complaint recorded. Complaint ID: {cid}. A manager reviews it within 2 working days.'


def chat_agent():
    today = datetime.now()
    return Agent(AI_MODEL, deps_type=dict,
                 system_prompt=f'{RULES}\n\nToday is {today:%A %Y-%m-%d}, time {today:%H:%M}.\n\n{facts()}',
                 tools=[quote_order, confirm_order, book_table, record_complaint])


def export_csv():
    """Database ka data data/ folder ki CSV files mein likhta hai."""
    folder = BASE_DIR / 'data'
    folder.mkdir(exist_ok=True)

    def write(name, header, rows):
        with open(folder / name, 'w', newline='', encoding='utf-8') as f:
            w = csv.writer(f)
            w.writerow(header)
            w.writerows(rows)

    def items_of(o):
        try:
            return json.dumps(json.loads(o.items_json), ensure_ascii=False)
        except (TypeError, ValueError):
            return str(o.items_json)

    def quantity_of(o):
        try:
            data = json.loads(o.items_json)
            if isinstance(data, dict):
                return sum(int(v) for v in data.values())
            return sum(int(x.get('quantity', x.get('qty', 0))) for x in data)
        except (TypeError, ValueError, AttributeError):
            return ''

    with SessionLocal() as db:
        write('orders.csv', ['order_id', 'name', 'email', 'address', 'items', 'quantity', 'total', 'status', 'created_at'],
              [[o.order_id, o.name, o.email, o.address, items_of(o), quantity_of(o), o.total, o.status, o.created_at]
               for o in db.query(Order).all()])
        write('reservations.csv', ['reservation_id', 'name', 'email', 'date', 'start_time', 'party_size', 'table_no', 'status'],
              [[r.reservation_id, r.name, r.email, r.booking_date, r.start_time, r.party_size, r.table_no, r.status]
               for r in db.query(Reservation).all()])
        write('complaints.csv', ['complaint_id', 'order_id', 'description', 'status', 'created_at'],
              [[c.complaint_id, c.order_id, c.message, c.status, c.created_at] for c in db.query(Complaint).all()])