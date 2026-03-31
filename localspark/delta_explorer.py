"""
LocalSpark - Delta Lake Explorer
Wraps delta-rs DeltaTable with Databricks-style helpers:
  describe(), history(), read_version(), read_as_of()
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional, Union

import pandas as pd
import pyarrow as pa
from deltalake import DeltaTable


class DeltaExplorer:
    """
    A Databricks-style interface for Delta tables stored on Azure.

    Args:
        path: abfss:// or az:// URI to the Delta table root.
        storage_options: Dict from AzureAuthenticator.get_storage_options().
        version: Optional version number for time travel at load time.
    
    Example:
        from localspark import AzureAuthenticator, DeltaExplorer

        auth = AzureAuthenticator().login()
        opts = auth.get_storage_options("mystorageaccount")
        path = auth.build_path("mystorageaccount", "mycontainer", "silver/orders")

        explorer = DeltaExplorer(path, opts)
        explorer.describe()
        explorer.history()
    """

    def __init__(
        self,
        path: str,
        storage_options: dict,
        version: Optional[int] = None,
        read_only: Optional[bool] = None,
    ):
        self._path = path
        # Extract _read_only flag before passing options to delta-rs
        opts = dict(storage_options)  # copy so we don't mutate caller's dict
        if read_only is None:
            read_only = bool(opts.pop("_read_only", True))  # default: read-only
        else:
            opts.pop("_read_only", None)  # remove private key if present
        self._storage_options = opts
        self._read_only = read_only
        self._version = version
        self._dt: Optional[DeltaTable] = None
        self._load(version=version)

    def _load(self, version: Optional[int] = None, timestamp: Optional[str] = None):
        kwargs = {"storage_options": self._storage_options}
        if version is not None:
            kwargs["version"] = version
        elif timestamp is not None:
            self._dt = DeltaTable(self._path, **kwargs)
            self._dt.load_as_version(timestamp)
            return
        self._dt = DeltaTable(self._path, **kwargs)

    def _check_writable(self):
        """Raise if read_only mode is active."""
        if self._read_only:
            raise PermissionError(
                "This DeltaExplorer is in READ-ONLY mode. "
                "Pass read_only=False to auth.get_storage_options() to enable writes."
            )

    # ------------------------------------------------------------------
    # DESCRIBE TABLE (schema + partitions + metadata)
    # ------------------------------------------------------------------

    def describe(self, extended: bool = True) -> pd.DataFrame:
        """
        Return a DataFrame describing the table schema, similar to
        Databricks DESCRIBE TABLE EXTENDED.

        Args:
            extended: If True, also include partition columns and metadata.

        Returns:
            DataFrame with columns: col_name, data_type, comment
        """
        schema = self._dt.schema()
        rows = []

        for field in schema.fields:
            rows.append({
                "col_name": field.name,
                "data_type": str(field.type),
                "nullable": field.nullable,
                "metadata": str(field.metadata) if field.metadata else "",
            })

        if extended:
            # Partition columns
            partitions = self._dt.metadata().partition_columns
            if partitions:
                rows.append({"col_name": "", "data_type": "", "nullable": "", "metadata": ""})
                rows.append({"col_name": "# Partition Information", "data_type": "", "nullable": "", "metadata": ""})
                for p in partitions:
                    rows.append({"col_name": f"# {p}", "data_type": "(partition)", "nullable": "", "metadata": ""})

            # Table metadata
            meta = self._dt.metadata()
            rows.append({"col_name": "", "data_type": "", "nullable": "", "metadata": ""})
            rows.append({"col_name": "# Table Metadata", "data_type": "", "nullable": "", "metadata": ""})
            rows.append({"col_name": "Table ID", "data_type": meta.id, "nullable": "", "metadata": ""})
            rows.append({"col_name": "Name", "data_type": meta.name or "(unnamed)", "nullable": "", "metadata": ""})
            rows.append({"col_name": "Description", "data_type": meta.description or "", "nullable": "", "metadata": ""})
            rows.append({"col_name": "Location", "data_type": self._path, "nullable": "", "metadata": ""})
            rows.append({"col_name": "Current Version", "data_type": str(self._dt.version()), "nullable": "", "metadata": ""})

            # Delta protocol
            protocol = self._dt.protocol()
            rows.append({"col_name": "Min Reader Version", "data_type": str(protocol.min_reader_version), "nullable": "", "metadata": ""})
            rows.append({"col_name": "Min Writer Version", "data_type": str(protocol.min_writer_version), "nullable": "", "metadata": ""})

        df = pd.DataFrame(rows)
        return df

    # ------------------------------------------------------------------
    # HISTORY (commit log)
    # ------------------------------------------------------------------

    def history(self, limit: int = 20) -> pd.DataFrame:
        """
        Return a DataFrame of the Delta table commit history,
        similar to DESCRIBE HISTORY in Databricks.

        Args:
            limit: Maximum number of commits to return (most recent first).

        Returns:
            DataFrame with version, timestamp, operation, operationParameters,
            operationMetrics, userName, clusterId columns.
        """
        commits = self._dt.history(limit=limit)
        rows = []
        for c in commits:
            rows.append({
                "version": c.get("version", ""),
                "timestamp": c.get("timestamp", ""),
                "operation": c.get("operation", ""),
                "operationParameters": str(c.get("operationParameters", {})),
                "operationMetrics": str(c.get("operationMetrics", {})),
                "userName": c.get("userName", ""),
            })
        return pd.DataFrame(rows)

    # ------------------------------------------------------------------
    # TIME TRAVEL
    # ------------------------------------------------------------------

    def read_version(self, version: int) -> "DeltaExplorer":
        """
        Return a new DeltaExplorer pinned to the given version number.

        Example:
            v0 = explorer.read_version(0)
            v0.to_pandas()
        """
        return DeltaExplorer(self._path, self._storage_options, version=version,
                             read_only=self._read_only)

    def read_as_of(self, timestamp: Union[str, datetime]) -> "DeltaExplorer":
        """
        Return a new DeltaExplorer pinned to the nearest version at or
        before the given timestamp.

        Args:
            timestamp: ISO datetime string or datetime object.
                       Examples: "2024-01-15", "2024-01-15T12:00:00"

        Example:
            old = explorer.read_as_of("2024-01-01")
            old.to_pandas()
        """
        if isinstance(timestamp, datetime):
            timestamp = timestamp.isoformat()
        explorer = DeltaExplorer.__new__(DeltaExplorer)
        explorer._path = self._path
        explorer._storage_options = self._storage_options
        explorer._read_only = self._read_only
        explorer._version = None
        explorer._load(timestamp=timestamp)
        return explorer

    # ------------------------------------------------------------------
    # Data Access
    # ------------------------------------------------------------------

    def to_pandas(self, columns: Optional[list] = None, limit: Optional[int] = None) -> pd.DataFrame:
        """
        Read the Delta table into a pandas DataFrame.

        Args:
            columns: Optional list of column names to select.
            limit: Optional row limit.
        """
        df = self._dt.to_pandas(columns=columns)
        if limit is not None:
            df = df.head(limit)
        return df

    def to_arrow(self) -> pa.Table:
        """Read the Delta table as a PyArrow Table."""
        return self._dt.to_pyarrow_table()

    # ------------------------------------------------------------------
    # Properties
    # ------------------------------------------------------------------

    @property
    def version(self) -> int:
        """Current version of the loaded table."""
        return self._dt.version()

    @property
    def schema(self) -> dict:
        """PyArrow schema of the table."""
        return self._dt.schema().to_pyarrow()

    @property
    def files(self) -> list[str]:
        """List of active data files in this version."""
        return self._dt.files()

    def __repr__(self) -> str:
        mode = "🔒 READ-ONLY" if self._read_only else "✏️  READ-WRITE"
        return (
            f"DeltaExplorer(\n"
            f"  path='{self._path}',\n"
            f"  version={self.version},\n"
            f"  mode={mode},\n"
            f"  columns={[f.name for f in self._dt.schema().fields]}\n"
            f")"
        )
