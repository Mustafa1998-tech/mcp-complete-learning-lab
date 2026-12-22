"""Tkinter GUI client for MCP over Streamable HTTP.

The GUI is a thin view. All MCP communication goes through
``MCPHttpClient`` so transport logic stays separate from widget code.

Run:
    python module_05_advanced_applications\\gui_app.py --url http://127.0.0.1:8020/mcp
"""

from __future__ import annotations

import argparse
import asyncio
import concurrent.futures
import json
import re
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, simpledialog, ttk
from tkinter.scrolledtext import ScrolledText
from typing import Any, Callable, Coroutine

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from mcp.types import ElicitResult, GetPromptResult, InitializeResult, Prompt, Resource, ResourceTemplate, Tool  # noqa: E402

from module_05_advanced_applications.config import (  # noqa: E402
    DEFAULT_ADVANCED_URL,
    WORKSPACE,
)
from module_05_advanced_applications.http_client import (  # noqa: E402
    HttpConfig,
    MCPHttpClient,
)
from shared.helpers import configure_console, load_environment, tool_result_text  # noqa: E402


class AsyncWorker:
    """Run one asyncio event loop in a background thread for the GUI."""

    def __init__(self) -> None:
        self.loop = asyncio.new_event_loop()
        self._thread = threading.Thread(
            target=self._run, name="mcp-gui-loop", daemon=True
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
            except Exception as exc:  # noqa: BLE001 - forwarded to the UI
                on_error(exc)
            else:
                on_success(result)

        future.add_done_callback(done)

    def stop(self) -> None:
        self.loop.call_soon_threadsafe(self.loop.stop)
        self._thread.join(timeout=5)


def _parse_value(raw: str, schema_type: str | None) -> Any:
    if schema_type in {"number", "integer", "boolean", "array", "object"}:
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return raw
    return raw


def _resource_text(result: Any) -> str:
    parts: list[str] = []
    for item in result.contents:
        text = getattr(item, "text", None)
        parts.append(
            text if text is not None else f"[non-text resource: {getattr(item, 'uri', '?')}]"
        )
    return "\n".join(parts)


def _prompt_text(result: GetPromptResult) -> str:
    lines = [f"Prompt: {result.description or ''}"]
    for message in result.messages:
        content = message.content
        lines.append(f"[{message.role}] {getattr(content, 'text', content)}")
    return "\n".join(lines)


class MCPGuiApp:
    """Widgets + callbacks; MCP calls run on AsyncWorker."""

    def __init__(self, root: tk.Tk, url: str = DEFAULT_ADVANCED_URL) -> None:
        self.root = root
        self.worker = AsyncWorker()
        self.client: MCPHttpClient | None = None
        self.tools_by_name: dict[str, Tool] = {}
        self.prompts_by_name: dict[str, Prompt] = {}
        self.tool_entries: dict[str, ttk.Entry] = {}
        self.prompt_entries: dict[str, ttk.Entry] = {}
        self.resource_items: list[str] = []

        root.title("MCP Advanced GUI Client")
        root.geometry("980x700")
        self._build_ui(url)
        root.protocol("WM_DELETE_WINDOW", self.on_close)

    # ------------------------------------------------------------------ UI
    def _build_ui(self, url: str) -> None:
        top = ttk.Frame(self.root, padding=8)
        top.pack(fill="x")
        ttk.Label(top, text="Server URL:").pack(side="left")
        self.url_var = tk.StringVar(value=url)
        ttk.Entry(top, textvariable=self.url_var, width=58).pack(
            side="left", padx=4
        )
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
        self._build_resources_tab(notebook)
        self._build_prompts_tab(notebook)

        result_frame = ttk.LabelFrame(self.root, text="Result", padding=4)
        result_frame.pack(fill="both", expand=True, padx=8, pady=8)
        self.result_text = ScrolledText(
            result_frame, height=10, state="disabled", wrap="word"
        )
        self.result_text.pack(fill="both", expand=True)
        ttk.Button(result_frame, text="Clear", command=self.clear_result).pack(
            anchor="e", pady=(4, 0)
        )

    def _build_tools_tab(self, notebook: ttk.Notebook) -> None:
        tab = ttk.Frame(notebook, padding=4)
        notebook.add(tab, text="Tools")

        left = ttk.Frame(tab)
        left.pack(side="left", fill="y")
        self.tools_list = tk.Listbox(left, width=42, exportselection=False)
        self.tools_list.pack(fill="y", expand=True)
        self.tools_list.bind("<<ListboxSelect>>", self.on_tool_selected)

        right = ttk.Frame(tab, padding=(8, 0))
        right.pack(side="left", fill="both", expand=True)
        self.tool_desc = ttk.Label(right, text="", wraplength=560)
        self.tool_desc.pack(anchor="w")
        self.schema_frame = ttk.LabelFrame(right, text="Arguments")
        self.schema_frame.pack(fill="x", pady=6)
        ttk.Button(right, text="Call Tool", command=self.call_tool).pack(
            anchor="w"
        )

    def _build_resources_tab(self, notebook: ttk.Notebook) -> None:
        tab = ttk.Frame(notebook, padding=4)
        notebook.add(tab, text="Resources")
        self.resources_list = tk.Listbox(tab, height=12, exportselection=False)
        self.resources_list.pack(fill="both", expand=True)
        ttk.Button(tab, text="Read Resource", command=self.read_resource).pack(
            anchor="w", pady=4
        )

    def _build_prompts_tab(self, notebook: ttk.Notebook) -> None:
        tab = ttk.Frame(notebook, padding=4)
        notebook.add(tab, text="Prompts")
        self.prompts_list = tk.Listbox(tab, height=8, exportselection=False)
        self.prompts_list.pack(fill="x")
        self.prompts_list.bind("<<ListboxSelect>>", self.on_prompt_selected)
        self.prompt_args_frame = ttk.LabelFrame(tab, text="Arguments")
        self.prompt_args_frame.pack(fill="x", pady=6)
        ttk.Button(tab, text="Get Prompt", command=self.get_prompt).pack(
            anchor="w"
        )

    # --------------------------------------------------------------- helpers
    def _set_status(self, text: str) -> None:
        self.status_var.set(text)

    def _set_result(self, text: str) -> None:
        self.result_text.configure(state="normal")
        self.result_text.delete("1.0", "end")
        self.result_text.insert("1.0", text)
        self.result_text.configure(state="disabled")

    def clear_result(self) -> None:
        self._set_result("")

    def _ui(self, callback: Callable[[], None]) -> None:
        self.root.after(0, callback)

    def _error_cb(self, exc: Exception) -> None:
        def show() -> None:
            self._set_status(f"Error: {exc}")
            self._set_result(f"{type(exc).__name__}: {exc}")
            messagebox.showerror("MCP error", str(exc))

        self._ui(show)

    # ------------------------------------------------------------- connection
    def connect(self) -> None:
        if self.client is not None:
            return
        url = self.url_var.get().strip()
        if not url:
            messagebox.showwarning("MCP", "Enter a server URL first.")
            return
        self._set_status("Connecting...")
        self.worker.submit(
            self._connect_async(url), self._connected_cb, self._error_cb
        )

    async def _connect_async(self, url: str) -> tuple:
        client = MCPHttpClient(
            HttpConfig(
                url=url,
                roots=(WORKSPACE,),
                elicitation_handler=self._elicitation_handler,
            )
        )
        init = await client.connect()
        tools = await client.list_tools()
        resources = await client.list_resources()
        templates = await client.list_resource_templates()
        prompts = await client.list_prompts()
        return client, init, tools, resources, templates, prompts

    def _connected_cb(self, payload: tuple) -> None:
        client, init, tools, resources, templates, prompts = payload

        def apply() -> None:
            self.client = client
            self.tools_by_name = {tool.name: tool for tool in tools}
            self.prompts_by_name = {prompt.name: prompt for prompt in prompts}

            self.tools_list.delete(0, "end")
            for tool in tools:
                self.tools_list.insert("end", tool.name)

            self.resource_items = [str(r.uri) for r in resources] + [
                t.uri_template for t in templates
            ]
            self.resources_list.delete(0, "end")
            for item in self.resource_items:
                self.resources_list.insert("end", item)

            self.prompts_list.delete(0, "end")
            for prompt in prompts:
                self.prompts_list.insert("end", prompt.name)

            self._set_status(
                f"Connected: {init.server_info.name} {init.server_info.version}"
            )
            self.connect_button.configure(state="disabled")
            self.disconnect_button.configure(state="normal")
            self._set_result(
                f"Connected to {init.server_info.name} {init.server_info.version}\n"
                f"Protocol: {init.protocol_version}\n"
                f"Capabilities: {init.capabilities.model_dump(exclude_none=True)}\n"
                f"Tools: {len(tools)} | Resources: {len(resources)} | "
                f"Templates: {len(templates)} | Prompts: {len(prompts)}"
            )

        self._ui(apply)

    def disconnect(self) -> None:
        if self.client is None:
            return
        client = self.client
        self.worker.submit(client.close(), lambda _: self._ui(self._disconnected), self._error_cb)

    def _disconnected(self) -> None:
        self.client = None
        self.tools_by_name.clear()
        self.prompts_by_name.clear()
        self.tools_list.delete(0, "end")
        self.resources_list.delete(0, "end")
        self.prompts_list.delete(0, "end")
        self.connect_button.configure(state="normal")
        self.disconnect_button.configure(state="disabled")
        self._set_status("Disconnected")

    # ---------------------------------------------------------------- tools
    def on_tool_selected(self, event: object = None) -> None:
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
        properties: dict[str, Any] = schema.get("properties", {})
        required = set(schema.get("required", []))
        for row, (name, spec) in enumerate(properties.items()):
            label = f"{name} ({spec.get('type', 'any')}){' *' if name in required else ''}"
            ttk.Label(self.schema_frame, text=label).grid(
                row=row, column=0, sticky="w", padx=4, pady=2
            )
            entry = ttk.Entry(self.schema_frame, width=45)
            entry.grid(row=row, column=1, sticky="ew", padx=4, pady=2)
            self.tool_entries[name] = entry
        self.schema_frame.columnconfigure(1, weight=1)

    def call_tool(self) -> None:
        if self.client is None or self.client.tools is None:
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
            arguments[arg] = _parse_value(raw, spec.get("type"))

        self._set_status(f"Calling {name}...")
        self.worker.submit(
            self.client.tools.call_tool(name, arguments),
            lambda result: self._ui(
                lambda: (
                    self._set_result(tool_result_text(result)),
                    self._set_status("Ready"),
                )
            ),
            self._error_cb,
        )

    # ------------------------------------------------------------ resources
    def read_resource(self) -> None:
        if self.client is None or self.client.resources is None:
            return
        selection = self.resources_list.curselection()
        if not selection:
            messagebox.showinfo("MCP", "Select a resource first.")
            return
        uri = self.resource_items[selection[0]]
        if re.search(r"\{[^}]+\}", uri):
            value = simpledialog.askstring(
                "Resource template", f"Value for {uri}:", parent=self.root
            )
            if not value:
                return
            uri = re.sub(r"\{[^}]+\}", value, uri, count=1)

        self._set_status(f"Reading {uri}...")
        self.worker.submit(
            self.client.resources.read_resource(uri),
            lambda result: self._ui(
                lambda: (
                    self._set_result(_resource_text(result)),
                    self._set_status("Ready"),
                )
            ),
            self._error_cb,
        )

    # --------------------------------------------------------------- prompts
    def on_prompt_selected(self, event: object = None) -> None:
        selection = self.prompts_list.curselection()
        if not selection:
            return
        prompt = self.prompts_by_name.get(self.prompts_list.get(selection[0]))
        if prompt is None:
            return
        for child in self.prompt_args_frame.winfo_children():
            child.destroy()
        self.prompt_entries.clear()
        for row, argument in enumerate(prompt.arguments or []):
            label = f"{argument.name}{' *' if argument.required else ''}"
            ttk.Label(self.prompt_args_frame, text=label).grid(
                row=row, column=0, sticky="w", padx=4, pady=2
            )
            entry = ttk.Entry(self.prompt_args_frame, width=45)
            entry.grid(row=row, column=1, sticky="ew", padx=4, pady=2)
            self.prompt_entries[argument.name] = entry
        self.prompt_args_frame.columnconfigure(1, weight=1)

    def get_prompt(self) -> None:
        if self.client is None or self.client.prompts is None:
            return
        selection = self.prompts_list.curselection()
        if not selection:
            messagebox.showinfo("MCP", "Select a prompt first.")
            return
        name = self.prompts_list.get(selection[0])
        arguments = {
            arg: entry.get()
            for arg, entry in self.prompt_entries.items()
            if entry.get() != ""
        }
        self.worker.submit(
            self.client.prompts.get_prompt(name, arguments),
            lambda result: self._ui(
                lambda: self._set_result(_prompt_text(result))
            ),
            self._error_cb,
        )

    # ----------------------------------------------------------- elicitation
    async def _ask_approval(self, message: str) -> bool:
        future: concurrent.futures.Future[bool] = concurrent.futures.Future()

        def ask() -> None:
            future.set_result(
                messagebox.askyesno("MCP approval", message, parent=self.root)
            )

        self.root.after(0, ask)
        return await asyncio.wrap_future(future)

    async def _elicitation_handler(self, context: Any, params: Any) -> ElicitResult:
        message = getattr(params, "message", str(params))
        approved = await self._ask_approval(message)
        schema = getattr(params, "requested_schema", {}) or {}
        properties = schema.get("properties", {}) if isinstance(schema, dict) else {}
        content: dict[str, Any] = {}
        if "approve" in properties:
            content["approve"] = approved
        if "reason" in properties:
            content["reason"] = "GUI user decision"
        return ElicitResult(action="accept", content=content)

    # --------------------------------------------------------------- lifecycle
    def shutdown(self) -> None:
        if self.client is not None:
            try:
                future = asyncio.run_coroutine_threadsafe(
                    self.client.close(), self.worker.loop
                )
                future.result(timeout=15)
            except Exception:  # noqa: BLE001 - best effort cleanup
                pass
            self.client = None
        self.worker.stop()

    def on_close(self) -> None:
        self.shutdown()
        self.root.destroy()


if __name__ == "__main__":
    configure_console()
    load_environment()
    parser = argparse.ArgumentParser(description="MCP GUI client")
    parser.add_argument("--url", default=DEFAULT_ADVANCED_URL)
    args = parser.parse_args()

    root = tk.Tk()
    app = MCPGuiApp(root, args.url)
    root.mainloop()
