# Robinhood Tax Estimator

This script analyzes Robinhood transaction export CSVs to estimate quarterly income and capital gains for tax purposes.

## Usage
Simply place your Robinhood CSV exports in the same directory.

**Analyze taxes for the current tax year (Default: 2025):**
```bash
python3 analyze_taxes_detailed.py
```

**Analyze a specific tax year (e.g., 2024):**
```bash
python3 analyze_taxes_detailed.py --year 2024
```

The script will:
1.  **Find all CSV files** in the directory.
2.  **Deduplicate transactions** (in case you downloaded overlapping reports).
3.  **Filter by Tax Year**: It calculates realized gains and income specifically for the requested year.
4.  **Output a standardized table** for each tax quarter.

## Methodology

### 1. Determining "Income"
*   **Interest**: Sums all transactions with code `INT` or `GDBP` (Gold Deposit Boost).
*   **Dividends**: Sums all transactions with code `CDIV` or `MDIV`.
*   **Transfers**: (Ignored in Income Table) Tracks `ACH` or `WIRE` movements but excludes them from Taxable Income.

### 2. Handling Stocks & Capital Gains
The script utilizes a **FIFO (First-In, First-Out)** method for stock inventory to match Buy and Sell orders.

*   **Stock Assignments**:
    *   **Put Assignment**: If you are put stock (Buy), the premium received from the put option is **deducted** from your cost basis.
    *   **Call Assignment**: If your stock is called away (Sell), the premium received from the call option is **added** to your sale proceeds.
    *   *The script performs a two-pass analysis to find these historical assignments and apply them to the stock transactions automatically.*

*   **Stock Sales**:
    *   The script calculates Gain/Loss based on: `Proceeds (from CSV Amount) - Adjusted Cost Basis`.
    *   By using the exact CSV `Amount` column, it accounts for regulatory fees and exact trade execution prices.

*   **"REC" Transactions**:
    *   Transactions marked `REC` (Received), such as fractional shares from dividends or promos, are treated as acquisitions with a **$0.00 Cost Basis**.
    *   When these shares are sold, they result in a 100% gain (minus fees) and are flagged in the report output.

### 3. Handling Options (Pure Trading)
For options that are simply traded (not assigned):

*   **Closed Positions**: It only counts gain/loss when a position is fully closed (e.g., BTC, STC, OEXP).
*   **Carry-over**: Positions opened in the current year but closed in a future year are identified as "Future Impact" items.
*   **Open Positions**: Premium from open positions is treated as "Unrealized" and excluded from taxable income until closed.

## Disclaimer
Built with Antigravity (Gemini 3 Pro (Low)).

**I am a script, not a CPA.** This tool provides an estimate based on cash flow logic and standard tax principles for options. It does not account for:
*   Wash Sale Rules (complex disallowed loss logic).
*   Straddles or complex multi-leg option strategies.
*   Specific tax bracket rates.

Always verify with official 1099-B forms from Robinhood.
