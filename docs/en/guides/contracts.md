# Prepare SAP contracts and mappings

English | [繁體中文](../../guides/contracts.md)

[Configuration reference](configuration.md) · [Verdict rules](../architecture/overview.md#hop-by-hop-tracing) · [Adapter](../../../adapters/README.md)

This page is for people who maintain `sources` files. HTTP services come from the [CI index](../../examples/ci/README.md) automatically. Only SAP RFCs and SDK calls that cannot be resolved automatically need to be added by hand.

`sources` is data that every reader of the project may read, including excerpts that can be sent to the AI you turn on. Do not use it to import snapshots around Raggle. Put in only offline RFC contracts, reviewed private mappings or separate synthetic cases. HTTP operations that Raggle already provides do not need to be declared again here.

## File format

This example maps an SAP output field to an HTTP operation provided by Raggle. Replace the consumer's `version` with the full Git SHA of the real operation. For the complete synthetic format, see [catalog.json](../../../fixtures/go-demo/catalog.json).

```json
{
  "operations": [{
    "id": "erp-demo:SD:Z_DEMO_ORDER", "service": "erp-demo", "protocol": "sap",
    "module": "SD", "name": "Z_DEMO_ORDER", "version": "2026.12",
    "environment": "demo", "start": "2026-12-01T00:00:00+08:00",
    "fields": [{"direction":"output","path":"ORDER.AMOUNT","type":"decimal"}]
  }],
  "edges": [{
    "from":"erp-demo:SD:Z_DEMO_ORDER", "upstream":"2026.12",
    "to":"demo-orders:GET /orders/{id}", "version":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    "direction":"output", "field":"ORDER.AMOUNT", "target":"amount",
    "use":"forward", "file":"OrderClient.java", "line":42
  }],
  "gaps":[]
}
```

## Field rules

- An operation's `id` must tell different systems apart and is unique together with `version`. `protocol` is `sap`, `http` or `ui`. `start` is inclusive and `end` is exclusive. Without a period, the operation is always in effect. `candidate:true` is included only when it is chosen. Static and Raggle sources use different service names.
- `direction` supports `input`, `output`, `changing` and `tables`. Use field paths that show the structure, such as `ITEMS[].PRICE`. `upstream` names the provider version. Leaving it out means that the mapping was confirmed for every provider version. Every mapping must name the consumer version.
- `forward` passes a value to `target`. To pass the whole payload, set both `field` and `target` to `*`. `derive` is a derived value, and `request` is a parameter of a later request. `display`, `branch` and `validate` are display, condition and validation. With only `read` or `unknown`, the real effect is uncertain.
- `strict` with `accepts` lists the accepted values or types. `field:"*"` with `strict` means unknown fields are rejected. `ignore` and `tolerant` may declare `complete:true` only after you confirm that parsing is compatible and the field is neither used nor passed on. `group` marks fields that are used together within one version of an operation. `risk` can record an evidenced risk of a meaning change.
- `gaps` is an array of strings that the page shows as written. You can add `gapCodes` in the same order with [sentence codes](api.md#sentence-codes).
- Evidence needs a `file` and either a positive `line` or a nonempty `symbol`. `excerpt` is optional. Without a location to check, a known mapping still passes the change on, but the result needs review.

The architecture explorer uses the same mappings and treats each relation as a direct call from consumer to provider. If `file` is missing, or both `line` and `symbol` are missing, the page shows the relation as inferred.

## Update a contract file

1. Start an isolated copy with the new file and confirm that the catalog has no new data gaps.
2. Write the new file under a temporary name in the same directory, then rename it over the old one. The next request uses it without a restart.
3. Check that an existing report still opens.

Each time an existing report opens, it is analyzed again with its original versions. If you rewrite or remove an operation, mapping or line number that a report uses, the report returns 404. When you add a version, keep the old entries and use `start` and `end` to separate the periods.
