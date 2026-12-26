import json, re
from uuid import uuid4
from datetime import datetime, timezone, timedelta
from database.db import SessionLocal
from models.entities import Order, MenuItem, Complaint, OrderItem, Customer
from services.knowledge import DELIVERY

class OrderError(ValueError): pass

def price_order(cart, order_type, area=''):
    if not cart: raise OrderError('Your cart is empty.')
    subtotal=0
    with SessionLocal() as db:
        for code,qty in cart.items():
            item=db.get(MenuItem,code)
            if not item: raise OrderError(f'Unknown menu item: {code}')
            if not isinstance(qty,int) or qty<1 or qty>20: raise OrderError('Each item quantity must be between 1 and 20.')
            subtotal += item.price*qty
    fee=0
    if order_type=='Delivery':
        if area not in DELIVERY: raise OrderError('Delivery is available only in Clifton, DHA, Saddar and PECHS.')
        fee=DELIVERY[area][0]
        if subtotal<800: raise OrderError('Minimum delivery order is Rs 800 before delivery fee.')
    return subtotal,fee,subtotal+fee

def create_order(name,email,phone,cart,order_type,address='',area='',instructions=''):
    if not name.strip() or not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+',email): raise OrderError('Enter a name and valid email address.')
    if not re.fullmatch(r'[0-9+()\- ]{7,20}',phone): raise OrderError('Enter a valid phone number.')
    if order_type=='Delivery' and not address.strip(): raise OrderError('Delivery address is required.')
    subtotal,fee,total=price_order(cart,order_type,area)
    with SessionLocal() as db:
        names={x.code:x.name for x in db.query(MenuItem).all()}
        payload=[{'code':c,'name':names[c],'quantity':q} for c,q in cart.items()]
        oid='SC-O-'+uuid4().hex[:8].upper()
        db.merge(Customer(email=email,name=name,phone=phone))
        db.add(Order(order_id=oid,name=name,email=email,phone=phone,address=address,area=area,order_type=order_type,items_json=json.dumps(payload),subtotal=subtotal,delivery_fee=fee,total=total,instructions=instructions))
        for row in payload:
            menu_item=db.get(MenuItem,row['code'])
            db.add(OrderItem(order_id=oid,item_code=row['code'],item_name=row['name'],quantity=row['quantity'],unit_price=menu_item.price))
        db.commit()
        if not db.get(Order,oid): raise OrderError('Database confirmation failed; order was not confirmed.')
    return oid,total

def cancel_order(oid):
    with SessionLocal() as db:
        o=db.get(Order,oid)
        if not o: raise OrderError('Order ID not found.')
        created=o.created_at.replace(tzinfo=timezone.utc) if o.created_at.tzinfo is None else o.created_at
        if datetime.now(timezone.utc)-created > timedelta(minutes=5): raise OrderError('Orders can only be cancelled within 5 minutes of confirmation.')
        o.status='Cancelled'; db.commit(); return True

def submit_complaint(oid,category,message):
    with SessionLocal() as db:
        o=db.get(Order,oid)
        if not o: raise OrderError('A valid Order ID is required.')
        created=o.created_at.replace(tzinfo=timezone.utc) if o.created_at.tzinfo is None else o.created_at
        if datetime.now(timezone.utc)-created > timedelta(hours=24): raise OrderError('Complaints must be submitted within 24 hours of the order.')
        cid='SC-C-'+uuid4().hex[:8].upper()
        db.add(Complaint(complaint_id=cid,order_id=oid,category=category,message=message)); db.commit(); return cid
