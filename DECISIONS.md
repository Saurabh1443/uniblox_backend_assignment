# Design Decisions

## Decision: Plain Django views instead of Django REST Framework

**Context:** The service exposes a JSON HTTP API (carts, checkout, orders, coupons, admin report). We needed an API layer without pulling in more stack than the timebox requires.

**Options considered:**
- Django REST Framework (serializers, viewsets, browsable API)
- Plain Django views returning `JsonResponse` / parsing JSON from `request.body`

**Choice:** Plain Django views only; no DRF dependency.

**Why:** The assignment grades checkout invariants, concurrency, idempotency, and coupons—not API framework fluency. DRF would add serializers, settings, and another package to learn/debug under a 4–6 hour cap. Django’s `JsonResponse` and manual validation keep the request/response path obvious and easy to explain in follow-up discussion.

**Consequences:** Slightly more boilerplate for request parsing and response shaping. No browsable API out of the box. Error contracts and serializers (if any) are hand-rolled—acceptable for a focused backend assignment.

## Decision: Product price as integer; order money as Decimal

**Context:** The assignment forbids floating-point money math. Catalog prices and order totals (after percent coupons) both need precise representation.

**Options considered:**
- All money as integers (cents) end-to-end
- All money as `DecimalField`
- Hybrid: integer catalog price; `Decimal` on order / order lines / discounts

**Choice:** `Product.price` stays integer (minor units). `Order` / `OrderItem` money fields use `DecimalField(decimal_places=2)`. Never use Python `float` for money.

**Why:** Catalog stays simple; percent-off totals can land on fractional major units without inventing a second rounding story in integer cents. Checkout converts product integers → `Decimal` when snapshotting lines.

**Consequences:** Two representations in the system—conversion must be explicit at checkout. Discount uses `Decimal` + `ROUND_HALF_UP` to 2 dp (see coupon section below).

## Decision: Coupon discount applies to order total, not line items

**Context:** A valid coupon (e.g. 10% off) may be supplied at checkout. We must decide whether discount mutates each line or only the order totals.

**Options considered:**
- Apply percent to each `OrderItem.line_total` (and sum)
- Apply percent once to `gross_total`; leave line snapshots undiscounted

**Choice:** **Order-level discount only.**
- `line_total = unit_price * quantity` (full price snapshot, no coupon)
- `gross_total = sum(line_total)`
- `discount_total = (gross_total * percent_off / 100).quantize(0.01, ROUND_HALF_UP)`
- `total = max(gross_total - discount_total, 0)`
- Cart / cart items never store coupon state
- Optional `coupon_code` on checkout; codes matched case-insensitively (stored uppercase)
- Lock coupon with `select_for_update`, create order with FK, then mark `redeemed` in the same `atomic()`

**Why:** Assignment requires explaining how the total was calculated and that discount never makes the order negative. One discount on the order is deterministic, easy to report (`gross` / `discounts` / `net`), and avoids pennies drifting across lines. Line items remain a clean “what was purchased at what unit price.”

**Consequences:** UI that shows “per-line discounted price” would derive it for display only; DB lines stay pre-discount. Reporting uses `Order.discount_total`, not item fields.

## Decision: Order model — PLACED only, snapshots, optional coupon FK

**Context:** Checkout creates an order that must survive later product price/inventory changes.

**Choice:** `Order` with `status=PLACED` only; `order_num` generated via `Order.generate_order_num()`; `gross_total` / `discount_total` / `total`; nullable `coupon` FK. `OrderItem` stores `product` (PROTECT), `product_name`, `unit_price`, `quantity`, `line_total`.

**Why:** No shipping workflow in scope. Snapshots + order-level money satisfy “explain what was purchased and how total was calculated.”

**Consequences:** Shipping/cancel flows deferred. Minimal `Coupon` model exists so the FK can be migrated; redeem/milestone fields come in the coupons phase.

## Decision: Standalone User model (not Django AUTH_USER_MODEL)

**Context:** Carts and orders must belong to a seeded user. Auth is out of scope for the assignment.

**Options considered:**
- Replace `AUTH_USER_MODEL` with a custom Django auth user
- Standalone `users.User` model used only as a domain owner FK

**Choice:** Standalone `User` with `email`, `name`, auto `user_id`, and `role` (`user` / `admin` via `TextChoices`).

