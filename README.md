# Billing Sample Repo

Small Python project used as a target repository for testing Dev Agent and QA Agent workflows (branching, implementing Jira tickets, running `pytest`, and opening GitHub PRs).

## Setup & Test

```bash
pip install -e ".[dev]"
pytest
```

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
