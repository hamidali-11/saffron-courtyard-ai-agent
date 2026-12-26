"""Typed application tools shared by the Pydantic AI agent and UI services."""
from datetime import date, time
from services.knowledge import INFO, MENU, DELIVERY
from services.orders import price_order, create_order as _create_order, cancel_order as _cancel_order, submit_complaint as _complaint
from services.booking import available_tables, create_reservation as _create_reservation, cancel_reservation as _cancel_reservation
from database.db import SessionLocal
from models.entities import MenuItem, Order, Reservation, Customer
import json

def get_restaurant_information() -> str:
    """Return authoritative restaurant details, opening hours, payment and policies."""
    return INFO

def get_menu(category: str = "") -> list[dict]:
    """Return menu items with exact names, prices and listed allergens; optionally filter by category."""
    return [x for x in MENU if not category or x['category'].lower()==category.lower()]

def get_menu_item_details(code: str) -> dict:
    """Return details for an exact menu code."""
    item=next((x for x in MENU if x['code'].lower()==code.lower()),None)
    return item or {'error':'Menu item code not found.'}

def search_menu(query: str) -> list[dict]:
    """Search menu item names, codes and categories."""
    q=query.lower(); return [x for x in MENU if q in x['name'].lower() or q in x['code'].lower() or q in x['category'].lower()]

def check_delivery_area(area: str) -> dict:
    """Check approved delivery area, fee and estimated delivery time."""
    return {'area':area,'fee':DELIVERY[area][0],'estimated_time':DELIVERY[area][1]} if area in DELIVERY else {'error':'No delivery to this area.'}

def calculate_order_total(items: dict[str,int], order_type: str, area: str = '') -> dict:
    """Calculate subtotal, delivery fee and total with all quantity and minimum-order rules."""
    try:
        sub,fee,total=price_order(items,order_type,area); return {'subtotal':sub,'delivery_fee':fee,'total':total}
    except Exception as e: return {'error':str(e)}

def check_table_availability(booking_date: str, start_time: str, party_size: int) -> dict:
    """Check real table availability for a date, time and party size."""
    try: return {'available_tables':available_tables(date.fromisoformat(booking_date),time.fromisoformat(start_time),party_size)}
    except Exception as e: return {'error':str(e)}

def get_available_tables(booking_date: str, start_time: str, party_size: int) -> list[int]:
    """List available table numbers from the live reservation database."""
    try: return available_tables(date.fromisoformat(booking_date),time.fromisoformat(start_time),party_size)
    except Exception: return []

def create_reservation(name: str,email: str,booking_date: str,start_time: str,party_size: int,table_no: int = 0) -> dict:
    """Create a reservation after the customer has explicitly confirmed details."""
    try:
        rid,table=_create_reservation(name,email,date.fromisoformat(booking_date),time.fromisoformat(start_time),party_size,table_no or None)
        return {'reservation_id':rid,'table_no':table,'status':'Reserved'}
    except Exception as e: return {'error':str(e)}

def cancel_reservation(reservation_id: str) -> dict:
    """Cancel a reservation when at least two hours remain before its start."""
    try: _cancel_reservation(reservation_id); return {'status':'Cancelled'}
    except Exception as e: return {'error':str(e)}

def create_order(name: str,email: str,phone: str,items: dict[str,int],order_type: str,address: str = '',area: str = '',instructions: str = '') -> dict:
    """Create an order only after explicit customer confirmation in the conversation or checkout."""
    try:
        oid,total=_create_order(name,email,phone,items,order_type,address,area,instructions); return {'order_id':oid,'total':total,'status':'Confirmed'}
    except Exception as e: return {'error':str(e)}

def get_order_status(order_id: str) -> dict:
    """Look up the status of an exact Order ID without exposing unrelated customer data."""
    with SessionLocal() as db:
        o=db.get(Order,order_id)
        return {'order_id':o.order_id,'status':o.status,'total':o.total} if o else {'error':'Order ID not found.'}

def cancel_order(order_id: str) -> dict:
    """Cancel an order only within five minutes of confirmation."""
    try: _cancel_order(order_id); return {'status':'Cancelled'}
    except Exception as e: return {'error':str(e)}

def submit_complaint(order_id: str,category: str,message: str) -> dict:
    """Record a complaint for a valid order within 24 hours; no refund is authorized."""
    try: return {'complaint_id':_complaint(order_id,category,message),'status':'Pending manager review'}
    except Exception as e: return {'error':str(e)}

def get_customer_order_history(email: str, phone: str) -> list[dict]:
    """Return order history only after matching both the customer's email and phone number."""
    with SessionLocal() as db:
        customer=db.get(Customer,email)
        if not customer or customer.phone != phone: return []
        return [{'order_id':o.order_id,'status':o.status,'total':o.total,'created_at':str(o.created_at)} for o in db.query(Order).filter(Order.email==email,Order.phone==phone).order_by(Order.created_at.desc()).all()]
