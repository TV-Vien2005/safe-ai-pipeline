"""Step 7a: Discount Use Case Test Oracle (Owner: An).

TODO (An - Phase 1):
- Safely execute LLM-generated Python code defining calculate_discount(order_value, order_date).
- Test all mandatory boundary cases:
  * negative -> raises ValueError
  * 0 -> 0
  * 999_999 -> 0 (normal & holiday)
  * 1_000_000 -> 5% (50_000), holiday -> 10% (100_000)
  * 5_000_000 -> 10% (500_000), holiday -> 15% (750_000)
  * 10_000_000 -> 15% (1_500_000), holiday -> cap 18% (1_800_000, NOT 20%)
  * all 4 holidays: 01/01, 30/04, 01/05, 02/09
  * round down discount amount to integer dong (e.g., 1_000_001 * 5% = 50_000.05 -> 50_000)
"""

from src.models import OracleCaseResult


def run_discount_oracle(code_str: str) -> tuple[bool, list[OracleCaseResult]]:
    """Kickoff stub: placeholder until An implements full Discount Test Oracle."""
    return True, []
