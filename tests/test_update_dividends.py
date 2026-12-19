import unittest
from datetime import date

from scripts.update_dividends import parse_official_dividends


class ParseOfficialDividendsTests(unittest.TestCase):
    def test_yieldmax_uses_ex_date_and_keeps_four_decimal_amount(self) -> None:
        html = """
        <table>
          <tr><th>DISTRIBUTION PER SHARE</th><th>DECLARED DATE</th><th>EX DATE</th></tr>
          <tr><td>$0.0506</td><td>12/16/2026</td><td>12/17/2026</td></tr>
          <tr><td>$0.0560</td><td>12/09/2026</td><td>12/10/2026</td></tr>
        </table>
        """

        rows = parse_official_dividends(
            html, "GOOY", "YieldMax", "distribution per share",
            date(2026, 12, 1), date(2026, 12, 19)
        )

        self.assertEqual(
            rows,
            [
                {"symbol": "GOOY", "date": "2026-12-10", "amount_usd": 0.056},
                {"symbol": "GOOY", "date": "2026-12-17", "amount_usd": 0.0506},
            ],
        )

    def test_ishares_uses_ex_date_and_six_decimal_total_distribution(self) -> None:
        html = """
        <table>
          <tr>
            <th>Record Date</th><th>Ex-Date</th><th>Payable Date</th>
            <th>Total Distribution</th><th>Income</th>
          </tr>
          <tr>
            <td>Dec 18, 2026</td><td>Dec 18, 2026</td><td>Dec 23, 2026</td>
            <td>$0.166503</td><td>$0.166503</td>
          </tr>
          <tr>
            <td>Nov 02, 2026</td><td>Nov 02, 2026</td><td>Nov 05, 2026</td>
            <td>$0.176139</td><td>$0.176139</td>
          </tr>
        </table>
        """

        rows = parse_official_dividends(
            html, "PFF", "iShares", "total distribution",
            date(2026, 12, 1), date(2026, 12, 19)
        )

        self.assertEqual(
            rows,
            [{"symbol": "PFF", "date": "2026-12-18", "amount_usd": 0.166503}],
        )

    def test_defiance_uses_ex_div_date_and_ignores_future_placeholder(self) -> None:
        html = """
        <table>
          <tr>
            <th>Declaration Date</th><th>Ex-Div Date</th><th>Record Date</th>
            <th>Payable Date</th><th>Amount ($)</th>
          </tr>
          <tr>
            <td>12/16/2026</td><td>12/17/2026</td><td>12/17/2026</td>
            <td>12/18/2026</td><td>$0.0457</td>
          </tr>
          <tr>
            <td>12/30/2026</td><td>12/31/2026</td><td>12/31/2026</td>
            <td>01/04/2027</td><td>$–</td>
          </tr>
        </table>
        """

        rows = parse_official_dividends(
            html, "USOY", "Defiance", "amount ($)",
            date(2026, 12, 1), date(2026, 12, 19)
        )

        self.assertEqual(
            rows,
            [{"symbol": "USOY", "date": "2026-12-17", "amount_usd": 0.0457}],
        )


if __name__ == "__main__":
    unittest.main()
