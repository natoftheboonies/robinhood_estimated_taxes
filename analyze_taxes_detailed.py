import csv
from collections import defaultdict

def parse_amount(amount_str):
    if not amount_str:
        return 0.0
    clean_str = amount_str.replace('$', '').replace(',', '')
    if clean_str.startswith('(') and clean_str.endswith(')'):
        return -float(clean_str[1:-1])
    return float(clean_str)

import glob
import os
import csv
from datetime import datetime
from collections import defaultdict

def parse_amount(amount_str):
    if not amount_str:
        return 0.0
    clean_str = amount_str.replace('$', '').replace(',', '')
    if clean_str.startswith('(') and clean_str.endswith(')'):
        return -float(clean_str[1:-1])
    return float(clean_str)

def get_quarter(date_str):
    """
    Returns the tax quarter (Q1, Q2, Q3, Q4) based on the custom periods:
    Q1: Jan 1 - Mar 31
    Q2: Apr 1 - May 31
    Q3: Jun 1 - Aug 31
    Q4: Sep 1 - Dec 31
    """
    if not date_str:
        return 'Unknown'
    
    try:
        dt = datetime.strptime(date_str, "%m/%d/%Y")
    except ValueError:
        return 'Unknown'

    year = dt.year
    # For robust handling across years, we might want to include year in key, 
    # but user request implies 2025 context. We'll return key like "2025-Q1"
    
    # IRS Estimated Tax Periods logic requested by user:
    # 3/31, 5/31, 8/31, 12/31
    
    md = (dt.month, dt.day)
    
    if md <= (3, 31):
        return f"{year}-Q1 (Ending 3/31)"
    elif md <= (5, 31):
        return f"{year}-Q2 (Ending 5/31)"
    elif md <= (8, 31):
        return f"{year}-Q3 (Ending 8/31)"
    else:
        return f"{year}-Q4 (Ending 12/31)"

