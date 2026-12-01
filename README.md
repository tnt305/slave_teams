# Billing Sample Repo

Small Python project used as a target repository for testing Dev Agent and QA Agent workflows (branching, implementing Jira tickets, running `pytest`, and opening GitHub PRs).

## Setup & Test

```bash
pip install -e ".[dev]"
pytest
```

## Billing Core coupon contract (KAN-4)

**Merge blocker — Product approval pending.** No existing coupon policy was
found. The implementation below is provisional until Product confirms the
fixed-amount and percentage offer types, the caller-configured catalog as the
configuration source, and invoice-wide eligibility (inclusive pre-tax minimum
applied after the invoice discount, and exclusive expiry). Record explicit
approval in [KAN-4](https://thiendc3005.atlassian.net/browse/KAN-4) or
[PR #1](https://github.com/tnt305/slave_teams/pull/1) before merging.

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

### Billing API handoff (KAN-5)

[KAN-5 / PR #2](https://github.com/tnt305/slave_teams/pull/2) consumes
`InvoicePricing` and `CouponError` directly as of `a7ed440`. The API binds the
Core lookup to its configured catalog when wiring the adapter. The table below
records the implemented interface.

| Boundary | Implemented contract |
| --- | --- |
| Input and lookup | Pass the parsed `Invoice` and `coupon_code=None` when omitted, or the accepted code unchanged. API wiring binds `lookup_coupon` to the application-configured catalog (e.g. with `functools.partial`); it is required when a code is supplied and never called when omitted. Use the default UTC clock in production. |
| Success | Use `InvoicePricing.total` as-is. On coupon requests use `InvoicePricing.coupon_discount` as the API's `discount_amount` (pre-tax, including zero); do not recalculate it. Omit `discount_amount` when there is no coupon. |
| Coupon rejection | Handle `CouponError` before any `ValueError` handler, and map `exc.code.value` to the corresponding documented 422 code: `coupon_not_found`, `coupon_expired`, or `coupon_ineligible`. |
| Other failures | KAN-5 owns request validation (including null and blank coupon fields). Missing lookup, invalid clock, and other non-coupon failures are not coupon rejections; do not map them to a coupon 422. As of `aba3d23`, known amount overflows and non-finite response amounts map to `422 pricing_out_of_range`; unexpected Core failures propagate. |

**Integration verified:** Six smoke cases passed against the real KAN-4 Core
with both the `a7ed440` and `aba3d23` KAN-5 adapters: no coupon, valid coupon,
unknown code, expiry at the exact boundary, ineligible invoice, and malformed
coupon input. KAN-4 does not change HTTP behavior.

**Billing API owner sign-off pending.** The working integration verifies
compatibility, not owner agreement. The Billing API owner should confirm the
inputs (including lookup wiring), outputs, and error mapping in KAN-4 or PR #1
before merge.
