import asyncio
import base64
import html
import threading
import traceback
from datetime import date, time, datetime, timedelta
from uuid import uuid4

import streamlit as st
from sqlalchemy import text

from config import BASE_DIR, ADMIN_USERNAME, ADMIN_PASSWORD, OPENAI_API_KEY
from database.db import init_db, SessionLocal
from models.entities import Order, Reservation, Complaint, Feedback
from services.knowledge import MENU, DELIVERY, TABLES, INFO, ALLERGY
from services.orders import price_order, create_order, cancel_order, submit_complaint, OrderError
from services.booking import available_tables, create_reservation, cancel_reservation, BookingError
from agent.concierge import answer_local
from chat_tools import chat_agent, export_csv

# Apni asli details yahan likhein. Khali chhori hui cheez page par nahi dikhegi.
CONTACT_PHONE = ''
CONTACT_EMAIL = ''
SOCIAL_LINKS = {'Instagram': '', 'Facebook': ''}
ADDRESS = 'Block 4, Clifton, Karachi'

PAGES = ['Home', 'Explore Menu', 'Order Builder', 'Cart & Checkout', 'Reservations',
         'Live Availability', 'AI Concierge', 'Track Order', 'Feedback',
         'Restaurant Information', 'Admin Dashboard']
ORDER_STEPS = ['Pending', 'Confirmed', 'Preparing', 'Ready', 'Delivered']
VEGETARIAN = {'S2', 'S3', 'M4', 'M7', 'R1', 'R2', 'D1', 'D2', 'D3', 'K1', 'K2', 'K3', 'K4'}
ITEMS = {x['code']: x for x in MENU}
CATEGORIES = list(dict.fromkeys(x['category'] for x in MENU))
IMAGE_DIR = BASE_DIR / 'assets' / 'images'
MAX_QTY = 20

st.set_page_config(page_title='Saffron Courtyard', page_icon='✦', layout='wide',
                   initial_sidebar_state='auto')

CSS = '''<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Cormorant+Garamond:wght@600;700&display=swap');
:root{--maroon:#6B1E2E;--maroon-dark:#4A1320;--gold:#C9A14A;--cream:#FBF6EC;--beige:#EFE3CC;--ink:#2B2627}
.stApp{background:var(--cream);color:var(--ink);font-family:'Inter',sans-serif}
header[data-testid="stHeader"]{background:var(--cream)}
h1,h2,h3{font-family:'Cormorant Garamond',serif!important;color:var(--maroon)!important}
.stApp p,.stApp li,.stApp label{color:var(--ink)}
[data-testid="stSidebar"]{background:var(--maroon-dark)}
[data-testid="stSidebar"] p,[data-testid="stSidebar"] label,[data-testid="stSidebar"] span{color:#FBF6EC!important}
.brand{text-align:center;padding:8px 0 14px;border-bottom:1px solid rgba(201,161,74,.5);font-family:'Cormorant Garamond',serif}
.brand div{color:#E7C678!important;line-height:1.2}
input,textarea,[data-baseweb="select"]>div,[data-baseweb="input"],[data-baseweb="base-input"],[data-baseweb="textarea"]{background:#fff!important;color:var(--ink)!important}
input::placeholder,textarea::placeholder{color:#8a8083!important}
[data-baseweb="input"],[data-baseweb="select"]>div,[data-baseweb="textarea"]{border:1px solid #d8c7a5!important;border-radius:8px}
.stButton button,.stFormSubmitButton button{background:var(--maroon);border:1px solid var(--gold);border-radius:8px;font-weight:600;transition:.2s}
.stButton button p,.stFormSubmitButton button p{color:#fff!important}
.stButton button:hover,.stFormSubmitButton button:hover{background:var(--maroon-dark);transform:translateY(-1px);border-color:var(--gold)}
.stButton button:disabled{background:#b9aaa0}
[data-testid="stVerticalBlockBorderWrapper"]{border-color:#e3d3b2!important;border-radius:14px}
[data-testid="stForm"]{background:#fffdf8;border:1px solid #e3d3b2;border-radius:16px;padding:1.4rem}
[data-testid="stImage"] img{aspect-ratio:4/3;object-fit:cover;border-radius:12px}
[data-testid="stChatMessage"]{background:#fff;border:1px solid #e3d3b2;border-radius:16px;padding:1rem}
[data-testid="stBottom"]>div{background:var(--cream)}
[data-testid="stChatInput"]{background:#fff;border:2px solid var(--gold);border-radius:14px}
[data-testid="stMetric"]{background:#fff;border:1px solid #e3d3b2;border-radius:14px;padding:1rem}
.hero{border-radius:20px;padding:8rem 2rem;margin-bottom:1.5rem;background-size:cover;background-position:center;text-align:center;border:1px solid var(--gold)}
.hero h1{color:#FBF6EC!important;font-size:clamp(2.2rem,6vw,4.2rem);letter-spacing:3px}
.stApp .hero p{color:#F3E7CF;font-size:1.1rem}
.stApp .eyebrow{color:#9a7526;letter-spacing:3px;font-size:.72rem;font-weight:700;text-transform:uppercase}
.stApp .hero .eyebrow{color:#E7C678}
.band{background:linear-gradient(120deg,#4A1320,#6B1E2E);border:1px solid var(--gold);border-radius:18px;text-align:center;padding:2.2rem 1rem;margin:2rem 0 .8rem}
.stApp .band h2{color:#FBF6EC!important}.stApp .band p{color:#F3E7CF}.stApp .band .eyebrow{color:#E7C678}
.card{background:#fffdf8;border:1px solid #e3d3b2;border-radius:14px;padding:1.1rem;margin-bottom:.8rem;min-height:120px}
.stApp .price{color:var(--maroon);font-weight:700;font-size:1.15rem;margin:.2rem 0}
.stApp .muted{color:#6d6366;font-size:.86rem}
.badge{display:inline-block;padding:3px 12px;border-radius:20px;font-size:.8rem;font-weight:700}
.free{background:#e3f1e2;color:#1f5d2a}.busy{background:#f7e0e0;color:#8a1f2c}.na{background:#ece8e0;color:#6d6366}
.steps{display:flex;flex-wrap:wrap;gap:8px;margin:.6rem 0 1rem}
.step{padding:8px 14px;border-radius:20px;background:var(--beige);color:var(--ink);font-size:.85rem}
.step.on{background:var(--maroon);color:#fff}
</style>'''


