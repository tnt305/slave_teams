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
(array of line items, default `[]`), `discount_percent` (number, default `0`),
and `tax_rate` (number, default `0`). `coupon_code` is optional. If supplied, it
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
| 400 | `invalid_request` | Malformed request or coupon field; the core is not called. |
| 422 | `coupon_not_found` | The code does not exist. |
| 422 | `coupon_expired` | The code has expired. |
| 422 | `coupon_ineligible` | The invoice does not qualify for the code. |

### KAN-4 integration

The coupon core is not present on `main`. `billing.api_contract.BillingCore`
defines the integration point tested with mocks: a callable that accepts an
`Invoice` and the keyword `coupon_code` (`None` when omitted), and returns
`InvoiceAmounts` or raises `CouponRejected` with a `CouponFailure` reason.
Confirm or adapt this interface when wiring the KAN-4 implementation. The
existing calculator functions are unchanged.
