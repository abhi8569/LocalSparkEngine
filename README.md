# LocalSpark 🔥

**Query Delta Lake tables on Azure Storage from your local machine — no Spark, no admin rights, no Databricks required.**

Authenticate with MFA, browse your storage accounts interactively, and explore Delta tables with SQL, Python, searchable tables, and drag-and-drop visual charts.

---

## ✨ Features

| Feature | Details |
|---|---|
| 🔐 MFA Login | Browser-based Azure MFA — no service principal or storage key needed |
| 🧠 Token Cache | After first login, tokens are cached in Windows Credential Manager — no repeated MFA prompts |
| 🗂️ Smart Pickers | Interactive subscription → storage account → container selection with last-used memory |
| 🦆 SQL Queries | Full SQL over Delta tables using DuckDB (no JVM, no Spark) |
| 🔮 Delta Operations | `describe()`, `history()`, time travel by version or timestamp |
| 📊 Interactive Tables | Searchable, filterable, sortable, paginated tables via `itables` |
| 🦅 Visual Explorer | Tableau-style drag-and-drop charts via `pygwalker` (lazy DuckDB connector for big data) |
| 🔒 Read-Only Mode | Default read-only flag prevents accidental writes — easy toggle |
| 🚫 No Admin | Everything runs in a local Python `venv` — no system installs needed |

---

## 🚀 Quick Start

### Prerequisites

- **Python 3.9+** must be installed (no admin rights needed to install Python 3.11+)
  ```
  winget install Python.Python.3.11
  ```
- **Internet access** to Azure (for MFA and storage)

### Step 1 — Install (once)

Double-click **`setup.bat`** or run it in a terminal.

- Creates a `.venv` folder in the project directory (user-space, no admin)
- Installs all dependencies from `requirements.txt`
- Pre-downloads DuckDB extensions (`delta` + `azure`)
- Window stays open and shows progress — safe to re-run after updates

### Step 2 — Launch

Double-click **`launch.bat`**

JupyterLab opens in your browser at the `notebooks/` folder.

---

## 📓 Notebooks

| # | Notebook | Purpose |
|---|---|---|
| 01 | `01_table_browser.ipynb` | Interactive card UI (`LocalSparkUI`), directory browsing, read-only query & multi-table JOIN sample cell |
| 02 | `02_exploratory_data_analysis.ipynb` | Extensive Read-Only Exploratory Data Analysis (EDA): Delta history, missing value audit, summary stats, outliers & pygwalker charts |

---

## 🔐 Authentication

### First login

A browser window opens for MFA. Sign in with your Azure account.

```python
from localspark import AzureAuthenticator
auth = AzureAuthenticator().login()
# 🌐 Opening browser for MFA login...
# ✅ Login successful!
```

### Subsequent logins (same machine)