# ---------- helpers ----------
def esc(value):
    return html.escape(str(value))


def image_path(code):
    """Asli photo (jpg/png/webp) ho to wo, warna placeholder SVG."""
    for ext in ('jpg', 'jpeg', 'png', 'webp', 'svg'):
        p = IMAGE_DIR / f'{code}.{ext}'
        if p.exists():
            return str(p)
    return None


def show_image(code):
    p = image_path(code)
    if p:
        st.image(p, use_container_width=True)


def section(eyebrow, title):
    st.markdown(f'<div style="text-align:center;margin-top:2rem"><p class="eyebrow">{eyebrow}</p>'
                f'<h2>{title}</h2></div>', unsafe_allow_html=True)


def show_credits():
    credits = IMAGE_DIR / 'CREDITS.txt'
    if credits.exists():
        with st.expander('Photo credits'):
            st.text(credits.read_text(encoding='utf-8'))


def heading(title, help_text):
    st.title(title)
    st.write(help_text)


def go_to(page):
    st.session_state.page = page


def change_qty(code, delta):
    qty = min(MAX_QTY, st.session_state.cart.get(code, 0) + delta)
    if qty > 0:
        st.session_state.cart[code] = qty
    else:
        st.session_state.cart.pop(code, None)


def remove_item(code):
    st.session_state.cart.pop(code, None)


def cart_count():
    return sum(st.session_state.cart.values())


def cart_subtotal():
    return sum(ITEMS[c]['price'] * q for c, q in st.session_state.cart.items())


def stepper(code, where, cols=None):
    qty = st.session_state.cart.get(code, 0)
    a, b, c = cols or st.columns([1, 1, 1])
    a.button('−', key=f'{where}_minus_{code}', on_click=change_qty, args=(code, -1),
             disabled=qty == 0, use_container_width=True)
    b.markdown(f"<p style='text-align:center;font-weight:700;padding-top:6px'>{qty}</p>",
               unsafe_allow_html=True)
    c.button('＋', key=f'{where}_plus_{code}', on_click=change_qty, args=(code, 1),
             disabled=qty >= MAX_QTY, use_container_width=True)


