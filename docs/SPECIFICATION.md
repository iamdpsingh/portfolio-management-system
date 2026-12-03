# Portfolio Management System — local v0.1 contract

PORTFOLIO_ROOT selects state. Cash commands add/subtract currency amounts. Fill commands are unique execution IDs with signed buy/sell quantity, price, fee, currency and time. Commit cash, position, trading realized P&L and execution receipt together; identical execution retries do not repost. Average cost is maintained through additions/partial closes, shorts and sign flips; fees are charged to realized trading P&L immediately, not capitalized into average price. Internal repeating averages retain full local Decimal precision for later fills/restarts. Splits change quantity/inverse average cost; dividends change cash (signed for shorts) separately from trading realized P&L. Value requires explicit positive base-per-local FX with base=1 and unique known/fresh marked prices; missing required marks/currencies fail. Shorts/negative cash are representable accounting, not risk authorization. No broker/custody/settlement/tax-lot system is implemented.

## Common interface

`portfolio-management-system run --file request.json` returns component_id, contract=`local-analysis-v1`, input_sha256 and result. SDK: `platform_portfolio.engine.analyze(request)`. Financial inputs are finite exact decimal strings/integers within the documented helper bounds, not bool/binary floats. External decimals are capped at 34 digits/18 exponent places; internal arithmetic uses a 60-digit context. Statistical/solver functions explicitly use binary64. Unknown fields, duplicate JSON keys, nonfinite constants and requests over 10 MiB fail. Invalid/unavailable CLI operations exit 2 with generic redacted errors; SDK errors raise. State failures are not silently converted into successful execution.


## Durable local state

Mutations have unique command id and optional expected_revision. A single SQLite transaction checks current state, runs a trusted deterministic transition and writes state plus command receipt together. Identical commands return their original response even after later state changes; conflicting ID reuse or stale CAS fails. This is historical idempotency, not a fresh authorization decision. Failed transitions/size checks roll back. Snapshots checksum the state; private roots/files and symlink checks enforce a local filesystem boundary, not remote authentication or encryption. State is capped at 1 MiB, commands at 64 KiB, responses at 128 KiB and retained receipts at 100,000; no automatic pruning is implemented. Owner/venue identities are operator assertions. Use new roots for incompatible configurations.

## Evidence and rights

[Primary design reference](https://www.sec.gov/about/reports-publications/beginners-guide-financial-statements) informs conventions or scope; it is not a claim of complete standard/venue compliance, current rules, data rights or empirical validity. No third-party corpus, personal account or vendor market dataset is redistributed. Source metadata, model assumptions, roles and benchmark/rule choices must be reviewed by the operator. Tests and the executable example define the bounded release contract.
