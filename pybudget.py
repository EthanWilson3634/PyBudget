import tkinter as tk
from tkinter import ttk, messagebox
import sqlite3
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

DB_NAME = "budget.db"

def init_db():
    conn = sqlite3.connect(DB_NAME)
    cursor = conn.cursor()
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS entries (
        id INTEGER PRIMARY KEY,
        amount REAL NOT NULL,
        category TEXT NOT NULL,
        type TEXT NOT NULL CHECK(type IN ('Income', 'Expense'))
    )""")
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS goals (
        id INTEGER PRIMARY KEY,
        name TEXT NOT NULL,
        type TEXT NOT NULL CHECK(type IN ('Monthly', 'Sink')),
        target_amount REAL NOT NULL DEFAULT 0,
        current_amount REAL NOT NULL DEFAULT 0,
        monthly_contribution REAL DEFAULT 0
    )
    """)
    conn.commit()
    conn.close()

class BudgetApp:
    def __init__(self, root):
        self.root = root
        ttk.Label(self.root, text="💰 PyBudget", font=("Arial", 24, "bold")).pack(pady=5)

        self.tabs = ttk.Notebook(self.root)
        self.tabs.pack(fill="both", expand=True, padx=15, pady=10)

        self.main_frame = ttk.Frame(self.tabs, style="Dark.TFrame")
        self.chart_tab = ttk.Frame(self.tabs, style="Dark.TFrame")
        self.goals_tab = ttk.Frame(self.tabs, style="Dark.TFrame")

        self.tabs.add(self.main_frame, text="Overview")
        self.tabs.add(self.chart_tab, text="Spending Chart")
        self.tabs.add(self.goals_tab, text="Goals")

        self.root.geometry("900x700")
        self.root.configure(bg="#1e1e1e")

        self.amount_var = tk.StringVar()
        self.category_var = tk.StringVar()
        self.type_var = tk.StringVar(value="Expense")
        self.summary_var = tk.StringVar()
        self.selected_entry_id = None

        self.goal_name_var = tk.StringVar()
        self.goal_type_var = tk.StringVar(value="Monthly")
        self.goal_target_var = tk.StringVar()
        self.goal_contribution_var = tk.StringVar()

        self.build_ui()
        self.build_goals_ui()
        self.refresh()

    def build_ui(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("Dark.TFrame", background="#1e1e1e")
        style.configure("TLabel", background="#1e1e1e", foreground="white")
        style.configure("TEntry", fieldbackground="#2a2a2a", background="#2a2a2a", foreground="white")
        style.configure("TRadiobutton", background="#1e1e1e", foreground="white")
        style.configure("TButton", background="#444", foreground="white", borderwidth=0)
        style.configure("TProgressbar", background="#5c7cfa", troughcolor="#2a2a2a", thickness=20)
        style.map("TButton", background=[("active", "#666")])
        style.configure("Treeview", background="#2e2e2e", foreground="white",
                        fieldbackground="#2e2e2e", rowheight=28, font=("Arial", 10))
        style.configure("Treeview.Heading", font=('Arial', 11, 'bold'),
                        background="#3a3a3a", foreground="white")
        style.map("Treeview", background=[('selected', '#5c7cfa')])

        ttk.Label(self.main_frame, text="💰 PyBudget", font=("Arial", 24, "bold")).pack(pady=10)

        form = ttk.Frame(self.main_frame, style="Dark.TFrame")
        form.pack(pady=5)
        for i, label in enumerate(["Amount ($)", "Category", "Type"]):
            ttk.Label(form, text=label).grid(row=0, column=i, padx=8)
        ttk.Entry(form, textvariable=self.amount_var, width=15).grid(row=1, column=0, padx=5)
        ttk.Entry(form, textvariable=self.category_var, width=18).grid(row=1, column=1, padx=5)
        type_frame = ttk.Frame(form, style="Dark.TFrame")
        type_frame.grid(row=1, column=2)
        ttk.Radiobutton(type_frame, text="Income", variable=self.type_var, value="Income", style="TRadiobutton").pack(side="left")
        ttk.Radiobutton(type_frame, text="Expense", variable=self.type_var, value="Expense", style="TRadiobutton").pack(side="left")

        btns = ttk.Frame(self.main_frame, style="Dark.TFrame")
        btns.pack(pady=5)
        ttk.Button(btns, text="➕ Add / Update", command=self.add_or_update).grid(row=0, column=0, padx=2, pady=2, ipadx=8, ipady=4)
        ttk.Button(btns, text="❌ Delete Selected", command=self.delete_selected).grid(row=0, column=1, padx=2, pady=2, ipadx=8, ipady=4)

        self.summary_label = ttk.Label(self.main_frame, textvariable=self.summary_var,
                                       font=("Arial", 12, "bold"),
                                       background="#2a2a2a",
                                       foreground="white",
                                       anchor="center")
        self.summary_label.pack(fill="x", padx=20, pady=8)

        self.tree = ttk.Treeview(self.main_frame, columns=("ID", "Amount", "Category", "Type"), show="headings")
        for col in self.tree["columns"]:
            self.tree.heading(col, text=col)
            self.tree.column(col, anchor="center", width=180 if col == "Category" else 120)
        self.tree.bind("<<TreeviewSelect>>", self.on_select)
        self.tree.pack(fill="both", expand=True, padx=20, pady=10)

        self.chart_frame = ttk.Frame(self.chart_tab, style="Dark.TFrame")
        self.chart_frame.pack(fill="both", expand=True, padx=0, pady=0)

    def build_goals_ui(self):
        ttk.Label(self.goals_tab, text="🎯 Goals", font=("Arial", 18, "bold")).pack(pady=10)

        form = ttk.Frame(self.goals_tab, style="Dark.TFrame")
        form.pack(pady=5)

        ttk.Label(form, text="Name:").grid(row=0, column=0, padx=5)
        ttk.Entry(form, textvariable=self.goal_name_var, width=20).grid(row=0, column=1, padx=5)
        ttk.Label(form, text="Type:").grid(row=0, column=2, padx=5)
        ttk.OptionMenu(form, self.goal_type_var, "Monthly", "Monthly", "Sink").grid(row=0, column=3, padx=5)

        ttk.Label(form, text="Target ($):").grid(row=1, column=0, padx=5)
        ttk.Entry(form, textvariable=self.goal_target_var, width=15).grid(row=1, column=1, padx=5)
        ttk.Label(form, text="Monthly Contribution ($):").grid(row=1, column=2, padx=5)
        ttk.Entry(form, textvariable=self.goal_contribution_var, width=15).grid(row=1, column=3, padx=5)

        ttk.Button(form, text="➕ Add Goal", command=self.add_goal).grid(row=2, column=0, columnspan=4, pady=10)

        # Add Progress column
        self.goals_tree = ttk.Treeview(
            self.goals_tab,
            columns=("Name", "Type", "Target", "Current", "Monthly", "Progress"),
            show="headings"
        )
        for col in self.goals_tree["columns"]:
            self.goals_tree.heading(col, text=col)
            self.goals_tree.column(col, anchor="center", width=130 if col == "Progress" else 120)

        self.goals_tree.pack(fill="both", expand=True, padx=20, pady=10)

        self.progress_frame = ttk.Frame(self.goals_tab, style="Dark.TFrame")
        self.progress_frame.pack(fill="both", expand=True, padx=20, pady=10)

        actions = ttk.Frame(self.goals_tab, style="Dark.TFrame")
        actions.pack(pady=5)
        ttk.Button(actions, text="➕ Add to Sink Fund", command=self.add_to_sink).pack(side="left", padx=5)
        ttk.Button(actions, text="➖ Remove from Sink Fund", command=self.remove_from_sink).pack(side="left", padx=5)
        ttk.Button(actions, text="❌ Remove Goal", command=self.remove_goal).pack(side="left", padx=5)
        
        self.progress_frame = ttk.Frame(self.goals_tab, style="Dark.TFrame")
        self.progress_frame.pack(fill="both", expand=True, padx=20, pady=(0, 10))

        self.load_goals()

    def load_goals(self):
        self.goals_tree.delete(*self.goals_tree.get_children())

        # Clear progress bar widgets
        for widget in self.progress_frame.winfo_children():
            widget.destroy()

        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        cursor.execute("SELECT id, name, type, target_amount, current_amount, monthly_contribution FROM goals")
        rows = cursor.fetchall()
        conn.close()

        row_index = 0  # used for laying out progress bars via grid()

        for row in rows:
            _, name, type_, target, current, monthly = row

            progress = "N/A"
            percent = 0

            if type_ == "Sink" and target > 0:
                percent = min(current / target, 1.0) * 100
                progress = f"{percent:.0f}%"

            self.goals_tree.insert("", "end", values=(
                name,
                type_,
                f"${target:.2f}" if target else "N/A",
                f"${current:.2f}" if type_ == "Sink" else "N/A",
                f"${monthly:.2f}" if type_ == "Monthly" else "N/A",
                progress
            ))

            # Render progress bars for each Sink fund
            if type_ == "Sink" and target > 0:
                label = ttk.Label(self.progress_frame, text=f"{name}: ${current:.2f} / ${target:.2f}",
                                foreground="white", background="#1e1e1e", font=("Arial", 10, "bold"))
                label.grid(row=row_index, column=0, sticky="w", padx=10, pady=(6, 0))

                progress_bar = ttk.Progressbar(
                    self.progress_frame,
                    maximum=100,
                    value=percent,
                    length=300
                )
                progress_bar.grid(row=row_index, column=1, padx=5, pady=4)

                percent_label = ttk.Label(
                    self.progress_frame, text=f"{int(percent)}%",
                    foreground="white", background="#1e1e1e"
                )
                percent_label.grid(row=row_index, column=2, sticky="w", padx=5)

                row_index += 1


    def add_goal(self):
        name = self.goal_name_var.get().strip()
        type_ = self.goal_type_var.get()
        try:
            target = float(self.goal_target_var.get()) if self.goal_target_var.get() else 0
            monthly = float(self.goal_contribution_var.get()) if self.goal_contribution_var.get() else 0
        except ValueError:
            messagebox.showerror("Input Error", "Invalid number input.")
            return

        if not name:
            messagebox.showerror("Input Error", "Name is required.")
            return

        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        cursor.execute("INSERT INTO goals (name, type, target_amount, current_amount, monthly_contribution) VALUES (?, ?, ?, 0, ?)",
                       (name, type_, target, monthly))
        conn.commit()
        conn.close()
        self.goal_name_var.set("")
        self.goal_target_var.set("")
        self.goal_contribution_var.set("")
        self.load_goals()

    def remove_goal(self):
        selected = self.goals_tree.focus()
        if not selected:
            messagebox.showerror("Selection Error", "Select a goal to remove.")
            return
        name = self.goals_tree.item(selected, "values")[0]
        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        cursor.execute("DELETE FROM goals WHERE name=?", (name,))
        conn.commit()
        conn.close()
        self.load_goals()

    def get_selected_goal_name(self):
        selected = self.goals_tree.focus()
        if not selected:
            messagebox.showerror("Selection Error", "Select a sink fund goal first.")
            return None
        values = self.goals_tree.item(selected, "values")
        name = values[self.goals_tree["columns"].index("Name")]
        type_ = values[self.goals_tree["columns"].index("Type")]
        if type_ != "Sink":
            messagebox.showerror("Type Error", "Selected goal is not a Sink Fund.")
            return None
        return name


    def prompt_amount(self, title):
        popup = tk.Toplevel(self.root)
        popup.title(title)
        popup.geometry("250x120")
        popup.configure(bg="#1e1e1e")
        ttk.Label(popup, text="Amount ($):", background="#1e1e1e", foreground="white").pack(pady=10)
        var = tk.StringVar()
        ttk.Entry(popup, textvariable=var).pack(pady=5)
        result = []

        def confirm():
            try:
                result.append(float(var.get()))
                popup.destroy()
            except ValueError:
                messagebox.showerror("Input Error", "Please enter a valid number.")

        ttk.Button(popup, text="OK", command=confirm).pack()
        self.root.wait_window(popup)
        return result[0] if result else None

    def add_to_sink(self):
        name = self.get_selected_goal_name()
        if not name:
            return
        amount = self.prompt_amount("Add to Sink Fund")
        if amount is None:
            return
        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        cursor.execute("UPDATE goals SET current_amount = current_amount + ? WHERE name=? AND type='Sink'", (amount, name))
        conn.commit()
        conn.close()
        self.load_goals()

    def remove_from_sink(self):
        name = self.get_selected_goal_name()
        if not name:
            return
        amount = self.prompt_amount("Remove from Sink Fund")
        if amount is None:
            return
        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        cursor.execute("UPDATE goals SET current_amount = MAX(current_amount - ?, 0) WHERE name=? AND type='Sink'", (amount, name))
        conn.commit()
        conn.close()
        self.load_goals()

    def add_or_update(self):
        try:
            amount = float(self.amount_var.get())
            category = self.category_var.get().strip()
            type_ = self.type_var.get()

            if not category:
                raise ValueError("Category is required.")

            conn = sqlite3.connect(DB_NAME)
            cursor = conn.cursor()
            if self.selected_entry_id:
                cursor.execute("""
                    UPDATE entries SET amount=?, category=?, type=? WHERE id=?
                """, (amount, category, type_, self.selected_entry_id))
            else:
                cursor.execute("""
                    INSERT INTO entries (amount, category, type) VALUES (?, ?, ?)
                """, (amount, category, type_))
            conn.commit()
            conn.close()

            self.clear_form()
            self.refresh()

        except ValueError as e:
            messagebox.showerror("Input Error", str(e))

    def delete_selected(self):
        if self.selected_entry_id:
            conn = sqlite3.connect(DB_NAME)
            cursor = conn.cursor()
            cursor.execute("DELETE FROM entries WHERE id=?", (self.selected_entry_id,))
            conn.commit()
            conn.close()
            self.clear_form()
            self.refresh()

    def on_select(self, event):
        selected = self.tree.focus()
        if selected:
            values = self.tree.item(selected, "values")
            self.selected_entry_id = values[0]
            self.amount_var.set(values[1].replace("$", "").strip())
            self.category_var.set(values[2])
            self.type_var.set(values[3])

    def clear_form(self):
        self.amount_var.set("")
        self.category_var.set("")
        self.type_var.set("Expense")
        self.selected_entry_id = None

    def refresh(self):
        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM entries")
        rows = cursor.fetchall()

        self.tree.delete(*self.tree.get_children())
        for i, row in enumerate(rows):
            styled_row = (row[0], f"${row[1]:.2f}", row[2], row[3])
            tag = "evenrow" if i % 2 == 0 else "oddrow"
            self.tree.insert("", "end", values=styled_row, tags=(tag,))

        self.tree.tag_configure("evenrow", background="#2e2e2e")
        self.tree.tag_configure("oddrow", background="#383838")

        cursor.execute("SELECT SUM(amount) FROM entries WHERE type='Income'")
        income = cursor.fetchone()[0] or 0
        cursor.execute("SELECT SUM(amount) FROM entries WHERE type='Expense'")
        expense = cursor.fetchone()[0] or 0
        balance = income - expense
        self.summary_var.set(
            f"Monthly Income: ${income:.2f}   Expense: ${expense:.2f}   Balance: ${balance:.2f}"
        )
        conn.close()

        self.update_chart()

    def update_chart(self):
        for widget in self.chart_frame.winfo_children():
            widget.destroy()

        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()

        cursor.execute("SELECT SUM(amount) FROM entries WHERE type='Income'")
        income = cursor.fetchone()[0] or 0

        cursor.execute("SELECT SUM(amount) FROM entries WHERE type='Expense'")
        total_expense = cursor.fetchone()[0] or 0

        cursor.execute("""
            SELECT category, SUM(amount) FROM entries
            WHERE type='Expense'
            GROUP BY category
        """)
        category_data = cursor.fetchall()
        conn.close()

        balance = income - total_expense

        if balance < 0:
            label = ttk.Label(
                self.chart_frame,
                text="⚠️ Warning: You're overspending! Your balance is negative.",
                foreground="red",
                font=("Arial", 12, "bold"),
                background="#1e1e1e"
            )
            label.pack()

        if not category_data and balance <= 0:
            label = ttk.Label(
                self.chart_frame,
                text="No expense data to display yet 🐣",
                font=("Arial", 13),
                background="#1e1e1e",
                foreground="white"
            )
            label.pack()
            return

        categories = [d[0] for d in category_data]
        amounts = [d[1] for d in category_data]

        if balance > 0:
            categories.append("Unallocated")
            amounts.append(balance)

        fig = Figure(figsize=(8, 6.5), dpi=100, facecolor="#1e1e1e")
        ax = fig.add_subplot(111)

        wedges, _, autotexts = ax.pie(
            amounts,
            autopct="%1.1f%%",
            startangle=140,
            textprops=dict(color="white"),
            pctdistance=0.8
        )

        for text in autotexts:
            text.set_fontsize(10)

        ax.set_title("Monthly Expenses by Category", fontsize=15, color="white")
        ax.axis("equal")

        legend_labels = [f"{cat} - ${amt:.2f}" for cat, amt in zip(categories, amounts)]
        ax.legend(
            wedges, legend_labels, loc="center left", bbox_to_anchor=(1.05, 0.5),
            labelcolor="white", facecolor="#1e1e1e", edgecolor="#1e1e1e"
        )

        fig.tight_layout(pad=2.5)
        canvas = FigureCanvasTkAgg(fig, master=self.chart_frame)
        canvas.draw()
        canvas.get_tk_widget().pack()


if __name__ == "__main__":
    init_db()
    root = tk.Tk()
    app = BudgetApp(root)
    root.mainloop()