def ensure_extras_table():
    """Phone aur special request ke liye alag table, purana schema nahi badalta."""
    with SessionLocal() as db:
        db.execute(text('CREATE TABLE IF NOT EXISTS reservation_extras '
                        '(reservation_id VARCHAR PRIMARY KEY, phone VARCHAR, requests TEXT)'))
        db.commit()


def save_extras(rid, phone, requests):
    with SessionLocal() as db:
        db.execute(text('INSERT INTO reservation_extras VALUES (:i,:p,:r)'),
                   {'i': str(rid), 'p': phone, 'r': requests})
        db.commit()


@st.cache_resource
def ai_loop():
    """AI calls ke liye ek hi background event loop (Streamlit thread mein loop nahi hota)."""
    loop = asyncio.new_event_loop()
    threading.Thread(target=loop.run_forever, daemon=True).start()
    return loop


def ask_ai(prompt, history):
    try:
        if not OPENAI_API_KEY:
            return answer_local(prompt) + '\n\n_Local mode: .env mein API key add karein._'
        deps = st.session_state.setdefault('ai_deps', {'turn': 0})
        deps['turn'] += 1
        future = asyncio.run_coroutine_threadsafe(
            chat_agent().run(prompt, deps=deps, message_history=st.session_state.get('ai_history')),
            ai_loop())
        result = future.result(timeout=90)
        st.session_state.ai_history = result.all_messages()
        return str(getattr(result, 'output', None) or getattr(result, 'data', result))
    except Exception as e:
        print(f'AI ERROR: {type(e).__name__}: {e}')
        traceback.print_exc()
        return (answer_local(prompt) +
                '\n\n_AI service abhi available nahi, is liye local jawab diya gaya hai._')


# ---------- pages ----------
def home():
    hero = next((IMAGE_DIR / f'hero.{e}' for e in ('jpg', 'jpeg', 'png', 'webp')
                 if (IMAGE_DIR / f'hero.{e}').exists()), None)
    bg = 'linear-gradient(120deg,rgba(40,8,16,.82),rgba(107,30,46,.55))'
    if hero:
        mime = 'jpeg' if hero.suffix in ('.jpg', '.jpeg') else hero.suffix[1:]
        data = base64.b64encode(hero.read_bytes()).decode()
        bg += f',url(data:image/{mime};base64,{data})'
    st.markdown(f'<div class="hero" style="background-image:{bg}">'
                '<p class="eyebrow">Fine dining · Clifton, Karachi</p><h1>SAFFRON COURTYARD</h1>'
                '<p>Welcome. Pakistani warmth and continental favourites, served with care.</p></div>',
                unsafe_allow_html=True)
    a, b, c = st.columns(3)
    a.button('Explore Menu', on_click=go_to, args=('Explore Menu',), use_container_width=True)
    b.button('Reserve a Table', on_click=go_to, args=('Reservations',), use_container_width=True)
    c.button('Ask our AI Concierge', on_click=go_to, args=('AI Concierge',), use_container_width=True)
    cards = [('Opening hours', 'Sat–Thu · 12:00–23:00<br>Friday · 14:00–23:00'),
             ('Dine with us', f'{len(TABLES)} tables for every kind of gathering'),
             ('Home delivery', ', '.join(esc(x) for x in DELIVERY))]
    for col, (title, body) in zip(st.columns(3), cards):
        col.markdown(f'<div class="card"><b>{title}</b><p class="muted">{body}</p></div>',
                     unsafe_allow_html=True)
    section('From our kitchen', 'Signature dishes')
    favourites = [ITEMS[c] for c in ('M1', 'M3', 'B3', 'B2', 'M2', 'D1') if c in ITEMS]
    for start in range(0, len(favourites), 3):
        for col, item in zip(st.columns(3), favourites[start:start + 3]):
            with col, st.container(border=True):
                show_image(item['code'])
                st.subheader(item['name'])
                st.markdown(f'<p class="price">Rs {item["price"]:,}</p>', unsafe_allow_html=True)
                st.button('Add to Cart', key=f'fav_{item["code"]}', on_click=change_qty,
                          args=(item['code'], 1), use_container_width=True)
    section('Explore', 'Something for every craving')
    tiles = [('Starters', 'S2'), ('Barbecue & Breads', 'B1'), ('Desserts', 'D3'), ('Drinks', 'K1')]
    for col, (label, code) in zip(st.columns(4), tiles):
        with col:
            show_image(code)
            st.button(label, key=f'tile_{code}', on_click=go_to, args=('Explore Menu',),
                      use_container_width=True)
    st.markdown('<div class="band"><p class="eyebrow">AI Concierge</p><h2>Questions? Just ask.</h2>'
                '<p>Dishes, prices, allergens, delivery areas, opening hours and bookings.</p></div>',
                unsafe_allow_html=True)
    st.button('Chat with the Concierge', on_click=go_to, args=('AI Concierge',), use_container_width=True)
    st.caption(f'{ADDRESS} · Fictional restaurant for a student project · Photos are for illustration.')
    show_credits()


