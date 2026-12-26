import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from services.knowledge import MENU, DELIVERY, TABLES
from services.orders import price_order, OrderError
from database.db import init_db, SessionLocal
from services.booking import available_tables
from datetime import date, time, timedelta

def setup_module(): init_db()
def test_menu_exact_count_and_price():
    assert len(MENU)==23
    assert next(x for x in MENU if x['code']=='M1')['price']==1400
    assert next(x for x in MENU if x['code']=='K4')['price']==80
def test_delivery_fees(): assert DELIVERY['Clifton'][0]==100 and DELIVERY['PECHS'][0]==250
def test_cart_total_dine_in():
    sub,fee,total=price_order({'M3':2,'R1':2},'Dine-in'); assert (sub,fee,total)==(1180,0,1180)
def test_delivery_minimum():
    try: price_order({'S1':1},'Delivery','Clifton')
    except OrderError as e: assert 'Minimum' in str(e)
    else: assert False
def test_quantity_limit():
    try: price_order({'S1':21},'Dine-in')
    except OrderError: pass
    else: assert False
def test_unknown_delivery_area():
    try: price_order({'M3':2},'Delivery','Gulshan')
    except OrderError: pass
    else: assert False
def test_table_capacity_map(): assert TABLES[10][0]==10 and TABLES[8][0]==6
def test_past_date_availability_empty(): assert available_tables(date.today()-timedelta(days=1),time(19),2)==[]
def test_outside_reservation_window_empty(): assert available_tables(date.today()+timedelta(days=31),time(19),2)==[]
def test_knowledge_allergen_field(): assert next(x for x in MENU if x['code']=='S4')['allergens']=='Fish, gluten, egg'

def test_order_persists_and_complaint_validates():
    from services.orders import create_order, submit_complaint, cancel_order
    oid,total=create_order('Demo Customer','demo@example.test','03001234567',{'M3':2,'R1':1},'Dine-in')
    assert total==1140
    with SessionLocal() as db:
        from models.entities import Order, OrderItem, Customer
        saved=db.get(Order,oid)
        assert saved is not None and saved.total==1140
        assert db.query(OrderItem).filter_by(order_id=oid).count()==2
        assert db.get(Customer,'demo@example.test') is not None
    cid=submit_complaint(oid,'Food quality','Test complaint')
    assert cid.startswith('SC-C-')
    assert cancel_order(oid) is True

def test_reservation_persists_and_blocks_full_capacity_table():
    from services.booking import create_reservation, BookingError
    from models.entities import Reservation
    from datetime import date, time, timedelta
    d=date.today()+timedelta(days=2)
    with SessionLocal() as db:
        db.query(Reservation).filter_by(booking_date=d.isoformat()).delete(); db.commit()
    rid,table=create_reservation('Demo Guest','guest@example.test',d,time(19,0),10)
    assert table==10
    assert available_tables(d,time(19,0),10)==[]
    with SessionLocal() as db:
        saved=db.get(Reservation,rid)
        assert saved is not None and saved.table_no==10
    try:
        create_reservation('Second Guest','second@example.test',d,time(19,0),10)
    except BookingError:
        pass
    else:
        assert False, 'Overlapping reservation on the only 10-seat table must be rejected'

def test_wrong_order_id_returns_error():
    from tools.restaurant_tools import get_order_status
    assert 'error' in get_order_status('SC-O-NOTREAL')

def test_off_topic_question_is_safely_redirected():
    from agent.concierge import answer_local
    response=answer_local('Explain quantum computing')
    assert 'not available' in response.lower() or 'can help' in response.lower()

def test_parties_above_ten_have_no_availability():
    assert available_tables(date.today()+timedelta(days=1),time(19),11)==[]
