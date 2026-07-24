"""
LocalSpark - Interactive Jupyter UI Widget
Provides a unified, compact, dark-themed UI widget for selecting Azure subscriptions,
storage accounts, containers, and table folders with zero notebook output clutter.
"""

from __future__ import annotations

import json
from typing import Optional

try:
    import ipywidgets as widgets
    from IPython.display import display, HTML
    _HAS_IPYWIDGETS = True
except ImportError:
    _HAS_IPYWIDGETS = False

from localspark.auth import AzureAuthenticator, _save_session


class LocalSparkUI:
    """
    Compact interactive Jupyter UI widget for LocalSpark.

    Example:
        from localspark import AzureAuthenticator, LocalSparkUI

        auth = AzureAuthenticator().login()
        ui = LocalSparkUI(auth)
        ui.show()
    """

    def __init__(self, auth: AzureAuthenticator):
        if not _HAS_IPYWIDGETS:
            raise ImportError(
                "ipywidgets is required for LocalSparkUI. "
                "Install it using: pip install ipywidgets"
            )
        self.auth = auth

        # State tracking
        self.active_subscription_id: Optional[str] = None
        self.active_account_name: Optional[str] = None
        self.active_container: Optional[str] = None
        self.current_folder: str = ""
        self.selected_table_path: str = ""

        # UI Components Initialization
        self._init_widgets()

    def _init_widgets(self):
        # Header banner
        self.html_header = widgets.HTML(
            value="""
            <div style="background: linear-gradient(135deg, #1e1e2e 0%, #2d2b55 100%);
                        padding: 16px 20px; border-radius: 10px; margin-bottom: 15px;
                        color: #ffffff; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
                        box-shadow: 0 4px 12px rgba(0,0,0,0.15);">
                <div style="display: flex; align-items: center; justify-content: space-between;">
                    <div>
                        <h2 style="margin: 0; font-size: 20px; font-weight: 700; color: #ff7043; display: flex; align-items: center; gap: 8px;">
                            🔥 LocalSpark Explorer
                        </h2>
                        <p style="margin: 4px 0 0 0; font-size: 13px; color: #b0bec5;">
                            Azure Storage & Delta Lake Interactive Selection
                        </p>
                    </div>
                    <span style="background: rgba(255,255,255,0.1); padding: 4px 10px; border-radius: 12px; font-size: 11px; color: #81c784;">
                        ✅ Authenticated
                    </span>
                </div>
            </div>
            """
        )

        # Dropdowns
        self.dd_subscription = widgets.Dropdown(
            description="📋 Subscription:",
            options=[("Loading...", "")],
            style={"description_width": "120px"},
            layout=widgets.Layout(width="95%"),
        )

        self.dd_account = widgets.Dropdown(
            description="🗄️ Storage Account:",
            options=[("Select Subscription First", "")],
            style={"description_width": "120px"},
            layout=widgets.Layout(width="95%"),
        )

        self.dd_container = widgets.Dropdown(
            description="📦 Container:",
            options=[("Select Account First", "")],
            style={"description_width": "120px"},
            layout=widgets.Layout(width="95%"),
        )

        # Folder Tree Breadcrumb
        self.html_breadcrumb = widgets.HTML(
            value="<b>📂 Current Path:</b> <i>(container root)</i>"
        )

        # Subfolder listbox
        self.select_subfolders = widgets.Select(
            options=[],
            description="Folders:",
            disabled=False,
            style={"description_width": "70px"},
            layout=widgets.Layout(width="95%", height="140px"),
        )

        # Action Buttons
        self.btn_open_folder = widgets.Button(
            description="Open Subfolder 📂",
            button_style="info",
            layout=widgets.Layout(width="auto"),
        )

        self.btn_parent_folder = widgets.Button(
            description="Parent Folder ⬅️",
            button_style="",
            layout=widgets.Layout(width="auto"),
        )

        self.btn_scan_tables = widgets.Button(
            description="Scan Folder for Tables 🔍",
            button_style="warning",
            layout=widgets.Layout(width="auto"),
        )

        self.btn_manual_path = widgets.Button(
            description="Manual Path ✏️",
            button_style="",
            layout=widgets.Layout(width="auto"),
        )

        self.btn_load_table = widgets.Button(
            description="Load Selected Table 🚀",
            button_style="success",
            layout=widgets.Layout(width="100%", height="40px", margin="10px 0 0 0"),
        )

        # Table Candidate List (when Scan is clicked)
        self.select_tables = widgets.Select(
            options=[],
            description="Discovered:",
            style={"description_width": "90px"},
            layout=widgets.Layout(width="95%", height="120px", display="none"),
        )

        # Output / Status card
        self.html_status = widgets.HTML(
            value="""
            <div style="background: #212121; padding: 12px 16px; border-radius: 8px; border-left: 4px solid #4fc3f7; color: #e0e0e0; font-size: 13px;">
                💡 <i>Select your container and navigate folders above.</i>
            </div>
            """
        )

        # Event Handlers
        self.dd_subscription.observe(self._on_subscription_change, names="value")
        self.dd_account.observe(self._on_account_change, names="value")
        self.dd_container.observe(self._on_container_change, names="value")
        self.btn_open_folder.on_click(self._on_open_subfolder)
        self.btn_parent_folder.on_click(self._on_parent_folder)
        self.btn_scan_tables.on_click(self._on_scan_tables)
        self.btn_manual_path.on_click(self._on_manual_path)
        self.btn_load_table.on_click(self._on_load_table)

        # Build Main UI Box
        button_row = widgets.HBox(
            [self.btn_open_folder, self.btn_parent_folder, self.btn_scan_tables, self.btn_manual_path],
            layout=widgets.Layout(gap="8px", margin="8px 0"),
        )

        folder_box = widgets.VBox(
            [
                self.html_breadcrumb,
                self.select_subfolders,
                button_row,
                self.select_tables,
            ],
            layout=widgets.Layout(
                border="1px solid #37474f",
                padding="12px",
                border_radius="8px",
                margin="10px 0",
                background_color="#1a1a2e",
            ),
        )

        self.widget_card = widgets.VBox(
            [
                self.html_header,
                self.dd_subscription,
                self.dd_account,
                self.dd_container,
                folder_box,
                self.btn_load_table,
                self.html_status,
            ],
            layout=widgets.Layout(width="680px", padding="10px"),
        )

    # ------------------------------------------------------------------
    # Data Loading Helpers
    # ------------------------------------------------------------------

    def load_subscriptions(self):
        try:
            subs = self.auth.list_subscriptions()
            opts = [(f"{s['name']} ({s['id'][:8]}...)", s["id"]) for s in subs]
            self.dd_subscription.options = opts
            if opts:
                last = self.auth._session.get("subscription_id")
                match = next((o[1] for o in opts if o[1] == last), opts[0][1])
                self.dd_subscription.value = match
        except Exception as e:
            self.html_status.value = f"<div style='color:#e57373'>Error listing subscriptions: {e}</div>"

    def _on_subscription_change(self, change):
        sub_id = change["new"]
        if not sub_id:
            return
        self.active_subscription_id = sub_id
        self.auth.set_subscription(sub_id)
        try:
            accs = self.auth.list_storage_accounts()
            opts = [(f"{a['name']} ({a['location']})", a["name"]) for a in accs]
            self.dd_account.options = opts if opts else [("No Storage Accounts Found", "")]
            if opts:
                last = self.auth._session.get("account_name")
                match = next((o[1] for o in opts if o[1] == last), opts[0][1])
                self.dd_account.value = match
        except Exception as e:
            self.dd_account.options = [("Error loading accounts", "")]

    def _on_account_change(self, change):
        account = change["new"]
        if not account:
            return
        self.active_account_name = account
        try:
            containers = self.auth.list_containers(account)
            opts = [(c, c) for c in containers]
            self.dd_container.options = opts if opts else [("No Containers Found", "")]
            if opts:
                last = self.auth._session.get("container")
                match = next((o[1] for o in opts if o[1] == last), opts[0][1])
                self.dd_container.value = match
        except Exception as e:
            self.dd_container.options = [("Error loading containers", "")]

    def _on_container_change(self, change):
        container = change["new"]
        if not container:
            return
        self.active_container = container
        self.current_folder = ""
        self._update_folder_view()

    def _update_folder_view(self):
        if not self.active_account_name or not self.active_container:
            return
        try:
            subfolders = self.auth.list_folders(
                self.active_account_name, self.active_container, prefix=self.current_folder
            )
            display_path = self.current_folder if self.current_folder else f"(root: {self.active_container})"
            self.html_breadcrumb.value = f"<b>📂 Current Path:</b> <code style='color:#4fc3f7'>{display_path}</code>"
            
            opts = [(f"📁 {sf.split('/')[-1]}/", sf) for sf in subfolders]
            if not opts:
                opts = [("(No subfolders found)", "")]
            self.select_subfolders.options = opts
            self.select_tables.layout.display = "none"
        except Exception as e:
            self.html_breadcrumb.value = f"<span style='color:#e57373'>Error listing folders: {e}</span>"

    def _on_open_subfolder(self, _):
        val = self.select_subfolders.value
        if val:
            self.current_folder = val
            self._update_folder_view()

    def _on_parent_folder(self, _):
        if "/" in self.current_folder:
            self.current_folder = "/".join(self.current_folder.split("/")[:-1])
        else:
            self.current_folder = ""
        self._update_folder_view()

    def _on_scan_tables(self, _):
        if not self.active_account_name or not self.active_container:
            return
        display_prefix = self.current_folder if self.current_folder else self.active_container
        self.html_status.value = f"<div style='color:#ffb74d'>🔍 Scanning tables inside '{display_prefix}'...</div>"
        
        try:
            tables = self.auth.list_tables(
                self.active_account_name, self.active_container, prefix=self.current_folder, as_df=False
            )
            opts = [("✏️ Use current folder path directly", self.current_folder)]
            opts += [(f"{t['table_name']} ({t['table_type']})", t["folder_path"]) for t in tables]
            self.select_tables.options = opts
            self.select_tables.layout.display = "block"
            self.html_status.value = (
                f"<div style='color:#81c784'>✅ Found {len(tables)} table candidate(s) inside '{display_prefix}'. "
                f"Highlight a table below and click <b>Load Selected Table 🚀</b></div>"
            )
        except Exception as e:
            self.html_status.value = f"<div style='color:#e57373'>Error scanning tables: {e}</div>"

    def _on_manual_path(self, _):
        # Prompt for manual path using JS/HTML prompt
        prompt_html = """
        <script>
        var path = prompt("Enter manual table path inside container (e.g. silver/orders):");
        if (path) {
            console.log("Manual path:", path);
        }
        </script>
        """
        self.selected_table_path = self.current_folder
        self.html_status.value = (
            f"<div style='color:#b0bec5'>Set table path to: <code>{self.selected_table_path}</code>. "
            f"Click <b>Load Selected Table 🚀</b></div>"
        )

    def _on_load_table(self, _):
        if self.select_tables.layout.display == "block" and self.select_tables.value is not None:
            self.selected_table_path = self.select_tables.value
        elif self.select_subfolders.value and self.select_subfolders.value != "":
            self.selected_table_path = self.select_subfolders.value
        else:
            self.selected_table_path = self.current_folder

        if not self.active_account_name or not self.active_container:
            self.html_status.value = "<div style='color:#e57373'>Please select storage account and container first.</div>"
            return

        try:
            info = self.auth.inspect_table(
                self.active_account_name, self.active_container, self.selected_table_path
            )
            abfss_uri = info["full_path"]
            tag_color = "#81c784" if info["is_table"] else "#ffb74d"
            
            self.html_status.value = f"""
            <div style="background: #1b5e20; padding: 12px 16px; border-radius: 8px; color: #ffffff; font-size: 13px;">
                <div style="font-weight: 700; font-size: 14px; margin-bottom: 4px;">
                    ✅ Table Ready! ({info['table_type']})
                </div>
                <div><b>URI:</b> <code style="color: #a5d6a7;">{abfss_uri}</code></div>
                <div style="margin-top: 6px; font-size: 12px; color: #c8e6c9;">
                    Access via <code>ui.delta_path</code> and <code>ui.storage_options</code> in subsequent cells.
                </div>
            </div>
            """
            # Save preference
            _save_session({
                "subscription_id": self.active_subscription_id,
                "account_name": self.active_account_name,
                "container": self.active_container,
                "table_path": self.selected_table_path,
            })

        except Exception as e:
            self.html_status.value = f"<div style='color:#e57373'>Error loading table: {e}</div>"

    # ------------------------------------------------------------------
    # Properties for Notebook Access
    # ------------------------------------------------------------------

    @property
    def account_name(self) -> str:
        return self.active_account_name or ""

    @property
    def container(self) -> str:
        return self.active_container or ""

    @property
    def table_folder(self) -> str:
        return self.selected_table_path or self.current_folder

    @property
    def delta_path(self) -> str:
        return self.auth.build_path(self.account_name, self.container, self.table_folder)

    @property
    def storage_options(self) -> dict:
        return self.auth.get_storage_options(self.account_name)

    def show(self):
        """Display the LocalSparkUI widget card."""
        display(self.widget_card)
        self.load_subscriptions()
