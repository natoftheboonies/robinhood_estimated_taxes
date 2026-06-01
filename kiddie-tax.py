import os
import json

# --- CACHE SETUP ---
CACHE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "kiddie-tax-cache.json")

# --- TAX LIMITS CONFIGURATION ---
TAX_LIMITS = {
    2024: {
        "MAX_STD_DEDUCTION": 14600,
        "MIN_STD_DEDUCTION": 1300,
        "EARNED_INCOME_ADD_ON": 450,
        "KIDDIE_STEP": 1300,
        "PARENT_ORD_RATE": 0.35,
        "PARENT_QUAL_RATE": 0.238,
        "CHILD_ORD_RATE": 0.10,
    },
    2025: {
        "MAX_STD_DEDUCTION": 15100,
        "MIN_STD_DEDUCTION": 1350,
        "EARNED_INCOME_ADD_ON": 450,
        "KIDDIE_STEP": 1350,
        "PARENT_ORD_RATE": 0.35,
        "PARENT_QUAL_RATE": 0.238,
        "CHILD_ORD_RATE": 0.10,
    },
    2026: {
        "MAX_STD_DEDUCTION": 16100,
        "MIN_STD_DEDUCTION": 1350,
        "EARNED_INCOME_ADD_ON": 450,
        "KIDDIE_STEP": 1350,
        "PARENT_ORD_RATE": 0.35,
        "PARENT_QUAL_RATE": 0.238,
        "CHILD_ORD_RATE": 0.10,
    }
}

# --- DEFAULT INPUTS (Historical/Current baseline fallback) ---
DEFAULT_INPUTS = {
    "w2_income": 2487.0,
    "se_income": 0.0,
    "taxable_interest": 179.0,
    "ordinary_dividends": 289.0,
    "qualified_dividends": 289.0,
    "st_cap_gain": 2461.0,
    "lt_cap_gain": 0.0
}

def load_cache():
    if os.path.exists(CACHE_FILE):
        try:
            with open(CACHE_FILE, "r") as f:
                data = json.load(f)
                year = data.get("year", 2026)
                inputs = data.get("inputs", {})
                
                # Merge cache with defaults to ensure all keys exist
                merged_inputs = DEFAULT_INPUTS.copy()
                for k, v in inputs.items():
                    if k in merged_inputs:
                        merged_inputs[k] = float(v)
                return year, merged_inputs
        except Exception as e:
            print(f"Note: Could not read cache ({e}). Using standard defaults.")
    return 2026, DEFAULT_INPUTS.copy()

def save_cache(year, inputs):
    try:
        with open(CACHE_FILE, "w") as f:
            json.dump({"year": year, "inputs": inputs}, f, indent=4)
    except Exception as e:
        print(f"Warning: Could not save values to cache ({e}).")

def prompt_year(default_year=2026):
    while True:
        user_input = input(f"Select Tax Year (2024, 2025, 2026) [{default_year}]: ").strip()
        if not user_input:
            return default_year
        try:
            year = int(user_input)
            if year in TAX_LIMITS:
                return year
            else:
                print(f"Supported years are: {', '.join(map(str, TAX_LIMITS.keys()))}. Please try again.")
        except ValueError:
            print("Please enter a valid integer year.")

def prompt_float(prompt_text, default_val):
    while True:
        user_input = input(f"{prompt_text} [${default_val:,.2f}]: ").strip()
        if not user_input:
            return default_val
        try:
            # Clean up the input string (remove $ and commas)
            cleaned = user_input.replace("$", "").replace(",", "")
            return float(cleaned)
        except ValueError:
            print("Invalid input. Please enter a valid number (e.g. 1250 or 1,250.50).")