def explore_menu():
    heading('Explore the Menu', 'Search or pick a category, then press **Add to Cart** on any dish.')
    a, b, c = st.columns([2, 1, 1])
    q = a.text_input('Search dishes', placeholder='e.g. biryani or M3').strip().lower()
    cat = b.selectbox('Category', ['All'] + CATEGORIES)
    sort = c.selectbox('Sort by', ['Menu order', 'Price: low to high', 'Price: high to low'])
    veg = st.checkbox('Vegetarian options only')
    items = [x for x in MENU if (cat == 'All' or x['category'] == cat)
             and (q in x['name'].lower() or q in x['code'].lower())
             and (not veg or x['code'] in VEGETARIAN)]
    if sort != 'Menu order':
        items = sorted(items, key=lambda x: x['price'], reverse=sort.endswith('low'))
    if not items:
        st.info('No dish matches your search.')
    for category in CATEGORIES:
        group = [x for x in items if x['category'] == category]
        if not group:
            continue
        st.header(category)
        for start in range(0, len(group), 3):
            for col, item in zip(st.columns(3), group[start:start + 3]):
                code = item['code']
                with col, st.container(border=True):
                    show_image(code)
                    st.subheader(item['name'])
                    st.markdown(f'<p class="price">Rs {item["price"]:,}</p>'
                                f'<p class="muted">Allergens: {esc(item["allergens"])}<br>Code: {code}</p>',
                                unsafe_allow_html=True)
                    in_cart = st.session_state.cart.get(code, 0)
                    st.button(f'Add to Cart ({in_cart})' if in_cart else 'Add to Cart',
                              key=f'menu_{code}', on_click=change_qty, args=(code, 1),
                              disabled=in_cart >= MAX_QTY, use_container_width=True)
    st.warning(ALLERGY)
    if cart_count():
        st.button(f'View Cart · {cart_count()} item(s) · Rs {cart_subtotal():,}',
                  on_click=go_to, args=('Cart & Checkout',), use_container_width=True)


def order_builder():
    heading('Order Builder', '**1.** Choose quantities  →  **2.** Check your order  →  **3.** Checkout')
    left, right = st.columns([3, 2], gap='large')
    with left:
        for tab, category in zip(st.tabs(CATEGORIES), CATEGORIES):
            with tab:
                for item in (x for x in MENU if x['category'] == category):
                    with st.container(border=True):
                        a, b, *buttons = st.columns([2, 3, 1, 1, 1])
                        with a:
                            show_image(item['code'])
                        b.markdown(f'**{item["name"]}**  \nRs {item["price"]:,}')
                        stepper(item['code'], 'build', buttons)
    with right, st.container(border=True):
        st.header('Your order')
        if not st.session_state.cart:
            st.info('Nothing selected yet. Press ＋ next to a dish.')
            return
        for code, qty in st.session_state.cart.items():
            item = ITEMS[code]
            a, b, c = st.columns([1, 3, 1])
            with a:
                show_image(code)
            b.markdown(f'**{item["name"]}**  \n{qty} × Rs {item["price"]:,} = Rs {qty * item["price"]:,}')
            c.button('✕', key=f'bremove_{code}', on_click=remove_item, args=(code,), help='Remove')
        st.subheader(f'Total: Rs {cart_subtotal():,}')
        st.caption('Delivery fee, if any, is added at checkout.')
        st.button('Proceed to Checkout', on_click=go_to, args=('Cart & Checkout',),
                  use_container_width=True)


