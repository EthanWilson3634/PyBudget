import pandas as pd
import tkinter as tk
from tkinter import ttk
from tkinterdnd2 import TkinterDnD, DND_FILES
import sqlite3
import os

from CATEGORY_GROUPS import CATEGORY_GROUPS, OTHER_GROUPS

# ======================================================
# DATABASE
# ======================================================

DB_FILE = "retrospective.db"


def get_connection():
    return sqlite3.connect(DB_FILE)

def init_database():

    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT,
            month TEXT,
            description TEXT,
            amount REAL,
            source TEXT,
            account TEXT,

            category TEXT,
            other_category TEXT,
            memo TEXT,

            UNIQUE(
                date,
                description,
                amount,
                account
            )
        )
    """)

    conn.commit()
    conn.close()

def save_transactions(df):

    conn = get_connection()

    df = df.copy()

    # SQLite does not understand pandas Timestamp objects
    df["date"] = df["date"].dt.strftime("%m/%d/%Y")

    # Period objects also need conversion
    df["month"] = df["month"].astype(str)

    records = df[
        [
            "date",
            "month",
            "description",
            "amount",
            "source",
            "account",
            "category",
            "other_category",
            "memo"
        ]
    ].values.tolist()

    conn.executemany(
        """
        INSERT OR IGNORE INTO transactions
        (
            date,
            month,
            description,
            amount,
            source,
            account,
            category,
            other_category,
            memo
        )
        VALUES (?,?,?,?,?,?,?,?,?)
        """,
        records
    )

    conn.commit()
    conn.close()

def load_transactions():

    conn = get_connection()

    df = pd.read_sql_query(
        """
        SELECT *
        FROM transactions
        """,
        conn
    )

    conn.close()

    if df.empty:
        return None

    df["date"] = pd.to_datetime(df["date"])

    df["month"] = pd.PeriodIndex(
        df["month"],
        freq="M"
    )

    df.reset_index(drop=True, inplace=True)

    return df


# ======================================================
# PARSERS
# ======================================================

def parse_sofi_csv(path):
    df = pd.read_csv(path)

    df["Date"] = pd.to_datetime(
        df["Date"],
        format="%Y-%m-%d",
        errors="coerce"
    ).dt.strftime("%m/%d/%Y")

    return [{
        "date": row["Date"],
        "description": row["Description"],
        "amount": float(row["Amount"]),
        "source": "sofi",
        "account": "SoFi",
        "raw_category": row["Type"]
    } for _, row in df.iterrows()]


def parse_amex_csv(path):
    df = pd.read_csv(path)
    return [{
        "date": row["Date"],
        "description": row["Description"],
        "amount": float(row["Amount"]),
        "source": "amex",
        "account": f"Amex {row['Account #']}",
        "raw_category": None
    } for _, row in df.iterrows()]


def parse_chase_csv(path):
    df = pd.read_csv(path)
    return [{
        "date": row["Post Date"],
        "description": row["Description"],
        "amount": float(row["Amount"]),
        "source": "chase",
        "account": "Chase",
        "raw_category": row["Category"]
    } for _, row in df.iterrows()]


def parse_bofa_csv(path):
    df = pd.read_csv(path)
    return [{
        "date": row["Posted Date"],
        "description": row["Payee"],
        "amount": float(row["Amount"]),
        "source": "bofa",
        "account": "BoA",
        "raw_category": None
    } for _, row in df.iterrows()]


PARSERS = {
    "sofi": parse_sofi_csv,
    "amex": parse_amex_csv,
    "chase": parse_chase_csv,
    "bofa": parse_bofa_csv
}


# ======================================================
# DETECTION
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


# ======================================================
# CATEGORIZATION
# ======================================================

def apply_category_groups(df):
    df["category"] = "Uncategorized"

    # Mark OTHER_GROUPS first
    df["other_category"] = None

    for category_name, keywords in OTHER_GROUPS.items():
        mask = df["description"].str.upper().apply(
            lambda d: any(k.upper() in d for k in keywords)
        )

        df.loc[mask, "other_category"] = category_name
        df.loc[mask, "category"] = "OTHER_GROUPS"

    # Apply normal categories only to non-other transactions
    for category_name, keywords in CATEGORY_GROUPS.items():
        df.loc[
            (df["category"] != "OTHER_GROUPS") &
            df["description"].str.upper().apply(
                lambda d: any(k.upper() in d for k in keywords)
            ),
            "category"
        ] = category_name

    return df


# ======================================================
# PIPELINE
# ======================================================

def run_files(paths):
    all_tx = []

    for path in paths:
        try:
            df_raw = pd.read_csv(path)
            bank = detect_bank(df_raw)
            all_tx.extend(PARSERS[bank](path))
        except Exception as e:
            print(f"Failed {path}: {e}")

    if not all_tx:
        return None

    df = pd.DataFrame(all_tx)

    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df["month"] = df["date"].dt.to_period("M")

    df.loc[df["source"] == "chase", "amount"] *= -1
    df.loc[df["source"] == "bofa", "amount"] *= -1

    df = apply_category_groups(df)

    df.reset_index(drop=True, inplace=True)
    df["id"] = df.index
    df["memo"] = ""  # <--- Initialize an empty memo field for every transaction

    return {
        "df": df,
        "uncategorized": df[df["category"] == "Uncategorized"].sort_values("description"),
        "by_account": df.groupby("account")["amount"].sum(),
        "by_category": df.groupby("category")["amount"].sum().sort_values(ascending=False),
        "monthly_pivot": df.pivot_table(
            index="month",
            columns="category",
            values="amount",
            aggfunc="sum",
            fill_value=0
        )
    }


# ======================================================
# GUI
# ======================================================

def launch_ui():
    root = TkinterDnD.Tk()
    root.title("Retrospective")
    root.geometry("1200x700")

    state = {
        "df": load_transactions(),
        "manual_categories": {},
        "selected_category": None,
        "selected_other_category": None
    }

    main = tk.Frame(root)
    main.pack(fill="both", expand=True)

    left = tk.Frame(main, width=250)
    left.pack(side="left", fill="y")

    right = tk.Frame(main)
    right.pack(side="right", fill="both", expand=True)

    # ======================================================
    # DROP
    # ======================================================

    drop_label = tk.Label(left, text="Drop CSV Files Here", relief="ridge", height=8)
    drop_label.pack(pady=20)

    # ======================================================
    # NOTEBOOK
    # ======================================================

    notebook = ttk.Notebook(right)
    notebook.pack(fill="both", expand=True)

    summary_tab = tk.Frame(notebook)
    uncat_tab = tk.Text(notebook)
    category_tab = tk.Frame(notebook)
    other_tab = tk.Frame(notebook)

    notebook.add(summary_tab, text="Summary")
    notebook.add(uncat_tab, text="Uncategorized")
    notebook.add(category_tab, text="Categories")
    notebook.add(other_tab, text="Other")

    # ======================================================
    # SUMMARY
    # ======================================================

    tk.Label(summary_tab, text="By Account", font=("Segoe UI", 11, "bold")).pack()

    account_tree = ttk.Treeview(summary_tab, columns=("acct", "amt"), show="headings")
    account_tree.heading("acct", text="Account")
    account_tree.heading("amt", text="Total")
    account_tree.pack(fill="both", expand=True)

    details = tk.Text(summary_tab, height=12)
    details.pack(fill="both", expand=True)

    def show(df, title):
        details.delete("1.0", tk.END)
        details.insert(tk.END, f"{title}\n\n")
        for r in df.itertuples():
            details.insert(
                tk.END,
                f"{r.date.date()} | {r.account} | {r.description} | ${r.amount:.2f}\n"
            )

    def on_account(_):
        sel = account_tree.focus()
        if not sel:
            return
        acct = account_tree.item(sel)["values"][0]
        df = state["df"]
        show(df[df["account"] == acct], f"Account: {acct}")

    account_tree.bind("<<TreeviewSelect>>", on_account)

    # ======================================================
    # CATEGORIES (UPGRADED)
    # ======================================================

    top_frame = tk.Frame(category_tab)
    top_frame.pack(fill="x")

    tk.Label(top_frame, text="Filter Month:").pack(side="left")

    month_var = tk.StringVar()
    month_dropdown = ttk.Combobox(top_frame, textvariable=month_var, state="readonly")
    month_dropdown.pack(side="left")

    cat_tree = ttk.Treeview(category_tab, columns=("cat", "amt"), show="headings")
    cat_tree.heading("cat", text="Category")
    cat_tree.heading("amt", text="Total")
    cat_tree.pack(fill="both", expand=True)

    # Dynamic status bar for the entire upper section's combined spending total
    grand_total_label = tk.Label(category_tab, text="Total Budget Spending: $0.00", font=("Segoe UI", 11, "bold"), anchor="e", bg="#e1e1e1", padx=10, pady=4)
    grand_total_label.pack(fill="x", pady=(0, 10))

    # --- Search and Subtotal Bar ---
    search_frame = tk.Frame(category_tab)
    search_frame.pack(fill="x", pady=5)

    tk.Label(search_frame, text="Smart Search:").pack(side="left", padx=5)
    
    search_var = tk.StringVar()
    search_entry = tk.Entry(search_frame, textvariable=search_var, width=30)
    search_entry.pack(side="left", padx=5)

    # Label to dynamically display matching counts and totals
    stats_label = tk.Label(search_frame, text="0 transactions | Total: $0.00", font=("Segoe UI", 10, "bold"))
    stats_label.pack(side="right", padx=10)

    # Core bottom table setup (Added "memo")
    cat_details = ttk.Treeview(category_tab, columns=("date", "account", "desc", "amt", "memo"), show="headings", height=12)
    cat_details.heading("date", text="Date")
    cat_details.heading("account", text="Account")
    cat_details.heading("desc", text="Description")
    cat_details.heading("amt", text="Amount")
    cat_details.heading("memo", text="Memo")  # <--- Heading for the Memo column
    cat_details.pack(fill="both", expand=True)

    def update_categories():
        df = state["df"]
        if df is None:
            return

        selected_month = month_var.get()

        filtered = df.copy()

        # Remove OTHER_GROUPS from Categories view
        filtered = filtered[filtered["category"] != "OTHER_GROUPS"]

        if selected_month and selected_month != "All":
            filtered = filtered[
                filtered["month"].astype(str) == selected_month
            ]

        grouped = (
            filtered.groupby("category")["amount"]
            .sum()
            .sort_values(ascending=False)
        )

        grand_total = grouped.sum()
        grand_total_label.config(
            text=f"Total Budget Spending: ${grand_total:.2f}"
        )

        cat_tree.delete(*cat_tree.get_children())

        for c, v in grouped.items():
            cat_tree.insert(
                "",
                "end",
                values=(c, f"${v:.2f}")
            )

        # restore blue selection
        if state.get("selected_category"):
            for item in cat_tree.get_children():
                if cat_tree.item(item)["values"][0] == state["selected_category"]:
                    cat_tree.selection_set(item)
                    cat_tree.focus(item)
                    break

    def on_category_click(_):

        if state["df"] is None:
            return

        sel = cat_tree.focus()

        # keep current category after refresh/edit
        if sel:
            state["selected_category"] = cat_tree.item(sel)["values"][0]

        if state.get("selected_category") is None:
            cat_details.delete(*cat_details.get_children())
            stats_label.config(text="0 transactions | Total: $0.00")
            return

        cat = state["selected_category"]

        df = state["df"]

        selected_month = month_var.get()
        filtered = df[
            (df["category"] == cat) &
            (df["category"] != "OTHER_GROUPS")
        ]

        if selected_month and selected_month != "All":
            filtered = filtered[filtered["month"].astype(str) == selected_month]

        # --- Smart Search Filtering ---
        keyword = search_var.get().strip().upper()
        if keyword:
            # Match against description OR memo (case-insensitive)
            filtered = filtered[
                filtered["description"].str.upper().str.contains(keyword, na=False) |
                filtered["memo"].str.upper().str.contains(keyword, na=False)
            ]

        # Calculate live subtotals for matched items
        match_count = len(filtered)
        match_total = filtered["amount"].sum()
        stats_label.config(text=f"{match_count} transaction{'s' if match_count != 1 else ''} | Total: ${match_total:.2f}")

        # Clear and rebuild the treeview rows safely
        cat_details.delete(*cat_details.get_children())

        for r in filtered.itertuples():
            cat_details.insert(
                "", 
                "end", 
                iid=str(r.id), 
                values=(r.date.date(), r.account, r.description, f"${r.amount:.2f}", r.memo)
            )

    cat_tree.bind("<<TreeviewSelect>>", on_category_click)

    def on_month_change(_):
        search_var.set("")
        update_categories()

        # refresh current category view instead of clearing it
        on_category_click(None)

    month_dropdown.bind("<<ComboboxSelected>>", on_month_change)

    # ======================================================
    # OTHER TAB
    # ======================================================

    other_top_frame = tk.Frame(other_tab)
    other_top_frame.pack(fill="x")

    tk.Label(other_top_frame, text="Filter Month:").pack(side="left")

    other_month_var = tk.StringVar()
    other_month_dropdown = ttk.Combobox(other_top_frame, textvariable=other_month_var, state="readonly")
    other_month_dropdown.pack(side="left")

    other_tree = ttk.Treeview(other_tab, columns=("cat", "amt"), show="headings")
    other_tree.heading("cat", text="Category")
    other_tree.heading("amt", text="Total")
    other_tree.pack(fill="both", expand=True)

    # Dynamic status bar for the entire upper section's combined spending total
    other_total_label = tk.Label(other_tab, text="Total Budget Spending: $0.00", font=("Segoe UI", 11, "bold"), anchor="e", bg="#e1e1e1", padx=10, pady=4)
    other_total_label.pack(fill="x", pady=(0, 10))

    # --- Search and Subtotal Bar ---
    search_frame = tk.Frame(other_tab)
    search_frame.pack(fill="x", pady=5)

    tk.Label(search_frame, text="Smart Search:").pack(side="left", padx=5)
    
    other_search_var = tk.StringVar()
    search_entry = tk.Entry(search_frame, textvariable=other_search_var, width=30)
    search_entry.pack(side="left", padx=5)

    # Label to dynamically display matching counts and totals
    other_stats_label = tk.Label(search_frame, text="0 transactions | Total: $0.00", font=("Segoe UI", 10, "bold"))
    other_stats_label.pack(side="right", padx=10)

    # Core bottom table setup (Added "memo")
    other_details = ttk.Treeview(other_tab, columns=("date", "account", "desc", "amt", "memo"), show="headings", height=12)
    other_details.heading("date", text="Date")
    other_details.heading("account", text="Account")
    other_details.heading("desc", text="Description")
    other_details.heading("amt", text="Amount")
    other_details.heading("memo", text="Memo")  # <--- Heading for the Memo column
    other_details.pack(fill="both", expand=True)

    def update_other():
        df = state["df"]
        if df is None:
            return

        selected_month = other_month_var.get()

        filtered = df.copy()

        filtered = filtered[
            filtered["other_category"].notna()
        ]

        if selected_month and selected_month != "All":
            filtered = filtered[
                filtered["month"].astype(str) == selected_month
            ]

        grouped = (
            filtered.groupby("other_category")["amount"]
            .sum()
            .sort_values(ascending=False)
        )

        other_total = grouped.sum()
        other_total_label.config(
            text=f"Total Budget Spending: ${other_total:.2f}"
        )

        other_tree.delete(*other_tree.get_children())

        for c, v in grouped.items():
            other_tree.insert(
                "",
                "end",
                values=(c, f"${v:.2f}")
            )

        # restore blue selection
        if state.get("selected_other_category"):
            for item in other_tree.get_children():
                if other_tree.item(item)["values"][0] == state["selected_other_category"]:
                    other_tree.selection_set(item)
                    other_tree.focus(item)
                    break

    def on_other_click(_):

        if state["df"] is None:
            return

        sel = other_tree.focus()

        if sel:
            state["selected_other_category"] = (
                other_tree.item(sel)["values"][0]
            )

        if state.get("selected_other_category") is None:
            return

        cat = state["selected_other_category"]

        df = state["df"]

        filtered = df[
            df["other_category"] == cat
        ]

        selected_month = other_month_var.get()

        if selected_month and selected_month != "All":
            filtered = filtered[
                filtered["month"].astype(str) == selected_month
            ]

        # Smart Search
        keyword = other_search_var.get().strip().upper()

        if keyword:
            filtered = filtered[
                filtered["description"]
                .str.upper()
                .str.contains(keyword, na=False)
                |
                filtered["memo"]
                .str.upper()
                .str.contains(keyword, na=False)
            ]

        count = len(filtered)
        total = filtered["amount"].sum()

        other_stats_label.config(
            text=f"{count} transaction{'s' if count != 1 else ''} | Total: ${total:.2f}"
        )

        other_details.delete(*other_details.get_children())

        for r in filtered.itertuples():
            other_details.insert(
                "",
                "end",
                iid=str(r.id),
                values=(
                    r.date.date(),
                    r.account,
                    r.description,
                    f"${r.amount:.2f}",
                    r.memo
                )
            )

    other_search_var.trace_add(
        "write",
        lambda *args: on_other_click(None)
    )

    other_tree.bind("<<TreeviewSelect>>", on_other_click)

    def on_other_month_change(_):
        other_search_var.set("")
        update_other()

        # refresh current category view instead of clearing
        on_other_click(None)

    other_month_dropdown.bind("<<ComboboxSelected>>", on_other_month_change)


    # ======================================================
    # RENDER
    # ======================================================

    def render(res):
        df = res["df"]

        state["df"] = df

        save_transactions(df)

        search_var.set("")

        account_tree.delete(*account_tree.get_children())
        cat_details.delete(*cat_details.get_children())  # <--- Clear Treeview rows safely
        cat_tree.delete(*cat_tree.get_children())
        details.delete("1.0", tk.END)

        # accounts
        for a, v in res["by_account"].items():
            account_tree.insert("", "end", values=(a, f"${v:.2f}"))

        # month dropdown
        months = ["All"] + sorted(df["month"].astype(str).unique().tolist())
        month_dropdown["values"] = months
        month_dropdown.set("All")
        other_month_dropdown["values"] = months
        other_month_dropdown.set("All")

        # categories initial load
        update_categories()

        update_other()

    # ======================================================
    # DROP
    # ======================================================

    def on_drop(event):
        files = root.tk.splitlist(event.data)
        files = [f.strip("{}") for f in files]

        res = run_files(files)
        if res:
            render(res)

    drop_label.drop_target_register(DND_FILES)
    drop_label.dnd_bind("<<Drop>>", on_drop)

    def on_transaction_double_click(_):
        sel = cat_details.focus()
        if not sel:
            return
        
        tx_id = int(sel)

        df = state["df"]

        tx_row = df[df["id"] == tx_id].iloc[0]
        
        # Create a slightly taller popup window to fit the text box safely
        popup = tk.Toplevel(root)
        popup.title("Edit Transaction Details")
        popup.geometry("380x220")
        popup.transient(root)
        popup.grab_set()
        
        tk.Label(popup, text=f"Editing:\n{tx_row['description']}", font=("Segoe UI", 10, "bold"), justify="center").pack(pady=5)
        
        # --- Category Selection Section ---
        tk.Label(popup, text="Category:").pack()
        categories = sorted(list(CATEGORY_GROUPS.keys()))
        if "Uncategorized" not in categories:
            categories.append("Uncategorized")
            
        new_cat_var = tk.StringVar(value=tx_row["category"])
        cat_dropdown = ttk.Combobox(popup, textvariable=new_cat_var, values=categories, state="readonly")
        cat_dropdown.pack(pady=2)
        
        # --- Memo Entry Section ---
        tk.Label(popup, text="Memo:").pack(pady=(5, 0))
        memo_var = tk.StringVar(value=tx_row["memo"])
        memo_entry = tk.Entry(popup, textvariable=memo_var, width=40)
        memo_entry.pack(pady=2)
        memo_entry.focus_set() # Puts the cursor in the memo box automatically for fast typing
        
        def save_change():
            new_cat = new_cat_var.get()
            new_memo = memo_var.get()

            # Update dataframe immediately
            state["df"].loc[
                state["df"]["id"] == tx_id,
                "category"
            ] = new_cat

            state["df"].loc[
                state["df"]["id"] == tx_id,
                "memo"
            ] = new_memo

            # Save to database
            save_changes(tx_id)

            popup.destroy()

            # Refresh everything immediately
            update_categories()
            update_other()

            # Rebuild the visible transaction lists
            cat_details.delete(*cat_details.get_children())
            other_details.delete(*other_details.get_children())

            on_category_click(None)
            on_other_click(None)
            
        tk.Button(popup, text="Save", command=save_change, width=10).pack(pady=10)

    # Bind the double-click event to the transaction details table
    cat_details.bind("<Double-1>", on_transaction_double_click)

    # Trigger filter calculation instantly whenever the user types in the search box
    search_var.trace_add("write", lambda *args: on_category_click(None))

    def on_other_double_click(_):
        sel = other_details.focus()

        if not sel:
            return

        tx_id = int(sel)

        df = state["df"]

        tx_row = df[df["id"] == tx_id].iloc[0]

        popup = tk.Toplevel(root)
        popup.title("Edit Other Transaction")
        popup.geometry("380x220")
        popup.transient(root)
        popup.grab_set()

        tk.Label(
            popup,
            text=f"Editing:\n{tx_row['description']}",
            font=("Segoe UI",10,"bold"),
            justify="center"
        ).pack(pady=5)


        tk.Label(
            popup,
            text="Other Category:"
        ).pack()

        categories = sorted(list(OTHER_GROUPS.keys()))

        new_cat_var = tk.StringVar(
            value=tx_row["other_category"]
        )

        cat_dropdown = ttk.Combobox(
            popup,
            textvariable=new_cat_var,
            values=categories,
            state="readonly"
        )

        cat_dropdown.pack(pady=2)


        tk.Label(
            popup,
            text="Memo:"
        ).pack(pady=(5,0))


        memo_var = tk.StringVar(
            value=tx_row["memo"]
        )

        memo_entry = tk.Entry(
            popup,
            textvariable=memo_var,
            width=40
        )

        memo_entry.pack(pady=2)
        memo_entry.focus_set()


        def save_change():

            new_other = new_cat_var.get()
            new_memo = memo_var.get()

            # Update dataframe immediately
            state["df"].loc[
                state["df"]["id"] == tx_id,
                "other_category"
            ] = new_other

            state["df"].loc[
                state["df"]["id"] == tx_id,
                "memo"
            ] = new_memo

            # Save to database
            save_changes(tx_id)

            popup.destroy()

            # Refresh everything immediately
            update_other()
            update_categories()

            # Rebuild the visible transaction lists
            other_details.delete(*other_details.get_children())
            cat_details.delete(*cat_details.get_children())

            on_other_click(None)
            on_category_click(None)


        tk.Button(
            popup,
            text="Save",
            command=save_change,
            width=10
        ).pack(pady=10)

    other_details.bind(
        "<Double-1>",
        on_other_double_click
    )

    if state["df"] is not None:
        render({
            "df": state["df"],
            "by_account": state["df"].groupby("account")["amount"].sum(),
            "uncategorized": state["df"][state["df"]["category"]=="Uncategorized"],
        })

    def save_changes(tx_id):

        conn = get_connection()
        cur = conn.cursor()

        row = state["df"][
            state["df"]["id"] == tx_id
        ].iloc[0]

        cur.execute(
            """
            UPDATE transactions
            SET
                category=?,
                other_category=?,
                memo=?
            WHERE id=?
            """,
            (
                row["category"],
                row["other_category"],
                row["memo"],
                tx_id
            )
        )

        conn.commit()
        conn.close()

    # root.mainloop() MUST always be the last line in launch_ui() because blocking
    root.mainloop()


# ======================================================
# ENTRY
# ======================================================

if __name__ == "__main__":
    init_database()
    launch_ui()