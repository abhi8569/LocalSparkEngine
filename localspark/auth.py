"""
LocalSpark - Azure Delta Lake Explorer
Authenticate with Azure using MFA, then browse subscriptions,
storage accounts, containers, and Delta tables.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Optional, Union

import pandas as pd

from azure.identity import (
    InteractiveBrowserCredential,
    DeviceCodeCredential,
    TokenCachePersistenceOptions,
)
from azure.mgmt.subscription import SubscriptionClient
from azure.mgmt.storage import StorageManagementClient
from azure.storage.blob import BlobServiceClient


# ---------------------------------------------------------------------------
# File paths
# ---------------------------------------------------------------------------
_ROOT = Path(__file__).parent.parent
_CONFIG_FILE  = _ROOT / "localspark_config.json"
_SESSION_FILE = _ROOT / "localspark_session.json"   # saves last-used preferences


def _load_config() -> dict:
    if _CONFIG_FILE.exists():
        with open(_CONFIG_FILE) as f:
            return json.load(f)
    return {}


def _load_session() -> dict:
    if _SESSION_FILE.exists():
        try:
            with open(_SESSION_FILE) as f:
                return json.load(f)
        except Exception:
            pass
    return {}


def _save_session(data: dict):
    try:
        existing = _load_session()
        existing.update(data)
        with open(_SESSION_FILE, "w") as f:
            json.dump(existing, f, indent=2)
    except Exception:
        pass  # never crash the user's workflow over a preference save


# ---------------------------------------------------------------------------
# AzureAuthenticator
# ---------------------------------------------------------------------------

class AzureAuthenticator:
    """
    Handles MFA login to Azure and provides helper methods to browse
    subscriptions, storage accounts, and containers.

    Token caching: after the first MFA login, the token is stored in the
    Windows Credential Manager. Subsequent calls to .login() will silently
    reuse the token — no MFA prompt unless it has genuinely expired
    (typically after 24 hours or when your org's session policy expires).

    Session preferences: the last-used subscription, storage account, and
    container are saved to localspark_session.json and shown as defaults in
    the interactive pickers, so you just press Enter to reuse last choice.

    Args:
        use_device_code: If True, use device-code flow instead of browser
                         popup (useful in headless environments).
        client_id: Optional Entra app registration client ID.
        tenant_id: Optional tenant ID.
    """

    _DEFAULT_CLIENT_ID = "04b07795-8ddb-461a-bbee-02f9e1bf7b46"

    def __init__(
        self,
        use_device_code: bool = False,
        client_id: Optional[str] = None,
        tenant_id: Optional[str] = None,
    ):
        cfg = _load_config()
        self._client_id = client_id or cfg.get("client_id", self._DEFAULT_CLIENT_ID)
        self._tenant_id = tenant_id or cfg.get("tenant_id", "organizations")
        self._use_device_code = use_device_code

        self.credential = None
        self._subscription_id: Optional[str] = None
        self._subscriptions: list[dict] = []

        # Load last-used preferences
        self._session = _load_session()

    # ------------------------------------------------------------------
    # Login
    # ------------------------------------------------------------------

    def login(self) -> "AzureAuthenticator":
        """
        Authenticate with Azure.

        First call: opens a browser MFA popup.
        Subsequent calls (same machine): silently reuses cached token —
        no MFA prompt until the token truly expires.
        """
        # Persistent token cache — stored in Windows Credential Manager
        cache_opts = TokenCachePersistenceOptions(
            name="LocalSpark",
            allow_unencrypted_storage=True,   # fallback if Credential Manager unavailable
        )

        kwargs = dict(
            client_id=self._client_id,
            tenant_id=self._tenant_id,
            cache_persistence_options=cache_opts,
        )

        if self._use_device_code:
            print("📱 Using device code flow — check the printed URL and code.")
            self.credential = DeviceCodeCredential(**kwargs)
        else:
            self.credential = InteractiveBrowserCredential(**kwargs)

        # Attempt silent token acquisition first
        try:
            self.credential.get_token("https://management.azure.com/.default")
            print("✅ Authenticated successfully (token from cache — no MFA needed).\n")
        except Exception:
            # Token expired or first time — MFA popup will appear
            print("🌐 Opening browser for MFA login...")
            self.credential.get_token("https://management.azure.com/.default")
            print("✅ Login successful!\n")

        return self

    def _require_login(self):
        if self.credential is None:
            raise RuntimeError("Not logged in. Call .login() first.")

    # ------------------------------------------------------------------
    # Subscriptions
    # ------------------------------------------------------------------

    def list_subscriptions(self) -> list[dict]:
        """Return list of accessible subscriptions."""
        self._require_login()
        client = SubscriptionClient(self.credential)
        self._subscriptions = [
            {
                "id": s.subscription_id,
                "name": s.display_name,
                "state": s.state,
            }
            for s in client.subscriptions.list()
        ]
        return self._subscriptions

    def pick_subscription(self, fresh: bool = False) -> str:
        """
        Interactive prompt to choose a subscription.
        Remembers last choice — just press Enter to reuse it.

        Args:
            fresh: If True, ignore the last-used choice and always show the
                   full picker. Useful when switching subscriptions.
        """
        subs = self.list_subscriptions()
        if not subs:
            raise RuntimeError("No subscriptions found for this account.")

        last = None if fresh else self._session.get("subscription_id")
        last_name = next((s["name"] for s in subs if s["id"] == last), None)

        print("\n📋 Available Subscriptions:")
        for i, s in enumerate(subs):
            marker = "  ◀ last used" if (s["id"] == last and not fresh) else ""
            print(f"  [{i+1}] {s['name']}{marker}")

        if last_name and not fresh:
            prompt = f"\nEnter number (or press Enter to reuse '{last_name}'): "
        else:
            prompt = "\nEnter number (or press Enter for [1]): "

        choice = input(prompt).strip()

        if not choice and last:
            # Reuse last subscription
            self._subscription_id = last
            print(f"\n✅ Active subscription: {last_name}\n")
        else:
            idx = (int(choice) - 1) if choice.isdigit() else 0
            selected = subs[idx]
            self._subscription_id = selected["id"]
            print(f"\n✅ Active subscription: {selected['name']}\n")

        _save_session({"subscription_id": self._subscription_id})
        return self._subscription_id

    def set_subscription(self, subscription_id: str) -> "AzureAuthenticator":
        """Programmatically set the active subscription."""
        self._subscription_id = subscription_id
        _save_session({"subscription_id": subscription_id})
        return self

    # ------------------------------------------------------------------
    # Storage Accounts
    # ------------------------------------------------------------------

    def list_storage_accounts(self) -> list[dict]:
        """Return storage accounts in the active subscription."""
        self._require_login()
        if not self._subscription_id:
            raise RuntimeError("No subscription selected. Call .pick_subscription() first.")
        client = StorageManagementClient(self.credential, self._subscription_id)
        return [
            {
                "name": sa.name,
                "resource_group": sa.id.split("/")[4] if sa.id else "",
                "location": sa.location,
                "kind": sa.kind,
                "sku": sa.sku.name if sa.sku else "",
            }
            for sa in client.storage_accounts.list()
        ]

    def pick_storage_account(self, fresh: bool = False) -> str:
        """
        Interactive prompt to choose a storage account.
        Remembers last choice — just press Enter to reuse it.

        Args:
            fresh: If True, ignore the last-used choice and always prompt.
        """
        accounts = self.list_storage_accounts()
        if not accounts:
            raise RuntimeError("No storage accounts found in this subscription.")

        last = None if fresh else self._session.get("account_name")

        print("\n🗄️  Available Storage Accounts:")
        for i, a in enumerate(accounts):
            marker = "  ◀ last used" if (a["name"] == last and not fresh) else ""
            print(f"  [{i+1}] {a['name']}  ({a['location']}, {a['sku']}){marker}")

        if last and not fresh:
            prompt = f"\nEnter number (or press Enter to reuse '{last}'): "
        else:
            prompt = "\nEnter number (or press Enter for [1]): "

        choice = input(prompt).strip()

        if not choice and last and any(a["name"] == last for a in accounts):
            selected = last
        else:
            idx = (int(choice) - 1) if choice.isdigit() else 0
            selected = accounts[idx]["name"]

        print(f"\n✅ Selected storage account: {selected}\n")
        _save_session({"account_name": selected})
        return selected

    # ------------------------------------------------------------------
    # Containers
    # ------------------------------------------------------------------

    def list_containers(self, account_name: str) -> list[str]:
        """List all blob containers in a storage account."""
        self._require_login()
        url = f"https://{account_name}.blob.core.windows.net"
        client = BlobServiceClient(account_url=url, credential=self.credential)
        return [c["name"] for c in client.list_containers()]

    def pick_container(self, account_name: str, fresh: bool = False) -> str:
        """
        Interactive prompt to choose a container.
        Remembers last choice — just press Enter to reuse it.

        Args:
            fresh: If True, ignore the last-used choice and always prompt.
        """
        containers = self.list_containers(account_name)
        if not containers:
            raise RuntimeError(f"No containers found in storage account '{account_name}'.")

        last = None if fresh else self._session.get("container")

        print(f"\n📦 Containers in '{account_name}':")
        for i, c in enumerate(containers):
            marker = "  ◀ last used" if (c == last and not fresh) else ""
            print(f"  [{i+1}] {c}{marker}")

        if last and last in containers and not fresh:
            prompt = f"\nEnter number (or press Enter to reuse '{last}'): "
        else:
            prompt = "\nEnter number (or press Enter for [1]): "

        choice = input(prompt).strip()

        if not choice and last and last in containers:
            selected = last
        else:
            idx = (int(choice) - 1) if choice.isdigit() else 0
            selected = containers[idx]

        print(f"\n✅ Selected container: {selected}\n")
        _save_session({"container": selected})
        return selected

    # ------------------------------------------------------------------
    # Table Discovery & Selection
    # ------------------------------------------------------------------

    # ------------------------------------------------------------------
    # Tree-Based Directory Browsing & Selection (Strictly No Pre-Scanning)
    # ------------------------------------------------------------------

    def list_folders(
        self,
        account_name: str,
        container: str,
        prefix: str = "",
    ) -> list[str]:
        """
        Instantly list direct subfolders inside a container or prefix path
        using Azure directory delimiters (delimiter='/') in < 50ms. Zero file scanning.

        Args:
            account_name: Storage account name.
            container: Blob container name.
            prefix: Optional folder prefix (e.g. 'silver' or 'silver/orders').

        Returns:
            Sorted list of subfolder paths (e.g. ['silver/orders', 'silver/customers']).
        """
        self._require_login()
        url = f"https://{account_name}.blob.core.windows.net"
        client = BlobServiceClient(account_url=url, credential=self.credential)
        container_client = client.get_container_client(container)

        clean_prefix = prefix.strip("/")
        search_prefix = f"{clean_prefix}/" if clean_prefix else ""

        subfolders = []
        for item in container_client.walk_blobs(name_starts_with=search_prefix, delimiter="/"):
            if hasattr(item, "name") and item.name:
                folder_name = item.name.rstrip("/")
                if folder_name and folder_name != clean_prefix:
                    subfolders.append(folder_name)

        return sorted(list(set(subfolders)))

    def inspect_table(
        self,
        account_name: str,
        container: str,
        folder_path: str,
    ) -> dict:
        """
        Check if a specifically selected folder path is a Delta or Parquet table.
        Called ONLY after the user has selected a folder path.

        Args:
            account_name: Storage account name.
            container: Blob container name.
            folder_path: Path inside container to inspect (e.g. 'silver/orders').

        Returns:
            Dict with table status metadata.
        """
        self._require_login()
        url = f"https://{account_name}.blob.core.windows.net"
        client = BlobServiceClient(account_url=url, credential=self.credential)
        container_client = client.get_container_client(container)

        clean_path = folder_path.strip("/")
        search_prefix = f"{clean_path}/" if clean_path else ""
        delta_log_prefix = f"{clean_path}/_delta_log/" if clean_path else "_delta_log/"

        blobs_sample = []
        for b in container_client.list_blobs(name_starts_with=search_prefix):
            blobs_sample.append(b.name)
            if len(blobs_sample) >= 30:
                break

        is_delta = any(b.startswith(delta_log_prefix) for b in blobs_sample)
        is_parquet = False
        if not is_delta:
            for b in blobs_sample:
                if b.lower().endswith((".parquet", ".pq")):
                    rel = b[len(search_prefix):]
                    parts = rel.split("/")
                    if len(parts) == 1 or all("=" in p for p in parts[:-1]):
                        is_parquet = True
                        break

        if is_delta:
            t_type = "Delta"
        elif is_parquet:
            t_type = "Parquet"
        else:
            t_type = "Directory / Unknown"

        return {
            "folder_path": clean_path if clean_path else "/",
            "is_table": is_delta or is_parquet,
            "table_type": t_type,
            "full_path": self.build_path(account_name, container, clean_path),
        }

    def pick_folder(
        self,
        account_name: str,
        container: str,
        start_path: str = "",
        fresh: bool = False,
    ) -> str:
        """
        Tree-based interactive directory browser. Lists subfolders level-by-level
        using directory delimiters. Strictly NO pre-scanning of tables until user
        chooses to scan a folder.

        Args:
            account_name: Storage account name.
            container: Blob container name.
            start_path: Starting path inside container.
            fresh: If True, ignore saved last-used choice.
        """
        last = None if fresh else self._session.get("table_path")
        current_path = start_path.strip("/")

        while True:
            subfolders = self.list_folders(account_name, container, prefix=current_path)
            display_path = current_path if current_path else f"(container root: {container})"

            print(f"\n📂 Current Directory: '{display_path}'")
            print("Options:")
            print(f"  [0] 🔍 Scan '{display_path}' for tables")

            for i, sf in enumerate(subfolders):
                sf_name = sf.split("/")[-1]
                marker = "  ◀ last used" if (sf == last and not fresh) else ""
                print(f"  [{i+1}] 📁 {sf_name}/  ({sf}){marker}")

            print("  [B] ⬅️ Go back to parent folder")
            print("  [M] ✏️ Enter manual path string directly")

            prompt = "\nEnter selection (0 = scan current folder for tables, number = open folder, B = back, M = manual): "
            choice = input(prompt).strip()

            if choice == "0":
                selected = self.scan_and_pick_table(account_name, container, prefix=current_path, fresh=fresh)
                break
            elif choice.upper() == "B":
                if "/" in current_path:
                    current_path = "/".join(current_path.split("/")[:-1])
                else:
                    current_path = ""
            elif choice.upper() == "M":
                selected = input("Enter manual table path inside container (e.g. silver/orders): ").strip()
                break
            elif choice.isdigit() and 1 <= int(choice) <= len(subfolders):
                current_path = subfolders[int(choice) - 1]
            elif choice and not choice.isdigit():
                selected = choice
                break
            else:
                if last:
                    selected = last
                    break
                selected = self.scan_and_pick_table(account_name, container, prefix=current_path, fresh=fresh)
                break

        print(f"\n✅ Selected table path: {selected}")
        info = self.inspect_table(account_name, container, selected)
        print(f"  Format: {'✅ ' + info['table_type'] if info['is_table'] else '📁 Folder'}\n")

        _save_session({"table_path": selected})
        return selected

    def scan_and_pick_table(
        self,
        account_name: str,
        container: str,
        prefix: str = "",
        fresh: bool = False,
    ) -> str:
        """
        Scan ONLY inside a specifically selected folder prefix for Delta/Parquet tables,
        then list discovered table options for user selection.
        """
        clean_prefix = prefix.strip("/")
        display_prefix = clean_prefix if clean_prefix else f"(container root: {container})"

        print(f"\n🔍 Scanning for tables inside '{display_prefix}'...")
        tables = self.list_tables(account_name, container, prefix=clean_prefix, as_df=False)

        last = None if fresh else self._session.get("table_path")

        print(f"\n📊 Discovered {len(tables)} Table candidate(s) in '{display_prefix}':")
        print(f"  [0] ✏️  Use '{display_prefix}' directly as table path")

        for i, t in enumerate(tables):
            marker = "  ◀ last used" if (t["folder_path"] == last and not fresh) else ""
            print(f"  [{i+1}] {t['folder_path']}  ({t['table_type']}){marker}")

        prompt = f"\nEnter selection (0 = use '{display_prefix}' directly, number = pick table): "
        choice = input(prompt).strip()

        if choice == "0" or not choice:
            return clean_prefix
        elif choice.isdigit() and 1 <= int(choice) <= len(tables):
            return tables[int(choice) - 1]["folder_path"]
        else:
            return choice

    def pick_table(
        self,
        account_name: str,
        container: str,
        start_path: str = "",
        fresh: bool = False,
    ) -> str:
        """
        Interactive tree-based table picker. Strictly lists directory folders
        without scanning for tables across the container.
        """
        return self.pick_folder(account_name, container, start_path=start_path, fresh=fresh)

    def list_tables(
        self,
        account_name: str,
        container: str,
        prefix: str = "",
        as_df: bool = True,
    ) -> Union[pd.DataFrame, list[dict]]:
        """
        List immediate subfolders under prefix path using directory delimiters.
        Does NOT perform full container file scanning.
        """
        folders = self.list_folders(account_name, container, prefix=prefix)
        tables = []
        for f in folders:
            info = self.inspect_table(account_name, container, f)
            t_name = f.split("/")[-1] if f else "(root)"
            tables.append({
                "table_name": t_name,
                "table_type": info["table_type"],
                "folder_path": f,
                "full_path": info["full_path"],
            })
        if as_df:
            return pd.DataFrame(tables)
        return tables

    # ------------------------------------------------------------------
    # Storage Options (for deltalake / DuckDB)
    # ------------------------------------------------------------------

    def get_storage_options(self, account_name: str, read_only: bool = True) -> dict:
        """
        Returns storage_options dict for use with DeltaTable() and DuckDBEngine.
        Token is refreshed automatically from cache — no MFA needed.

        Args:
            read_only: If True (default), marks the options as read-only.
                       Pass to DeltaExplorer(path, opts, read_only=opts.get('_read_only'))
                       or use READ_ONLY constant in notebooks for an easy toggle.
        """
        self._require_login()
        token = self.credential.get_token("https://storage.azure.com/.default").token
        return {
            "azure_storage_account_name": account_name,
            "azure_storage_token": token,
            "_read_only": read_only,   # consumed by DeltaExplorer, not sent to SDK
        }

    # ------------------------------------------------------------------
    # Convenience: build abfss path
    # ------------------------------------------------------------------

    @staticmethod
    def build_path(account_name: str, container: str, table_path: str) -> str:
        """
        Build an abfss:// URI for a Delta table.

        Example:
            build_path("myaccount", "mycontainer", "silver/orders")
            -> "abfss://mycontainer@myaccount.dfs.core.windows.net/silver/orders"
        """
        table_path = table_path.lstrip("/")
        return f"abfss://{container}@{account_name}.dfs.core.windows.net/{table_path}"