def checkout():
    heading('Cart & Checkout', 'Review your dishes, fill in your details and place the order.')
    last = st.session_state.get('last_order')
    if last:
        st.success(f'**Order confirmed!** Your Order ID is **{last[0]}** · Total Rs {last[1]:,}. '
                   'Save this ID to track your order.')
    if not st.session_state.cart:
        st.info('Your cart is empty.')
        st.button('Browse the Menu', on_click=go_to, args=('Explore Menu',))
        return
    for code, qty in list(st.session_state.cart.items()):
        item = ITEMS[code]
        with st.container(border=True):
            a, b, c, d = st.columns([1, 3, 2, 1])
            with a:
                show_image(code)
            b.markdown(f'**{item["name"]}**  \nRs {item["price"]:,} each  \n**Rs {item["price"] * qty:,}**')
            with c:
                stepper(code, 'cart')
            d.button('Remove', key=f'remove_{code}', on_click=remove_item, args=(code,))
    st.header('Checkout')
    order_type = st.radio('Service type', ['Delivery', 'Dine-in'], horizontal=True)
    area = st.selectbox('Delivery area', list(DELIVERY)) if order_type == 'Delivery' else ''
    try:
        sub, fee, total = price_order(st.session_state.cart, order_type, area)
        problem = None
    except OrderError as e:
        sub, fee, total, problem = cart_subtotal(), 0, cart_subtotal(), str(e)
    with st.form('checkout'):
        a, b = st.columns(2)
        name = a.text_input('Full name', placeholder='Your name')
        phone = b.text_input('Phone number', placeholder='03XX XXXXXXX')
        email = st.text_input('Email', placeholder='you@example.com')
        address = st.text_area('Delivery address', placeholder='House, street, block') \
            if order_type == 'Delivery' else ''
        notes = st.text_area('Special instructions (optional)', placeholder='e.g. less spicy')
        if problem:
            st.warning(problem)
        st.markdown(f'**Subtotal:** Rs {sub:,}  \n**Delivery fee:** Rs {fee:,}  \n### Total: Rs {total:,}')
        st.caption('Cash on delivery for home orders; cash or card for dine-in.')
        confirm = st.checkbox('I confirm the items, total and address are correct.')
        if st.form_submit_button('Place Order', use_container_width=True):
            if not confirm:
                st.error('Please tick the confirmation box first.')
            else:
                try:
                    oid, grand = create_order(name, email, phone, st.session_state.cart,
                                              order_type, address, area, notes)
                except OrderError as e:
                    st.error(str(e))
                else:
                    st.session_state.cart = {}
                    st.session_state.last_order = (oid, grand)
                    st.rerun()


def reservations():
    heading('Reserve a Table', 'Pick a date, time and guests first, then enter your details. '
                               'Each booking holds one table for 90 minutes.')
    ensure_extras_table()
    a, b, c = st.columns(3)
    d = a.date_input('Date', min_value=date.today(), max_value=date.today() + timedelta(days=30))
    t = b.time_input('Time', value=time(19, 0), step=900)
    party = c.number_input('Number of guests', min_value=1, max_value=10, value=2)
    free = available_tables(d, t, party)
    if free:
        st.success(f'{len(free)} suitable table(s) available.')
    else:
        st.error('No table available for this selection. Try another time.')
    with st.form('reservation'):
        name = st.text_input('Customer name', placeholder='Your full name')
        a, b = st.columns(2)
        email = a.text_input('Email', placeholder='you@example.com')
        phone = b.text_input('Phone number', placeholder='03XX XXXXXXX')
        table = st.selectbox('Table (smallest suitable is first)', free,
                             format_func=lambda n: f'Table {n} · {TABLES[n][0]} seats · {TABLES[n][1]}') \
            if free else None
        requests = st.text_area('Special requests (optional)', placeholder='e.g. birthday, high chair')
        agreed = st.checkbox('I understand the 90-minute booking and 2-hour cancellation policy.')
        if st.form_submit_button('Book Table', use_container_width=True):
            if not name.strip() or '@' not in email or not phone.strip() or not agreed:
                st.error('Enter your name, a valid email and phone number, and accept the policy.')
            elif table is None:
                st.error('No table is available. Choose another time.')
            else:
                try:
                    rid, number = create_reservation(name, email, d, t, party, table)
                except BookingError as e:
                    st.error(str(e))
                else:
                    save_extras(rid, phone.strip(), requests.strip())
                    st.success(f'**Reservation confirmed!** ID: **{rid}** · Table {number} · '
                               f'{d:%d %B %Y} at {t:%H:%M}')
    with st.expander('Cancel a reservation'):
        rid = st.text_input('Reservation ID', placeholder='Enter your reservation ID')
        if st.button('Cancel Reservation'):
            try:
                cancel_reservation(rid.strip())
                st.success('Reservation cancelled.')
            except BookingError as e:
                st.error(str(e))


