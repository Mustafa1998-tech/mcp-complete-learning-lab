"""Permissions tab: inspect and edit policy rules."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import messagebox, ttk

from module_06_mcp_security.base_client.policy_engine import Decision, PolicyEngine


class PermissionsView(ttk.Frame):
    """Tree of policy rules with an editable decision column."""

    def __init__(
        self,
        parent: tk.Misc,
        on_saved: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(parent, padding=4)
        self._policy: PolicyEngine | None = None
        self._on_saved = on_saved

        columns = ("tool", "operation", "risk", "decision", "workspace")
        self.tree = ttk.Treeview(self, columns=columns, show="headings", height=14)
        for column, label, width in (
            ("tool", "Tool", 180),
            ("operation", "Operation", 100),
            ("risk", "Risk", 90),
            ("decision", "Decision", 140),
            ("workspace", "Workspace only", 110),
        ):
            self.tree.heading(column, text=label)
            self.tree.column(column, width=width, anchor="w")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", self._on_select)

        controls = ttk.Frame(self)
        controls.pack(fill="x", pady=4)
        ttk.Label(controls, text="New decision:").pack(side="left")
        self.decision_var = tk.StringVar(value=Decision.ALLOW.value)
        ttk.Combobox(
            controls,
            textvariable=self.decision_var,
            values=[decision.value for decision in Decision],
            state="readonly",
            width=20,
        ).pack(side="left", padx=4)
        ttk.Button(controls, text="Apply & Save", command=self._apply).pack(
            side="left"
        )

    def set_policy(self, policy: PolicyEngine) -> None:
        self._policy = policy
        self.refresh()

    def refresh(self) -> None:
        self.tree.delete(*self.tree.get_children())
        if self._policy is None:
            return
        for index, rule in enumerate(self._policy.rules):
            self.tree.insert(
                "",
                "end",
                iid=str(index),
                values=(
                    rule.tool,
                    rule.operation,
                    rule.risk.value,
                    rule.decision.value,
                    "yes" if rule.workspace_only else "no",
                ),
            )

    def _on_select(self, event: object = None) -> None:
        selection = self.tree.selection()
        if not selection or self._policy is None:
            return
        rule = self._policy.rules[int(selection[0])]
        self.decision_var.set(rule.decision.value)

    def _apply(self) -> None:
        selection = self.tree.selection()
        if not selection or self._policy is None:
            messagebox.showinfo("Permissions", "Select a rule first.")
            return
        index = int(selection[0])
        try:
            decision = Decision(self.decision_var.get())
            self._policy.update_rule_decision(index, decision)
            path = self._policy.save()
        except Exception as exc:  # noqa: BLE001 - show the error in the UI
            messagebox.showerror("Permissions", str(exc))
            return
        self.refresh()
        self.tree.selection_set(str(index))
        messagebox.showinfo("Permissions", f"Policy saved to:\n{path}")
        if self._on_saved is not None:
            self._on_saved()
