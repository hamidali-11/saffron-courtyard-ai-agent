from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, DeclarativeBase
from config import DATABASE_URL

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
class Base(DeclarativeBase):
    pass

def init_db():
    from models.entities import MenuItem, Order, OrderItem, Customer, Reservation, Complaint, Feedback
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        if db.query(MenuItem).count() == 0:
            from services.knowledge import MENU
            db.add_all([MenuItem(code=x['code'], name=x['name'], category=x['category'], price=x['price'], allergens=x['allergens']) for x in MENU])
            db.commit()
