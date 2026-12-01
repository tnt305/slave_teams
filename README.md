# Billing Sample Repo

Small Python project used as a target repository for testing Dev Agent and QA Agent workflows (branching, implementing Jira tickets, running `pytest`, and opening GitHub PRs).

## Setup & Test

```bash
pip install -e ".[dev]"
pytest
```

## Billing API (KAN-5)

`billing.api.bill_invoice(payload, core=...)` accepts a decoded JSON object and
returns `(status, body)`, where `body` can be encoded as JSON. This repository
has no HTTP router; an HTTP handler can pass its decoded request to this adapter
and send the returned status and body.

The request uses the existing invoice fields: `invoice_id` (string), `items`
(array of line items, default `[]`), `discount_percent` (finite number from 0
through 100, default `0`), and `tax_rate` (finite non-negative number, default `0`). `coupon_code` is optional. If supplied, it
must be a non-blank string (`null` is not accepted). The code is passed to the
core unchanged; the API does not decide which codes are valid or eligible.

**Without a coupon — request:**

```json
{
  "invoice_id": "INV-001",
  "items": [{"name": "Pro Plan", "quantity": 1, "unit_price": 100.00}],
  "tax_rate": 0.1
}
```

**Response (200):**

```json
{"total": 110.0}
```

**With a coupon — request:**

```json
{
  "invoice_id": "INV-001",
  "items": [{"name": "Pro Plan", "quantity": 1, "unit_price": 100.00}],
  "tax_rate": 0.1,
  "coupon_code": "Summer-15"
}
```

**Response (200), using example amounts returned by the core:**

```json
{"total": 93.5, "discount_amount": 15.0}
```

Amounts use the calculator's numeric currency representation (JSON numbers,
not strings with fixed trailing zeroes). The API does not recalculate or round
the values returned by the core. `discount_amount` is included on successful
coupon requests, even when it is zero.

### Errors

Errors use `{"error": {"code": "…", "message": "…"}}`.

| Status | Code | Meaning |
| --- | --- | --- |
| 400 | `invalid_request` | Invalid invoice data or malformed coupon field; the core is not called. |
| 422 | `pricing_out_of_range` | The invoice amounts exceed the supported numeric range, with or without a coupon. |
| 422 | `coupon_not_found` | The code does not exist. |
| 422 | `coupon_expired` | The code has expired. |
| 422 | `coupon_ineligible` | The invoice does not qualify for the code. |

### KAN-4 integration

Bind the KAN-4 coupon lookup when wiring the API, for example:

```python
from functools import partial

from billing import calculate_invoice_pricing
from billing.api import bill_invoice

core = partial(calculate_invoice_pricing, lookup_coupon=catalog.get)
status, body = bill_invoice(payload, core=core)
```

`catalog` is the caller's mapping from codes to `Coupon` objects. The API maps
`InvoicePricing.coupon_discount` to the JSON field `discount_amount` and uses
`CouponError.code` for business rejections. Known non-finite pricing failures
and non-finite response amounts are reported as `pricing_out_of_range`, not as
successful JSON responses. Unexpected core failures propagate to the caller.

Until [KAN-4](https://thiendc3005.atlassian.net/browse/KAN-4) exposes a typed
pricing exception or a stable error code, the adapter recognizes only these
exact core `ValueError` messages:

- `subtotal must be finite when applying a coupon`
- `total must be finite when applying a coupon`

Changing either message changes the API error mapping. Keep them stable until
core and API migrate together; other core `ValueError`s are re-raised.

## Proposed Billing Core coupon contract (KAN-4)

**Approval pending:** The repository has no existing coupon rules or catalog and
contains no record of agreement with Billing API. Before approving PR #1, record
confirmation of the offer types, configuration source, and eligibility rules
below, and Billing API's agreement to the inputs, outputs, and error handling,
in KAN-4 or PR #1. This section describes the current implementation, not a sign-off.

The Billing API can call `billing.calculate_invoice_pricing(invoice, *, coupon_code=None,
lookup_coupon=None, clock=...)`. It returns an `InvoicePricing` with `total` (after tax)
and `coupon_discount` (the amount deducted before tax). The existing
`calculate_invoice_total(invoice)` still returns a float and never looks up a coupon.
No HTTP API or invoice model changes are required.

- The caller injects `lookup_coupon(code)`, which receives the code verbatim and
  returns a `Coupon` from the caller's configuration or `None` if it is unknown.
  Core does not define storage or management endpoints. `None` as the input code
  means no coupon; a supplied code, including an empty string, is looked up.
- A single invoice-wide coupon is either a fixed amount in the invoice currency
  (`CouponKind.FIXED`) or a percentage from 0 to 100 (`CouponKind.PERCENT`). Its
  eligible amount is the rounded subtotal after the existing invoice discount
  and before tax. `minimum_eligible_amount` is inclusive and defaults to zero.
- `expires_at` is timezone-aware and exclusive: at that instant the coupon is
  expired. `clock` defaults to current UTC time; callers can inject a fake clock.
- Amounts use the existing two-decimal `round` convention. For a percentage
  coupon, the remaining balance is rounded just as for the existing percentage
  discount. A fixed coupon is rounded and capped at the eligible amount. Tax is
  then computed on the remaining balance with the existing tax rule.
- `CouponError.code` distinguishes `coupon_not_found`, `coupon_expired`, and
  `coupon_ineligible`, in that validation order. Pricing does not mutate the
  invoice, whether it succeeds or rejects a coupon.
- With a coupon code, non-finite tax rates, subtotals, or final totals raise
  `ValueError`, not `CouponError`. Calls without a coupon retain legacy behavior.
