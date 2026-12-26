# SAFFRON COURTYARD — Luxury AI Restaurant Agent

A Streamlit restaurant concierge assignment built around the supplied 2-page Saffron Courtyard knowledge base. It includes SQLite persistence, order checkout, reservations, live table availability, complaints, feedback, admin reporting and a Pydantic AI integration with a local knowledge-based fallback.

## Requirements
- Windows 10/11
- Python 3.11 or newer (Python launcher `py` recommended)
- Internet connection for initial package installation; AI model calls additionally require a provider API key.

## Install and run
1. Extract the ZIP to a normal folder, e.g. `C:\Projects\restaurant_agent`.
2. Double-click `setup.bat`. It creates `.venv`, installs pinned packages and copies `.env.example` to `.env`.
3. Open `.env` in Notepad. Add your API key to `OPENAI_API_KEY`, set `AI_MODEL=openai:gpt-4o-mini`, and change `ADMIN_PASSWORD`.
4. Double-click `run.bat`. Open the local Streamlit URL printed in the terminal (normally http://localhost:8501).

The app works without an API key in local concierge mode. Pydantic AI model answers are enabled when a valid provider key and compatible model are configured. Never share `.env` or commit it to GitHub.

## Features
- 23 authoritative menu entries with exact prices and listed allergens.
- Search, category filtering, vegetarian filter, sorting and quantity controls (maximum 20 each).
- Dine-in and delivery checkout, approved areas/fees, Rs 800 delivery minimum, customer validation, explicit confirmation and unique Order IDs.
- Reservation date/time/party validation, table capacity, 90-minute overlap checks, smallest fitting table selection, 30-day window, 2-hour cancellation rule.
- Live availability from SQLite reservation records.
- Order tracking, five-minute order cancellation, complaints with valid Order ID and 24-hour window, general feedback.
- Admin dashboard; credentials are read from `.env`.

## Knowledge base fidelity
The supplied PDF does not provide dish descriptions or food photographs. The application explicitly displays that descriptions are unavailable and avoids unrelated/generated dish images. The PDF's listed allergens are reproduced, alongside its kitchen-wide allergen disclaimer. The source lists 23 menu items (4 starters, 7 mains, 5 barbecue/breads, 3 desserts, 4 drinks).

## Database
SQLite database `restaurant.db` is created on first launch and seeded with menu data. Orders, reservations, complaints and feedback persist across restarts. Delete the database only if you intentionally want to reset local assignment data.

## Admin
Default local development credentials are `admin` / `change-this-password` until changed in `.env`. Change them before presenting or deploying. Admin dashboard shows order, reservation, complaint and feedback records. This is a student-project local admin gate, not a hardened public deployment authentication system.

## Tests
From the project folder, activate the environment and run:
```
.venv\Scripts\activate
pytest -q
```
Tests cover menu seed data, key prices, delivery rules, cart totals, quantity limits, table capacities and reservation date bounds. For a full demo, manually exercise the Streamlit pages: create an order, reserve a table, refresh Live Availability, cancel within the allowed window, submit a complaint against the Order ID, then restart and verify persistence.

## Architecture
```
Streamlit UI (app.py)
   |-- agent/concierge.py (Pydantic AI + local fallback)
   |-- services/knowledge.py (authoritative PDF facts)
   |-- services/orders.py (checkout, cancellations, complaints)
   |-- services/booking.py (availability and reservations)
   |-- database/db.py + models/entities.py (SQLAlchemy + SQLite)
   `-- tests/ (pytest)
```

## Important scope notes
- The restaurant address is fictional as specified by the assignment.
- No dish descriptions or dish photos exist in the supplied knowledge base; the app does not invent them.
- Reservation start times are checked against opening time and last start time. Same-table overlapping 90-minute reservations are rejected.
- A real public deployment should add stronger authentication, CSRF/session controls, privacy controls, rate limiting, backups and operational monitoring.

## Troubleshooting
- `py` not found: install Python 3.11+ and enable the Python Launcher, then rerun setup.
- Port busy: run `streamlit run app.py --server.port 8502` from the activated environment.
- AI not answering: confirm `.env` is in the project root, API key is valid, model is supported, then restart Streamlit. Local concierge fallback remains available.
- Package installation error: upgrade pip inside `.venv` and rerun `pip install -r requirements.txt`.

## Assignment demo test table
| # | Scenario | Expected result | Automated coverage |
|---|---|---|---|
| 1 | Correct menu codes and prices | Exact source values displayed | Yes |
| 2 | Dine-in cart total | Correct subtotal and no delivery fee | Yes |
| 3 | Delivery order below Rs 800 | Checkout rejects it | Yes |
| 4 | Quantity greater than 20 | Validation rejects it | Yes |
| 5 | Delivery to an unlisted area | Validation rejects it | Yes |
| 6 | Reserve a 10-person party | Only table 10 is offered if free | Yes |
| 7 | Double-book table 10 for overlapping time | Second booking is rejected | Yes |
| 8 | Wrong Order ID | No order data is returned | Yes |
| 9 | Complaint with valid recent Order ID | Complaint ID is recorded | Yes |
| 10 | Off-topic question | Concierge redirects to restaurant topics | Yes |
| 11 | Reservation more than 30 days ahead | No availability is returned | Yes |
| 12 | Persistence | Order and reservation remain in SQLite | Yes |

The tests are automated business-logic/database tests. Browser rendering, Windows batch-file execution, external AI provider connectivity and full concurrent multi-process load testing have not been executed in this build environment.
