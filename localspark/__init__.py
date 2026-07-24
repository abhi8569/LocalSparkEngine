"""
LocalSpark
==========
Local Delta Lake explorer for Azure Storage with MFA authentication.

Quick start::

    from localspark import AzureAuthenticator, DeltaExplorer, DuckDBEngine

    # 1. Authenticate (opens browser MFA)
    auth = AzureAuthenticator().login()

    # 2. Pick subscription → storage account → container (interactive)
    auth.pick_subscription()
    account = auth.pick_storage_account()
    container = auth.pick_container(account)

    # 3. Build Delta table path
    path = auth.build_path(account, container, "silver/orders")
    opts = auth.get_storage_options(account)

    # 4a. Delta operations (describe, history, time travel)
    explorer = DeltaExplorer(path, opts)
    explorer.describe()
    explorer.history()
    old_df = explorer.read_version(0).to_pandas()

    # 4b. SQL queries with DuckDB
    db = DuckDBEngine(opts)
    db.register_table("orders", path)
    db.sql("SELECT status, COUNT(*) FROM orders GROUP BY status")
"""

from localspark.auth import AzureAuthenticator
from localspark.delta_explorer import DeltaExplorer
from localspark.duckdb_engine import DuckDBEngine
from localspark.display import show_table, setup_itables
try:
    from localspark.ui import LocalSparkUI
except ImportError:
    LocalSparkUI = None

__version__ = "1.0.0"
__all__ = ["AzureAuthenticator", "DeltaExplorer", "DuckDBEngine", "LocalSparkUI", "show_table", "setup_itables"]
