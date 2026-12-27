from datetime import datetime
from typing import Any

# Mapping US-GAAP XBRL tags to standardized metric names
GAAP_MAPPING = {
    "Revenues": "Revenue",
    "RevenueFromContractWithCustomerExcludingAssessedTax": "Revenue",
    "GrossProfit": "Gross Profit",
    "OperatingIncomeLoss": "Operating Income",
    "NetIncomeLoss": "Net Income",
    "CashAndCashEquivalentsAtCarryingValue": "Cash",
    "Assets": "Total Assets",
    "Liabilities": "Total Liabilities",
    "StockholdersEquity": "Total Equity",
    "NetCashProvidedByUsedInOperatingActivities": "Operating Cash Flow",
    "PaymentsToAcquirePropertyPlantAndEquipment": "CapEx",
    "CommonStockSharesOutstanding": "Shares Outstanding",
}


class XbrlParser:
    """Parse raw SEC CompanyFacts JSON and normalize into a standard time-series format."""

    @staticmethod
    def parse_facts(raw_json: dict[str, Any]) -> list[dict[str, Any]]:
        facts = raw_json.get("facts", {}).get("us-gaap", {})
        normalized_data: list[dict[str, Any]] = []

        for gaap_tag, mapped_metric in GAAP_MAPPING.items():
            tag_entry = facts.get(gaap_tag)
            if not tag_entry:
                continue
            units = tag_entry.get("units", {})
            unit_key = "USD" if "USD" in units else ("shares" if "shares" in units else None)
            if unit_key is None:
                continue

            for data_point in units[unit_key]:
                if data_point.get("form") not in {"10-K", "10-Q"}:
                    continue
                raw_end = data_point.get("end")
                raw_val = data_point.get("val")
                if not raw_end or raw_val is None:
                    continue
                try:
                    period_end = datetime.strptime(str(raw_end), "%Y-%m-%d").date()
                except ValueError:
                    continue
                normalized_data.append(
                    {
                        "metric_name": mapped_metric,
                        "value": raw_val,
                        "period_end_date": period_end,
                        "filing_type": data_point["form"],
                        "source": "SEC_XBRL",
                    }
                )

        return normalized_data
