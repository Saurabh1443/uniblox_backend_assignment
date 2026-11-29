# API Documentation

JSON HTTP API for the Uniblox checkout and rewards backend.  
Base URL (local): `http://127.0.0.1:8000`

**Notes**
- Auth is deferred; clients pass `user_id` / `admin_user_id` explicitly where needed.
- Money in order/cart responses is decimal strings (e.g. `"12.99"`). Catalog also exposes `price_cents` (integer minor units).
- CSRF is exempt on mutating cart/checkout/coupon endpoints for API clients.

---

## Products

### List / filter products

`GET /api/products/`

**Query parameters** (all optional; filters are additive)

| Param | Type | Description |
|-------|------|-------------|
| `id` | integer | Exact product id |
| `name` | string | Case-insensitive substring match (`icontains`) |

**Success — `200`**

```json
{
  "products": [
    {
      "product_id": 1,
      "name": "Limited Edition Mug",
      "description": "Ceramic mug with store logo. Limited stock.",
      "price": "12.99",
      "price_cents": 1299,
      "inventory": 2
    }
  ]
}
```

Empty match → `{"products": []}`.

**Examples**

```bash
# Full catalog
curl -s http://127.0.0.1:8000/api/products/ | python -m json.tool

# By id
curl -s 'http://127.0.0.1:8000/api/products/?id=1' | python -m json.tool

# By name substring
curl -s 'http://127.0.0.1:8000/api/products/?name=Mug' | python -m json.tool
```

**Errors**

| Status | When |
|--------|------|
| `400` | `id` present but not an integer |

---

## Cart

Carts are created with users (seed / signal). There is no separate “create cart” endpoint.

### Get cart

`GET /api/cart/?user_id=<id>`

**Query parameters**

| Param | Type | Required |
|-------|------|----------|
| `user_id` | integer | yes |

**Success — `200`**

```json
{
  "cart_id": 2,
  "user_id": 2,
  "items": [
    {
      "product_id": 1,
      "name": "Limited Edition Mug",
      "quantity": 2,
      "unit_price": "12.99",
      "line_total": "25.98",
      "inventory": 2
    }
  ],
  "total": "25.98",
  "is_empty": false
}
```

**Example**

```bash
curl -s 'http://127.0.0.1:8000/api/cart/?user_id=2' | python -m json.tool
```

**Errors**

| Status | When |
|--------|------|
| `400` | Missing `user_id` or not an integer |
| `404` | Cart for user not found |

---

### Add / set cart item (absolute quantity)

`POST /api/cart/items/`

Sets the line quantity to the value sent (not an increment). Soft inventory: `quantity` must be `<= product.inventory`.

**Body (JSON)**

| Field | Type | Required |
|-------|------|----------|
| `user_id` | integer | yes |
| `product_id` | integer | yes |
| `quantity` | integer | yes (≥ 1) |

```json
{
  "user_id": 2,
  "product_id": 1,
  "quantity": 2
}
```

**Success — `200`**  
Full cart payload (same shape as Get cart).

**Example**

```bash
curl -s -X POST http://127.0.0.1:8000/api/cart/items/ \
  -H 'Content-Type: application/json' \
  -d '{"user_id":2,"product_id":1,"quantity":2}' | python -m json.tool
```

**Errors**

| Status | When |
|--------|------|
| `400` | Invalid JSON; missing field; non-integer fields; `quantity < 1`; insufficient inventory (soft check) |
| `404` | Cart or product not found |

---

### Remove cart item

`DELETE /api/cart/items/<product_id>/`

**Path**

| Param | Type |
|-------|------|
| `product_id` | integer |

**Body (JSON)**

| Field | Type | Required |
|-------|------|----------|
| `user_id` | integer | yes |

```json
{ "user_id": 2 }
```

**Success — `200`**  
Full cart after removal.

**Example**

```bash
curl -s -X DELETE http://127.0.0.1:8000/api/cart/items/1/ \
  -H 'Content-Type: application/json' \
  -d '{"user_id":2}' | python -m json.tool
```

**Errors**

| Status | When |
|--------|------|
| `400` | Invalid JSON; missing/invalid `user_id` |
| `404` | Cart not found, or product not in cart |

---

## Checkout

### Place order

`POST /api/checkout/`

**Headers**

| Header | Required | Description |
|--------|----------|-------------|
| `Idempotency-Key` | yes | Client-generated key; same key + same body replays the same order |

**Body (JSON)**

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `user_id` | integer | yes | |
| `cart_id` | integer | yes | Must belong to `user_id` |
| `coupon_code` | string | no | Case-insensitive; omit/blank = no coupon |

```json
{
  "user_id": 2,
  "cart_id": 2,
  "coupon_code": "SAVE-XXXXXXXX"
}
```

**Success — `200`**