**Why:** No login/session/password flows are required. Swapping `AUTH_USER_MODEL` after initial migrations is painful. A simple domain user keeps ownership clear without auth machinery.

**Consequences:** Admin vs customer is a `role` field we check in views later (not Django permissions). `email` is unique so seeds and lookups stay deterministic.

## Decision: One cart per user via seed + post_save (+ atomic on API create)

**Context:** Every customer needs a basket. Add-to-cart should attach items to an existing cart; an empty cart is still a cart with zero lines. Creating a user without a cart would break that flow.

**Options considered:**
- Create cart only on first "add to cart" (lazy)
- `post_save` on User to create a cart (profile-style side effect)
- Outbox / retry table if cart creation fails after user commit
- Create user + cart in one `transaction.atomic()` in the service layer

**Choice:**
- **Seed:** create one cart for each seeded user in a carts data migration (signals do not run on `bulk_create`).
- **Runtime:** `post_save` on `User` (`created=True`) creates a cart via `get_or_create`.
- **API user create (intended):** wrap user + cart in one `atomic()` block so a failed cart insert rolls back the user; signal remains belt-and-suspenders with `get_or_create`.

**Why:** Matches common ecommerce UX (same cart, items come and go). `post_save` mirrors User→Profile. Prefer in-process `atomic()` over an outbox for this timebox; under autocommit a failed signal can leave a user without a cart—hence atomic create + ensure-cart on access later. Outbox/backoff is the multi-service evolution path, not required here.

**Consequences:** Exactly one durable cart row per user. Emptiness is defined by cart items (see next decision), not by deleting the cart.

## Decision: No cart status — checkout clears items (empty cart = reusable)

**Context:** The assignment says a cart must not be checked out more than once. We also want Flipkart-like behavior: the basket stays; lines are added/removed; zero lines means “empty cart.”

**Options considered:**
- `status` field (`open` / `checked_out`): retire cart on success and create a new cart
- Reuse one cart forever: on successful checkout, delete all `CartItem`s; empty cart is ready for the next shop
- Soft-delete / archive carts

**Choice:** No `status` column. A cart with items is the active basket; after successful checkout, remove all cart items so the same cart is empty and reusable. “Checked out more than once” is enforced by idempotency + locking around a single checkout of the current non-empty contents—not by a terminal cart status.

**Why:** Simpler model and closer to consumer UX (one basket, empty after order). Order history lives on `Order` / order lines (price and qty snapshots), so we do not need checked-out cart rows for reporting. A `status` field would force creating a new cart after every order without clear product benefit in this timebox.

**Consequences:**
- Concurrent double-checkout of the same items must still be prevented (`atomic`, row locks, idempotency key).
- Checkout of an empty cart is rejected.
- We cannot reconstruct “what was in the cart” after checkout from cart tables—only from orders (required anyway when product prices change later).

## Decision: add_item sets absolute quantity (client sends desired total)

**Context:** Cart UIs usually show a total qty (3, 4). Concurrent updates from mobile + Chrome on the same account must not corrupt the line (lost/torn updates).

**Options considered:**
- Increment API (`quantity` means “add this many”) with `F() + n`
- Absolute set API (`quantity` means “line should become this”) with row locks

**Choice:** Client sends the **desired total**. Inside `transaction.atomic()`: `select_for_update` on the **cart**, then `select_for_update` on the **CartItem** (or create), then assign `item.quantity = quantity`. Create races on unique `(cart, product)` retry under lock. Soft inventory: `quantity <= product.inventory`.

**Why:** Matches qty steppers; retries that resend the same total are safer than double-increment. Cart-level lock serializes multi-device updates for one user so each write applies on a consistent snapshot; last committed request wins.

**Consequences:** Two devices sending different totals → last commit wins (expected for absolute set). Not an increment API—docs/clients must send the full desired qty. Successful `add_item` returns the **full cart** (items + line/cart totals) so the UI can refresh in one response. Cart display prices use current `Product.price` (converted from minor units); checkout still snapshots into `OrderItem`.

## Decision: Soft inventory check on add-to-cart; hard check at checkout

**Context:** The system must not sell more than available inventory. Add-to-cart and checkout both see stock.

**Options considered:**
- Check only at checkout
- Soft-check on add (`requested_total <= inventory`); hard-check again at checkout
- Reserve/decrement inventory on add

