"""Tkinter GUI for the permission-aware MCP client.

The GUI is a view over PermissionAwareClient:
  * Tools tab       -> list tools, fill schema fields, call with policy gate.
  * Permissions tab -> inspect/edit policy rules.
  * Approvals tab   -> review pending sensitive operations.
  * Audit tab       -> security decisions and outcomes.

All MCP calls run on a background asyncio loop; Tk widgets are only touched
from the main thread through root.after().
"""

from __future__ import annotations

import argparse
import asyncio
import concurrent.futures
import json
import queue
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk
from tkinter.scrolledtext import ScrolledText
from typing import Any, Callable, Coroutine

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from mcp.types import ElicitResult, InitializeResult, Prompt, Resource, Tool  # noqa: E402

from module_04_custom_mcp_client.config import ClientConfig  # noqa: E402
from module_06_mcp_security.base_client.approval_manager import ApprovalRequest  # noqa: E402
from module_06_mcp_security.base_client.client import PermissionAwareClient  # noqa: E402
from module_06_mcp_security.gui_client.approvals_view import ApprovalsView  # noqa: E402
from module_06_mcp_security.gui_client.audit_view import AuditView  # noqa: E402
from module_06_mcp_security.gui_client.permissions_view import PermissionsView  # noqa: E402
from shared.helpers import configure_console, load_environment, tool_result_text  # noqa: E402

SECURE_SERVER = (
    PROJECT_ROOT / "module_06_mcp_security" / "servers" / "secure_demo_server.py"
)
WORKSPACE = PROJECT_ROOT / "module_06_mcp_security" / "servers" / "workspace"


class AsyncWorker:
    """One asyncio loop on a daemon thread."""

    def __init__(self) -> None:
        self.loop = asyncio.new_event_loop()
        self._thread = threading.Thread(
            target=self._run, name="mcp-security-gui", daemon=True
        )
        self._thread.start()

    def _run(self) -> None:
        asyncio.set_event_loop(self.loop)
        self.loop.run_forever()

    def submit(
        self,
        coro: Coroutine[Any, Any, Any],
        on_success: Callable[[Any], None],
        on_error: Callable[[Exception], None],
    ) -> None:
        future = asyncio.run_coroutine_threadsafe(coro, self.loop)

        def done(f: concurrent.futures.Future[Any]) -> None:
            try:
                result = f.result()
            except Exception as exc:  # noqa: BLE001
                on_error(exc)
            else:
                on_success(result)

        future.add_done_callback(done)

    def stop(self) -> None:
        self.loop.call_soon_threadsafe(self.loop.stop)
        self._thread.join(timeout=5)


class MCPGuiApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.worker = AsyncWorker()
        self.client: PermissionAwareClient | None = None
        self.tools_by_name: dict[str, Tool] = {}
        self.tool_entries: dict[str, ttk.Entry] = {}
        self._approval_queue: queue.Queue[
            tuple[ApprovalRequest, concurrent.futures.Future[bool]]
        ] = queue.Queue()
        self._pending: dict[str, concurrent.futures.Future[bool]] = {}

        root.title("MCP Security GUI Client")
        root.geometry("1100x760")
        self._build_ui()
        root.protocol("WM_DELETE_WINDOW", self.on_close)
        self._poll_approvals()

    # ------------------------------------------------------------------- UI
    def _build_ui(self) -> None:
        top = ttk.Frame(self.root, padding=8)
        top.pack(fill="x")
        self.connect_button = ttk.Button(
            top, text="Connect", command=self.connect
        )
        self.connect_button.pack(side="left", padx=2)
        self.disconnect_button = ttk.Button(
            top, text="Disconnect", command=self.disconnect, state="disabled"
        )
        self.disconnect_button.pack(side="left", padx=2)
        self.status_var = tk.StringVar(value="Disconnected")
        ttk.Label(top, textvariable=self.status_var).pack(side="left", padx=8)

        notebook = ttk.Notebook(self.root)
        notebook.pack(fill="both", expand=True, padx=8)
        self._build_tools_tab(notebook)
        self.permissions_view = PermissionsView(notebook)
        notebook.add(self.permissions_view, text="Permissions")
        self.approvals_view = ApprovalsView(notebook, on_decide=self._decide_approval)
        notebook.add(self.approvals_view, text="Approvals")
        self.audit_view = AuditView(notebook)
        notebook.add(self.audit_view, text="Audit")

    def _build_tools_tab(self, notebook: ttk.Notebook) -> None:
        tab = ttk.Frame(notebook, padding=4)
        notebook.add(tab, text="Tools")

        left = ttk.Frame(tab)
        left.pack(side="left", fill="y")
        self.tools_list = tk.Listbox(left, width=38, exportselection=False)
        self.tools_list.pack(fill="y", expand=True)
        self.tools_list.bind("<<ListboxSelect>>", self._on_tool_selected)

        right = ttk.Frame(tab, padding=(8, 0))
        right.pack(side="left", fill="both", expand=True)
        self.tool_desc = ttk.Label(right, text="", wraplength=620)
        self.tool_desc.pack(anchor="w")
        self.schema_frame = ttk.LabelFrame(right, text="Arguments")
        self.schema_frame.pack(fill="x", pady=6)
        ttk.Button(right, text="Call Tool", command=self.call_tool).pack(anchor="w")
        self.result_text = ScrolledText(right, height=12, state="disabled", wrap="word")
        self.result_text.pack(fill="both", expand=True, pady=(6, 0))

    def _set_result(self, text: str) -> None:
        self.result_text.configure(state="normal")
        self.result_text.delete("1.0", "end")
        self.result_text.insert("1.0", text)
        self.result_text.configure(state="disabled")

    def _set_status(self, text: str) -> None:
        self.status_var.set(text)

    def _ui(self, callback: Callable[[], None]) -> None:
        try:
            self.root.after(0, callback)
        except tk.TclError:
            # The window was destroyed while a background task finished.
            pass

    def _error(self, exc: Exception) -> None:
        def show() -> None:
            self._set_status(f"Error: {exc}")
            self._set_result(f"{type(exc).__name__}: {exc}")
            messagebox.showerror("MCP security GUI", str(exc))

        self._ui(show)

    # ------------------------------------------------------------ connection
    def connect(self) -> None:
        if self.client is not None:
            return
        self._set_status("Connecting...")
        self.worker.submit(self._connect_async(), self._connected, self._error)

    async def _connect_async(self) -> tuple:
        config = ClientConfig(server_script=SECURE_SERVER, workspace=WORKSPACE)
        client = PermissionAwareClient(
            config,
            approval_callback=self._approval_callback,
            elicitation_handler=self._elicitation_handler,
        )
        init = await client.connect()
        tools = await client.list_tools()
        resources = await client.list_resources()
        prompts = await client.list_prompts()
        return client, init, tools, resources, prompts

    def _connected(self, payload: tuple) -> None:
        client, init, tools, resources, prompts = payload

        def apply() -> None:
            self.client = client
            self.tools_by_name = {tool.name: tool for tool in tools}
            self.tools_list.delete(0, "end")
            for tool in tools:
                self.tools_list.insert("end", tool.name)
            self.permissions_view.set_policy(client.policy)
            self.audit_view.set_audit(client.permissions.audit)
            self.connect_button.configure(state="disabled")
            self.disconnect_button.configure(state="normal")
            self._set_status(
                f"Connected: {init.server_info.name} {init.server_info.version}"
            )
            self._set_result(
                f"Connected to {init.server_info.name}\n"
                f"Tools: {len(tools)} | Resources: {len(resources)} | Prompts: {len(prompts)}\n"
                f"Policy: {len(client.policy.rules)} rules"
            )

        self._ui(apply)

    def disconnect(self) -> None:
        if self.client is None:
            return
        for future in list(self._pending.values()):
            future.set_result(False)
        self._pending.clear()
        client = self.client
        self.worker.submit(client.close(), lambda _: self._ui(self._disconnected), self._error)

    def _disconnected(self) -> None:
        self.client = None
        self.connect_button.configure(state="normal")
        self.disconnect_button.configure(state="disabled")
        self._set_status("Disconnected")
        self.audit_view.refresh()

    # --------------------------------------------------------------- tools
    def _on_tool_selected(self, event: object = None) -> None:
        selection = self.tools_list.curselection()
        if not selection:
            return
        tool = self.tools_by_name.get(self.tools_list.get(selection[0]))
        if tool is None:
            return
        self.tool_desc.configure(text=tool.description or "(no description)")
        for child in self.schema_frame.winfo_children():
            child.destroy()
        self.tool_entries.clear()
        schema = tool.input_schema or {}
        required = set(schema.get("required", []))
        for row, (name, spec) in enumerate(schema.get("properties", {}).items()):
            label = f"{name} ({spec.get('type', 'any')}){' *' if name in required else ''}"
            ttk.Label(self.schema_frame, text=label).grid(
                row=row, column=0, sticky="w", padx=4, pady=2
            )
            entry = ttk.Entry(self.schema_frame, width=52)
            entry.grid(row=row, column=1, sticky="ew", padx=4, pady=2)
            self.tool_entries[name] = entry
        self.schema_frame.columnconfigure(1, weight=1)

    def call_tool(self) -> None:
        if self.client is None:
            return
        selection = self.tools_list.curselection()
        if not selection:
            messagebox.showinfo("MCP", "Select a tool first.")
            return
        name = self.tools_list.get(selection[0])
        tool = self.tools_by_name[name]
        arguments: dict[str, Any] = {}
        for arg, entry in self.tool_entries.items():
            raw = entry.get()
            if raw == "":
                continue
            spec = (tool.input_schema or {}).get("properties", {}).get(arg, {})
            arguments[arg] = _parse(raw, spec.get("type"))

        self._set_status(f"Calling {name}...")
        self.worker.submit(
            self.client.call_tool(name, arguments),
            lambda result: self._ui(
                lambda: (
                    self._set_result(tool_result_text(result)),
                    self._set_status("Ready"),
                    self.audit_view.refresh(),
                )
            ),
            self._error,
        )

    # ------------------------------------------------------------ approvals
    async def _approval_callback(self, request: ApprovalRequest) -> bool:
        future: concurrent.futures.Future[bool] = concurrent.futures.Future()
        self._approval_queue.put((request, future))
        return await asyncio.wrap_future(future)

    def _poll_approvals(self) -> None:
        while True:
            try:
                request, future = self._approval_queue.get_nowait()
            except queue.Empty:
                break
            self._pending[request.id] = future
            self.approvals_view.add_request(request)
        self.root.after(200, self._poll_approvals)

    def _decide_approval(self, request_id: str, approved: bool) -> None:
        future = self._pending.pop(request_id, None)
        if future is not None:
            future.set_result(approved)
        self.audit_view.refresh()

    # ---------------------------------------------------------- elicitation
    async def _elicitation_handler(self, context: Any, params: Any) -> ElicitResult:
        if getattr(params, "mode", "form") == "url":
            future: concurrent.futures.Future[bool] = concurrent.futures.Future()
            message = getattr(params, "message", "")
            url = getattr(params, "url", "")
            self.root.after(
                0,
                lambda: future.set_result(
                    messagebox.askyesno(
                        "MCP URL Elicitation",
                        f"{message}\n\n{url}\n\nDid you complete it?",
                    )
                ),
            )
            completed = await asyncio.wrap_future(future)
            return ElicitResult(action="accept" if completed else "decline")

        future_result: concurrent.futures.Future[ElicitResult] = concurrent.futures.Future()
        self.root.after(
            0, lambda: self._show_elicitation_dialog(params, future_result)
        )
        return await asyncio.wrap_future(future_result)

    def _show_elicitation_dialog(
        self, params: Any, future: concurrent.futures.Future[ElicitResult]
    ) -> None:
        schema = getattr(params, "requested_schema", {}) or {}
        properties = schema.get("properties", {})
        required = set(schema.get("required", []))

        dialog = tk.Toplevel(self.root)
        dialog.title("MCP Elicitation")
        ttk.Label(
            dialog, text=getattr(params, "message", "Input requested"), wraplength=460
        ).pack(anchor="w", padx=8, pady=6)

        widgets: dict[str, tuple[Any, dict[str, Any]]] = {}
        for name, spec in properties.items():
            row = ttk.Frame(dialog)
            row.pack(fill="x", padx=8, pady=2)
            label = f"{name} ({spec.get('type', 'string')}){' *' if name in required else ''}"
            ttk.Label(row, text=label, width=28).pack(side="left")
            if spec.get("type") == "boolean":
                variable = tk.BooleanVar(value=False)
                widget: Any = ttk.Checkbutton(row, variable=variable)
                widget.variable = variable  # type: ignore[attr-defined]
            else:
                widget = ttk.Entry(row, width=36)
            widget.pack(side="left", fill="x", expand=True)
            widgets[name] = (widget, spec)

        def finish(result: ElicitResult) -> None:
            dialog.destroy()
            if not future.done():
                future.set_result(result)

        def submit() -> None:
            content: dict[str, Any] = {}
            for name, (widget, spec) in widgets.items():
                if spec.get("type") == "boolean":
                    value: Any = widget.variable.get()
                else:
                    raw = widget.get()
                    if raw == "" and name not in required:
                        continue
                    value = _parse(raw, spec.get("type"))
                content[name] = value
            missing = required - set(content)
            if missing:
                messagebox.showwarning(
                    "Elicitation", f"Missing required fields: {sorted(missing)}"
                )
                return
            finish(ElicitResult(action="accept", content=content))

        buttons = ttk.Frame(dialog)
        buttons.pack(fill="x", padx=8, pady=6)
        ttk.Button(buttons, text="Submit", command=submit).pack(side="left")
        ttk.Button(
            buttons, text="Cancel", command=lambda: finish(ElicitResult(action="cancel"))
        ).pack(side="left", padx=4)
        dialog.protocol(
            "WM_DELETE_WINDOW", lambda: finish(ElicitResult(action="cancel"))
        )

    # -------------------------------------------------------------- lifecycle
    def shutdown(self) -> None:
        for future in list(self._pending.values()):
            if not future.done():
                future.set_result(False)
        self._pending.clear()
        if self.client is not None:
            try:
                future = asyncio.run_coroutine_threadsafe(
                    self.client.close(), self.worker.loop
                )
                future.result(timeout=15)
            except Exception:  # noqa: BLE001 - best effort
                pass
            self.client = None
        self.worker.stop()

    def on_close(self) -> None:
        self.shutdown()
        self.root.destroy()


def _parse(raw: str, kind: str | None) -> Any:
    if kind in {"number", "integer", "boolean", "array", "object"}:
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return raw
    return raw


if __name__ == "__main__":
    configure_console()
    load_environment()
    parser = argparse.ArgumentParser(description="MCP Security GUI client")
    parser.parse_args()
    root = tk.Tk()
    app = MCPGuiApp(root)
    root.mainloop()
