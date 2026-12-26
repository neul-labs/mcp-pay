//! x402 payment verification.
//!
//! This module implements the x402 protocol for HTTP 402 payments.
//! It communicates directly with x402 facilitators via HTTP.
//!
//! A payment is accepted only if:
//!
//! 1. it matches the payment requirement the server issued for the resource
//!    (scheme, network, amount, recipient, asset, resource and validity
//!    window), checked locally;
//! 2. its authorization nonce has not been used before;
//! 3. the facilitator's `/verify` endpoint accepts it against those same
//!    requirements; and
//! 4. the facilitator's `/settle` endpoint settles it.

use std::cmp::Ordering;
use std::collections::HashMap;
use std::sync::Mutex;

use async_trait::async_trait;
use serde::{Deserialize, Serialize};

use super::{
    PaymentError, PaymentReceipt, PaymentRequired, PaymentRequirement, PaymentVerifier,
    PriceRequirement,
};
use crate::config::Config;

/// Allowed clock skew, in seconds, when checking validity windows.
const CLOCK_SKEW_SECONDS: u64 = 60;

/// Validity window advertised in issued payment requirements.
const MAX_TIMEOUT_SECONDS: u64 = 60;

/// x402 payment payload (sent by client in X-PAYMENT header).
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct X402PaymentPayload {
    /// Protocol version
    #[serde(alias = "x402Version")]
    pub x402_version: u32,

    /// Payment scheme used
    pub scheme: String,

    /// Network
    pub network: String,

    /// Payment proof/signature
    pub payload: X402PayloadData,
}

/// x402 payload data containing the actual payment proof.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct X402PayloadData {
    /// Signature or authorization
    pub signature: String,

    /// Authorization data: either an opaque string or a structured
    /// transfer authorization (`from`, `to`, `value`, `validAfter`,
    /// `validBefore`, `nonce`).
    #[serde(skip_serializing_if = "Option::is_none")]
    pub authorization: Option<X402Authorization>,

    /// Amount being paid
    #[serde(skip_serializing_if = "Option::is_none")]
    pub amount: Option<String>,

    /// Recipient address the payment is made to
    #[serde(skip_serializing_if = "Option::is_none", alias = "payTo")]
    pub pay_to: Option<String>,

    /// Asset/token being paid
    #[serde(skip_serializing_if = "Option::is_none")]
    pub asset: Option<String>,

    /// Resource the payment is for
    #[serde(skip_serializing_if = "Option::is_none")]
    pub resource: Option<String>,

    /// Nonce to prevent replay
    #[serde(skip_serializing_if = "Option::is_none")]
    pub nonce: Option<String>,

    /// Expiry timestamp
    #[serde(skip_serializing_if = "Option::is_none")]
    pub expiry: Option<u64>,
}

/// Authorization data carried in an x402 payload.
#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(untagged)]
pub enum X402Authorization {
    /// Structured transfer authorization (e.g. EIP-3009).
    Transfer(TransferAuthorization),
    /// Opaque authorization string.
    Opaque(String),
}

/// Structured transfer authorization.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct TransferAuthorization {
    /// Payer address
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub from: Option<String>,

    /// Recipient address
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub to: Option<String>,

    /// Amount authorized
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub value: Option<String>,

    /// Not valid before this Unix timestamp
    #[serde(
        default,
        skip_serializing_if = "Option::is_none",
        alias = "validAfter",
        deserialize_with = "de_opt_u64"
    )]
    pub valid_after: Option<u64>,

    /// Not valid at or after this Unix timestamp
    #[serde(
        default,
        skip_serializing_if = "Option::is_none",
        alias = "validBefore",
        deserialize_with = "de_opt_u64"
    )]
    pub valid_before: Option<u64>,

    /// Authorization nonce
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub nonce: Option<String>,
}

