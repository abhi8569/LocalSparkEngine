"""
LocalSpark - DuckDB SQL Engine
In-process DuckDB engine with Delta Lake and Azure extensions,
pre-configured with Azure storage credentials from MFA login.
"""

from __future__ import annotations

from typing import Optional

import duckdb
import pandas as pd


class DuckDBEngine:
    """
    SQL engine backed by DuckDB with Delta Lake and Azure extensions loaded.
    Registered Delta tables can be queried by alias using standard SQL.

    Args:
        storage_options: Dict from AzureAuthenticator.get_storage_options().

    Example:
        from localspark import AzureAuthenticator, DuckDBEngine

        auth = AzureAuthenticator().login()
        opts = auth.get_storage_options("mystorageaccount")

        db = DuckDBEngine(opts)
        db.register_table("orders", "abfss://container@account.dfs.core.windows.net/silver/orders")
        result = db.sql("SELECT status, COUNT(*) as cnt FROM orders GROUP BY status")
    """

    def __init__(self, storage_options: dict):
        opts = dict(storage_options)
        self._read_only = bool(opts.pop("_read_only", True))  # strip private key
        self._storage_options = opts
        self._registered: dict[str, str] = {}  # alias -> delta_path
        self._con = duckdb.connect(database=":memory:")
        self._setup()

    def _setup(self):
        """Install and load required DuckDB extensions, configure Azure secret."""
        con = self._con

        # Load extensions (already installed by setup.bat)
        con.execute("LOAD delta")
        con.execute("LOAD azure")

        # Create Azure secret using the bearer token from MFA login
        account_name = self._storage_options.get("azure_storage_account_name", "")
        token = self._storage_options.get("azure_storage_token", "")

        # DuckDB Azure secret using bearer token
        # We use CREDENTIAL_CHAIN via token pass-through
        if token:
            con.execute(f"""
                CREATE OR REPLACE SECRET localspark_azure (
                    TYPE AZURE,
                    PROVIDER ACCESS_TOKEN,
                    ACCESS_TOKEN '{token}',
                    ACCOUNT_NAME '{account_name}'
                )
            """)
        else:
            # Fallback: use credential chain (e.g. az login)
            con.execute(f"""
                CREATE OR REPLACE SECRET localspark_azure (
                    TYPE AZURE,
                    PROVIDER CREDENTIAL_CHAIN,
                    ACCOUNT_NAME '{account_name}'
                )
            """)

    def refresh_token(self, storage_options: dict):
        """
        Refresh the Azure token (call this if you get auth errors after ~1 hour).
        Pass updated storage_options from auth.get_storage_options().
        """
        self._storage_options = storage_options
        self._setup()
        # Re-register all tables with fresh token
        for alias, path in self._registered.items():
            self._register_view(alias, path)
        print("✅ Token refreshed and all tables re-registered.")

    # ------------------------------------------------------------------
    # Table Registration
    # ------------------------------------------------------------------

    def _register_view(self, alias: str, delta_path: str):
        self._con.execute(
            f"CREATE OR REPLACE VIEW {alias} AS SELECT * FROM delta_scan('{delta_path}')"
        )

    def register_table(self, alias: str, delta_path: str) -> "DuckDBEngine":
        """
        Register a Delta table as a named SQL view.

        Args:
            alias: SQL name to use in queries (e.g. "orders").
            delta_path: abfss:// URI to the Delta table root.

        Returns:
            Self for chaining.
        """
        # Validate alias is a safe SQL identifier
        if not alias.replace("_", "").isalnum():
            raise ValueError(f"Table alias '{alias}' must be alphanumeric with underscores.")
        self._register_view(alias, delta_path)
        self._registered[alias] = delta_path
        print(f"✅ Registered table '{alias}' → {delta_path}")
        return self

    def register_tables(self, tables: dict[str, str]) -> "DuckDBEngine":
        """
        Register multiple tables at once.

        Args:
            tables: Dict of {alias: delta_path}.
        """
        for alias, path in tables.items():
            self.register_table(alias, path)
        return self

    # ------------------------------------------------------------------
    # SQL Execution
    # ------------------------------------------------------------------

    def sql(self, query: str) -> pd.DataFrame:
        """
        Execute a SQL query and return results as a pandas DataFrame.

        Args:
            query: SQL query string. Use registered alias names as table names.

        Returns:
            pandas DataFrame with query results.
        """
        return self._con.execute(query).df()

    def sql_arrow(self, query: str):
        """Execute query and return PyArrow Table (faster for large results)."""
        return self._con.execute(query).arrow()

    # ------------------------------------------------------------------
    # Introspection
    # ------------------------------------------------------------------

    def show_tables(self) -> pd.DataFrame:
        """List all registered Delta table aliases."""
        if not self._registered:
            print("No tables registered yet. Use register_table() first.")
            return pd.DataFrame(columns=["alias", "path"])
        rows = [{"alias": k, "path": v} for k, v in self._registered.items()]
        return pd.DataFrame(rows)

    def describe_table(self, alias: str) -> pd.DataFrame:
        """Describe schema of a registered table (DuckDB-native DESCRIBE)."""
        return self._con.execute(f"DESCRIBE {alias}").df()

    # ------------------------------------------------------------------
    # Magic: allow db["orders"] as shorthand
    # ------------------------------------------------------------------

    def __getitem__(self, alias: str) -> "TableProxy":
        if alias not in self._registered:
            raise KeyError(f"Table '{alias}' is not registered. Call register_table() first.")
        return TableProxy(self, alias)

    def __repr__(self) -> str:
        tables = list(self._registered.keys())
        mode = "🔒 READ-ONLY" if self._read_only else "✏️  READ-WRITE"
        return f"DuckDBEngine(mode={mode}, tables={tables})"


class TableProxy:
    """Proxy returned by db['tablename'] for convenient inline queries."""

    def __init__(self, engine: DuckDBEngine, alias: str):
        self._engine = engine
        self._alias = alias

    def head(self, n: int = 10) -> pd.DataFrame:
        return self._engine.sql(f"SELECT * FROM {self._alias} LIMIT {n}")

    def count(self) -> int:
        return self._engine.sql(f"SELECT COUNT(*) as n FROM {self._alias}").iloc[0]["n"]

    def sample(self, n: int = 1000) -> pd.DataFrame:
        return self._engine.sql(f"SELECT * FROM {self._alias} USING SAMPLE {n}")

    def schema(self) -> pd.DataFrame:
        return self._engine.describe_table(self._alias)

    def __repr__(self) -> str:
        return f"TableProxy('{self._alias}', rows≈{self.count()})"
