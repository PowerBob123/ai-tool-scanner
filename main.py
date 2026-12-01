# -*- coding: utf-8 -*-
"""
Графический интерфейс сканера ИИ-инструментов (Tkinter, только stdlib).

Запуск:  python main.py
"""

import datetime
import json
import queue
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import scanner
import uninstall
import updater
import catalog

KIND_LABELS = {
    "gui": "GUI",
    "cli": "CLI",
    "both": "GUI + CLI",
}

CATEGORY_ORDER = [
    "coding",
    "runner",
    "editor",
    "chat",
    "image",
    "cloud",
    "lib",
    "models",
]


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        root.title("Сканер ИИ-инструментов")
        root.geometry("1060x640")
        root.minsize(820, 480)

        self.q: "queue.Queue" = queue.Queue()
        self.scanning = False
        self.results = []
        self.facts = {}
        self._item_map = {}

        self._build_ui()
        self._set_icon()

    def _set_icon(self):
        """Устанавливает иконку окна (встроенный PNG)."""
        try:
            from icon_b64 import ICON_B64

            img = tk.PhotoImage(data=ICON_B64)
            self.root.iconphoto(True, img)
            self._icon_img = img  # удерживаем ссылку
        except Exception:
            pass

    # ------------------------------------------------------------------
    # UI
    # ------------------------------------------------------------------
    def _build_ui(self):
        # Верхняя панель
        top = ttk.Frame(self.root, padding=(10, 8, 10, 4))
        top.pack(fill="x")

        self.btn_scan = ttk.Button(top, text="Сканировать", command=self.start_scan)
        self.btn_scan.pack(side="left")

        ttk.Button(top, text="Удалить…", command=self.delete_selected).pack(side="left", padx=(8, 0))

        ttk.Button(top, text="Обновить каталог", command=self.update_catalog).pack(side="left", padx=(8, 0))

        ttk.Button(top, text="Экспорт TXT", command=lambda: self.export("txt")).pack(
            side="left", padx=(8, 0)
        )
        ttk.Button(top, text="Экспорт JSON", command=lambda: self.export("json")).pack(
            side="left", padx=(8, 0)
        )
        ttk.Button(top, text="Экспорт HTML", command=lambda: self.export("html")).pack(
            side="left", padx=(8, 0)
        )

        self.only_found = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            top, text="Только найденные", variable=self.only_found, command=self.refresh_table
        ).pack(side="left", padx=(14, 0))

        # Поле фильтра
        ttk.Label(top, text="Фильтр:").pack(side="left", padx=(14, 4))
        self.filter_var = tk.StringVar()
        self.filter_var.trace_add("write", lambda *a: self.refresh_table())
        entry = ttk.Entry(top, textvariable=self.filter_var, width=28)
        entry.pack(side="left")

        # Прогресс
        progress_row = ttk.Frame(self.root, padding=(10, 0, 10, 4))
        progress_row.pack(fill="x")
        self.progress = ttk.Progressbar(progress_row, mode="determinate", maximum=100)
        self.progress.pack(side="left", fill="x", expand=True)
        self.status_var = tk.StringVar(value="Готово к сканированию.")
        ttk.Label(progress_row, textvariable=self.status_var).pack(side="left", padx=(8, 0))

        # Таблица
        table_frame = ttk.Frame(self.root, padding=(10, 4, 10, 4))
        table_frame.pack(fill="both", expand=True)

        columns = ("status", "name", "kind", "version", "size", "evidence")
        self.tree = ttk.Treeview(table_frame, columns=columns, show="headings", selectmode="extended")
        headings = {
            "status": "Статус",
            "name": "Инструмент",
            "kind": "Тип",
            "version": "Версия",
            "size": "Размер",
            "evidence": "Где найдено",
        }
        widths = {"status": 90, "name": 210, "kind": 90, "version": 150, "size": 90, "evidence": 460}
        for col in columns:
            self.tree.heading(col, text=headings[col], command=lambda c=col: self.sort_by(c))
            self.tree.column(col, width=widths[col], minwidth=40, stretch=(col == "evidence"))

        vsb = ttk.Scrollbar(table_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")

        self.tree.tag_configure("found", background="#e3f4e3")
        self.tree.tag_configure("missing", background="#f4f4f4")
        self.tree.bind("<Double-1>", self._on_tree_double_click)

        # Нижняя панель — сводка
        bottom = ttk.Frame(self.root, padding=(10, 4, 10, 8))
        bottom.pack(fill="x")
        self.summary_var = tk.StringVar(value="")
        ttk.Label(bottom, textvariable=self.summary_var).pack(side="left")

        self.sort_state = {"col": "status", "reverse": False}

    # ------------------------------------------------------------------
    # Сканирование
    # ------------------------------------------------------------------
    def update_catalog(self):
        """Скачивает свежий каталог инструментов с GitHub (в фоне)."""
        self.status_var.set("Проверка обновления каталога…")
        q = queue.Queue()

        def worker():
            ok, msg = updater.update_catalog()
            q.put((ok, msg))

        threading.Thread(target=worker, daemon=True).start()

        def poll():
            try:
                ok, msg = q.get_nowait()
                self.status_var.set(msg)
                if ok and "обновлён" in msg:
                    messagebox.showinfo("Каталог", msg + "\n\nНажмите «Сканировать», чтобы применить новый список.")
                else:
                    messagebox.showinfo("Каталог", msg)
                return
            except queue.Empty:
                pass
            self.root.after(150, poll)

        poll()

    def start_scan(self):
        if self.scanning:
            return
        self.scanning = True
        self.btn_scan.config(state="disabled")
        self.progress["value"] = 0
        self.status_var.set("Сбор данных о системе…")
        self.tree.delete(*self.tree.get_children())

        t = threading.Thread(target=self._worker, daemon=True)
        t.start()
        self.root.after(100, self._poll)

    def _worker(self):
        def prog(msg, frac):
            self.q.put(("status", f"{msg}  ({int(frac * 100)}%)"))
            self.q.put(("frac", frac))

        def tool_prog(i, total, name):
            frac = 0.68 + 0.32 * (i / max(total, 1))
            self.q.put(("status", f"Проверка {i + 1}/{total}: {name}"))
            self.q.put(("frac", frac))

        try:
            results, facts = scanner.scan(progress=prog, progress_tool=tool_prog)
            self.q.put(("done", results, facts))
        except Exception as exc:  # noqa: BLE001
            self.q.put(("error", str(exc)))

    def _poll(self):
        try:
            while True:
                item = self.q.get_nowait()
                kind = item[0]
                if kind == "status":
                    self.status_var.set(item[1])
                elif kind == "frac":
                    self.progress["value"] = item[1] * 100
                elif kind == "done":
                    self._finish(item[1], item[2])
                elif kind == "error":
                    self.scanning = False
                    self.btn_scan.config(state="normal")
                    self.status_var.set("Ошибка сканирования")
                    messagebox.showerror("Ошибка", item[1])
        except queue.Empty:
            pass

        if self.scanning:
            self.root.after(100, self._poll)

    def _finish(self, results, facts):
        self.scanning = False
        self.btn_scan.config(state="normal")
        self.progress["value"] = 100
        self.results = results
        self.facts = facts

        found = [r for r in results if r["found"]]
        self.status_var.set("Сканирование завершено.")
        self.summary_var.set(
            f"Найдено: {len(found)} из {len(results)} инструментов. "
            f"Проверено источников: реестр — {len(facts.get('registry', []))} записей, "
            f"ярлыков — {len(facts.get('startmenu', []))}, "
            f"npm — {len(facts.get('npm', []))}, pip — {len(facts.get('pip', []))}."
        )
        self.refresh_table()
        self._compute_sizes()

    def _compute_sizes(self):
        """В фоне считает размер найденных инструментов и обновляет колонку «Размер»."""
        q = queue.Queue()

        def worker():
            for r in self.results:
                if not r["found"]:
                    r["size"] = ""
                    continue
                try:
                    plan = uninstall.build_plan(r, self.facts)
                    total = sum(uninstall.path_size(p["path"]) for p in plan["paths"])
                    r["size"] = uninstall.human_size(total) if total else ""
                except Exception:
                    r["size"] = ""
            q.put(True)

        threading.Thread(target=worker, daemon=True).start()

        def poll():
            try:
                q.get_nowait()
                self.refresh_table()
                return
            except queue.Empty:
                pass
            self.root.after(200, poll)

        poll()

    def refresh_table(self):
        self.tree.delete(*self.tree.get_children())
        self._item_map = {}
        needle = self.filter_var.get().strip().lower()

        for r in self.results:
            if self.only_found.get() and not r["found"]:
                continue
            if needle:
                hay = " ".join([
                    r["name"], r.get("vendor", ""), r.get("version", ""),
                    " ".join(r.get("evidence", [])), catalog.get_categories().get(r.get("category", ""), ""),
                ]).lower()
                if needle not in hay:
                    continue

            status = "✔ Найден" if r["found"] else "—"
            evidence = "; ".join(r["evidence"]) if r["evidence"] else ""
            if r.get("note"):
                evidence = (evidence + " • " if evidence else "") + r["note"]

            iid = self.tree.insert(
                "",
                "end",
                values=(
                    status,
                    r["name"],
                    KIND_LABELS.get(r.get("kind"), r.get("kind", "")),
                    r.get("version", ""),
                    r.get("size", ""),
                    evidence,
                ),
                tags=("found" if r["found"] else "missing",),
            )
            self._item_map[iid] = r

    def sort_by(self, col):
        state = self.sort_state
        if state["col"] == col:
            state["reverse"] = not state["reverse"]
        else:
            state["col"] = col
            state["reverse"] = False

        # Перечитываем данные из дерева и сортируем
        rows = [(self.tree.set(k, col), k) for k in self.tree.get_children("")]
        rows.sort(key=lambda x: x[0].lower(), reverse=state["reverse"])
        for idx, (_val, k) in enumerate(rows):
            self.tree.move(k, "", idx)

    # ------------------------------------------------------------------
    # Детальная карточка
    # ------------------------------------------------------------------
    def _on_tree_double_click(self, _event):
        sel = self.tree.selection()
        if not sel:
            return
        r = self._item_map.get(sel[0])
        if r:
            self._show_detail(r)

    def _show_detail(self, r):
        dlg = tk.Toplevel(self.root)
        dlg.title(r["name"])
        dlg.geometry("720x560")
        dlg.transient(self.root)
        dlg.grab_set()

        header = ttk.Frame(dlg, padding=12)
        header.pack(fill="x")
        ttk.Label(header, text=r["name"], font=("Segoe UI", 13, "bold")).pack(anchor="w")

        meta = KIND_LABELS.get(r.get("kind"), r.get("kind", ""))
        cat = catalog.get_categories().get(r.get("category", ""), "")
        if cat:
            meta += f" · {cat}"
        if r.get("vendor"):
            meta = f"{r['vendor']} · {meta}"
        ttk.Label(header, text=meta).pack(anchor="w")
        if r.get("version"):
            ttk.Label(header, text=f"Версия: {r['version']}").pack(anchor="w")
        if r.get("size"):
            ttk.Label(header, text=f"Размер: {r['size']}").pack(anchor="w")

        body = ttk.Frame(dlg, padding=(12, 0, 12, 0))
        body.pack(fill="both", expand=True)
        txt = tk.Text(body, wrap="word")
        vsb = ttk.Scrollbar(body, orient="vertical", command=txt.yview)
        txt.configure(yscrollcommand=vsb.set)
        txt.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")
        txt.tag_configure("h", font=("Segoe UI", 10, "bold"))

        txt.insert("end", f"Статус: {'НАЙДЕН' if r['found'] else 'не найден'}\n")
        if r.get("evidence"):
            txt.insert("end", "\nОбнаружено по:\n", "h")
            for e in r["evidence"]:
                txt.insert("end", f"  • {e}\n")
        if r.get("note"):
            txt.insert("end", f"\nПримечание: {r['note']}\n")
        if r["found"] and self.facts:
            plan = uninstall.build_plan(r, self.facts)
            txt.insert("end", "\nПлан удаления:\n", "h")
            txt.insert("end", uninstall.describe_plan(plan) + "\n")
        txt.configure(state="disabled")

        btns = ttk.Frame(dlg, padding=12)
        btns.pack(fill="x")
        ttk.Button(btns, text="Закрыть", command=dlg.destroy).pack(side="right")

    # ------------------------------------------------------------------
    # Удаление
    # ------------------------------------------------------------------
    def delete_selected(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("Удаление", "Выберите найденные инструменты в таблице (Ctrl+клик — несколько).")
            return
        if not self.facts:
            messagebox.showinfo("Удаление", "Сначала выполните сканирование.")
            return

        plans = []
        for iid in sel:
            r = self._item_map.get(iid)
            if not r or not r["found"]:
                continue
            plan = uninstall.build_plan(r, self.facts)
            plans.append((r, plan))

        if not plans:
            messagebox.showinfo("Удаление", "Выбранные строки не являются найденными инструментами.")
            return
        self._show_delete_dialog(plans)

    def _show_delete_dialog(self, plans):
        dlg = tk.Toplevel(self.root)
        dlg.title("Подтверждение удаления")
        dlg.geometry("760x500")
        dlg.transient(self.root)
        dlg.grab_set()

        ttk.Label(
            dlg,
            text="Ниже — что будет удалено. Внимательно проверьте пути перед подтверждением.",
            padding=(10, 8),
        ).pack(anchor="w")

        body = ttk.Frame(dlg)
        body.pack(fill="both", expand=True, padx=10, pady=4)
        txt = tk.Text(body, wrap="word")
        vsb = ttk.Scrollbar(body, orient="vertical", command=txt.yview)
        txt.configure(yscrollcommand=vsb.set)
        txt.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")

        for r, plan in plans:
            txt.insert("end", f"\n■ {r['name']}\n", "title")
            txt.insert("end", uninstall.describe_plan(plan) + "\n")
        txt.configure(state="disabled")
        txt.tag_configure("title", font=("Segoe UI", 10, "bold"))

        size_lbl = ttk.Label(dlg, text="Подсчёт занимаемого места…", padding=(10, 4))
        size_lbl.pack(anchor="w")
        self._start_size_calc(dlg, size_lbl, plans)

        mode = tk.StringVar(value="recycle")
        mode_frame = ttk.Frame(dlg, padding=(10, 4))
        mode_frame.pack(fill="x")
        ttk.Radiobutton(
            mode_frame,
            text="Переместить в Корзину (рекомендуется — можно восстановить)",
            variable=mode,
            value="recycle",
        ).pack(anchor="w")
        ttk.Radiobutton(
            mode_frame,
            text="Удалить безвозвратно (восстановить будет НЕВОЗМОЖНО)",
            variable=mode,
            value="permanent",
        ).pack(anchor="w")

        btns = ttk.Frame(dlg, padding=10)
        btns.pack(fill="x")
        ttk.Button(btns, text="Отмена", command=dlg.destroy).pack(side="right")
        ttk.Button(
            btns,
            text="Удалить",
            command=lambda: self._confirm_delete(dlg, plans, mode.get()),
        ).pack(side="right", padx=6)

    def _start_size_calc(self, dlg, label, plans):
        all_paths = [p["path"] for _r, plan in plans for p in plan["paths"]]
        if not all_paths:
            label.config(text="Занимаемое место: —")
            return
        q = queue.Queue()

        def worker():
            total = 0
            for p in all_paths:
                total += uninstall.path_size(p)
            q.put(total)

        threading.Thread(target=worker, daemon=True).start()

        def poll():
            try:
                total = q.get_nowait()
                label.config(
                    text=f"Занимаемое место (папки/ярлыки): {uninstall.human_size(total)}"
                )
                return
            except queue.Empty:
                pass
            if dlg.winfo_exists():
                dlg.after(150, poll)

        poll()

    def _confirm_delete(self, dlg, plans, mode):
        permanent = mode == "permanent"
        if permanent:
            ok = messagebox.askyesno(
                "Внимание!",
                "Безвозвратное удаление НЕЛЬЗЯ отменить.\n\n"
                "Рекомендуется сначала переместить в Корзину.\nПродолжить безвозвратное удаление?",
                parent=dlg,
            )
            if not ok:
                return
        dlg.destroy()
        self._run_deletion(plans, permanent)

    def _run_deletion(self, plans, permanent):
        dlg = tk.Toplevel(self.root)
        dlg.title("Удаление…")
        dlg.geometry("700x440")
        dlg.transient(self.root)
        dlg.grab_set()

        status_lbl = ttk.Label(dlg, text="Подготовка…", wraplength=660)
        status_lbl.pack(fill="x", padx=10, pady=8)

        body = ttk.Frame(dlg)
        body.pack(fill="both", expand=True, padx=10, pady=4)
        txt = tk.Text(body, wrap="word")
        vsb = ttk.Scrollbar(body, orient="vertical", command=txt.yview)
        txt.configure(yscrollcommand=vsb.set)
        txt.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")

        txt.tag_configure("ok", foreground="#0a7d2c")
        txt.tag_configure("err", foreground="#b00020")
        txt.tag_configure("skip", foreground="#8a6d00")
        txt.tag_configure("hdr", font=("Segoe UI", 9, "bold"))

        close_btn = ttk.Button(dlg, text="Закрыть", command=dlg.destroy, state="disabled")
        close_btn.pack(pady=8)

        q = queue.Queue()

        def worker():
            for r, plan in plans:
                q.put(("hdr", f"=== {r['name']} ==="))
                log = uninstall.execute_plan(
                    plan,
                    permanent=permanent,
                    progress=lambda m: q.put(("msg", m)),
                )
                for status, msg in log:
                    q.put(("log", status, msg))
            q.put(("done", None))

        threading.Thread(target=worker, daemon=True).start()

        def poll():
            try:
                while True:
                    item = q.get_nowait()
                    kind = item[0]
                    if kind == "msg":
                        status_lbl.config(text=item[1])
                    elif kind == "hdr":
                        txt.insert("end", item[1] + "\n", "hdr")
                    elif kind == "log":
                        _, status, msg = item
                        tag = "ok" if status == "ok" else ("err" if status == "error" else "skip")
                        txt.insert("end", f"  {msg}\n", tag)
                    elif kind == "done":
                        status_lbl.config(text="Завершено. Повторно запустите сканирование для обновления списка.")
                        close_btn.config(state="normal")
                        return
                txt.see("end")
            except queue.Empty:
                pass
            dlg.after(100, poll)

        poll()

    # ------------------------------------------------------------------
    # Экспорт
    # ------------------------------------------------------------------
    def export(self, fmt):
        if not self.results:
            messagebox.showinfo("Экспорт", "Сначала выполните сканирование.")
            return
        default_name = f"ai-scan-{datetime.datetime.now():%Y%m%d-%H%M%S}.{fmt}"
        path = filedialog.asksaveasfilename(
            title="Сохранить отчёт",
            defaultextension=f".{fmt}",
            initialfile=default_name,
            filetypes=[
                ("Текстовый отчёт", "*.txt"),
                ("JSON", "*.json"),
                ("HTML", "*.html"),
            ],
        )
        if not path:
            return
        try:
            if fmt == "txt":
                content = self._render_txt()
            elif fmt == "json":
                content = self._render_json()
            elif fmt == "html":
                content = self._render_html()
            else:
                raise ValueError(fmt)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(content)
            messagebox.showinfo("Экспорт", f"Отчёт сохранён:\n{path}")
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Ошибка экспорта", str(exc))

    def _render_txt(self):
        found = [r for r in self.results if r["found"]]
        lines = [
            "Отчёт о найденных ИИ-инструментах",
            f"Дата: {datetime.datetime.now():%Y-%m-%d %H:%M:%S}",
            f"Найдено: {len(found)} из {len(self.results)}",
            "=" * 60,
        ]
        for cat in CATEGORY_ORDER:
            group = [r for r in found if r["category"] == cat]
            if not group:
                continue
            lines.append("")
            lines.append(f"[{catalog.get_categories()[cat]}]")
            for r in group:
                line = f"  • {r['name']}"
                if r.get("vendor"):
                    line += f" ({r['vendor']})"
                if r.get("version"):
                    line += f" — {r['version']}"
                lines.append(line)
                if r.get("evidence"):
                    lines.append(f"      найдено: {'; '.join(r['evidence'])}")
                if r.get("note"):
                    lines.append(f"      примечание: {r['note']}")
        lines.append("")
        lines.append("-" * 60)
        lines.append("Инструменты, которые не найдены:")
        missing = [r["name"] for r in self.results if not r["found"]]
        lines.append(", ".join(missing) if missing else "—")
        return "\n".join(lines) + "\n"

    def _render_json(self):
        data = {
            "generated": datetime.datetime.now().isoformat(),
            "total": len(self.results),
            "found": sum(1 for r in self.results if r["found"]),
            "tools": [
                {
                    "name": r["name"],
                    "vendor": r.get("vendor", ""),
                    "kind": r.get("kind", ""),
                    "category": r.get("category", ""),
                    "found": r["found"],
                    "version": r.get("version", ""),
                    "evidence": r.get("evidence", []),
                    "note": r.get("note", ""),
                }
                for r in self.results
            ],
        }
        return json.dumps(data, ensure_ascii=False, indent=2)

    def _render_html(self):
        found = [r for r in self.results if r["found"]]
        rows = []
        for cat in CATEGORY_ORDER:
            group = [r for r in found if r["category"] == cat]
            if not group:
                continue
            rows.append(f'<h2>{catalog.get_categories()[cat]}</h2><table>')
            rows.append(
                "<tr><th>Инструмент</th><th>Тип</th><th>Версия</th><th>Где найдено</th></tr>"
            )
            for r in group:
                ev = "; ".join(r["evidence"])
                if r.get("note"):
                    ev = (ev + " • " if ev else "") + r["note"]
                rows.append(
                    f"<tr><td>{_esc(r['name'])}</td>"
                    f"<td>{_esc(KIND_LABELS.get(r.get('kind'), r.get('kind', '')))}</td>"
                    f"<td>{_esc(r.get('version', ''))}</td>"
                    f"<td>{_esc(ev)}</td></tr>"
                )
            rows.append("</table>")
        body = "\n".join(rows)
        return f"""<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="utf-8">
<title>Отчёт ИИ-сканер</title>
<style>
 body {{ font-family: Segoe UI, Arial, sans-serif; margin: 24px; color: #1f2933; }}
 h1 {{ color: #0f5c8b; }}
 h2 {{ color: #1c7dbd; margin-top: 28px; border-bottom: 1px solid #d7e3ec; }}
 table {{ border-collapse: collapse; width: 100%; margin-bottom: 12px; }}
 th, td {{ border: 1px solid #cbd5e1; padding: 6px 10px; text-align: left; font-size: 14px; }}
 th {{ background: #eef4f9; }}
 .meta {{ color: #52606d; font-size: 14px; }}
</style>
</head>
<body>
<h1>Отчёт о найденных ИИ-инструментах</h1>
<p class="meta">Дата: {datetime.datetime.now():%Y-%m-%d %H:%M:%S} · Найдено {len(found)} из {len(self.results)}</p>
{body}
</body>
</html>
"""


def _esc(text):
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def run_cli(argv):
    """Консольный режим: python main.py --cli [--json] [--found-only]."""
    import json as _json

    use_json = "--json" in argv
    found_only = "--found-only" in argv or "--found" in argv
    if "--help" in argv or "-h" in argv:
        print("Использование: python main.py --cli [--json] [--found-only]")
        print("  --json        вывод в формате JSON")
        print("  --found-only  показать только найденные инструменты")
        return 0

    print("Сканирование…", file=sys.stderr)
    results, _facts = scanner.scan(
        progress=lambda m, f: print(f"  {m}", file=sys.stderr)
    )
    found = [r for r in results if r["found"]]
    target = found if found_only else results

    if use_json:
        payload = {
            "total": len(results),
            "found": len(found),
            "tools": [
                {
                    "name": r["name"],
                    "vendor": r.get("vendor", ""),
                    "kind": r.get("kind", ""),
                    "category": r.get("category", ""),
                    "found": r["found"],
                    "version": r.get("version", ""),
                    "evidence": r.get("evidence", []),
                }
                for r in target
            ],
        }
        print(_json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        for r in target:
            mark = "[OK] " if r["found"] else "[-]  "
            line = f"{mark}{r['name']}"
            if r.get("version"):
                line += f"  ({r['version']})"
            if r.get("evidence"):
                line += "  — " + "; ".join(r["evidence"])
            print(line)
        print(f"\nНайдено: {len(found)} из {len(results)}")
    return 0


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    if "--cli" in sys.argv:
        sys.exit(run_cli(sys.argv[1:]))
    main()