/// Accept a timestamp as either a JSON number or a decimal string.
fn de_opt_u64<'de, D>(deserializer: D) -> Result<Option<u64>, D::Error>
where
    D: serde::Deserializer<'de>,
{
    #[derive(Deserialize)]
    #[serde(untagged)]
    enum NumOrStr {
        Num(u64),
        Str(String),
    }

    match Option::<NumOrStr>::deserialize(deserializer)? {
        None => Ok(None),
        Some(NumOrStr::Num(n)) => Ok(Some(n)),
        Some(NumOrStr::Str(s)) => s.parse().map(Some).map_err(serde::de::Error::custom),
    }
}

/// The fields of a payment payload that are checked against the issued
/// requirement, resolved from either the flat or the structured form.
#[derive(Debug)]
struct PaymentTerms {
    amount: String,
    pay_to: String,
    payer: Option<String>,
    nonce: String,
    valid_after: Option<u64>,
    valid_before: u64,
}

impl X402PaymentPayload {
    fn transfer(&self) -> Option<&TransferAuthorization> {
        match &self.payload.authorization {
            Some(X402Authorization::Transfer(t)) => Some(t),
            _ => None,
        }
    }

    /// Resolve the payment terms, requiring every field that is needed to
    /// check the payment against the issued requirement.
    fn terms(&self) -> Result<PaymentTerms, PaymentError> {
        let transfer = self.transfer();
        let data = &self.payload;

        let amount = transfer
            .and_then(|t| t.value.clone())
            .or_else(|| data.amount.clone())
            .ok_or_else(|| PaymentError::InvalidPayload("missing payment amount".into()))?;

        let pay_to = transfer
            .and_then(|t| t.to.clone())
            .or_else(|| data.pay_to.clone())
            .ok_or_else(|| PaymentError::InvalidPayload("missing payment recipient".into()))?;

        let nonce = transfer
            .and_then(|t| t.nonce.clone())
            .or_else(|| data.nonce.clone())
            .filter(|n| !n.trim().is_empty())
            .ok_or_else(|| PaymentError::InvalidPayload("missing payment nonce".into()))?;

        let valid_before = transfer
            .and_then(|t| t.valid_before)
            .or(data.expiry)
            .ok_or_else(|| PaymentError::InvalidPayload("missing payment expiry".into()))?;

        Ok(PaymentTerms {
            amount,
            pay_to,
            payer: transfer.and_then(|t| t.from.clone()),
            nonce,
            valid_after: transfer.and_then(|t| t.valid_after),
            valid_before,
        })
    }
}

/// x402 facilitator verification response.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct VerifyResponse {
    #[serde(alias = "isValid")]
    pub valid: bool,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub tx_hash: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none", alias = "invalidReason")]
    pub error: Option<String>,
}

/// x402 facilitator settlement response.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SettleResponse {
    pub success: bool,
    #[serde(skip_serializing_if = "Option::is_none", alias = "transaction")]
    pub tx_hash: Option<String>,
    #[serde(skip_serializing_if = "Option::is_none", alias = "errorReason")]
    pub error: Option<String>,
}

/// Request body sent to the facilitator's `/verify` and `/settle` endpoints.
#[derive(Debug, Serialize)]
#[serde(rename_all = "camelCase")]
struct FacilitatorRequest<'a> {
    x402_version: u32,
    payment_payload: &'a serde_json::Value,
    payment_requirements: &'a PaymentRequirement,
}

/// Tracks payment nonces that have been accepted, until they expire.
#[derive(Debug, Default)]
struct ReplayGuard {
    seen: Mutex<HashMap<String, u64>>,
}

impl ReplayGuard {
    /// Reserve `key` until `expires_at`. Returns `false` if it is already
    /// reserved and has not expired.
    fn reserve(&self, key: &str, expires_at: u64, now: u64) -> bool {
        let mut seen = self.seen.lock().unwrap_or_else(|e| e.into_inner());
        seen.retain(|_, exp| *exp > now);
        if seen.contains_key(key) {
            return false;
        }
        seen.insert(key.to_string(), expires_at);
        true
    }