**Choice:** Both soft + hard. **Now:** `add_item` rejects with `InsufficientInventoryError` when requested absolute qty exceeds `product.inventory`. **Later:** checkout locks and decrements inventory so concurrent checkouts cannot oversell.

**Why:** Better UX (don’t fill the cart with impossible qty) without treating add-to-cart as a stock reservation. True correctness under concurrent buyers belongs at checkout.

**Consequences:** Two users can still each hold the last unit in their carts; only one checkout succeeds. Add does not reduce `Product.inventory`.

## Decision: Cart service raises domain errors; view maps to HTTP

**Context:** Missing cart/product must produce a clear API error, not a raw ORM 500.

**Choice:** Domain exceptions live in per-app `errors.py` (`apps/carts/errors.py`, `apps/products/errors.py`). `CartService` raises them; the view catches and returns JSON `{"error": "..."}` with **404** for not-found (other `CartServiceError` → **400**).

**Why:** Keeps HTTP in the view; errors are reusable across services without coupling to `cart_service.py`. Product not-found stays in the products app even when raised from cart flows.

## Decision: Checkout locks cart + product rows (ordered by product_id)

**Context:** Concurrent checkout/add from mobile and web must not corrupt the same cart or oversell. Locking the whole products table would serialize the entire catalog.

**Choice:** Inside `transaction.atomic()`: (1) `select_for_update` on the **cart**; (2) load items; reject empty cart; (3) lock each distinct **product** row with `select_for_update` in **ascending `product_id`** order. Do not lock the products table.

**Why:** Row locks minimize contention. A global lock order avoids deadlocks when two checkouts share overlapping SKUs but would otherwise lock in different sequences (circular wait).

**Consequences:** Inventory validation, decrement, order create, and cart clear must happen in the same atomic block while these locks are held (next increment).

## Decision: Per-user coupons (not global milestone codes)

**Context:** The brief’s “every nth successfully placed order” can be read as a global store counter. A single global coupon for milestone N could be redeemed by any user—including someone with no orders.

**Options considered:**
- Global order count → one shared coupon code per milestone
- Per-user order count → coupon belongs to that user only

**Choice:** **Per-user** milestones. `Coupon` has FK `user`, `milestone`, `percent_off`, `code`, and `status` (`available` / `redeemed` / `expired`). Redemption is recorded on **`Order.coupon`** only (no reverse order FK on Coupon). Unique `(user, milestone)` so each milestone is generated once.

**Why:** Prevents unrelated users from redeeming a store-wide reward; matches loyalty UX. `available` is the initial state after admin generate; `redeemed` after successful checkout; `expired` reserved for future TTL/policy.

**Consequences:** Admin generate and checkout redeem must check ownership + status. Config `n`/`x` still apply (e.g. n=5, x=10) but counted per user.

## Decision: Product catalog GET (list / id / name)

**Context:** Clients need product ids for add-to-cart without relying only on seed docs or Django admin.

**Choice:** `GET /api/products/` returns `{"products": [...]}`. No query → full catalog. Optional `id` and/or `name` (`icontains`) narrow the list; empty list if nothing matches. Response includes major-unit `price` string and `price_cents`.

**Why:** Catalog discovery for add-to-cart; filters are additive, not mutually exclusive.

## Decision: Admin report is aggregate-only (read-only)

**Context:** Assignment requires an admin summary of sales and coupons that reconciles with orders.

**Choice:** `GET /api/admin/report/` (no caller identity) returns store-wide `aggregate()` on `Order` with `status=PLACED`, status counts on `Coupon`, and `OrderItem` lines for those orders only. No writes. Path under `/api/admin/` marks it administrative; real auth deferred with the rest of the assignment.

**Why:** Totals belong in SQL aggregates, not loading all rows. Sold qty comes from order lines (snapshots), not product inventory. Requiring a fake `admin_user_id` without auth adds no security.

## Decision: GET orders via order_id or user_id query (stand-in for auth)

**Context:** Assignment requires retrieving an order. Without real auth, callers pass identity explicitly.

**Choice:** `GET /api/orders/` requires exactly one query param:
- `order_id` → that order (+ items) in `{"orders": [...]}`
- `user_id` (role=user) → that user’s orders
- `user_id` (role=admin) → **all** orders (admin stand-in)

