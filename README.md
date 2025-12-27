# Robinhood Tax Estimator

This script analyzes Robinhood transaction export CSVs to estimate quarterly income and capital gains for tax purposes.

## Usage
Simply place your Robinhood CSV exports in the same directory and run:

```bash
python3 analyze_taxes_detailed.py
```

The script will:
1.  **Find all CSV files** in the directory.
2.  **Deduplicate transactions** (in case you downloaded overlapping reports).
3.  **Output a standardized table** for each tax quarter.

## Methodology

### 1. Determining "Income"
*   **Interest**: Sums all transactions with code `INT` or `GDBP` (Gold Deposit Boost).
*   **Dividends**: Sums all transactions with code `CDIV` or `MDIV`.
*   **Transfers**: (Ignored in Income Table) Tracks `ACH` or `WIRE` movements but excludes them from Taxable Income.

### 2. Handling Options & Capital Gains
The script attempts to replicate IRS rules for **Realized Gains**:

*   **Closed Positions Only**: It only counts gain/loss when a position is fully closed (e.g., you sold a call and then bought it back, or it expired).
    *   *Logic*: It groups transactions by Description (e.g., "AMD 1/23/2026 Call $150").
    *   If the group contains a "Closing" event (`BTC`, `STC`, `OEXP`), the net cash flow is treated as **Realized Capital Gain/Loss**.
    *   The **Tax Quarter** is determined by the date of the *closing transaction*.

*   **Open Positions**:
    *   If a series of transactions has no closing event, it is marked as `[OPEN POSITION]`.
    *   The cash sitting in your account from these trades is labelled "Unrealized Cash" and is **NOT** included in the taxable income total for the current year.

*   **Assignments**:
    *   If an option was assigned (`OASGN`), the premiums are **deferred**.
    *   *Put Assignment*: Premium reduces the cost basis of the stock you bought.
    *   *Call Assignment*: Premium increases the proceeds of the stock you sold.
    *   These are listed separately under "ADJUSTMENTS" and are not included in the quarterly income totals (as they are part of the stock's eventual capital gain/loss).

## Disclaimer
**I am a script, not a CPA.** This tool provides an estimate based on cash flow logic and standard tax principles for options. It does not account for:
*   Wash Sale Rules (complex disallowed loss logic).
*   Straddles or complex multi-leg option strategies.
*   Specific tax bracket rates.

Always verify with official 1099-B forms from Robinhood.
