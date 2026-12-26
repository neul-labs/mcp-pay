# Payment Flow

The `mcp-pay` payment flow is built on HTTP 402 and is compatible with x402.
The reference server implements it end to end with a facilitator-backed
verifier.

## Discovery

1. The client fetches `/.well-known/mcp/pay.json`.
2. The client parses pricing for the desired tools.
3. The client selects a preferred payment rail from `accepts`.

## Request Diagram

```
Agent                          MCP Server                    Facilitator
  |                                |                              |
  |  GET /api/forecast             |                              |
  |------------------------------->|                              |
  |                                |                              |
  |  402 Payment Required          |                              |
  |  X-PAYMENT-REQUIRED: {...}     |                              |
  |<-------------------------------|                              |
  |                                |                              |
  |  [Create payment proof]        |                              |
  |                                |                              |
  |  GET /api/forecast             |                              |
  |  X-PAYMENT: {...}              |                              |
  |------------------------------->|                              |
  |                                |  POST /verify                |
  |                                |----------------------------->|
  |                                |                              |
  |                                |  { isValid: true }           |
  |                                |<-----------------------------|
  |                                |  POST /settle                |
  |                                |----------------------------->|
  |                                |  { success: true }           |
  |                                |<-----------------------------|
  |                                |                              |
  |  200 OK                        |                              |
  |  X-PAYMENT-RESPONSE: {...}     |                              |
  |  { forecast: ... }             |                              |
  |<-------------------------------|                              |
```

## Payment Required (HTTP 402)

When a client calls a paid tool without payment:

1. The server responds with `HTTP 402 Payment Required`.
2. The response includes an `X-PAYMENT-REQUIRED` header (base64 JSON).
3. The response body contains the payment requirements:

```json
{
  "x402Version": 2,
  "accepts": [{
    "scheme": "exact",
    "network": "eip155:8453",
    "maxAmountRequired": "0.003",
    "resource": "get_forecast",
    "payTo": "0x...",
    "asset": "USDC",
    "maxTimeoutSeconds": 60
  }]
}
```

The reference server uses `x402Version: 2`, `scheme: "exact"`, and a fixed
`maxTimeoutSeconds` of `60`. The 402 body and the `X-PAYMENT-REQUIRED` header
use the x402 wire names (camelCase); the previous snake_case names are still
accepted when reading. If a `CONTRACT` is configured, it is attached
to each requirement under an `extra` object as `{ "contract": "0x…" }`.

## Payment Submission

1. The client constructs a payment proof.
2. The client sends the request again with an `X-PAYMENT` header (base64 JSON).
3. The server verifies the payment with the facilitator.
4. On success the server returns `200 OK` with `X-PAYMENT-RESPONSE`.
5. On failure the server returns `402 Payment Required` with `X-PAYMENT-ERROR`.

### X402PaymentPayload Shape

The reference verifier expects this payload (after base64 decoding):

```json
{
  "x402_version": 2,
  "scheme": "exact",
  "network": "eip155:8453",
  "payload": {
    "signature": "0x…",
    "amount": "0.003",
    "pay_to": "0x…",
    "asset": "USDC",
    "resource": "get_forecast",
    "nonce": "0x…",
    "expiry": 1717678800
  }
}
```

`signature`, `amount`, `pay_to`, `nonce` and `expiry` are required. `asset`
and `resource` are optional, but must match the issued requirement when
present.

`authorization` may instead carry a structured transfer authorization, in
which case its fields take the place of the flat ones:

```json
"authorization": {
  "from": "0x…",
  "to": "0x…",
  "value": "0.003",
  "validAfter": 1717678200,
  "validBefore": 1717678860,
  "nonce": "0x…"
}
```

## Server-Side Verification

`X402Verifier::verify` does the following:

1. Base64-decode and JSON-parse the `X-PAYMENT` payload.
2. Check the payload against the requirement the server issued for the
   resource: scheme and network must match, the amount must be at least
   `max_amount_required`, the recipient must be the configured `pay_to`,
   `asset` and `resource` (when present) must match, and the validity window
   must be current and no longer than `max_timeout_seconds` (with 60 seconds
   of allowed clock skew).
3. Reject the payload if its nonce has already been accepted and has not
   yet expired.
4. POST `{ x402Version, paymentPayload, paymentRequirements }` to
   `<X402_FACILITATOR>/verify`, and reject if the facilitator returns a
   non-success HTTP status or a negative result (`valid` / `isValid`).
5. POST the same body to `<X402_FACILITATOR>/settle`, and reject unless it
   returns `success: true`.
6. Return a `PaymentReceipt` containing the settlement transaction hash,
   a `settled_at` epoch second, the amount paid, the request's currency, rail
   (`"x402"`), and network.

The receipt is serialised into the `X-PAYMENT-RESPONSE` header on the success
response.

## Error Responses

When verification fails the handler returns:

```http
HTTP/1.1 402 Payment Required
Content-Type: application/json
X-PAYMENT-ERROR: <message>

{
  "error": "payment_invalid",
  "message": "<verifier error>"
}
```

Errors surfaced by the verifier include:

- `InvalidPayload` — base64 or JSON parsing failed.
- `InvalidPayload` — a required field (amount, recipient, nonce, expiry) is
  missing or malformed.
- `InsufficientAmount` — the amount is below the issued requirement.
- `Expired` — the payment's validity window has passed.
- `AlreadyUsed` — the payment's nonce has already been accepted.
- `VerificationFailed` — a scheme, network, recipient, asset, resource or
  validity mismatch, a facilitator error, or a failed settlement.
- `NetworkError` — couldn't reach the facilitator.
- `InvalidSignature` — the facilitator rejected the payment.

## Security Considerations

From the specification:

1. **Payment data is public** — the manifest contains no secrets.
2. **HTTPS required** — payment endpoints MUST use HTTPS.
3. **Rate limiting** — servers SHOULD rate-limit manifest requests.
4. **Payment verification** — always verify payments with the facilitator.
