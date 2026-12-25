from typing import TypedDict


class DebateState(TypedDict, total=False):
    # Each case is written by one node and replaced on every round.
    ticker: str
    bull_case: list[dict]
    bear_case: list[dict]
    risk_factors: list[dict]
    valuation: list[dict]
    bull_proposed: int
    bear_proposed: int
    risk_proposed: int
    val_proposed: int
    committee_feedback: str
    reflection_count: int
    final_recommendation: str
    confidence: float