The token is cached in Windows Credential Manager. No MFA prompt until the token genuinely expires (typically 24 hours–7 days, depending on your org's Conditional Access policy).

```python
auth = AzureAuthenticator().login()
# ✅ Authenticated successfully (token from cache — no MFA needed).
```

### Device code flow (no browser / headless)

```python
auth = AzureAuthenticator(use_device_code=True).login()
```

### Custom app registration (if required by Conditional Access)

Create `localspark_config.json` (copy from `localspark_config.json.template`):

```json
{
  "client_id": "your-entra-app-client-id",
  "tenant_id": "your-tenant-id"
}
```

This file is gitignored — never committed.

## 🎨 Compact Interactive Jupyter UI (`LocalSparkUI`)

Instead of running sequential CLI text prompts that flood notebook outputs, launch the compact **`LocalSparkUI`** card widget in JupyterLab:

```python
from localspark import AzureAuthenticator, LocalSparkUI

auth = AzureAuthenticator().login()

# Launch in-place interactive workspace card
ui = LocalSparkUI(auth)
ui.show()

# Access selected paths & storage options in subsequent cells
delta_path   = ui.delta_path
storage_opts = ui.storage_options
```

---

## 🗂️ Interactive Command-Line Pickers

After login, use the guided pickers to select your Azure resources.
The **last-used selection** is remembered and shown as the default — just press Enter to reuse.

```python
auth.pick_subscription()
# 📋 Available Subscriptions:
#   [1] Fairlens
#   [2] DMO Subscription  ◀ last used
# Enter number (or press Enter to reuse 'DMO Subscription'):

account_name = auth.pick_storage_account()
container    = auth.pick_container(account_name)

# List subfolders instantaneously (< 50ms) using Azure directory delimiters
subfolders   = auth.list_folders(account_name, container, prefix="silver")

# Inspect a folder path to check if it contains a Delta/Parquet table (< 50ms)
info         = auth.inspect_folder(account_name, container, "silver/orders")

# Navigate folder tree interactively
table_folder = auth.pick_folder(account_name, container)

# Fast auto-discovery of all container tables (< 1 sec)
tables_df    = auth.list_tables(account_name, container)

# Interactive table picker with folder tree & manual fallback
table_folder = auth.pick_table(account_name, container)
```

### Force a fresh selection (ignore last-used)

```python
auth.pick_subscription(fresh=True)
auth.pick_storage_account(fresh=True)
auth.pick_container(account_name, fresh=True)
auth.pick_table(account_name, container, fresh=True)
```

### Set programmatically (skip prompts)

```python
auth.set_subscription("your-subscription-id")
```

---

## 🔮 Delta Operations

```python
from localspark import DeltaExplorer

path = auth.build_path(account_name, container, "path/to/your/table")
opts = auth.get_storage_options(account_name)   # read_only=True by default

explorer = DeltaExplorer(path, opts)
print(explorer)
# DeltaExplorer(
#   path='abfss://...',
#   version=872,
#   mode=🔒 READ-ONLY,
#   columns=[...]
# )
```

### DESCRIBE TABLE EXTENDED

```python
explorer.describe()
# Returns a DataFrame with columns, types, nullable, partition info,
# table metadata, current version, and Delta protocol versions
```

### DESCRIBE HISTORY

```python
explorer.history(limit=20)
# Returns version, timestamp, operation, operationParameters,
# operationMetrics, userName for each commit
```

### Time Travel

```python
# By version number
explorer.read_version(5).to_pandas()

# By timestamp
explorer.read_as_of("2024-01-01").to_pandas()
explorer.read_as_of("2024-06-15T12:00:00").to_pandas()
```

### Read-Only Mode

Tables are **read-only by default** — a safeguard against accidental writes.

```python
# Default (read-only) — safe for all users
opts = auth.get_storage_options(account_name)

# Explicitly enable writes (advanced use)
opts_rw = auth.get_storage_options(account_name, read_only=False)
```

---

## 🦆 SQL Queries (DuckDB)

```python
from localspark import DuckDBEngine

db = DuckDBEngine(opts)
db.register_table("orders", auth.build_path(account_name, container, "path/to/orders"))
db.register_table("customers", auth.build_path(account_name, container, "path/to/customers"))

# Run any SQL
db.sql("SELECT status, COUNT(*) FROM orders GROUP BY status")

# Shorthand access
db["orders"].head(10)
db["orders"].count()
db["orders"].schema()
```

### Token Refresh (long sessions)

Azure tokens expire after ~1 hour of inactivity. If you get an auth error:

```python
fresh_opts = auth.get_storage_options(account_name)
db.refresh_token(fresh_opts)
# ✅ Token refreshed and all tables re-registered.
```

---

## 📊 Preconfigured Interactive Tables (`show_table`)

Searchable, sortable, paginated tables powered by `itables` with optimized LocalSpark defaults (`maxBytes=0`, `pageLength=25`, `style='table-layout:auto; width:100%'`, `layout={"topStart": "search", "topEnd": None}`).

```python
from localspark import show_table

df = db.sql("SELECT * FROM orders")
show_table(df, caption="silver/orders")
```

---

## 🦅 Visual Explorer (pygwalker)

Drag-and-drop charts like Tableau or Power BI, directly in the notebook.

```python
import pygwalker as pyg

# Small/medium tables: load to pandas first
pyg.walk(db.sql("SELECT * FROM orders"))

# Large tables: pass DuckDB relation directly (lazy — only loads what each chart needs)
pyg.walk(db._con.sql("SELECT * FROM orders"))
```

---

## 💡 Big Data Patterns

```python
# 1. Aggregate before loading — always fast
db.sql("SELECT status, COUNT(*) FROM orders GROUP BY status")

# 2. Random sample for exploration
db.sql("SELECT * FROM orders USING SAMPLE 10000")

# 3. Filter first, then show
filtered = db.sql("SELECT * FROM orders WHERE status = 'Active'")
show(filtered)

# 4. Chunked export for very large results
import pandas as pd
CHUNK = 100_000
total = db.sql("SELECT COUNT(*) AS n FROM orders").iloc[0]["n"]
chunks = [db.sql(f"SELECT * FROM orders LIMIT {CHUNK} OFFSET {i}") for i in range(0, total, CHUNK)]
pd.concat(chunks).to_parquet("exports/orders.parquet", index=False)
```

---

## 📂 Project Structure

```
LocalSpark/
├── setup.bat                        ← One-click installer (double-click to run)
├── launch.bat                       ← Start JupyterLab
├── requirements.txt                 ← Python dependencies
├── README.md                        ← This file
├── localspark_config.json.template  ← Copy & rename to add custom app registration
├── .gitignore                       ← Excludes venv, session, secrets, exports
├── exports/                         ← Query results saved here (gitignored)
├── localspark/
│   ├── __init__.py                  ← Public API
│   ├── auth.py                      ← MFA login, pickers, token cache, session memory
│   ├── delta_explorer.py            ← describe(), history(), time travel
│   └── duckdb_engine.py             ← SQL engine over Delta tables
└── notebooks/
    ├── 01_quickstart.ipynb          ← Start here
    ├── 02_sql_queries.ipynb         ← SQL with DuckDB
    ├── 03_delta_operations.ipynb    ← DESCRIBE TABLE, HISTORY, time travel
    └── 04_interactive_explorer.ipynb← itables + pygwalker visual explorer
```

---

## 🔒 Security & Privacy

- **Credentials never stored on disk** — MFA tokens live in Windows Credential Manager only
- **No service principal or storage key required** — uses your own Azure identity
- **Read-only by default** — `get_storage_options()` sets `read_only=True` unless overridden
- **Your RBAC permissions apply** — users only see data they are authorised to access
- **gitignored runtime files:**

| File | Contains |
|---|---|
| `localspark_session.json` | Last-used subscription / account / container |
| `localspark_config.json` | Optional client_id / tenant_id |
| `pygwalker_state.json` | Saved chart layouts |
| `exports/` | Query result files |
| `.venv/` | Installed packages |

---

## 📦 Dependencies

| Package | Purpose |
|---|---|
| `deltalake` | Read Delta tables (Rust-based, no JVM) |
| `duckdb` | In-process SQL with Delta + Azure extensions |
| `azure-identity` | MFA authentication + token caching |
| `azure-mgmt-subscription` | List Azure subscriptions |
| `azure-mgmt-storage` | List storage accounts |
| `azure-storage-blob` | List containers |
| `pandas` / `pyarrow` | Data handling |
| `jupyterlab` | Notebook environment |
| `itables` | Interactive searchable/filterable tables |
| `pygwalker` | Visual explorer (Tableau-style charts) |