def calculate_taxes(year, inputs):
    # Retrieve constants for the selected tax year
    limits = TAX_LIMITS[year]
    max_std_deduct = limits["MAX_STD_DEDUCTION"]
    min_std_deduct = limits["MIN_STD_DEDUCTION"]
    earned_add_on = limits["EARNED_INCOME_ADD_ON"]
    kiddie_step = limits["KIDDIE_STEP"]
    parent_ord_rate = limits["PARENT_ORD_RATE"]
    parent_qual_rate = limits["PARENT_QUAL_RATE"]
    child_ord_rate = limits["CHILD_ORD_RATE"]

    # Extract inputs
    w2_income = inputs["w2_income"]
    se_income = inputs["se_income"]
    taxable_interest = inputs["taxable_interest"]
    ordinary_dividends = inputs["ordinary_dividends"]
    qualified_dividends = inputs["qualified_dividends"]
    st_cap_gain = inputs["st_cap_gain"]
    lt_cap_gain = inputs["lt_cap_gain"]

    # 1. Self-Employment Tax & Deduction
    se_tax = (se_income * 0.9235) * 0.153
    deductible_se_tax = se_tax / 2
    
    # 2. Capital Gains
    net_cap_gain = st_cap_gain + lt_cap_gain
    allowed_cap_gain_or_loss = max(-3000, net_cap_gain)
    taxable_lt_cap_gain = min(max(0, net_cap_gain), max(0, lt_cap_gain)) if net_cap_gain > 0 else 0
    
    # 3. Income
    total_unearned = taxable_interest + ordinary_dividends + allowed_cap_gain_or_loss
    unearned_qual = qualified_dividends + taxable_lt_cap_gain
    unearned_ord = total_unearned - unearned_qual
    
    total_earned = w2_income + se_income
    total_gross = total_earned + total_unearned
    agi = total_gross - deductible_se_tax
    
    # Standard Deduction & QBI
    std_deduction = min(max_std_deduct, max(min_std_deduct, total_earned - deductible_se_tax + earned_add_on))
    qbi_deduction = max(0, (se_income - deductible_se_tax) * 0.20)
    
    taxable_income = max(0, agi - std_deduction - qbi_deduction)
    
    # 4. Kiddie Tax: Net Unearned Income (Form 8615)
    nui = max(0, total_unearned - (kiddie_step * 2))
    nui = min(nui, taxable_income)
    
    ord_ratio = unearned_ord / total_unearned if total_unearned > 0 else 0
    qual_ratio = unearned_qual / total_unearned if total_unearned > 0 else 0
    nui_ord = nui * ord_ratio
    nui_qual = nui * qual_ratio
    
    # 5. Amount taxed at CHILD'S Rate
    child_rate_base = taxable_income - nui
    child_qual = min(unearned_qual - nui_qual, child_rate_base)
    child_ord = child_rate_base - child_qual
    
    # 6. Final Tax
    tax_at_parent_rate = (nui_ord * parent_ord_rate) + (nui_qual * parent_qual_rate)
    tax_at_child_rate = (child_ord * child_ord_rate)
    income_tax = tax_at_parent_rate + tax_at_child_rate
    grand_total = income_tax + se_tax
    
    print(f"\n==========================================")
    print(f"      TAX CALCULATION RESULTS ({year})    ")
    print(f"==========================================")
    print(f"AGI: ${agi:,.2f}")
    print(f"Standard Deduction: ${std_deduction:,.2f}")
    if qbi_deduction > 0:
        print(f"QBI Deduction: ${qbi_deduction:,.2f}")
    print(f"Total Taxable Income: ${taxable_income:,.2f}")
    
    print(f"\n--- PARENT RATE PORTION (Kiddie Tax) ---")
    print(f"Ordinary ({parent_ord_rate*100:.1f}%): ${nui_ord:,.2f} -> Tax: ${nui_ord * parent_ord_rate:,.2f}")
    print(f"Qualified ({parent_qual_rate*100:.1f}%): ${nui_qual:,.2f} -> Tax: ${nui_qual * parent_qual_rate:,.2f}")
    
    print(f"\n--- CHILD RATE PORTION (10%) ---")
    print(f"Ordinary (10.0%): ${child_ord:,.2f} -> Tax: ${child_ord * child_ord_rate:,.2f}")
    print(f"Qualified (0.0%): ${child_qual:,.2f} -> Tax: $0.00")
    
    print(f"\n--- TOTAL ESTIMATED TAX ---")
    print(f"Income Tax: ${income_tax:,.2f}")
    print(f"Self-Employment Tax: ${se_tax:,.2f}")
    print(f"GRAND TOTAL: ${grand_total:,.2f}")
    print(f"==========================================\n")

def main():
    print("Welcome to the Kiddie Tax Estimator Tool!")
    print("Press Enter at any prompt to use the default/current value.\n")
    
    # Load cache (if any)
    cached_year, cached_inputs = load_cache()
    
    year = prompt_year(cached_year)
    
    inputs = {}
    inputs["w2_income"] = prompt_float("W-2 Earned Income", cached_inputs["w2_income"])
    inputs["se_income"] = prompt_float("Self-Employment Income", cached_inputs["se_income"])
    inputs["taxable_interest"] = prompt_float("Taxable Interest", cached_inputs["taxable_interest"])
    inputs["ordinary_dividends"] = prompt_float("Ordinary Dividends", cached_inputs["ordinary_dividends"])
    inputs["qualified_dividends"] = prompt_float("Qualified Dividends", cached_inputs["qualified_dividends"])
    inputs["st_cap_gain"] = prompt_float("Short-Term Capital Gains", cached_inputs["st_cap_gain"])
    inputs["lt_cap_gain"] = prompt_float("Long-Term Capital Gains", cached_inputs["lt_cap_gain"])
    
    # Save the new values back to the cache
    save_cache(year, inputs)
    
    calculate_taxes(year, inputs)

if __name__ == "__main__":
    main()