```json
{
  "user_id": 2,
  "cart_id": 2,
  "order": {
    "order_id": 1,
    "order_num": "ORD-ABCDEF1234",
    "user_id": 2,
    "status": "PLACED",
    "gross_total": "25.98",
    "discount_total": "2.60",
    "total": "23.38",
    "coupon_id": 1,
    "coupon_code": "SAVE-XXXXXXXX",
    "items": [
      {
        "product_id": 1,
        "product_name": "Limited Edition Mug",
        "unit_price": "12.99",
        "quantity": 2,
        "line_total": "25.98"
      }
    ]
  }
}
```

On success the cart is cleared (empty, reusable). Hard inventory check runs under row locks.

**Examples**

```bash
# Without coupon
curl -s -X POST http://127.0.0.1:8000/api/checkout/ \
  -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: demo-key-001' \
  -d '{"user_id":2,"cart_id":2}' | python -m json.tool

# With coupon (replace code from generate response)
curl -s -X POST http://127.0.0.1:8000/api/checkout/ \
  -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: demo-key-002' \
  -d '{"user_id":2,"cart_id":2,"coupon_code":"SAVE-XXXXXXXX"}' | python -m json.tool

# Replay same key → same order (no double charge)
curl -s -X POST http://127.0.0.1:8000/api/checkout/ \
  -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: demo-key-001' \
  -d '{"user_id":2,"cart_id":2}' | python -m json.tool
```

**Errors**

| Status | When |
|--------|------|
| `400` | Missing/invalid body; missing `Idempotency-Key`; empty cart; cart/user mismatch; coupon not owned / not available; `coupon_code` not a string |
| `400` | Insufficient stock: `{"error":"insufficient_inventory","items":[...]}` |
| `404` | User, cart, product, or coupon code not found |
| `409` | Idempotency key reused with different body, or key still in progress |

---

## Orders

### Get order(s)

`GET /api/orders/`

Pass **exactly one** of:

| Query | Type | Behavior |
|-------|------|----------|
| `order_id` | integer | That order (as a one-element list) |
| `user_id` | integer | That user’s orders; if user role is `admin`, **all** orders |

**Success — `200`**

```json
{
  "orders": [
    {
      "order_id": 1,
      "order_num": "ORD-ABCDEF1234",
      "user_id": 2,
      "status": "PLACED",
      "gross_total": "25.98",
      "discount_total": "0.00",
      "total": "25.98",
      "coupon_id": null,
      "coupon_code": null,
      "items": [ ... ]
    }
  ]
}
```

**Examples**

```bash
# By order_id
curl -s 'http://127.0.0.1:8000/api/orders/?order_id=1' | python -m json.tool

# By user_id (customer → that user's orders)
curl -s 'http://127.0.0.1:8000/api/orders/?user_id=2' | python -m json.tool

# By user_id when role is admin → all orders
curl -s 'http://127.0.0.1:8000/api/orders/?user_id=1' | python -m json.tool
```

**Errors**

| Status | When |
|--------|------|
| `400` | Neither or both of `order_id` / `user_id`; non-integer values |
| `404` | Order or user not found |

---

## Admin — coupons

### Generate milestone coupon

`POST /api/admin/coupons/generate/`

Creates one per-user coupon for the oldest unrewarded milestone when the user has enough `PLACED` orders (`n` / `x` from settings).

**Body (JSON)**

| Field | Type | Required |
|-------|------|----------|
| `admin_user_id` | integer | yes (must be role `admin`) |
| `user_id` | integer | yes (target customer) |

```json
{
  "admin_user_id": 1,
  "user_id": 2
}
```

**Success — `201`**

```json
{
  "coupon_id": 1,
  "code": "SAVE-XXXXXXXX",
  "user_id": 2,
  "percent_off": 10,
  "milestone": 5,
  "status": "available"
}
```

**Example**

```bash
curl -s -X POST http://127.0.0.1:8000/api/admin/coupons/generate/ \
  -H 'Content-Type: application/json' \
  -d '{"admin_user_id":1,"user_id":2}' | python -m json.tool
```

**Errors**

| Status | When |
|--------|------|
| `400` | Invalid JSON / fields; no eligible milestone |
| `403` | `admin_user_id` is not an admin |
| `404` | Admin or target user not found |

---

## Admin — report

### Store summary (read-only)

`GET /api/admin/report/`

No query params. Aggregates `PLACED` orders and coupon status counts. Does not mutate state.

**Success — `200`**

```json
{
  "total_orders": 8,
  "gross_revenue": "163.95",
  "total_discounts": "1.30",
  "net_revenue": "162.65",
  "coupons": {
    "generated": 2,
    "available": 1,
    "redeemed": 1
  },
  "units_by_product": [
    {
      "product_id": 1,
      "product_name": "Limited Edition Mug",
      "quantity_sold": 1
    }
  ]
}
```

**Example**

```bash
curl -s http://127.0.0.1:8000/api/admin/report/ | python -m json.tool
```

**Errors**

| Status | When |
|--------|------|
| `500` | Unexpected failure: `{"error":"report_unavailable"}` |

---

## Django admin (non-JSON)

`GET /admin/` — Django admin UI (products inventory, coupons, idempotency records, etc.). Not part of the JSON API surface above.
