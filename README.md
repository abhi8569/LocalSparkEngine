# LocalSpark 🔥

**Query Delta Lake tables on Azure Storage from your local machine — no Spark, no admin rights, no Databricks required.**

Use MFA to securely authenticate with Azure, then browse your storage accounts and query Delta tables with SQL or Python.

---

## ✨ Features

| Feature | Details |
|---|---|
| 🔐 MFA Login | Browser-based Azure MFA via `azure-identity` |
| 🗂️ Guided Picker | Interactive subscription → storage account → container selection |
| 🦆 SQL Queries | Full SQL over Delta tables using DuckDB (no JVM) |
| 🔮 Delta Operations | `describe()`, `history()`, time travel by version or timestamp |
| 📓 Notebooks | Pre-built JupyterLab notebooks for every use case |
| 🚫 No Admin | Everything runs in a local Python `venv` — no admin rights needed |

---

## 🚀 Quick Start

### Prerequisites

- **Python 3.9+** installed (no admin needed)
  - If not installed: open a terminal and run `winget install Python.Python.3.11`
- **Internet access** to Azure (for auth + storage)

### Installation (one time)

```bat
# 1. Double-click OR run in terminal:
setup.bat
```

This creates a `.venv` folder and installs all dependencies (~2-5 minutes).

### Launch

```bat
launch.bat
```

JupyterLab opens in your browser. Start with **`01_quickstart.ipynb`**.

---

## 📓 Notebooks

| Notebook | Purpose |
|---|---|
| `01_quickstart.ipynb` | MFA login → pick storage → load first Delta table |
| `02_sql_queries.ipynb` | SQL queries with DuckDB (SELECT, JOIN, GROUP BY, window functions) |
| `03_delta_operations.ipynb` | DESCRIBE TABLE, DESCRIBE HISTORY, time travel |

---

## 🐍 Python API

```python
from localspark import AzureAuthenticator, DeltaExplorer, DuckDBEngine

# 1. Login with MFA (opens browser)
auth = AzureAuthenticator().login()
auth.pick_subscription()
account = auth.pick_storage_account()
container = auth.pick_container(account)

# 2. Build path and get credentials
path = auth.build_path(account, container, "silver/orders")
opts = auth.get_storage_options(account)

# 3. DESCRIBE TABLE
explorer = DeltaExplorer(path, opts)
explorer.describe()

# 4. DESCRIBE HISTORY
explorer.history()

# 5. Time travel
explorer.read_version(0).to_pandas()
explorer.read_as_of("2024-01-01").to_pandas()

# 6. SQL with DuckDB
db = DuckDBEngine(opts)
db.register_table("orders", path)
db.sql("SELECT status, COUNT(*) FROM orders GROUP BY status")
```

---

## ⚙️ Optional Configuration

If your organisation uses a custom Entra app registration (e.g. due to Conditional Access policies), create a `localspark_config.json` file in the project root:

```json
{
  "client_id": "your-entra-app-client-id",
  "tenant_id": "your-tenant-id"
}
```

Then use as normal — the config is picked up automatically.

---

## 🔄 Token Expiry

Azure tokens expire after ~1 hour. If you see an authentication error mid-session:

```python
# In your notebook, run:
fresh_opts = auth.get_storage_options(account_name)
db.refresh_token(fresh_opts)
```

---

## 📂 Project Structure

```
LocalSpark/
├── setup.bat              # One-click installer
├── launch.bat             # Start JupyterLab
├── requirements.txt       # Python dependencies
├── localspark_config.json # (optional) custom app registration
├── localspark/
│   ├── __init__.py        # Public API
│   ├── auth.py            # Azure MFA auth + pickers
│   ├── delta_explorer.py  # Delta table operations
│   └── duckdb_engine.py   # SQL engine
├── notebooks/
│   ├── 01_quickstart.ipynb
│   ├── 02_sql_queries.ipynb
│   └── 03_delta_operations.ipynb
└── exports/               # Output folder for saved results
```

---

## 🔒 Security Notes

- Credentials are **never stored on disk** — tokens are held in memory only.
- The MFA flow uses `InteractiveBrowserCredential` — the same mechanism as the Azure Portal.
- No service principal or storage account key is required.
- Your Azure RBAC permissions apply — users only see data they are authorised to access.

---

## 📦 Dependencies

| Package | Purpose |
|---|---|
| `deltalake` | Read/write Delta tables (Rust-based, no JVM) |
| `duckdb` | In-process SQL engine with Delta + Azure extensions |
| `azure-identity` | MFA authentication |
| `azure-mgmt-storage` | List storage accounts |
| `azure-mgmt-resource` | List subscriptions |
| `azure-storage-blob` | List containers |
| `pandas` / `pyarrow` | Data handling |
| `jupyterlab` | Interactive notebook environment |