def analyze_taxes(file_paths):
    # Data structures
    # Map Description -> list of (Code, Amount, DateStr)
    options_ledger = defaultdict(list) 
    
    # Quarterly Aggregates
    # Structure: quarter -> type -> amount
    quarterly_data = defaultdict(lambda: defaultdict(float))
    
    # Codes
    interest_codes = {'INT', 'GDBP'}
    dividend_codes = {'CDIV', 'MDIV'}
    slip_code = 'SLIP'
    transfer_codes = {'ACH'} # Add other codes if found (WIRE, DEPOSIT, etc.)
    option_action_codes = {'STO', 'BTC', 'BTO', 'STC', 'OEXP', 'OASGN'}
    
    seen_rows = set()
    rows = []

    print(f"Processing {len(file_paths)} files...")

    for file_path in file_paths:
        with open(file_path, mode='r', newline='', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                # Deduplication
                clean_row = {k: v for k, v in row.items() if k is not None}
                row_tuple = tuple(sorted(clean_row.items()))
                if row_tuple in seen_rows:
                    continue
                seen_rows.add(row_tuple)
                rows.append(row)
    
    print(f"Total unique transactions linked: {len(rows)}")

    for row in rows:
            try:
                code = row.get('Trans Code')
                if not code: continue

                amount = parse_amount(row.get('Amount'))
                desc = row.get('Description') or ''
                date_str = row.get('Activity Date')
                
                quarter = get_quarter(date_str)
                
                if code in interest_codes:
                    quarterly_data[quarter]['Interest'] += amount
                elif code in dividend_codes:
                    quarterly_data[quarter]['Dividends'] += amount
                elif code == slip_code:
                    quarterly_data[quarter]['StockLending'] += amount
                elif code in transfer_codes:
                    quarterly_data[quarter]['Transfers'] += amount
                
                # Check if it's an option transaction
                if code in option_action_codes or ('Call' in desc or 'Put' in desc):
                    # Normalize description
                    if desc.startswith("Option Expiration for "):
                        desc = desc.replace("Option Expiration for ", "")
                    elif desc.startswith("Option Assignment for "):
                        desc = desc.replace("Option Assignment for ", "")
                    
                    if code in option_action_codes:
                        options_ledger[desc].append((code, amount, date_str))
                        
            except ValueError:
                continue

    # Process Options Ledger to categorize Gains/Basis Adjustments
    # For Quarterly Realization, we need the CLOSE date of the position.
    
    # Adjustments don't hit the quarterly income statement, but we can track them.
    assigned_put_premiums = 0.0
    assigned_call_premiums = 0.0
    
    details = []

    for desc, transactions in options_ledger.items():
        # transactions list: (Code, Amount, DateStr)
        codes = [t[0] for t in transactions]
        net_cash = sum(t[1] for t in transactions)
        
        is_assigned = 'OASGN' in codes
        
        if is_assigned:
            if 'Put' in desc:
                assigned_put_premiums += net_cash
                details.append(f"[ASSIGNED PUT] {desc}: ${net_cash:,.2f} (Reduces Stock Basis)")
            elif 'Call' in desc:
                assigned_call_premiums += net_cash
                details.append(f"[ASSIGNED CALL] {desc}: ${net_cash:,.2f} (Increases Sale Proceeds)")
        else:
            # Check for close
            closing_events = [t for t in transactions if t[0] in {'BTC', 'STC', 'OEXP'}]
            
            if closing_events:
                # Use the DATE of the latest closing event to determine Tax Quarter
                # Parse dates to find max
                closing_dates = []
                for _, _, d_str in closing_events:
                    try:
                        closing_dates.append(datetime.strptime(d_str, "%m/%d/%Y"))
                    except:
                        pass
                
                if closing_dates:
                    last_close_date = max(closing_dates)
                    # Convert back to q-string
                    # We can reuse the logic or reconstruct string. 
                    # Let's reconstruct consistent string
                    q_close_date = last_close_date.strftime("%m/%d/%Y")
                    q_key = get_quarter(q_close_date)
                    
                    quarterly_data[q_key]['CapitalGains'] += net_cash
                    details.append(f"[CLOSED {q_key}] {desc}: ${net_cash:,.2f}")
                else:
                    # Weird case: has BTC code but no valid date? Should be impossible in valid CSV.
                    pass
                    
            else:
                details.append(f"[OPEN POSITION] {desc}: ${net_cash:,.2f} (Unrealized Cash)")

    print("="*80)
    print(f"{'QUARTER':<25} | {'INTEREST':>12} | {'DIVIDENDS':>12} | {'ST CAP GAINS':>14} | {'TOTAL INC':>12}")
    print("-" * 80)
    
    # Sort quarters
    sorted_quarters = sorted(quarterly_data.keys())
    
    grand_int = 0
    grand_div = 0
    grand_cg = 0
    
    for q in sorted_quarters:
        d = quarterly_data[q]
        intr = d['Interest'] + d['StockLending']
        div = d['Dividends']
        cg = d['CapitalGains']
        total = intr + div + cg 
        
        grand_int += intr
        grand_div += div
        grand_cg += cg
        
        print(f"{q:<25} | ${intr:11,.2f} | ${div:11,.2f} | ${cg:13,.2f} | ${total:11,.2f}")

    print("-" * 80)
    grand_total = grand_int + grand_div + grand_cg
    print(f"{'TOTAL (YTD)':<25} | ${grand_int:11,.2f} | ${grand_div:11,.2f} | ${grand_cg:13,.2f} | ${grand_total:11,.2f}")
    print("="*80)
    
    print("\nADJUSTMENTS (Deferred Assignments - Not in totals above):")
    print(f"Assigned Call Premiums (Add to Proceeds):   ${assigned_call_premiums:,.2f}")
    print(f"Assigned Put Premiums (Reduce Cost Basis):  ${assigned_put_premiums:,.2f}")

    print("\nDETAILS BY OPTION CONTRACT:")
    for d in sorted(details):
        print(d)

if __name__ == "__main__":
    csv_files = glob.glob('/home/nat/code/robinhood/*.csv')
    analyze_taxes(csv_files)
