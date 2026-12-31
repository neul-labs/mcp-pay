"""Payment statistics, mirroring `crates/mcp-pay-schema/src/stats.rs`."""

from __future__ import annotations

import math

from pydantic import BaseModel, ConfigDict, Field

from .pricing import AMOUNT_PATTERN


class PaymentStats(BaseModel):
    """`PaymentStats` in stats.rs."""

    model_config = ConfigDict(extra="allow")

    total_transactions: int | None = Field(default=None, ge=0)
    total_volume_usd: str | None = Field(default=None, pattern=AMOUNT_PATTERN)
    unique_payers: int | None = Field(default=None, ge=0)
    avg_settlement_ms: int | None = Field(default=None, ge=0)
    success_rate: str | None = Field(default=None, pattern=AMOUNT_PATTERN)
    last_updated: str | None = None
    transactions_30d: int | None = Field(default=None, ge=0)
    volume_30d_usd: str | None = Field(default=None, pattern=AMOUNT_PATTERN)

    def trust_score(self) -> float:
        """A 0.0-1.0 score from the published stats.

        Mirrors `PaymentStats::trust_score`: success rate up to 0.4,
        transactions up to 0.3 on a log10 scale capped at 1000, unique payers
        up to 0.2 on a log10 scale capped at 100, settlement speed up to 0.1.
        A zero transaction count contributes nothing; Rust returns negative
        infinity for it today (#49), which is not a useful score for a client.
        """
        score = 0.0
        factors = 0

        if self.success_rate is not None:
            try:
                rate = float(self.success_rate)
            except ValueError:
                rate = None
            if rate is not None:
                score += min(rate / 100.0, 1.0) * 0.4
                factors += 1

        if self.total_transactions is not None:
            if self.total_transactions > 0:
                score += min(math.log10(self.total_transactions), 3.0) / 3.0 * 0.3
            factors += 1

        if self.unique_payers is not None:
            if self.unique_payers > 0:
                score += min(math.log10(self.unique_payers), 2.0) / 2.0 * 0.2
            factors += 1

        if self.avg_settlement_ms is not None:
            score += (1.0 - min(self.avg_settlement_ms / 10000.0, 1.0)) * 0.1
            factors += 1

        return score if factors else 0.0