    /// Release a reservation (used when the facilitator rejects a payment,
    /// so that nothing was spent).
    fn release(&self, key: &str) {
        let mut seen = self.seen.lock().unwrap_or_else(|e| e.into_inner());
        seen.remove(key);
    }
}

/// Parse a non-negative decimal string into (integer digits, fraction
/// digits) with leading and trailing zeros stripped.
fn parse_decimal(s: &str) -> Option<(String, String)> {
    let s = s.trim();
    let (int, frac) = match s.split_once('.') {
        Some((i, f)) => (i, f),
        None => (s, ""),
    };
    if int.is_empty() && frac.is_empty() {
        return None;
    }
    if !int.bytes().all(|b| b.is_ascii_digit()) || !frac.bytes().all(|b| b.is_ascii_digit()) {
        return None;
    }
    Some((
        int.trim_start_matches('0').to_string(),
        frac.trim_end_matches('0').to_string(),
    ))
}

/// Compare two non-negative decimal strings exactly.
fn compare_decimal(a: &str, b: &str) -> Option<Ordering> {
    let (ai, af) = parse_decimal(a)?;
    let (bi, bf) = parse_decimal(b)?;
    Some(
        ai.len()
            .cmp(&bi.len())
            .then_with(|| ai.cmp(&bi))
            .then_with(|| af.cmp(&bf)),
    )
}

fn now_secs() -> u64 {
    std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(0)
}

/// x402 payment verifier.
///
/// Verifies payments by calling an x402 facilitator endpoint.
pub struct X402Verifier {
    facilitator_url: String,
    pay_to: String,
    network: String,
    asset: String,
    contract: Option<String>,
    client: reqwest::Client,
    replay: ReplayGuard,
}

impl X402Verifier {
    /// Create a new x402 verifier from config.
    pub fn new(config: &Config) -> Self {
        Self {
            facilitator_url: config.x402_facilitator.clone(),
            pay_to: config.pay_to_address.clone(),
            network: config.network.clone(),
            asset: config.asset.clone(),
            contract: config.contract.clone(),
            client: reqwest::Client::new(),
            replay: ReplayGuard::default(),
        }
    }

    /// Create a verifier with explicit parameters.
    #[allow(dead_code, reason = "unused by the current server entry point")]
    pub fn with_params(
        facilitator_url: impl Into<String>,
        pay_to: impl Into<String>,
        network: impl Into<String>,
        asset: impl Into<String>,
    ) -> Self {
        Self {
            facilitator_url: facilitator_url.into(),
            pay_to: pay_to.into(),
            network: network.into(),
            asset: asset.into(),
            contract: None,
            client: reqwest::Client::new(),
            replay: ReplayGuard::default(),
        }
    }

    /// Set the token contract address.
    #[allow(dead_code, reason = "unused by the current server entry point")]
    pub fn with_contract(mut self, contract: impl Into<String>) -> Self {
        self.contract = Some(contract.into());
        self
    }

    /// Parse a payment payload from base64-encoded string, returning both the
    /// typed payload and the raw JSON (forwarded to the facilitator as-is).
    fn parse_payload(
        &self,
        payload_b64: &str,
    ) -> Result<(X402PaymentPayload, serde_json::Value), PaymentError> {
        let bytes = base64::Engine::decode(&base64::engine::general_purpose::STANDARD, payload_b64)
            .map_err(|e| PaymentError::InvalidPayload(format!("Base64 decode error: {}", e)))?;

        let raw: serde_json::Value = serde_json::from_slice(&bytes)
            .map_err(|e| PaymentError::InvalidPayload(format!("JSON parse error: {}", e)))?;
        let payload = serde_json::from_value(raw.clone())
            .map_err(|e| PaymentError::InvalidPayload(format!("JSON parse error: {}", e)))?;
        Ok((payload, raw))
    }

    /// The payment requirement this server issues for `requirement`.
    fn issued_requirement(&self, requirement: &PriceRequirement) -> PaymentRequirement {
        PaymentRequirement {
            scheme: "exact".to_string(),
            network: self.network.clone(),
            max_amount_required: requirement.amount.clone(),
            resource: requirement.resource.clone(),
            pay_to: self.pay_to.clone(),
            asset: self.asset.clone(),
            max_timeout_seconds: MAX_TIMEOUT_SECONDS,
            extra: self.contract.as_ref().map(|c| {
                serde_json::json!({
                    "contract": c
                })
            }),
        }
    }

