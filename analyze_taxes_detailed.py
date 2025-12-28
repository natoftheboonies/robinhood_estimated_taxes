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



def parse_option_desc(desc):
    # Format: "NVDA 11/15/2024 Put $145.00"
    try:
        parts = desc.split(' ')
        # Naive parsing assuming consistent format from Robinhood
        # [Symbol, Date, Type, Price]
        # Check if first part matches symbol? 
        # Sometimes desc has "Option Expiration for..." prefix removed already by main loop logic
        
        symbol = parts[0]
        date_str = parts[1]
        op_type = parts[2] # Call or Put
        strike_str = parts[3].replace('$','')
        strike = float(strike_str)
        return symbol, date_str, op_type, strike
    except:
        return None, None, None, None

def analyze_taxes(file_paths, target_year=2025):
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
    transfer_codes = {'ACH', 'WIRE', 'DEPOSIT'} 
    option_action_codes = {'STO', 'BTC', 'BTO', 'STC', 'OEXP', 'OASGN'}
    stock_action_codes = {'Buy', 'Sell', 'REC'}
    
    seen_rows = set()
    rows = []
    
    stock_details = [] # Initialize here so we can add Stock details during loop
    details = [] # Legacy list for options (processed later)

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

    # Sort rows by date to ensure FIFO works
    def parse_row_date(r):
        try:
            return datetime.strptime(r.get('Activity Date', ''), "%m/%d/%Y")
        except:
            return datetime.min

    rows.sort(key=parse_row_date)

    # Stock FIFO Memory
    # key: Description (e.g., "Block") -> list of [Date, Quantity, PricePerShare]
    stock_inventory = defaultdict(list)

    # Pass 1: Build Options Ledger and Identify Assignments
    for row in rows:
        try:
            code = row.get('Trans Code')
            if not code: continue
            desc = row.get('Description') or ''
            amount = parse_amount(row.get('Amount'))
            date_str = row.get('Activity Date')
            
            # Normalize description
            if desc.startswith("Option Expiration for "):
                clean_desc = desc.replace("Option Expiration for ", "")
            elif desc.startswith("Option Assignment for "):
                clean_desc = desc.replace("Option Assignment for ", "")
            else:
                clean_desc = desc

            if code in option_action_codes or ('Call' in desc or 'Put' in desc):
                 # Verify it looks like an option desc before adding?
                 # Some descs are just "Call" or purely descriptive?
                 # Using the codes is safer.
                 if code in option_action_codes:
                    options_ledger[clean_desc].append((code, amount, date_str))
        except ValueError:
            continue

    # Assignments Cache
    # Key: (Symbol, Strike, Type) -> List of {date_obj, premium, used_bool, desc}
    assignments_cache = defaultdict(list)
    
    for desc, transactions in options_ledger.items():
        codes = [t[0] for t in transactions]
        net_cash = sum(t[1] for t in transactions)
        is_assigned = 'OASGN' in codes
        
        if is_assigned:
            sym, _, o_type, strike = parse_option_desc(desc)
            if sym:
                # Find the assignment date (max date of transactions usually)
                dates = []
                for t in transactions:
                    try:
                        dates.append(datetime.strptime(t[2], "%m/%d/%Y"))
                    except: pass
                last_date = max(dates) if dates else datetime.min
                
                assignments_cache[(sym, strike, o_type)].append({
                    'date': last_date,
                    'premium': net_cash,
                    'used': False,
                    'desc': desc
                })

    # Pass 2: Process All Transactions sequentially for Income & Stock Logic
    # We re-iterate rows to maintain time-order for stocks
    
    for row in rows:
            try:
                code = row.get('Trans Code')
                if not code: continue

                amount = parse_amount(row.get('Amount'))
                desc = row.get('Description') or ''
                date_str = row.get('Activity Date')
                
                # Basic Income
                quarter = get_quarter(date_str)
                if code in interest_codes:
                    quarterly_data[quarter]['Interest'] += amount
                elif code in dividend_codes:
                    quarterly_data[quarter]['Dividends'] += amount
                elif code == slip_code:
                    quarterly_data[quarter]['StockLending'] += amount
                elif code in transfer_codes:
                    quarterly_data[quarter]['Transfers'] += amount
                
                # Check option income realization (closings)
                # We already aggregated options in Pass 1. 
                # But we need to add Realized Gains to the quarter buckets.
                # Since options_ledger groups by contract, we can't easily do it row-by-row here without duplicating.
                # Let's Skip options here and do them in a batch at the end (like before),
                # EXCEPT we need to respect the 'used' status for assignments.
                
                # Stock Handling (Buy/Sell)
                if code in stock_action_codes:
                     qty = float(row.get('Quantity') or 0)
                     price = float(row.get('Price').replace('$','').replace(',','') or 0)
                     symbol = row.get('Instrument')
                     
                     simple_desc = desc.split('\n')[0].strip()
                     
                     # Adjustment Logic for Assigned Options
                     is_option_assigned_transaction = "Option Assigned" in desc
                     adjustment_amount = 0.0
                     
                     if is_option_assigned_transaction:
                         # Try to find matching assignment
                         # Buy -> Put Assignment (We were put the stock)
                         # Sell -> Call Assignment (We had called away the stock)
                         
                         match_type = 'Put' if code == 'Buy' else 'Call'
                         
                         row_date = datetime.strptime(date_str, "%m/%d/%Y")
                         
                         # Robinhood CSVs for assigned options often have the strike price in the 'Price' column.
                         # We need to use this 'price' as the strike for matching.
                         candidates = assignments_cache.get((symbol, price, match_type), [])
                         
                         # Find closest candidate that hasn't been used
                         best_match = None
                         min_diff = 999
                         
                         for cand in candidates:
                             if cand['used']: continue
                             diff = abs((cand['date'] - row_date).days)
                             if diff < 5: # Within 5 days
                                 if diff < min_diff:
                                     min_diff = diff
                                     best_match = cand
                        
                         if best_match:
                             adjustment_amount = best_match['premium']
                             best_match['used'] = True
                             # Log it?
                             # print(f"DEBUG: Matched {desc} to {best_match['desc']} premium {adjustment_amount}")

                     if code == 'Buy':
                         # If Put Assigned: Cost Basis = BuyPrice - Premium(NetCash which is >0 usually)
                         # Note: NetCash for writing an option is Positive.
                         # Reduced Basis = Cost (Outflow) - Premium (Inflow).
                         # Here 'price' is the Strike.
                         # Total Cost for this Lot = (Qty * Price) - Adjustment
                         
                         # USE EXACT AMOUNT FROM CSV IF AVAILABLE TO CATCH FEES
                         # Start with explicit outflow from CSV (negative value)
                         # Cost is positive magnitude of outflow.
                         base_cost = abs(amount) if amount != 0 else (qty * price)
                         
                         total_lot_cost = base_cost - adjustment_amount
                         effective_price_per_share = total_lot_cost / qty if qty else 0
                         
                         stock_inventory[simple_desc].append({
                             'date': date_str,
                             'qty': qty,
                             'price': effective_price_per_share,
                             'orig_price': price,
                             'is_assigned': is_option_assigned_transaction,
                             'adjustment': adjustment_amount
                         })
                         
                     elif code == 'REC':
                         # Receipt of stock (likely Spin-off, Gift, or Promo)
                         # Cost basis is unknown or zero in the CSV usually.
                         # Treat as acquisition with 0 basis for now (conservative for tax: 100% gain).
                         # Amount is usually empty or 0.
                         
                         stock_inventory[simple_desc].append({
                             'date': date_str,
                             'qty': qty,
                             'price': 0.0,
                             'orig_price': 0.0,
                             'is_assigned': False,
                             'adjustment': 0.0,
                             'source': 'REC'
                         })

                     elif code == 'Sell':
                         # If Call Assigned: Proceeds = SellPrice + Premium
                         # Total Proceeds = (Qty * Price) + Adjustment
                         
                         has_rec_basis = False # Reset flag for this transaction

                         # USE EXACT AMOUNT FROM CSV IF AVAILABLE TO CATCH FEES
                         base_proceeds = amount if amount != 0 else (qty * price)
                         gross_proceeds = base_proceeds + adjustment_amount
                         
                         # FIFO Logic
                         remaining_to_sell = qty
                         total_cost_basis = 0.0
                         
                         inventory = stock_inventory[simple_desc]
                         
                         while remaining_to_sell > 0.00000001:
                            if not inventory:
                                break
                            item = inventory[0]
                            available = item['qty']
                            
                            if available > remaining_to_sell:
                                used_qty = remaining_to_sell
                                cost_chunk = used_qty * item['price']
                                total_cost_basis += cost_chunk
                                if item.get('source') == 'REC': has_rec_basis = True
                                item['qty'] -= used_qty
                                remaining_to_sell = 0
                            else:
                                used_qty = available
                                cost_chunk = used_qty * item['price']
                                total_cost_basis += cost_chunk
                                if item.get('source') == 'REC': has_rec_basis = True
                                remaining_to_sell -= used_qty
                                inventory.pop(0)
                         
                         gain = gross_proceeds - total_cost_basis
                         quarterly_data[quarter]['CapitalGains'] += gain
                         quarterly_data[quarter]['StockGains'] += gain
                         
                         note = ""
                         if adjustment_amount != 0:
                             note += f" (Incl. Option Premium ${adjustment_amount:,.2f})"
                         if 'has_rec_basis' in locals() and has_rec_basis:
                             note += " (Includes lots with 0/Unknown Basis from 'REC')"
                        
                         stock_details.append(f"[STOCK SALE {date_str}] {simple_desc}: Sold {qty} @ ${price:.2f} | Gain: ${gain:,.2f} (Proceeds ${gross_proceeds:,.2f} - Cost ${total_cost_basis:,.2f}){note}")

            except ValueError:
                continue
    
    # Process Options Ledger for Closings (Pass 3 essentially) of NON-ASSIGNED or Unused Assignments?
    # Actually, assigned options used for Basis Adjustment should NOT be realized as Capital Gains here.
    # They are effectively realized via the stock sale.
    # BUT, what about options that were closed (BTC/STC) and thus realized? The code below handles that.
    # The only overlap is OASGN.
    # We need to skip OASGN if it was 'used'.

    # Process Options Ledger to categorize Gains/Basis Adjustments
    # For Quarterly Realization, we need the CLOSE date of the position.
    
    # Adjustments don't hit the quarterly income statement, but we can track them.
    assigned_put_premiums = 0.0
    assigned_call_premiums = 0.0
    


    for desc, transactions in options_ledger.items():
        # transactions list: (Code, Amount, DateStr)
        codes = [t[0] for t in transactions]
        net_cash = sum(t[1] for t in transactions)
        
        is_assigned = 'OASGN' in codes
        
        if is_assigned:
            # Check if this assignment was used in stock adjustment
            # We need to find if this specific option series was marked used in cache.
            # Cache key: (Sym, type, strike). 
            # This is imprecise if there are duplicates.
            # But we can try to infer.
            sym, _, o_type, match_strike = parse_option_desc(desc)
            if sym:
                candidates = assignments_cache.get((sym, match_strike, o_type), [])
                # If ANY candidate is used, we assume it's this one (simplification).
                # Ideally we link exact instances.
                # If candidates have 'used' true, we skip printing "Reduces Stock Basis" here?
                if any(c['used'] for c in candidates):
                    # It's been applied. Do not list in Adjustments or Details as a separate item?
                    # Or list it as [ASSIGNED/APPLIED]
                    display_this = True
                    note = f"[ASSIGNED/APPLIED] {desc}: Premium ${net_cash:,.2f} (Included in Stock Basis/Proceeds)"
                    # Don't add to separate adjustment counters if applied
                    # But we want to see it.
                else:
                    # Not applied (maybe stock not sold yet, or not bought yet?)
                    if 'Put' in desc:
                        assigned_put_premiums += net_cash
                        details.append(f"[ASSIGNED PUT] {desc}: ${net_cash:,.2f} (Reduces Stock Basis - Future/Unmatched)")
                    elif 'Call' in desc:
                        assigned_call_premiums += net_cash
                        details.append(f"[ASSIGNED CALL] {desc}: ${net_cash:,.2f} (Increases Sale Proceeds - Unmatched)")
            else:
                # Fallback
                 if 'Put' in desc:
                     assigned_put_premiums += net_cash
                     details.append(f"[ASSIGNED PUT] {desc}: ${net_cash:,.2f}")
                 else:
                     assigned_call_premiums += net_cash
                     details.append(f"[ASSIGNED CALL] {desc}: ${net_cash:,.2f}")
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
    
    sorted_quarters = sorted(quarterly_data.keys())
    
    grand_int = 0
    grand_div = 0
    grand_cg = 0
    
    target_year_str = str(target_year) if target_year else None
    
    for q in sorted_quarters:
        if target_year_str and not q.startswith(target_year_str):
            continue
            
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
    print(f"{'TOTAL (' + (str(target_year) if target_year else 'YTD') + ')':<25} | ${grand_int:11,.2f} | ${grand_div:11,.2f} | ${grand_cg:13,.2f} | ${grand_total:11,.2f}")
    print("="*80)
    
    print("\nADJUSTMENTS (Deferred Assignments - Not in totals above):")
    print(f"Assigned Call Premiums (Add to Proceeds):   ${assigned_call_premiums:,.2f}")
    print(f"Assigned Put Premiums (Reduce Cost Basis):  ${assigned_put_premiums:,.2f}")

    print(f"\nSTOCK SALES ({target_year if target_year else 'ALL'}):")
    for d in stock_details:
        # Format: "[STOCK SALE MM/DD/YYYY] ..."
        try:
            # Extract date between first space and first ]
            # "[STOCK SALE 12/20/2024] ..."
            prefix = d.split(']')[0]
            date_part = prefix.split(' ')[-1]
            dt = datetime.strptime(date_part, "%m/%d/%Y")
            
            if target_year and dt.year != target_year:
                continue
                
            print(d)
        except:
            # Fallback if parse fails
            print(d)

    print(f"\nDETAILS BY OPTION CONTRACT ({target_year if target_year else 'ALL'}):")
    
    future_impact_items = []

    for desc, transactions in options_ledger.items():
        codes = [t[0] for t in transactions]
        net_cash = sum(t[1] for t in transactions)
        
        dates = []
        for t in transactions:
            try:
                dates.append(datetime.strptime(t[2], "%m/%d/%Y"))
            except:
                pass
        
        if not dates: continue
        min_date = min(dates)
        max_date = max(dates)
        
        is_assigned = 'OASGN' in codes
        closing_events = [t for t in transactions if t[0] in {'BTC', 'STC', 'OEXP'}]
        
        display_this = False
        note = ""
        
        if is_assigned:
            assign_year = max_date.year
            if target_year and assign_year != target_year:
                display_this = False
            else:
                display_this = True
                type_str = "PUT" if 'Put' in desc else "CALL"
                effect = "Reduces Stock Basis" if 'Put' in desc else "Increases Sale Proceeds"
                note = f"[ASSIGNED {type_str}] {desc}: ${net_cash:,.2f} ({effect})"

        elif closing_events:
            close_date = max([datetime.strptime(t[2], "%m/%d/%Y") for t in closing_events])
            close_year = close_date.year
            
            if target_year:
                if close_year == target_year:
                    q_key = get_quarter(close_date.strftime("%m/%d/%Y"))
                    note = f"[CLOSED {q_key}] {desc}: ${net_cash:,.2f}"
                    display_this = True
                elif close_year > target_year and min_date.year <= target_year:
                    future_impact_items.append(f"[CARRYOVER to {close_year}] {desc}: ${net_cash:,.2f} (Realized in {close_year})")
                    display_this = False
            else:
                q_key = get_quarter(close_date.strftime("%m/%d/%Y"))
                note = f"[CLOSED {q_key}] {desc}: ${net_cash:,.2f}"
                display_this = True
                
        else:
            if target_year:
                if min_date.year <= target_year:
                    note = f"[OPEN POSITION] {desc}: ${net_cash:,.2f} (Unrealized Cash)"
                    display_this = True
            else:
                note = f"[OPEN POSITION] {desc}: ${net_cash:,.2f} (Unrealized Cash)"
                display_this = True
        
        if display_this:
            print(note)
            
    if future_impact_items:
        print(f"\n--- ITEMS AFFECTING FUTURE TAX YEARS (Start in {target_year}, Realized later) ---")
        for item in future_impact_items:
            print(item)

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description='Analyze Robinhood Tax Data')
    parser.add_argument('--year', type=int, default=2025, help='Tax Year to analyze (default: 2025)')
    args = parser.parse_args()

    csv_files = glob.glob('/home/nat/code/robinhood/*.csv')
    analyze_taxes(csv_files, target_year=args.year)