def availability():
    heading('Live Availability', 'Choose date, time and guests, then press **Check Availability**.')
    with st.form('availability'):
        a, b, c = st.columns(3)
        d = a.date_input('Date', min_value=date.today(), max_value=date.today() + timedelta(days=30))
        t = b.time_input('Time', value=time(19, 0), step=900)
        party = c.number_input('Guests', min_value=1, max_value=10, value=2)
        st.form_submit_button('Check Availability', use_container_width=True)
    free = available_tables(d, t, party)
    if free:
        st.success(f'Yes! {len(free)} table(s) available for {party} guest(s).')
    else:
        st.error('Sorry, no table is available for this selection.')
    with SessionLocal() as db:
        rows = db.query(Reservation).filter_by(booking_date=d.isoformat(), status='Reserved').all()
    start = datetime.combine(d, t)
    busy = set()
    for r in rows:
        other = datetime.combine(d, time.fromisoformat(r.start_time))
        if start < other + timedelta(minutes=90) and other < start + timedelta(minutes=90):
            busy.add(r.table_no)
    cols = st.columns(5)
    for i, (n, (seats, loc)) in enumerate(TABLES.items()):
        if n in busy:
            css, label = 'busy', 'Reserved'
        elif n in free:
            css, label = 'free', 'Available'
        else:
            css, label = 'na', 'Too small' if seats < party else 'Unavailable'
        cols[i % 5].markdown(f'<div class="card"><h3>Table {n}</h3><span class="badge {css}">{label}</span>'
                             f'<p class="muted">{seats} seats · {esc(loc)}</p></div>', unsafe_allow_html=True)
    if free:
        st.button('Book a Table', on_click=go_to, args=('Reservations',))


def concierge():
    heading('AI Concierge', 'Ask about the menu, place an order, book a table or record a complaint right here.')
    suggestions = ['What are your opening hours?', 'Which dishes are vegetarian?',
                   'What are the delivery fees?']
    clicked = None
    for col, s in zip(st.columns(3), suggestions):
        if col.button(s, use_container_width=True):
            clicked = s
    if not st.session_state.chat:
        with st.chat_message('assistant'):
            st.markdown('Assalam o alaikum! How may I help you today?')
    for role, msg, stamp in st.session_state.chat:
        with st.chat_message(role):
            st.markdown(msg)
            st.caption(stamp)
    prompt = st.chat_input('Type your question here…') or clicked
    if prompt:
        history = list(st.session_state.chat)
        now = datetime.now().strftime('%H:%M')
        with st.chat_message('user'):
            st.markdown(prompt)
        with st.chat_message('assistant'), st.spinner('Concierge is typing…'):
            reply = ask_ai(prompt, history)
        st.session_state.chat += [('user', prompt, now),
                                  ('assistant', reply, datetime.now().strftime('%H:%M'))]
        st.rerun()
    if st.session_state.chat and st.button('Clear conversation'):
        st.session_state.chat = []
        st.session_state.pop('ai_history', None)
        st.session_state.pop('ai_deps', None)
        st.rerun()


def track_order():
    heading('Track Order', 'Enter the Order ID you received after placing your order.')
    with st.form('track'):
        oid = st.text_input('Order ID', placeholder='Paste your Order ID')
        check = st.form_submit_button('Track Order', use_container_width=True)
    if check:
        with SessionLocal() as db:
            o = db.get(Order, oid.strip())
        if not o:
            st.error('We could not find that Order ID. Please check it and try again.')
        else:
            st.success(f'Order {o.order_id} · {o.order_type} · Rs {o.total:,}')
            current = str(o.status)
            if current in ORDER_STEPS:
                steps = ''.join(f'<span class="step {"on" if s == current else ""}">{s}</span>'
                                for s in ORDER_STEPS)
                st.markdown(f'<div class="steps">{steps}</div>', unsafe_allow_html=True)
            st.info(f'Current status: **{current}**')
    with st.expander('Cancel an order'):
        cid = st.text_input('Order ID to cancel', placeholder='Orders can be cancelled within 5 minutes')
        if st.button('Request Cancellation'):
            try:
                cancel_order(cid.strip())
                st.success('Order cancelled.')
            except OrderError as e:
                st.error(str(e))


