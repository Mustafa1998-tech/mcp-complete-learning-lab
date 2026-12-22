"""Audit tab: security decisions and execution outcomes (secrets redacted)."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from module_06_mcp_security.base_client.permission_manager import AuditLog


class AuditView(ttk.Frame):
    """Read-only table over the in-memory AuditLog."""

    def __init__(self, parent: tk.Misc) -> None:
        super().__init__(parent, padding=4)
        self._audit: AuditLog | None = None

        columns = ("time", "event", "tool", "risk", "decision", "reason", "outcome")
        self.tree = ttk.Treeview(self, columns=columns, show="headings", height=16)
        for column, label, width in (
            ("time", "Time", 130),
            ("event", "Event", 160),
            ("tool", "Tool", 140),
            ("risk", "Risk", 80),
            ("decision", "Decision", 130),
            ("reason", "Reason", 260),
            ("outcome", "Outcome", 180),
        ):
            self.tree.heading(column, text=label)
            self.tree.column(column, width=width, anchor="w")
        self.tree.pack(fill="both", expand=True)

        ttk.Button(self, text="Refresh", command=self.refresh).pack(
            anchor="e", pady=4
        )

    def set_audit(self, audit: AuditLog) -> None:
        self._audit = audit
        self.refresh()

    def refresh(self) -> None:
        self.tree.delete(*self.tree.get_children())
        if self._audit is None:
            return
        for entry in reversed(self._audit.entries()):
            self.tree.insert(
                "",
                "end",
                values=(
                    entry.timestamp,
                    entry.event,
                    entry.tool,
                    entry.risk.value if entry.risk else "",
                    entry.decision.value if entry.decision else "",
                    entry.reason,
                    entry.outcome,
                ),
            )
