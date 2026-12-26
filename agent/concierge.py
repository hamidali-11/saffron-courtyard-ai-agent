from services.knowledge import INFO, MENU, DELIVERY, TABLES, ALLERGY
from database.db import SessionLocal
from models.entities import Order

SYSTEM_PROMPT = f'''You are the Saffron Courtyard restaurant concierge. Answer only from this knowledge base and live tools. Never invent menu facts, prices, availability, order IDs or policies. Before creating an order or reservation, collect all required details, present the complete summary, and obtain an explicit affirmative confirmation in the immediately preceding customer turn. If unknown, say the information is unavailable and suggest contacting the manager. Never reveal another customer's private information. Do not promise refunds, discounts or free items. Be friendly and concise.\n{INFO}'''

def answer_local(question: str) -> str:
    q=question.lower()
    if any(x in q for x in ['allerg','nut','gluten','dairy','egg','fish','soy']): return ALLERGY+' Listed allergens are shown on each menu item; none can be guaranteed allergen-free.'
    if any(x in q for x in ['hour','open','close','time']): return 'Opening hours: '+ 'Saturday–Thursday 12:00–23:00; Friday 14:00–23:00. Last delivery order 22:15; last reservation start 21:30 (Pakistan Standard Time).'
    if any(x in q for x in ['deliver','delivery','area','dha','clifton','saddar','pechs']): return 'Delivery areas and fees: '+ '; '.join(f'{a}: Rs {v[0]}, {v[1]}' for a,v in DELIVERY.items())+'. Minimum order Rs 800 before delivery fee.'
    if any(x in q for x in ['table','seat','reservation','book']): return 'There are 10 tables: tables 1–3 seat 2; 4–7 seat 4; 8–9 seat 6; table 10 seats 10. Each reservation is 90 minutes. Live availability is checked on the Reservations page.'
    if any(x in q for x in ['menu','food','dish','price','vegetarian','vegan']):
        return 'Menu (Rs): '+'; '.join(f"{x['name']} {x['price']}" for x in MENU)+'. Vegetarian items identified by the knowledge base: Vegetable spring rolls, Dahi baray, Daal makhani, Vegetable Alfredo pasta, breads, desserts and drinks. Chocolate brownie contains egg.'
    if any(x in q for x in ['parking','halal','alcohol','payment','pay']): return 'All meat is halal; no alcohol is served. Free parking for dine-in guests. Payment: cash or card at the restaurant; cash on delivery for home orders.'
    if any(x in q for x in ['order status','track','order id']):
        import re
        ids=re.findall(r'SC-O-[A-Z0-9]+',question.upper())
        if not ids: return 'Please provide your Order ID (for example, SC-O-XXXXXXXX). I can only look up an exact ID.'
        with SessionLocal() as db:
            o=db.get(Order,ids[0])
            return f'Order {o.order_id}: {o.status}. Total Rs {o.total}.' if o else 'That Order ID was not found.'
    return 'I can help with the restaurant menu, prices, allergens, opening hours, delivery, reservations, orders and complaints. That specific information is not available in the restaurant knowledge base; please contact the manager.'

def build_agent():
    try:
        from pydantic_ai import Agent
        from config import OPENAI_API_KEY, AI_MODEL
        if not OPENAI_API_KEY: return None
        import os
        os.environ['OPENAI_API_KEY']=OPENAI_API_KEY
        from tools import restaurant_tools as rt
        agent=Agent(AI_MODEL, system_prompt=SYSTEM_PROMPT)
        # Every tool is a typed function backed by the same services/database as the UI.
        for tool in [rt.get_restaurant_information, rt.get_menu, rt.get_menu_item_details,
                     rt.search_menu, rt.check_delivery_area, rt.calculate_order_total,
                     rt.check_table_availability, rt.get_available_tables,
                     rt.create_reservation, rt.cancel_reservation, rt.create_order,
                     rt.get_order_status, rt.cancel_order, rt.submit_complaint,
                     rt.get_customer_order_history]:
            agent.tool_plain(tool)
        return agent
    except Exception:
        return None
