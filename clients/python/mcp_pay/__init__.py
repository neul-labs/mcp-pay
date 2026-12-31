"""Read an mcp-pay manifest and check what a tool costs before calling it.

The types mirror `crates/mcp-pay-schema` in this repository; the manifest
format is the one in `specs/mcp-pay-specification.md` and
`specs/schema/pay.schema.json`.
"""

from __future__ import annotations

from .budget import BudgetedTool, BudgetGuard, Decision, Guard
from .client import DEFAULT_TIMEOUT_SECONDS, fetch_manifest, manifest_url
from .errors import (
    BudgetRefused,
    InvalidJson,
    InvalidManifest,
    ManifestError,
    ManifestFetchError,
)
from .manifest import (
    SCHEMA_URL,
    SCHEMA_VERSION,
    WELL_KNOWN_PATH,
    McpPayManifest,
    price_for_tool,
)
from .pricing import (
    BillingUnit,
    FreeQuota,
    Pricing,
    PricingModel,
    PricingRule,
    PricingTier,
    QuotaPeriod,
    TierLimit,
)
from .rails import PaymentRail, RailType
from .sla import PaymentSla, RefundPolicy
from .stats import PaymentStats

__version__ = "0.1.0"

__all__ = [
    "SCHEMA_URL",
    "SCHEMA_VERSION",
    "WELL_KNOWN_PATH",
    "BillingUnit",
    "BudgetGuard",
    "BudgetRefused",
    "BudgetedTool",
    "DEFAULT_TIMEOUT_SECONDS",
    "Decision",
    "FreeQuota",
    "Guard",
    "InvalidJson",
    "InvalidManifest",
    "McpPayManifest",
    "ManifestError",
    "ManifestFetchError",
    "PaymentRail",
    "PaymentSla",
    "PaymentStats",
    "Pricing",
    "PricingModel",
    "PricingRule",
    "PricingTier",
    "QuotaPeriod",
    "RailType",
    "RefundPolicy",
    "TierLimit",
    "__version__",
    "fetch_manifest",
    "manifest_url",
    "price_for_tool",
]