    /// Check a payment payload against the issued requirement.
    fn check_terms(
        &self,
        payload: &X402PaymentPayload,
        terms: &PaymentTerms,
        expected: &PaymentRequirement,
        now: u64,
    ) -> Result<(), PaymentError> {
        if payload.scheme != expected.scheme {
            return Err(PaymentError::VerificationFailed(format!(
                "Scheme mismatch: expected {}, got {}",
                expected.scheme, payload.scheme
            )));
        }

        if payload.network != expected.network {
            return Err(PaymentError::VerificationFailed(format!(
                "Network mismatch: expected {}, got {}",
                expected.network, payload.network
            )));
        }

        match compare_decimal(&terms.amount, &expected.max_amount_required) {
            Some(Ordering::Less) => {
                return Err(PaymentError::InsufficientAmount {
                    required: expected.max_amount_required.clone(),
                    actual: terms.amount.clone(),
                });
            }
            Some(_) => {}
            None => {
                return Err(PaymentError::InvalidPayload(format!(
                    "invalid payment amount: {}",
                    terms.amount
                )));
            }
        }

        if !terms.pay_to.eq_ignore_ascii_case(&expected.pay_to) {
            return Err(PaymentError::VerificationFailed(format!(
                "Recipient mismatch: expected {}, got {}",
                expected.pay_to, terms.pay_to
            )));
        }

        if let Some(asset) = &payload.payload.asset {
            let matches = asset.eq_ignore_ascii_case(&expected.asset)
                || self
                    .contract
                    .as_deref()
                    .is_some_and(|c| asset.eq_ignore_ascii_case(c));
            if !matches {
                return Err(PaymentError::VerificationFailed(format!(
                    "Asset mismatch: expected {}, got {}",
                    expected.asset, asset
                )));
            }
        }

        if let Some(resource) = &payload.payload.resource
            && resource != &expected.resource
        {
            return Err(PaymentError::VerificationFailed(format!(
                "Resource mismatch: expected {}, got {}",
                expected.resource, resource
            )));
        }

        if let Some(valid_after) = terms.valid_after
            && valid_after > now + CLOCK_SKEW_SECONDS
        {
            return Err(PaymentError::VerificationFailed(
                "Payment is not yet valid".into(),
            ));
        }

        if terms.valid_before <= now {
            return Err(PaymentError::Expired);
        }

        if terms.valid_before > now + expected.max_timeout_seconds + CLOCK_SKEW_SECONDS {
            return Err(PaymentError::VerificationFailed(format!(
                "Payment validity exceeds {} seconds",
                expected.max_timeout_seconds
            )));
        }

        Ok(())
    }

    async fn post_facilitator<T: serde::de::DeserializeOwned>(
        &self,
        endpoint: &str,
        body: &FacilitatorRequest<'_>,
    ) -> Result<T, PaymentError> {
        let url = format!(
            "{}/{}",
            self.facilitator_url.trim_end_matches('/'),
            endpoint
        );

        let response = self
            .client
            .post(&url)
            .json(body)
            .send()
            .await
            .map_err(|e| PaymentError::NetworkError(e.to_string()))?;

        if !response.status().is_success() {
            let status = response.status();
            let body = response.text().await.unwrap_or_default();
            return Err(PaymentError::VerificationFailed(format!(
                "Facilitator returned {}: {}",
                status, body
            )));
        }

        response
            .json()
            .await
            .map_err(|e| PaymentError::VerificationFailed(format!("Invalid response: {}", e)))
    }
}

