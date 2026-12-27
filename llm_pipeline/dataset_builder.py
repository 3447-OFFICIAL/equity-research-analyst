import json


def export_db_to_jsonl(output_path: str = "dataset.jsonl") -> None:
    """Export curated golden samples into ChatML JSONL format for fine-tuning."""
    reports = [
        {
            "instruction": (
                "Analyze the financial health of AAPL based on the following "
                "XBRL and earnings data."
            ),
            "input": "Revenue: 383B, Net Income: 96B, SEC Filings context...",
            "output": (
                "Based on the robust net margin and strong FCF generation, AAPL remains highly "
                "solvent. Risks include supply chain concentration."
            ),
        }
    ]

    with open(output_path, "w", encoding="utf-8") as f:
        for r in reports:
            formatted = {
                "messages": [
                    {
                        "role": "system",
                        "content": "You are an elite quantitative equity research analyst.",
                    },
                    {"role": "user", "content": f"{r['instruction']}\n{r['input']}"},
                    {"role": "assistant", "content": r["output"]},
                ]
            }
            f.write(json.dumps(formatted) + "\n")

    print(f"Generated {len(reports)} golden training samples at {output_path}")


if __name__ == "__main__":
    export_db_to_jsonl()
