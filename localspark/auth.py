"""
LocalSpark - Azure Delta Lake Explorer
Authenticate with Azure using MFA, then browse subscriptions,
storage accounts, containers, and Delta tables.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Optional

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