**Why:** Matches “either fetch one order or list for a principal.” Admin list doubles as an ops view until a dedicated report is enough. Not real authorization—document as temporary stand-in for a logged-in user/admin.

## Decision: Checkout idempotency via insert-first key table

**Context:** Clients retry checkout after timeouts; without a key they may get `EmptyCartError` or (if the cart was refilled) a second order.

**Choice:** `checkout.IdempotencyRecord` scoped by `(user, key)`. Client sends `Idempotency-Key` header. Claim with **unique insert** (`in_progress`); on `IntegrityError` (savepoint), `select_for_update` the existing row:
- `fulfilled` + same request hash → replay stored JSON response
- same key + different body hash → 409
- `in_progress` → 409
- `failed` → reclaim and proceed
Success path marks `fulfilled` with `response_body` / `order` **after** order create, inside the same `atomic()` as checkout. Business failure rolls back a fresh claim (retry can insert again). Request hash is SHA-256 of canonical `{user_id, cart_id, coupon_code}`.

**Why:** Cannot lock a missing row; the unique constraint is the create-time lock. Matches retry semantics (same key → same outcome).

## Automated tests developed

Focused tests for assignment-critical invariants (not full CRUD coverage). Run with `python manage.py test`.

### `apps/checkout/tests/`

| File | Cases |
|------|--------|
| `test_idempotency.py` | Same `Idempotency-Key` twice → one order, inventory −1 once, fulfilled record; same key + different body → mismatch / HTTP 409; missing header → 400; HTTP replay returns same `order_id` |
| `test_concurrency.py` | Two buyers, inventory=1, concurrent checkout → exactly one success, inventory 0, one order (loser: `InsufficientStockError` or SQLite lock) |
| `test_coupon_apply.py` | Coupon applies discount + `redeemed`; second use fails; concurrent same coupon → one redeem, one order with discount |

### `apps/carts/tests/`

| File | Cases |
|------|--------|
| `test_soft_inventory.py` | qty > inventory → `InsufficientInventoryError`, no line; qty ≤ inventory succeeds; absolute set above stock rejected, prior qty kept |

### `apps/orders/tests/`

| File | Cases |
|------|--------|
| `test_admin_report.py` | Empty store → zeros; known orders/coupons reconcile (gross/discount/net, units by product, coupon counts); non-`PLACED` orders excluded from totals |

### Intentionally not automated (deferred / covered by design)

- Coupon **generate** eligibility / admin-only (manual or future)
- Product list filters, get-orders query variants
- Multi-SKU deadlock stress (sorted `product_id` locks document the fix)
- Multi-instance / Postgres-only lock behavior beyond SQLite notes

## System invariants

These hold regardless of deploy topology (single process today; multi-pod later):

- Inventory never goes negative; concurrent checkouts cannot oversell (hard check + product row locks + decrement in one `atomic()`).
- Soft add-to-cart does not reserve stock; two carts may hold the last unit, but only one checkout succeeds.
- A coupon is redeemed at most once; failed/rolled-back checkout does not mark it `redeemed`.
- Same `(user, Idempotency-Key)` + same request hash → same order / stored response; same key + different body → 409; never a silent second charge.
- Discount is order-level only; `total = max(gross_total - discount_total, 0)` with `ROUND_HALF_UP` to 2 dp; never float money.
- Empty cart cannot check out; successful checkout clears cart items (same cart row reused).
- Admin report aggregates `Order` with `status=PLACED` only; sold units come from order-line snapshots.
- Coupon codes match case-insensitively (stored uppercase); coupons are per-user (not global store codes).

## Ambiguities resolved

| Ambiguity | Reading we chose |
|-----------|------------------|
| “Every nth order” coupon | Per-user milestone count + per-user coupon row, not one global code |
| Cart after checkout | One durable cart; clear items (no `checked_out` status / new cart) |
| When to enforce stock | Soft on add; hard under locks at checkout |
| Coupon code casing | Case-insensitive match; canonicalize to uppercase |
| Who may call admin report | Path under `/api/admin/`; real auth deferred (no fake `admin_user_id`) |
| GET orders identity | Query `order_id` XOR `user_id`; admin `user_id` lists all (stand-in for auth) |

## Implemented vs intentionally deferred