#[async_trait]
impl PaymentVerifier for X402Verifier {
    async fn verify(
        &self,
        payment_payload: &str,
        requirement: &PriceRequirement,
    ) -> Result<PaymentReceipt, PaymentError> {
        let (payload, raw) = self.parse_payload(payment_payload)?;
        let expected = self.issued_requirement(requirement);
        let terms = payload.terms()?;
        let now = now_secs();

        // Check the payment against the requirement this server issued.
        self.check_terms(&payload, &terms, &expected, now)?;

        // Reject reuse of an authorization that has already been accepted.
        let replay_key = format!(
            "{}|{}|{}",
            payload.network,
            terms.payer.as_deref().unwrap_or("").to_ascii_lowercase(),
            terms.nonce.to_ascii_lowercase()
        );
        if !self
            .replay
            .reserve(&replay_key, terms.valid_before + CLOCK_SKEW_SECONDS, now)
        {
            return Err(PaymentError::AlreadyUsed);
        }

        let body = FacilitatorRequest {
            x402_version: payload.x402_version,
            payment_payload: &raw,
            payment_requirements: &expected,
        };

        // Verify with the facilitator against the same requirements.
        let verified = match self
            .post_facilitator::<VerifyResponse>("verify", &body)
            .await
        {
            Ok(v) if v.valid => v,
            Ok(_) => {
                self.replay.release(&replay_key);
                return Err(PaymentError::InvalidSignature);
            }
            Err(e) => {
                self.replay.release(&replay_key);
                return Err(e);
            }
        };

        // Settle before granting access. The nonce stays reserved even if
        // settlement fails, since the outcome on-chain may be unknown.
        let settled: SettleResponse = self.post_facilitator("settle", &body).await?;
        if !settled.success {
            return Err(PaymentError::VerificationFailed(format!(
                "Settlement failed: {}",
                settled.error.unwrap_or_else(|| "unknown error".into())
            )));
        }

        Ok(PaymentReceipt {
            tx_hash: settled.tx_hash.or(verified.tx_hash),
            settled_at: now_secs(),
            amount: terms.amount,
            currency: requirement.currency.clone(),
            rail: "x402".to_string(),
            network: Some(self.network.clone()),
        })
    }

    fn create_payment_required(&self, requirement: &PriceRequirement) -> PaymentRequired {
        PaymentRequired {
            x402_version: 2,
            accepts: vec![self.issued_requirement(requirement)],
        }
    }

    fn rail(&self) -> &str {
        "x402"
    }
}

/// Mock x402 verifier for testing.
#[cfg(test)]
pub struct MockX402Verifier {
    pub should_succeed: bool,
}

#[cfg(test)]
#[async_trait]
impl PaymentVerifier for MockX402Verifier {
    async fn verify(
        &self,
        _payment_payload: &str,
        requirement: &PriceRequirement,
    ) -> Result<PaymentReceipt, PaymentError> {
        if self.should_succeed {
            Ok(PaymentReceipt {
                tx_hash: Some("0xmock_tx_hash".to_string()),
                settled_at: 1234567890,
                amount: requirement.amount.clone(),
                currency: requirement.currency.clone(),
                rail: "x402".to_string(),
                network: Some("eip155:8453".to_string()),
            })
        } else {
            Err(PaymentError::InvalidSignature)
        }
    }

    fn create_payment_required(&self, requirement: &PriceRequirement) -> PaymentRequired {
        PaymentRequired {
            x402_version: 2,
            accepts: vec![PaymentRequirement {
                scheme: "exact".to_string(),
                network: "eip155:8453".to_string(),
                max_amount_required: requirement.amount.clone(),
                resource: requirement.resource.clone(),
                pay_to: "0xmock_address".to_string(),
                asset: "USDC".to_string(),
                max_timeout_seconds: 60,
                extra: None,
            }],
        }
    }

