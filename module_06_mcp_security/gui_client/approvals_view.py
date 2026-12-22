"""Approvals tab: review pending sensitive operations before deciding."""

from __future__ import annotations

import json
import tkinter as tk
from collections.abc import Callable
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText

from module_06_mcp_security.base_client.approval_manager import ApprovalRequest


class ApprovalsView(ttk.Frame):
    """Pending requests with full details and Approve/Reject buttons."""

    def __init__(
        self,
        parent: tk.Misc,
        on_decide: Callable[[str, bool], None],
    ) -> None:
        super().__init__(parent, padding=4)
        self._on_decide = on_decide
        self._requests: dict[str, ApprovalRequest] = {}

        self.tree = ttk.Treeview(
            self, columns=("tool", "risk", "status"), show="headings", height=8
        )
        for column, label, width in (
            ("tool", "Tool", 200),
            ("risk", "Risk", 100),
            ("status", "Status", 120),
        ):
            self.tree.heading(column, text=label)
            self.tree.column(column, width=width, anchor="w")
        self.tree.pack(fill="x")
        self.tree.bind("<<TreeviewSelect>>", self._on_select)

        self.details = ScrolledText(self, height=12, state="disabled", wrap="word")
        self.details.pack(fill="both", expand=True, pady=4)

        buttons = ttk.Frame(self)
        buttons.pack(fill="x")
        ttk.Button(
            buttons, text="Approve", command=lambda: self._decide(True)
        ).pack(side="left", padx=2)
        ttk.Button(
            buttons, text="Reject", command=lambda: self._decide(False)
        ).pack(side="left", padx=2)

    def add_request(self, request: ApprovalRequest) -> None:
        if request.id in self._requests:
            return
        self._requests[request.id] = request
        self.tree.insert(
            "", "end", iid=request.id,
            values=(request.tool_name, request.risk.value, request.status.value),
        )
        self.tree.selection_set(request.id)
        self._show(request)

    def _selected(self) -> ApprovalRequest | None:
        selection = self.tree.selection()
        return self._requests.get(selection[0]) if selection else None

    def _on_select(self, event: object = None) -> None:
        request = self._selected()
        if request is not None:
            self._show(request)

    def _show(self, request: ApprovalRequest) -> None:
        preview = request.preview()
        text = (
            f"Approval ID: {request.id}\n"
            f"Tool:       {request.tool_name}\n"
            f"Risk:       {request.risk.value}\n"
            f"Reason:     {request.reason}\n"
            f"Expires:    {request.expires_at:.0f} (epoch)\n\n"
            f"Arguments (redacted):\n"
            f"{json.dumps(preview['arguments'], ensure_ascii=False, indent=2)}\n\n"
            f"Digest: {request.arguments_digest}\n"
        )
        self.details.configure(state="normal")
        self.details.delete("1.0", "end")
        self.details.insert("1.0", text)
        self.details.configure(state="disabled")

    def _decide(self, approved: bool) -> None:
        request = self._selected()
        if request is None:
            return
        self._on_decide(request.id, approved)
        self.tree.set(request.id, "status", "APPROVED" if approved else "REJECTED")
        self._requests.pop(request.id, None)
        self.tree.delete(request.id)