def stars(label, key):
    st.write(label)
    value = st.feedback('stars', key=key)
    return None if value is None else value + 1


def feedback():
    heading('Feedback', 'Tell us about your visit, or report a problem with an order.')
    general, complaint = st.tabs(['Share feedback', 'Order complaint'])
    with general, st.form('feedback', clear_on_submit=False):
        a, b = st.columns(2)
        name = a.text_input('Your name', placeholder='Your name')
        email = b.text_input('Your email', placeholder='you@example.com')
        a, b, c = st.columns(3)
        with a:
            food = stars('Food quality', 'r_food')
        with b:
            service = stars('Service', 'r_service')
        with c:
            overall = stars('Overall experience', 'r_overall')
        msg = st.text_area('Comments', placeholder='What did you enjoy? What can we improve?')
        if st.form_submit_button('Submit Feedback', use_container_width=True):
            if not name.strip() or '@' not in email or not msg.strip() or None in (food, service, overall):
                st.error('Please fill every field with a valid email and choose all three star ratings.')
            else:
                with SessionLocal() as db:
                    db.add(Feedback(feedback_id='SC-F-' + uuid4().hex[:8].upper(), name=name,
                                    email=email, rating=overall,
                                    message=f'[Food {food}/5 | Service {service}/5] {msg}'))
                    db.commit()
                st.success('Thank you! Your feedback has been recorded.')
    with complaint, st.form('complaint'):
        oid = st.text_input('Order ID', placeholder='Order ID from your confirmation')
        category = st.selectbox('Category', ['Food quality', 'Delivery', 'Service', 'Order accuracy', 'Other'])
        message = st.text_area('Describe the problem')
        if st.form_submit_button('Submit Complaint', use_container_width=True):
            try:
                if not message.strip():
                    raise OrderError('Please describe the issue.')
                cid = submit_complaint(oid.strip(), category, message)
                st.success(f'Complaint recorded: {cid}. A manager reviews complaints within two '
                           'working days. No refund, discount or free item is promised.')
            except OrderError as e:
                st.error(str(e))


def information():
    heading('Restaurant Information', 'Everything you need before your visit.')
    a, b = st.columns(2)
    with a, st.container(border=True):
        st.subheader('SAFFRON COURTYARD')
        st.write('Pakistani warmth and continental favourites in Clifton, Karachi.')
        st.markdown(f'📍 {ADDRESS}')
        if CONTACT_PHONE:
            st.markdown(f'📞 {CONTACT_PHONE}')
        if CONTACT_EMAIL:
            st.markdown(f'✉️ {CONTACT_EMAIL}')
        for label, url in SOCIAL_LINKS.items():
            if url:
                st.link_button(label, url)
    with b, st.container(border=True):
        st.subheader('Opening hours')
        st.markdown('Saturday to Thursday: **12:00–23:00**  \nFriday: **14:00–23:00**')
        st.subheader('Services')
        st.markdown('🍽️ Dine-in  \n📅 Table reservations  \n🛵 Home delivery  \n🤖 AI concierge')
    st.header('Delivery areas')
    for col, (area, (fee, eta)) in zip(st.columns(len(DELIVERY)), DELIVERY.items()):
        col.markdown(f'<div class="card"><b>{esc(area)}</b><p class="price">Rs {fee}</p>'
                     f'<p class="muted">{esc(eta)}</p></div>', unsafe_allow_html=True)
    st.header('Seating')
    cols = st.columns(5)
    for i, (n, (seats, loc)) in enumerate(TABLES.items()):
        cols[i % 5].markdown(f'<div class="card"><b>Table {n}</b><p class="muted">{seats} seats<br>{esc(loc)}</p></div>',
                             unsafe_allow_html=True)
    st.header('Policies and FAQs')
    with st.expander('Read restaurant policies'):
        st.write(INFO)
    st.warning(ALLERGY)


