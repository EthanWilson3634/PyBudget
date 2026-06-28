import pandas as pd
import tkinter as tk
from tkinterdnd2 import TkinterDnD, DND_FILES
from CATEGORY_GROUPS import CATEGORY_GROUPS

# ======================================================
# Bank Parsers
# ======================================================

def parse_sofi_csv(path):
    df = pd.read_csv(path)
    return [
        {
            "date": row["Date"],
            "description": row["Description"],
            "amount": float(row["Amount"]),
            "source": "sofi",
            "account": "SoFi",
            "raw_category": row["Type"]
        }
        for _, row in df.iterrows()
    ]


def parse_amex_csv(path):
    df = pd.read_csv(path)
    return [
        {
            "date": row["Date"],
            "description": row["Description"],
            "amount": float(row["Amount"]),
            "source": "amex",
            "account": f"Amex {row['Account #']}",
            "raw_category": None
        }
        for _, row in df.iterrows()
    ]


def parse_chase_csv(path):
    df = pd.read_csv(path)
    return [
        {
            "date": row["Post Date"],
            "description": row["Description"],
            "amount": float(row["Amount"]),
            "source": "chase",
            "account": "Chase",
            "raw_category": row["Category"]
        }
        for _, row in df.iterrows()
    ]


def parse_bofa_csv(path):
    df = pd.read_csv(path)
    return [
        {
            "date": row["Posted Date"],
            "description": row["Payee"],
            "amount": float(row["Amount"]),
            "source": "bofa",
            "account": "BoA",
            "raw_category": None
        }
        for _, row in df.iterrows()
    ]


# ======================================================
# Bank Detection
# ======================================================

def detect_bank(df):
    cols = set(df.columns)

    if "Current balance" in cols:
        return "sofi"
    if "Card Member" in cols:
        return "amex"
    if "Post Date" in cols:
        return "chase"
    if "Reference Number" in cols:
        return "bofa"

    raise ValueError("Unknown CSV format")


PARSERS = {
    "sofi": parse_sofi_csv,
    "amex": parse_amex_csv,
    "chase": parse_chase_csv,
    "bofa": parse_bofa_csv
}


def apply_category_groups(df):
    df["category"] = "Uncategorized"

    for category_name, keywords in CATEGORY_GROUPS.items():
        mask = df["description"].str.upper().apply(
            lambda desc: any(keyword.upper() in desc for keyword in keywords)
        )
        df.loc[mask, "category"] = category_name

    return df

# ======================================================
# Multi-file Import Runner
# ======================================================

def run_files(csv_paths):
    all_transactions = []

    for path in csv_paths:
        try:
            df_raw = pd.read_csv(path)
            bank = detect_bank(df_raw)
            transactions = PARSERS[bank](path)
            all_transactions.extend(transactions)
            print(f"✔ Imported {len(transactions)} transactions from {bank.upper()} → {path}")
        except Exception as e:
            print(f"✖ Failed to import {path}: {e}")

    if not all_transactions:
        print("\nNo transactions imported.")
        return None
    
    df = pd.DataFrame(all_transactions)
    df["date"] = pd.to_datetime(df["date"], format="mixed", errors="coerce")
    df["month"] = df["date"].dt.to_period("M")

    # Flip Chase and Bofa amounts
    df.loc[df["source"] == "chase", "amount"] *= -1
    df.loc[df["source"] == "bofa", "amount"] *= -1

    # Remove negative transactions
    df = df[df["amount"] >= 0].copy()

    # --- DEBUG: print all descriptions ---
    # print("\n--- All Transaction Descriptions ---")
    # for idx, desc in enumerate(df["description"], 1):
        # print(f"{idx}: {desc}")

    df = apply_category_groups(df)
    # --- DEBUG: Print only uncategorized transactions ---
    uncategorized = df[df["category"] == "Uncategorized"]

    if not uncategorized.empty:
        print("\n--- Uncategorized Transactions ---")
        for idx, row in enumerate(uncategorized.itertuples(index=False), 1):
            print(f"{idx}: {row.description} (${row.amount:.2f}) [{row.account}]")
    else:
        print("\n✓ All transactions categorized.")
    #__________________________________________________________________________

    total_amount = df["amount"].sum()
    print(f"\n💰 TOTAL AMOUNT: ${total_amount:,.2f}")

    print("\n================ SUMMARY ================")

    print("\n--- Spending by Account ---")
    print(df.groupby("account")["amount"].sum().to_string())

    print("\n--- Custom Category Breakdown ---")
    print(
        df.groupby("category")["amount"]
        .sum()
        .sort_values(ascending=False)
    )

    print("\n========================================\n")

    pivot = df.pivot_table(
        index="month",
        columns="category",
        values="amount",
        aggfunc="sum",
        fill_value=0
    )

    print("\n--- Monthly Category Pivot ---")
    print(pivot.to_string())

    return df


# ======================================================
# Drag & Drop UI
# ======================================================

def launch_drag_and_drop():
    root = TkinterDnD.Tk()
    root.title("pybudget – Retrospective Import")
    root.geometry("520x260")

    label = tk.Label(
        root,
        text="Drag & drop CSV files here\n\n(SoFi, Amex, Chase, BoA)",
        relief="ridge",
        borderwidth=3,
        width=55,
        height=8,
        font=("Segoe UI", 11)
    )
    label.pack(padx=20, pady=40)

    def on_drop(event):
        files = root.tk.splitlist(event.data)
        cleaned = [f.strip("{}") for f in files]

        print("\nDropped files:")
        for f in cleaned:
            print(" ", f)

        run_files(cleaned)

    label.drop_target_register(DND_FILES)
    label.dnd_bind("<<Drop>>", on_drop)

    root.mainloop()


# ======================================================
# Entry Point
# ======================================================

if __name__ == "__main__":
    launch_drag_and_drop()
