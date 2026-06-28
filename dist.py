from cx_Freeze import setup, Executable
import sys
import os

# Include matplotlib's data files
import matplotlib
matplotlib_data_path = matplotlib.get_data_path()

base = None
if sys.platform == "win32":
    base = "Win32GUI"  # No console window

build_exe_options = {
    "packages": ["tkinter", "sqlite3", "matplotlib", "matplotlib.backends.backend_tkagg"],
    "include_files": [
        ("budget.db", "budget.db"),
        (matplotlib_data_path, "mpl-data")
    ]
}

setup(
    name="PyBudget",
    version="1.0",
    description="Simple Personal Budget Tracker",
    options={"build_exe": build_exe_options},
    executables=[Executable("pybudget.py", base=base, target_name="PyBudget.exe")]
)