**Implemented in this submission**
- Cart add (absolute qty), soft inventory, checkout orchestrator with ordered product locks
- Order snapshots + order-level coupon discount; per-user coupons (generate + redeem)
- Checkout idempotency (`Idempotency-Key`, insert-first claim, replay / 409)
- GET products, GET orders, admin report; Django admin for products/coupons
- Focused automated tests (idempotency, concurrency, coupon apply, soft inventory, report)
- `ApiDocumentation.md`, `README.md`, `start.sh`

**Intentionally deferred**
- Real authentication / authorization (JWT/session); role checks today are query/`role` stand-ins
- Create-cart public API (carts created via seed / `post_save`)
- Coupon TTL / automatic `expired`; blocking generate while an `available` coupon exists
- Payment provider; shipping / cancel / non-`PLACED` lifecycle
- Redis, Postgres, multi-instance deploy, UI
- DRF / OpenAPI generation

## AI-assisted development

Development was **AI-assisted**: each feature (cart locks, soft/hard inventory, coupons, checkout orchestrator, idempotency, report, tests, docs) was specified, reviewed, and steered by human commands and recommendations. The AI drafted and iterated code under those constraints; design choices and invariant ownership stayed with the author.

**Example of correcting the AI:** On concurrent idempotency, an early suggestion treated unique-constraint `IntegrityError` as “client should use a different key.” That is wrong: the loser of the insert race must `select_for_update` the existing row and **replay** (same hash) or **409** (mismatch / in progress)—never invent a new key. Other steered corrections: XOR `order_id`/`user_id` validation in the **view** (not the service); concurrency tests use `TransactionTestCase` + threads because `TestCase` wraps each test in a transaction that other threads cannot see.

## Multi-instance and production scale

**Today:** one app process + SQLite. Correctness is DB-centric (`transaction.atomic()`, `select_for_update` in a fixed order, unique `(user, key)` on `IdempotencyRecord`). SQLite serializes writers and is a poor fit for multiple app instances.

**Target topology:** multiple Django pods (e.g. **EKS** Deployment with rolling updates) behind a load balancer, **one Postgres primary** as the source of truth, optional Redis for read caching. Pods stay stateless; carts, orders, coupons, and idempotency rows live in Postgres—so sticky sessions are unnecessary and rolling deploys do not orphan in-flight checkout state.

**What stays the same across pods**
- Checkout lock order: cart → products by ascending `product_id` → coupon, then decrement / create order / clear cart / fulfill idempotency in one transaction.
- Idempotency: insert-first unique claim already works **cross-instance** on a shared DB; a second pod hitting the same key gets `IntegrityError`, locks the row, and replays or conflicts. `pg_advisory_lock` is an optional extra for niche serialization (e.g. admin generate), not a replacement for the durable idempotency table.

**What must change for production**
- Migrate SQLite → **Postgres** (real row locks, concurrent connections, connection pooling / PgBouncer).
- Run migrations as a pre-deploy job so pods do not race schema changes.
- Readiness probes + connection draining on EKS rolling deploy so `in_progress` keys remain visible to all pods via the DB.

**Redis (planned)**
- **Catalogue cache** for `GET /api/products/` (cache-aside + TTL) to cut DB read load. Requires explicit **invalidation** on admin price/inventory edits (delete keys or bump a version prefix) and **stampede** control (singleflight / lock around refill, or probabilistic early expiration).
- Soft / approximate stock hints in Redis are optional for UX; **inventory truth and hard oversell prevention stay in Postgres** under row locks. Redis-only inventory locks would create a second source of truth and are out of scope for the first Redis cut.

**Later:** real authN/Z on admin and customer APIs; a thin UI against existing JSON endpoints; optional read replica for the admin report so aggregates do not contend with checkout writers.

## Next two hours (intended follow-up)

If continuing beyond this submission:

1. **Postgres migration** — enable multi-writer / multi-pod locking; keep insert-first idempotency; consider `pg_advisory_lock` only where row locks are awkward.
2. **Redis product catalogue** — cache-aside, invalidation on catalog writes, mitigate cache stampede; do not move hard inventory authority into Redis.
3. **EKS (or equivalent)** — multiple replicas, rolling deploy, health checks; one Postgres.
4. **Authentication and authorization** — replace `user_id` / role query stand-ins; protect coupon generate and admin report.
5. **Minimal UI** — browse products, cart, checkout with `Idempotency-Key`, view orders / admin report for demo clarity.