def admin():
    heading('Admin Dashboard', 'Staff only.')
    if not st.session_state.get('admin'):
        with st.form('admin_login'):
            u = st.text_input('Username', placeholder='Admin username')
            p = st.text_input('Password', type='password', placeholder='Admin password')
            if st.form_submit_button('Login', use_container_width=True):
                if u == ADMIN_USERNAME and p == ADMIN_PASSWORD:
                    st.session_state.admin = True
                    st.rerun()
                st.error('Wrong username or password.')
        return
    if st.button('Logout'):
        st.session_state.admin = False
        st.rerun()
    ensure_extras_table()
    with SessionLocal() as db:
        orders = db.query(Order).order_by(Order.created_at.desc()).all()
        bookings = db.query(Reservation).order_by(Reservation.booking_date.desc()).all()
        complaints = db.query(Complaint).all()
        reviews = db.query(Feedback).all()
        extras = {r[0]: (r[1], r[2]) for r in db.execute(text('SELECT * FROM reservation_extras'))}
        revenue = sum(o.total for o in orders if not str(o.status).lower().startswith('cancel'))
        a, b, c, d = st.columns(4)
        a.metric('Total orders', len(orders))
        b.metric('Reservations', len(bookings))
        c.metric('Order value (Rs)', f'{revenue:,}')
        d.metric('Feedback', len(reviews))
        t1, t2, t3, t4 = st.tabs(['Orders', 'Reservations', 'Complaints', 'Feedback'])
        with t1:
            st.dataframe([{'Order ID': o.order_id, 'Name': o.name, 'Phone': o.phone, 'Type': o.order_type,
                           'Total': o.total, 'Status': o.status, 'Created': str(o.created_at)}
                          for o in orders], use_container_width=True)
            if orders:
                with st.form('order_status'):
                    oid = st.selectbox('Order ID', [o.order_id for o in orders])
                    new = st.selectbox('New status', ORDER_STEPS + ['Cancelled'])
                    if st.form_submit_button('Update order status'):
                        db.get(Order, oid).status = new
                        db.commit()
                        st.rerun()
        with t2:
            st.dataframe([{'ID': r.reservation_id, 'Name': r.name, 'Phone': extras.get(r.reservation_id, ('', ''))[0],
                           'Date': r.booking_date, 'Time': r.start_time, 'Table': r.table_no,
                           'Guests': r.party_size, 'Status': r.status,
                           'Requests': extras.get(r.reservation_id, ('', ''))[1]}
                          for r in bookings], use_container_width=True)
            if bookings:
                with st.form('booking_status'):
                    rid = st.selectbox('Reservation ID', [r.reservation_id for r in bookings])
                    new = st.selectbox('New status', ['Reserved', 'Completed', 'Cancelled'])
                    if st.form_submit_button('Update reservation status'):
                        db.get(Reservation, rid).status = new
                        db.commit()
                        st.rerun()
        with t3:
            st.dataframe([{'ID': x.complaint_id, 'Order': x.order_id, 'Category': x.category,
                           'Message': x.message, 'Status': x.status} for x in complaints],
                         use_container_width=True)
        with t4:
            st.dataframe([{'Name': f.name, 'Rating': f.rating, 'Message': f.message} for f in reviews],
                         use_container_width=True)


# ---------- app ----------
init_db()
st.markdown(CSS, unsafe_allow_html=True)
st.session_state.setdefault('cart', {})
st.session_state.setdefault('chat', [])
st.session_state.setdefault('page', PAGES[0])

with st.sidebar:
    st.markdown('<div class="brand"><div style="font-size:30px">✦</div>'
                '<div style="font-size:32px;font-weight:700;letter-spacing:4px">SAFFRON</div>'
                '<div style="font-size:13px;letter-spacing:7px">COURTYARD</div></div>',
                unsafe_allow_html=True)
    page = st.radio('Navigation', PAGES, key='page')
    st.markdown('---')
    st.markdown(f'🛒 **Cart:** {cart_count()} item(s) · Rs {cart_subtotal():,}')

{'Home': home, 'Explore Menu': explore_menu, 'Order Builder': order_builder,
 'Cart & Checkout': checkout, 'Reservations': reservations, 'Live Availability': availability,
 'AI Concierge': concierge, 'Track Order': track_order, 'Feedback': feedback,
 'Restaurant Information': information, 'Admin Dashboard': admin}[page]()
export_csv()  # CSV files up to date rakhta hai