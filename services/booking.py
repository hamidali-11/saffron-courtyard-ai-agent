from datetime import date, datetime, time, timedelta
from uuid import uuid4
from sqlalchemy import select
from database.db import SessionLocal
from models.entities import Reservation
from services.knowledge import TABLES

class BookingError(ValueError): pass

def _open_time(day: date): return time(14,0) if day.weekday()==4 else time(12,0)
def available_tables(day: date, start: time, party_size: int):
    if day < date.today() or day > date.today()+timedelta(days=30): return []
    if party_size < 1 or party_size > 10: return []
    dt = datetime.combine(day,start)
    if start < _open_time(day) or start > time(21,30): return []
    if dt <= datetime.now(): return []
    with SessionLocal() as db:
        rows = db.scalars(select(Reservation).where(Reservation.booking_date==day.isoformat(), Reservation.status=='Reserved')).all()
        busy=[]
        requested_end=dt+timedelta(minutes=90)
        for r in rows:
            existing=datetime.combine(date.fromisoformat(r.booking_date),time.fromisoformat(r.start_time))
            if dt < existing+timedelta(minutes=90) and existing < requested_end: busy.append(r.table_no)
        return [n for n,(seats,_) in TABLES.items() if seats>=party_size and n not in busy]

def create_reservation(name,email,day,start,party_size,table_no=None):
    if day < date.today() or day > date.today()+timedelta(days=30): raise BookingError('Choose a date within the next 30 days.')
    if party_size>10: raise BookingError('Parties above 10 must contact the manager.')
    free=available_tables(day,start,party_size)
    if not free: raise BookingError('No suitable table is available for that time. Please choose another time.')
    chosen=table_no if table_no is not None else min(free,key=lambda n:TABLES[n][0])
    if chosen not in free: raise BookingError('That table is unavailable or cannot seat your party.')
    rid='SC-'+uuid4().hex[:8].upper()
    with SessionLocal() as db:
        # Recheck under write transaction to reduce double-booking races.
        db.connection().exec_driver_sql('BEGIN IMMEDIATE') if db.bind.dialect.name=='sqlite' else None
        free2=available_tables(day,start,party_size)
        if chosen not in free2: raise BookingError('That table was just booked. Please select another.')
        db.add(Reservation(reservation_id=rid,name=name,email=email,booking_date=day.isoformat(),start_time=start.strftime('%H:%M'),party_size=party_size,table_no=chosen))
        db.commit()
    return rid,chosen

def cancel_reservation(rid):
    with SessionLocal() as db:
        r=db.get(Reservation,rid)
        if not r: raise BookingError('Reservation ID not found.')
        dt=datetime.combine(date.fromisoformat(r.booking_date),time.fromisoformat(r.start_time))
        if dt-datetime.now() < timedelta(hours=2): raise BookingError('Reservations must be cancelled at least 2 hours ahead.')
        r.status='Cancelled'; db.commit(); return True