    fn rail(&self) -> &str {
        "x402"
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_payment_required_creation() {
        let verifier = X402Verifier::with_params(
            "https://test.facilitator.com",
            "0x1234",
            "eip155:8453",
            "USDC",
        );

        let req = PriceRequirement::new("get_forecast", "0.003", "USD");
        let payment_required = verifier.create_payment_required(&req);

        assert_eq!(payment_required.x402_version, 2);
        assert_eq!(payment_required.accepts.len(), 1);
        assert_eq!(payment_required.accepts[0].max_amount_required, "0.003");
        assert_eq!(payment_required.accepts[0].network, "eip155:8453");
    }

    #[tokio::test]
    async fn test_mock_verifier() {
        let verifier = MockX402Verifier {
            should_succeed: true,
        };

        let req = PriceRequirement::new("test", "0.001", "USD");
        let result = verifier.verify("mock_payload", &req).await;

        assert!(result.is_ok());
        let receipt = result.unwrap();
        assert_eq!(receipt.rail, "x402");
    }

    // ---- Verification against issued requirements -------------------------

    use std::sync::Arc;
    use std::sync::atomic::{AtomicUsize, Ordering as AtomicOrdering};

    const PAY_TO: &str = "0x1234567890abcdef1234567890abcdef12345678";
    const NETWORK: &str = "eip155:84532";

    /// Mock facilitator recording calls to `/verify` and `/settle`.
    #[derive(Default)]
    struct Facilitator {
        verify_calls: AtomicUsize,
        settle_calls: AtomicUsize,
        last_body: Mutex<Option<serde_json::Value>>,
        reject: bool,
        settle_fails: bool,
    }

    async fn spawn_facilitator(reject: bool, settle_fails: bool) -> (String, Arc<Facilitator>) {
        use axum::{Json, Router, extract::State, routing::post};

        let state = Arc::new(Facilitator {
            reject,
            settle_fails,
            ..Default::default()
        });

        async fn verify(
            State(s): State<Arc<Facilitator>>,
            Json(body): Json<serde_json::Value>,
        ) -> Json<serde_json::Value> {
            s.verify_calls.fetch_add(1, AtomicOrdering::SeqCst);
            *s.last_body.lock().unwrap() = Some(body);
            Json(serde_json::json!({ "isValid": !s.reject }))
        }

        async fn settle(
            State(s): State<Arc<Facilitator>>,
            Json(body): Json<serde_json::Value>,
        ) -> Json<serde_json::Value> {
            s.settle_calls.fetch_add(1, AtomicOrdering::SeqCst);
            *s.last_body.lock().unwrap() = Some(body);
            Json(serde_json::json!({
                "success": !s.settle_fails,
                "transaction": "0xsettled",
            }))
        }

        let app = Router::new()
            .route("/verify", post(verify))
            .route("/settle", post(settle))
            .with_state(state.clone());
        let listener = tokio::net::TcpListener::bind("127.0.0.1:0").await.unwrap();
        let addr = listener.local_addr().unwrap();
        tokio::spawn(async move {
            axum::serve(listener, app).await.unwrap();
        });
        (format!("http://{}", addr), state)
    }

    fn verifier(url: &str) -> X402Verifier {
        X402Verifier::with_params(url, PAY_TO, NETWORK, "USDC")
    }

    fn requirement() -> PriceRequirement {
        PriceRequirement::new("get_forecast", "0.003", "USD")
    }

    /// A payment that satisfies `requirement()`.
    fn valid_payment() -> serde_json::Value {
        serde_json::json!({
            "x402_version": 2,
            "scheme": "exact",
            "network": NETWORK,
            "payload": {
                "signature": "0xsig",
                "amount": "0.003",
                "pay_to": PAY_TO,
                "asset": "USDC",
                "resource": "get_forecast",
                "nonce": "0xnonce1",
                "expiry": now_secs() + 30,
            }
        })
    }

    fn encode(v: &serde_json::Value) -> String {
        base64::Engine::encode(&base64::engine::general_purpose::STANDARD, v.to_string())
    }

    async fn verify_payment(
        v: &X402Verifier,
        payment: &serde_json::Value,
    ) -> Result<PaymentReceipt, PaymentError> {
        v.verify(&encode(payment), &requirement()).await
    }

    #[tokio::test]
    async fn test_valid_payment_is_verified_and_settled() {
        let (url, fac) = spawn_facilitator(false, false).await;
        let v = verifier(&url);

        let receipt = verify_payment(&v, &valid_payment()).await.unwrap();
        assert_eq!(receipt.tx_hash.as_deref(), Some("0xsettled"));
        assert_eq!(receipt.amount, "0.003");
        assert_eq!(fac.verify_calls.load(AtomicOrdering::SeqCst), 1);
        assert_eq!(fac.settle_calls.load(AtomicOrdering::SeqCst), 1);

        // The facilitator is given the requirements the server issued.
        let body = fac.last_body.lock().unwrap().clone().unwrap();
        let reqs = &body["paymentRequirements"];
        assert_eq!(reqs["payTo"], PAY_TO);
        assert_eq!(reqs["maxAmountRequired"], "0.003");
        assert_eq!(reqs["asset"], "USDC");
        assert_eq!(reqs["resource"], "get_forecast");
        assert_eq!(reqs["network"], NETWORK);

        // The nested requirement uses the x402 wire names (camelCase), not snake_case.
        let mut keys: Vec<&str> = reqs
            .as_object()
            .unwrap()
            .keys()
            .map(String::as_str)
            .collect();
        keys.sort_unstable();
        assert_eq!(
            keys,
            [
                "asset",
                "maxAmountRequired",
                "maxTimeoutSeconds",
                "network",
                "payTo",
                "resource",
                "scheme",
            ]
        );
        assert_eq!(body["x402Version"], 2);
        assert!(body.get("x402_version").is_none());
        assert_eq!(body["paymentPayload"]["payload"]["nonce"], "0xnonce1");
    }

    #[tokio::test]
    async fn test_structured_authorization_is_accepted() {
        let (url, _fac) = spawn_facilitator(false, false).await;
        let v = verifier(&url);
        let now = now_secs();

        let payment = serde_json::json!({
            "x402Version": 2,
            "scheme": "exact",
            "network": NETWORK,
            "payload": {
                "signature": "0xsig",
                "authorization": {
                    "from": "0xpayer",
                    "to": PAY_TO.to_uppercase().replace("0X", "0x"),
                    "value": "0.0030",
                    "validAfter": (now - 600).to_string(),
                    "validBefore": (now + 60).to_string(),
                    "nonce": "0xabc",
                }
            }
        });
        assert!(verify_payment(&v, &payment).await.is_ok());
    }

    #[tokio::test]
    async fn test_underpayment_is_rejected() {
        let (url, fac) = spawn_facilitator(false, false).await;
        let v = verifier(&url);
        let mut payment = valid_payment();
        payment["payload"]["amount"] = "0.0029".into();

        let err = verify_payment(&v, &payment).await.unwrap_err();
        assert!(
            matches!(err, PaymentError::InsufficientAmount { .. }),
            "{err}"
        );
        assert_eq!(fac.verify_calls.load(AtomicOrdering::SeqCst), 0);
        assert_eq!(fac.settle_calls.load(AtomicOrdering::SeqCst), 0);
    }

    #[tokio::test]
    async fn test_missing_amount_is_rejected() {
        let (url, fac) = spawn_facilitator(false, false).await;
        let v = verifier(&url);
        let mut payment = valid_payment();
        payment["payload"].as_object_mut().unwrap().remove("amount");

        let err = verify_payment(&v, &payment).await.unwrap_err();
        assert!(matches!(err, PaymentError::InvalidPayload(_)), "{err}");
        assert_eq!(fac.verify_calls.load(AtomicOrdering::SeqCst), 0);
    }

    #[tokio::test]
    async fn test_wrong_recipient_is_rejected() {
        let (url, fac) = spawn_facilitator(false, false).await;
        let v = verifier(&url);
        let mut payment = valid_payment();
        payment["payload"]["pay_to"] = "0xattacker".into();

        let err = verify_payment(&v, &payment).await.unwrap_err();
        assert!(err.to_string().contains("Recipient mismatch"), "{err}");
        assert_eq!(fac.verify_calls.load(AtomicOrdering::SeqCst), 0);
    }

    #[tokio::test]
    async fn test_wrong_asset_is_rejected() {
        let (url, fac) = spawn_facilitator(false, false).await;
        let v = verifier(&url);
        let mut payment = valid_payment();
        payment["payload"]["asset"] = "DAI".into();

        let err = verify_payment(&v, &payment).await.unwrap_err();
        assert!(err.to_string().contains("Asset mismatch"), "{err}");
        assert_eq!(fac.verify_calls.load(AtomicOrdering::SeqCst), 0);
    }

    #[tokio::test]
    async fn test_wrong_resource_is_rejected() {
        let (url, _fac) = spawn_facilitator(false, false).await;
        let v = verifier(&url);
        let mut payment = valid_payment();
        payment["payload"]["resource"] = "other_tool".into();

        let err = verify_payment(&v, &payment).await.unwrap_err();
        assert!(err.to_string().contains("Resource mismatch"), "{err}");
    }

    #[tokio::test]
    async fn test_wrong_network_is_rejected() {
        let (url, _fac) = spawn_facilitator(false, false).await;
        let v = verifier(&url);
        let mut payment = valid_payment();
        payment["network"] = "eip155:1".into();

        let err = verify_payment(&v, &payment).await.unwrap_err();
        assert!(err.to_string().contains("Network mismatch"), "{err}");
    }

    #[tokio::test]
    async fn test_expired_and_overlong_validity_are_rejected() {
        let (url, _fac) = spawn_facilitator(false, false).await;
        let v = verifier(&url);

        let mut expired = valid_payment();
        expired["payload"]["expiry"] = (now_secs() - 1).into();
        let err = verify_payment(&v, &expired).await.unwrap_err();
        assert!(matches!(err, PaymentError::Expired), "{err}");

        let mut overlong = valid_payment();
        overlong["payload"]["expiry"] = (now_secs() + 3600).into();
        let err = verify_payment(&v, &overlong).await.unwrap_err();
        assert!(err.to_string().contains("validity"), "{err}");
    }

    #[tokio::test]
    async fn test_replayed_payment_is_rejected() {
        let (url, fac) = spawn_facilitator(false, false).await;
        let v = verifier(&url);
        let payment = valid_payment();

        assert!(verify_payment(&v, &payment).await.is_ok());
        let err = verify_payment(&v, &payment).await.unwrap_err();
        assert!(matches!(err, PaymentError::AlreadyUsed), "{err}");
        assert_eq!(fac.settle_calls.load(AtomicOrdering::SeqCst), 1);
    }

    #[tokio::test]
    async fn test_facilitator_rejection_does_not_settle() {
        let (url, fac) = spawn_facilitator(true, false).await;
        let v = verifier(&url);

        let err = verify_payment(&v, &valid_payment()).await.unwrap_err();
        assert!(matches!(err, PaymentError::InvalidSignature), "{err}");
        assert_eq!(fac.settle_calls.load(AtomicOrdering::SeqCst), 0);
    }

    #[tokio::test]
    async fn test_settlement_failure_is_rejected() {
        let (url, _fac) = spawn_facilitator(false, true).await;
        let v = verifier(&url);

        let err = verify_payment(&v, &valid_payment()).await.unwrap_err();
        assert!(err.to_string().contains("Settlement failed"), "{err}");
    }

    #[test]
    fn test_compare_decimal() {
        assert_eq!(compare_decimal("0.003", "0.003"), Some(Ordering::Equal));
        assert_eq!(compare_decimal("0.0030", "0.003"), Some(Ordering::Equal));
        assert_eq!(compare_decimal("0.0029", "0.003"), Some(Ordering::Less));
        assert_eq!(compare_decimal("1", "0.999"), Some(Ordering::Greater));
        assert_eq!(compare_decimal("010", "9"), Some(Ordering::Greater));
        assert_eq!(compare_decimal("-1", "0"), None);
        assert_eq!(compare_decimal("1e3", "0"), None);
        assert_eq!(compare_decimal("", "0"), None);
    }
}
