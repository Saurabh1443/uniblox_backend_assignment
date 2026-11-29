# Uniblox — Reliable Checkout and Rewards

Django/SQLite backend for cart, checkout, per-user milestone coupons, and an admin sales report. No frontend.

Design notes: [`DECISIONS.md`](DECISIONS.md)  
Endpoint reference: [`ApiDocumentation.md`](ApiDocumentation.md)

## Requirements

- Python 3.9+
- pip

## One command (venv + deps + migrate/seed + server)

```bash
cd uniblox_backend_assignment
./start.sh
```

Creates `.venv` if missing, installs `requirements.txt`, runs `migrate` (seeds users/products/carts), then `runserver` on `http://127.0.0.1:8000/`.

## Setup (manual)

```bash
cd uniblox_backend_assignment
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
```

Migrations seed:

- Users (admin + customers) and one cart per user  
- Catalog products (including limited-inventory SKUs)

Optional Django admin UI login (separate from seeded API users):

```bash
python manage.py createsuperuser
```

## Run

```bash
source .venv/bin/activate
python manage.py runserver
```

API base: `http://127.0.0.1:8000`  
Django admin: `http://127.0.0.1:8000/admin/`

## Seeded API users (after migrate)

| Role | Email (typical) | Notes |
|------|-----------------|--------|
| admin | `admin@example.com` | Use `user_id` / `admin_user_id` from DB (often `1`) |
| user | `alice@example.com`, `bob@example.com`, `carol@example.com` | Customers with carts |

Confirm ids:

```bash
python manage.py shell -c "from apps.users.models import User; print(list(User.objects.values_list('user_id','email','role')))"
```

## Quick smoke (curl)

List products:

```bash
curl -s http://127.0.0.1:8000/api/products/ | python -m json.tool
```

Add to cart (replace ids as needed):

```bash
curl -s -X POST http://127.0.0.1:8000/api/cart/items/ \
  -H 'Content-Type: application/json' \
  -d '{"user_id":2,"product_id":4,"quantity":1}' | python -m json.tool
```

Checkout (requires `Idempotency-Key`):

```bash
curl -s -X POST http://127.0.0.1:8000/api/checkout/ \
  -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: demo-key-001' \
  -d '{"user_id":2,"cart_id":2}' | python -m json.tool
```

Admin report:

```bash
curl -s http://127.0.0.1:8000/api/admin/report/ | python -m json.tool
```

Full request/response/error tables: [`ApiDocumentation.md`](ApiDocumentation.md).

## Tests

```bash
source .venv/bin/activate
python manage.py test
# or scoped:
python manage.py test apps.checkout.tests apps.carts.tests apps.orders.tests
```

Tests use an isolated in-memory SQLite DB (your `db.sqlite3` is not modified).

## Configuration

In `config/settings.py`:

- `COUPON_MILESTONE_N` (default `5`) — every nth placed order per user  
- `COUPON_PERCENT_OFF_X` (default `10`) — percent off on generated coupons  

## Project layout

```text
apps/
  users/      products/   carts/
  orders/     coupons/    checkout/
config/       # Django settings + root urls
ApiDocumentation.md
DECISIONS.md
```

## Admin operations (API)

- Generate coupon: `POST /api/admin/coupons/generate/` with `admin_user_id` + target `user_id`  
- Report: `GET /api/admin/report/` (read-only aggregates for `PLACED` orders)

Product inventory can also be edited in Django admin after `createsuperuser`.
