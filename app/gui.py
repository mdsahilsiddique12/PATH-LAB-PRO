import json
import os
import threading
import calendar
from datetime import datetime
from pathlib import Path

import tkinter as tk
import ttkbootstrap as tb
from ttkbootstrap.constants import *
from ttkbootstrap.scrolled import ScrolledFrame
from tkinter import messagebox

from .tests import TESTS
from .utils import (
    ensure_dirs,
    next_lab_number,
    today_str,
    PDF_DIR,
    load_recent_patients,
    save_recent_patients,
)
from .db import init_db, insert_report, update_drive_link, get_summary
from .pdf import PdfRenderer
from .printing import print_pdf
from .docx_gen import render_docx

CONFIG_PATH = Path.home() / "Documents" / "Path Lab Connect" / "config.json"
TEMPLATE_DIR = Path(__file__).resolve().parents[1] / "templates"


def _load_config():
    if CONFIG_PATH.exists():
        try:
            return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


class App:
    def __init__(self, root):
        self.root = root
        ensure_dirs()
        init_db()

        self.config = _load_config()
        self.selected_tests = []
        self.value_vars = {}
        self.current_pdf = None
        self.current_pdf_print = None
        self.current_docx = None
        self.current_lab_number = None

        self.root.title("Path Lab Pro")
        self.root.geometry("1100x700")

        self._build_ui()
        self._bind_shortcuts()

    def _build_ui(self):
        frame = tb.Frame(self.root, padding=8)
        frame.pack(fill=BOTH, expand=YES)

        sidebar = tb.Frame(frame, width=220)
        sidebar.pack(side=LEFT, fill=Y)

        content_wrap = tb.Frame(frame)
        content_wrap.pack(side=LEFT, fill=BOTH, expand=YES, padx=(8, 8))

        status_panel = tb.Frame(frame, width=260)
        status_panel.pack(side=LEFT, fill=Y)

        tb.Label(
            sidebar,
            text="Unique Path",
            font=("Helvetica", 13, "bold"),
            wraplength=200,
            justify=LEFT,
        ).pack(anchor=W, padx=10, pady=(6, 10))

        self.nav_buttons = {}
        nav_items = [
            ("Patient Details", "patient"),
            ("Select Tests", "tests"),
            ("Generate Report", "generate"),
            ("Print", "print"),
            ("Upload to Drive", "drive"),
            ("Send WhatsApp", "whatsapp"),
            ("Revenue Summary", "revenue"),
            ("Settings", "settings"),
        ]
        for label, key in nav_items:
            btn = tb.Button(
                sidebar,
                text=label,
                bootstyle=SECONDARY,
                command=lambda k=key: self._show_page(k),
                width=20,
            )
            btn.pack(anchor=W, padx=10, pady=4)
            self.nav_buttons[key] = btn

        self.pages = {}
        self.page_container = tb.Frame(content_wrap)
        self.page_container.pack(fill=BOTH, expand=YES)

        status_box = tb.Labelframe(status_panel, text="Status", padding=8)
        status_box.pack(fill=X, padx=6, pady=(4, 8))
        tb.Label(status_box, text="Ready for Input", bootstyle=SUCCESS).pack(anchor=W, pady=2)
        tb.Label(status_box, text="Printer Connected", bootstyle=SUCCESS).pack(anchor=W, pady=2)
        tb.Label(status_box, text="Drive Offline", bootstyle=WARNING).pack(anchor=W, pady=2)

        shortcuts = tb.Labelframe(status_panel, text="Shortcuts", padding=8)
        shortcuts.pack(fill=X, padx=6, pady=6)
        tb.Label(shortcuts, text="Ctrl+G  Generate").pack(anchor=W, pady=2)
        tb.Label(shortcuts, text="Ctrl+P  Print").pack(anchor=W, pady=2)
        tb.Label(shortcuts, text="Ctrl+U  Upload to Drive").pack(anchor=W, pady=2)
        tb.Label(shortcuts, text="Ctrl+W  Send WhatsApp").pack(anchor=W, pady=2)
        tb.Label(shortcuts, text="Ctrl+R  Revenue Summary").pack(anchor=W, pady=2)

        # Shared vars
        self.name_var = tb.StringVar()
        self.age_var = tb.StringVar()
        self.age_unit_var = tb.StringVar(value="Years")
        self.gender_var = tb.StringVar(value="Male")
        self.doctor_var = tb.StringVar()
        self.collection_var = tb.StringVar(value=today_str())
        self.reporting_var = tb.StringVar(value=today_str())
        self.whatsapp_var = tb.StringVar()
        self.amount_var = tb.StringVar()
        self.payment_var = tb.StringVar()
        self.use_color_var = tb.BooleanVar(value=True)

        recent = load_recent_patients()
        names = sorted({r.get("name", "") for r in recent if r.get("name")})
        doctors = sorted({r.get("doctor", "") for r in recent if r.get("doctor")})

        # Page: Patient Details
        p_patient = tb.Frame(self.page_container)
        self.pages["patient"] = p_patient
        tb.Label(p_patient, text="Enter Patient Details", font=("Helvetica", 16, "bold")).pack(
            anchor=W, pady=(4, 10)
        )
        form = tb.Frame(p_patient)
        form.pack(anchor=W, fill=X, padx=4)

        def _row(lbl, widget):
            row = tb.Frame(form)
            row.pack(fill=X, pady=4)
            tb.Label(row, text=lbl, width=20, anchor=W).pack(side=LEFT)
            widget.pack(side=LEFT, fill=X, expand=YES)

        _row(
            "Patient Name",
            tb.Combobox(form, textvariable=self.name_var, values=names),
        )
        age_row = tb.Frame(form)
        age_row.pack(fill=X, pady=4)
        tb.Label(age_row, text="Age", width=20, anchor=W).pack(side=LEFT)
        tb.Entry(age_row, textvariable=self.age_var, width=10).pack(side=LEFT, padx=(0, 6))
        tb.Combobox(
            age_row,
            textvariable=self.age_unit_var,
            values=["Years", "Months", "Days"],
            width=10,
        ).pack(side=LEFT)

        gender_row = tb.Frame(form)
        gender_row.pack(fill=X, pady=4)
        tb.Label(gender_row, text="Gender", width=20, anchor=W).pack(side=LEFT)
        tb.Radiobutton(
            gender_row, text="Male", variable=self.gender_var, value="Male"
        ).pack(side=LEFT, padx=6)
        tb.Radiobutton(
            gender_row, text="Female", variable=self.gender_var, value="Female"
        ).pack(side=LEFT, padx=6)

        _row(
            "Referring Doctor",
            tb.Combobox(form, textvariable=self.doctor_var, values=doctors),
        )
        self.collection_entry = tb.Entry(form, textvariable=self.collection_var)
        self.reporting_entry = tb.Entry(form, textvariable=self.reporting_var)
        _row("Collection Date", self._date_row(form, self.collection_entry, self.collection_var))
        _row("Reporting Date", self._date_row(form, self.reporting_entry, self.reporting_var))
        _row("WhatsApp Number", tb.Entry(form, textvariable=self.whatsapp_var))
        _row("Amount", tb.Entry(form, textvariable=self.amount_var))
        _row(
            "Payment Mode",
            tb.Combobox(
                form, textvariable=self.payment_var, values=["Cash", "UPI", "Card", "Other"]
            ),
        )
        tb.Checkbutton(
            p_patient,
            text="Color Abnormal Values (Red)",
            variable=self.use_color_var,
            bootstyle="round-toggle",
        ).pack(anchor=W, pady=6)
        tb.Button(
            p_patient,
            text="Next: Select Tests",
            bootstyle=PRIMARY,
            command=lambda: self._show_page("tests"),
        ).pack(anchor=W, pady=8)

        # Page: Select Tests
        p_tests = tb.Frame(self.page_container)
        self.pages["tests"] = p_tests
        tb.Label(p_tests, text="Select Tests", font=("Helvetica", 16, "bold")).pack(
            anchor=W, pady=(4, 10)
        )
        cards = tb.Frame(p_tests)
        cards.pack(fill=X, pady=4)

        self.selected_tests = []
        self.test_buttons = {}
        card_defs = [
            ("LFT", "Liver Function"),
            ("KFT", "Kidney Function"),
            ("CBC", "CBC"),
            ("BG", "Blood Group"),
            ("ELECTROLYTE", "Electrolytes"),
            ("TSH", "Thyroid (TSH)"),
            ("LIPID PROFILE", "Lipid Profile"),
            ("RBS", "Glucose (RBS)"),
            ("UA", "Uric Acid"),
            ("CALCIUM", "Calcium"),
            ("CRP", "CRP"),
            ("ESR", "ESR"),
            ("PT/INR", "PT/INR"),
            ("BT/CT", "BT/CT"),
            ("BG+HB+RBS", "BG+HB+RBS"),
            ("CBC+CRP+ESR", "CBC+CRP+ESR"),
            ("CRP+ESR", "CRP+ESR"),
            ("KFT+CL", "KFT+CL"),
            ("VRL", "VRL"),
            ("VRL+HBS", "VRL+HBS"),
            ("VRL+RBS", "VRL+RBS"),
            ("VRL+RBS+HBS", "VRL+RBS+HBS"),
            ("FAST", "FAST"),
            ("PP", "PP"),
            ("F+PP", "F+PP"),
            ("CREATININE", "Creatinine"),
            ("ROUTINE", "Routine"),
            ("HbA1c", "HbA1c"),
            ("Dengue Panel", "Dengue Panel"),
            ("Malaria Test", "Malaria Test"),
            ("Widal Test", "Widal Test"),
            ("Troponin I", "Troponin I"),
            ("Thyroid Profile", "Thyroid Profile"),
            ("Vitamin D3", "Vitamin D3"),
            ("Vitamin B12", "Vitamin B12"),
            ("Uric Acid", "Uric Acid"),
            ("Iron Profile", "Iron Profile"),
            ("APTT", "APTT"),
            ("Procalcitonin", "Procalcitonin"),
        ]

        def _make_card(parent, key, label, r, c):
            btn = tb.Button(
                parent,
                text=label,
                bootstyle=SECONDARY,
                width=18,
                command=lambda k=key: self._toggle_test_card(k),
            )
            btn.grid(row=r, column=c, padx=6, pady=6)
            self.test_buttons[key] = btn

        cols = 4
        for i, (key, label) in enumerate(card_defs):
            _make_card(cards, key, label, i // cols, i % cols)

        custom_box = tb.Labelframe(p_tests, text="Custom Tests")
        custom_box.pack(fill=X, pady=8)
        self.custom_tests_frame = tb.Frame(custom_box)
        self.custom_tests_frame.pack(fill=X, padx=6, pady=6)
        tb.Button(
            custom_box,
            text="Add Custom Test",
            bootstyle=PRIMARY,
            command=self._add_custom_test_row,
        ).pack(anchor=W, padx=6, pady=6)

        tb.Label(p_tests, text="Results", font=("Helvetica", 12, "bold")).pack(
            anchor=W, pady=(8, 0)
        )
        self.results_frame = ScrolledFrame(p_tests, height=220, width=520, autohide=False)
        self.results_frame.pack(fill=X, pady=4)
        tb.Button(
            p_tests,
            text="Generate Report",
            bootstyle=SUCCESS,
            command=self._go_generate,
        ).pack(anchor=W, pady=8)

        # Page: Generate Report
        p_generate = tb.Frame(self.page_container)
        self.pages["generate"] = p_generate
        tb.Label(p_generate, text="Generate Report", font=("Helvetica", 16, "bold")).pack(
            anchor=W, pady=(4, 10)
        )
        self.log = tb.Text(p_generate, height=16)
        self.log.pack(fill=BOTH, expand=YES)
        self.progress = tb.Progressbar(p_generate, mode="indeterminate")
        self.progress.pack(fill=X, pady=6)
        actions = tb.Frame(p_generate)
        actions.pack(fill=X, pady=4)
        tb.Button(actions, text="Generate", command=self.generate, bootstyle=SUCCESS).pack(
            side=LEFT, padx=5
        )
        tb.Button(actions, text="Print", command=self.print_report, bootstyle=INFO).pack(
            side=LEFT, padx=5
        )
        tb.Button(
            actions,
            text="Upload to Drive",
            command=self.upload_drive,
            bootstyle=PRIMARY,
            state=DISABLED,
        ).pack(side=LEFT, padx=5)
        tb.Button(
            actions,
            text="Send WhatsApp",
            command=self.send_whatsapp,
            bootstyle=WARNING,
            state=DISABLED,
        ).pack(side=LEFT, padx=5)
        tb.Button(
            actions,
            text="Open Reports Folder",
            command=self._open_reports_dir,
            bootstyle=SECONDARY,
        ).pack(side=LEFT, padx=5)
        tb.Button(
            actions,
            text="Open Report",
            command=self._open_current_report,
            bootstyle=SECONDARY,
        ).pack(side=LEFT, padx=5)

        # Page: Print
        p_print = tb.Frame(self.page_container)
        self.pages["print"] = p_print
        tb.Label(p_print, text="Print", font=("Helvetica", 16, "bold")).pack(
            anchor=W, pady=(4, 10)
        )
        tb.Label(p_print, text="Use this to print the latest generated report.").pack(
            anchor=W, pady=4
        )
        tb.Button(p_print, text="Print Latest", command=self.print_report, bootstyle=INFO).pack(
            anchor=W, pady=6
        )

        # Page: Drive
        p_drive = tb.Frame(self.page_container)
        self.pages["drive"] = p_drive
        tb.Label(p_drive, text="Upload to Drive", font=("Helvetica", 16, "bold")).pack(
            anchor=W, pady=(4, 10)
        )
        tb.Label(p_drive, text="Drive upload is disabled for now.").pack(
            anchor=W, pady=4
        )
        tb.Button(p_drive, text="Upload (Disabled)", state=DISABLED).pack(anchor=W, pady=6)

        # Page: WhatsApp
        p_wh = tb.Frame(self.page_container)
        self.pages["whatsapp"] = p_wh
        tb.Label(p_wh, text="Send WhatsApp", font=("Helvetica", 16, "bold")).pack(
            anchor=W, pady=(4, 10)
        )
        tb.Label(p_wh, text="WhatsApp sending is disabled for now.").pack(
            anchor=W, pady=4
        )
        tb.Button(p_wh, text="Send (Disabled)", state=DISABLED).pack(anchor=W, pady=6)

        # Page: Revenue
        p_rev = tb.Frame(self.page_container)
        self.pages["revenue"] = p_rev
        tb.Label(p_rev, text="Revenue Summary", font=("Helvetica", 16, "bold")).pack(
            anchor=W, pady=(4, 10)
        )
        tb.Button(p_rev, text="Show Summary", command=self.show_summary, bootstyle=SECONDARY).pack(
            anchor=W, pady=6
        )

        # Page: Settings
        p_set = tb.Frame(self.page_container)
        self.pages["settings"] = p_set
        tb.Label(p_set, text="Settings", font=("Helvetica", 16, "bold")).pack(
            anchor=W, pady=(4, 10)
        )
        tb.Label(p_set, text="Settings will be added here.").pack(anchor=W, pady=4)

        self._show_page("patient")

    def _show_page(self, key):
        for k, page in self.pages.items():
            page.pack_forget()
        self.pages[key].pack(fill=BOTH, expand=YES)
        if key in self.nav_buttons:
            for btn in self.nav_buttons.values():
                btn.configure(bootstyle=SECONDARY)
            self.nav_buttons[key].configure(bootstyle=PRIMARY)

    def _date_row(self, parent, entry_widget, var):
        wrap = tb.Frame(parent)
        entry_widget.pack(in_=wrap, side=LEFT, fill=X, expand=YES)
        tb.Button(
            wrap,
            text="📅",
            width=3,
            bootstyle=SECONDARY,
            command=lambda v=var: self._open_calendar(v),
        ).pack(side=LEFT, padx=4)
        return wrap

    def _open_calendar(self, var):
        top = tb.Toplevel(self.root)
        top.title("Select Date")
        top.resizable(False, False)

        now = datetime.now()
        month_var = tk.IntVar(value=now.month)
        year_var = tk.IntVar(value=now.year)

        header = tb.Frame(top)
        header.pack(fill=X, padx=8, pady=6)
        tb.Label(header, text="Month").pack(side=LEFT)
        month_menu = tb.Combobox(
            header,
            values=list(range(1, 13)),
            textvariable=month_var,
            width=5,
        )
        month_menu.pack(side=LEFT, padx=4)
        tb.Label(header, text="Year").pack(side=LEFT, padx=(10, 0))
        year_menu = tb.Combobox(
            header,
            values=list(range(now.year - 5, now.year + 6)),
            textvariable=year_var,
            width=7,
        )
        year_menu.pack(side=LEFT, padx=4)

        body = tb.Frame(top)
        body.pack(padx=8, pady=4)

        def _render_days():
            for w in body.winfo_children():
                w.destroy()
            y = year_var.get()
            m = month_var.get()
            cal = calendar.monthcalendar(y, m)
            for i, day_name in enumerate(["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"]):
                tb.Label(body, text=day_name).grid(row=0, column=i, padx=2, pady=2)
            for r, week in enumerate(cal, start=1):
                for c, day in enumerate(week):
                    if day == 0:
                        tb.Label(body, text="").grid(row=r, column=c, padx=2, pady=2)
                    else:
                        def _pick(d=day, mo=m, yr=y):
                            var.set(f"{d:02d}/{mo:02d}/{yr}")
                            top.destroy()
                        tb.Button(body, text=str(day), width=3, command=_pick).grid(
                            row=r, column=c, padx=2, pady=2
                        )

        def _on_change(_=None):
            _render_days()

        month_menu.bind("<<ComboboxSelected>>", _on_change)
        year_menu.bind("<<ComboboxSelected>>", _on_change)
        _render_days()

        tb.Button(top, text="Today", bootstyle=SECONDARY, command=lambda: var.set(datetime.now().strftime("%d/%m/%Y"))).pack(pady=4)

    def _toggle_test_card(self, key):
        if key in self.selected_tests:
            self.selected_tests.remove(key)
            self.test_buttons[key].configure(bootstyle=SECONDARY)
        else:
            self.selected_tests.append(key)
            self.test_buttons[key].configure(bootstyle=PRIMARY)
        self._load_fields()

    def _add_custom_test_row(self):
        row = tb.Frame(self.custom_tests_frame)
        row.pack(fill=X, pady=4)
        name_var = tb.StringVar()
        value_var = tb.StringVar()
        unit_var = tb.StringVar()
        tb.Entry(row, textvariable=name_var, width=25).pack(side=LEFT, padx=4)
        tb.Entry(row, textvariable=value_var, width=12).pack(side=LEFT, padx=4)
        tb.Entry(row, textvariable=unit_var, width=10).pack(side=LEFT, padx=4)

    def _bind_shortcuts(self):
        self.root.bind("<Control-g>", lambda e: self._go_generate())
        self.root.bind("<Control-p>", lambda e: self._go_print())
        self.root.bind("<Control-u>", lambda e: self.upload_drive())
        self.root.bind("<Control-w>", lambda e: self.send_whatsapp())
        self.root.bind("<Control-r>", lambda e: self.show_summary())

    def _log(self, msg):
        self.log.insert(END, msg + "\n")
        self.log.see(END)

    def _load_fields(self):
        self.value_vars.clear()
        for child in self.results_frame.winfo_children():
            child.destroy()

        selected = list(self.selected_tests)
        test_defs = []
        if len(selected) > 1:
            combo_name = "+".join(selected)
            if combo_name in TESTS:
                test_defs = [TESTS[combo_name]]
            else:
                test_defs = [TESTS[t] for t in selected]
        elif len(selected) == 1:
            test_defs = [TESTS[selected[0]]]

        for test_def in test_defs:
            tb.Label(self.results_frame, text=test_def.name, font=("Helvetica", 10, "bold")).pack(
                anchor=W
            )
            auto_keys = {"HB%", "HB_PERCENT", "HB_100", "%", "LAB_REF", "SE_CR_LR"}
            for section in test_def.sections:
                for label, key, _ref in section.rows:
                    if not key:
                        continue
                    if key in auto_keys:
                        continue
                    var = tb.StringVar()
                    self.value_vars[key] = var
                    tb.Label(self.results_frame, text=label).pack(anchor=W)
                    tb.Entry(self.results_frame, textvariable=var).pack(
                        anchor=W, fill=X, pady=1
                    )

    def _collect_values(self):
        return {k: v.get() for k, v in self.value_vars.items()}

    def _collect_patient(self):
        lab_number = self.current_lab_number or next_lab_number()
        self.current_lab_number = lab_number
        age_gender = f"{self.age_var.get()} {self.age_unit_var.get()} {self.gender_var.get()}".strip()
        return {
            "name": self.name_var.get().strip(),
            "age_gender": age_gender,
            "referred_by": self.doctor_var.get().strip(),
            "collection_date": self.collection_var.get().strip(),
            "reporting_date": self.reporting_var.get().strip(),
            "lab_number": lab_number,
        }

    def generate(self):
        if not self.selected_tests:
            self._log("Select at least one test.")
            return
        patient = self._collect_patient()
        values = self._collect_values()

        combo_name = "+".join(self.selected_tests)
        if len(self.selected_tests) > 1 and combo_name in TESTS:
            tests_to_render = [TESTS[combo_name]]
            test_label = combo_name
        else:
            tests_to_render = [TESTS[t] for t in self.selected_tests]
            test_label = "+".join(self.selected_tests)

        pdf_name = f"{patient['name'].replace(' ', '_')}_{patient['lab_number']}_{test_label}.pdf"
        pdf_path = PDF_DIR / pdf_name

        self._log(f"Generating PDF: {pdf_path}")
        r = PdfRenderer(str(pdf_path), use_color=self.use_color_var.get())
        for tdef in tests_to_render:
            r.draw_report(patient, tdef, values)
        r.save()
        self.current_pdf = str(pdf_path)

        print_pdf_path = PDF_DIR / pdf_name.replace(".pdf", "_PRINT.pdf")
        r_print = PdfRenderer(str(print_pdf_path), use_color=False)
        for tdef in tests_to_render:
            r_print.draw_report(patient, tdef, values)
        r_print.save()
        self.current_pdf_print = str(print_pdf_path)

        template_name = self._resolve_template_name(test_label)
        if template_name:
            docx_name = f"{patient['name'].replace(' ', '_')}_{patient['lab_number']}_{test_label}.docx"
            docx_path = PDF_DIR / docx_name
            render_docx(TEMPLATE_DIR / template_name, docx_path, patient, values)
            self.current_docx = str(docx_path)
            self._log(f"DOCX generated: {docx_path}")
        else:
            self._log("Template not found for selected test(s).")

        self._log("Report generation completed.")

        recent = load_recent_patients()
        recent.append({"name": patient["name"], "doctor": patient["referred_by"]})
        save_recent_patients(recent)

        insert_report(
            {
                "lab_number": patient["lab_number"],
                "name": patient["name"],
                "age": self.age_var.get(),
                "gender": self.gender_var.get(),
                "tests": ",".join(self.selected_tests),
                "pdf_path": str(pdf_path),
                "amount": self.amount_var.get(),
                "date": patient["reporting_date"],
                "payment_mode": self.payment_var.get(),
                "drive_link": "",
            }
        )

    def print_report(self):
        if not self.current_pdf and not self.current_docx:
            self._log("Generate a report first.")
            return
        target = self.current_docx or self.current_pdf_print or self.current_pdf
        ok = print_pdf(target, self._log)
        if ok:
            self._log("Print sent.")

    def upload_drive(self):
        self._log("Drive upload is disabled for now.")
        return

        def _task():
            link = upload_to_drive(self.current_pdf, self.config.get("drive", {}), self._log)
            if link:
                update_drive_link(self.current_lab_number, link)
                self._log(f"Drive link: {link}")
            self.progress.stop()

        threading.Thread(target=_task, daemon=True).start()

    def send_whatsapp(self):
        self._log("WhatsApp sending is disabled for now.")
        return

        def _task():
            ok = send_whatsapp(
                self.current_pdf,
                self.name_var.get(),
                self.current_lab_number,
                self.config.get("whatsapp", {}),
                self._log,
            )
            self._log("WhatsApp sent." if ok else "WhatsApp failed.")
            self.progress.stop()

        threading.Thread(target=_task, daemon=True).start()

    def show_summary(self):
        count, total = get_summary()
        messagebox.showinfo("Revenue Summary", f"Total Reports: {count}\nTotal Amount: {total}")

    def _resolve_template_name(self, test_label):
        mapping = {
            "BG": "BG.docx",
            "HB": "HB.docx",
            "RBS": "RBS.docx",
            "BG+HB+RBS": "BG+HB+RBS.docx",
            "CBC": "CBC.docx",
            "CBC+CRP+ESR": "CBC_CRP_ESR.docx",
            "CRP": "CRP.docx",
            "CRP+ESR": "CRP_ESR.docx",
            "ESR": "ESR.docx",
            "LFT": "LFT.docx",
            "KFT": "KFT.docx",
            "KFT+CL": "KFT+CL.docx",
            "ELECTROLYTE": "ELECTROLYTE.docx",
            "CALCIUM": "CALCIUM.docx",
            "TSH": "TSH.docx",
            "LIPID PROFILE": "LPD.docx",
            "PT/INR": "PT_INR.docx",
            "BT/CT": "BT_CT.docx",
            "UA": "UA.docx",
            "VRL": "VRL.docx",
            "VRL+HBS": "VRL_HBS.docx",
            "VRL+RBS": "VRL_RBS.docx",
            "VRL+RBS+HBS": "VRL_RBS_HBS.docx",
            "FAST": "FAST.docx",
            "PP": "PP.docx",
            "F+PP": "F_PP.docx",
            "CREATININE": "CREATININE.docx",
            "ROUTINE": "ROUTINE.docx",
            "Dengue Panel": "DENGUE.docx",
            "Malaria Test": "MALARIA.docx",
            "Widal Test": "WIDAL.docx",
            "RA Factor": "RA.docx",
            "Iron Profile": "IRON_PROFILE.docx",
            "Vitamin B12": "VITAMIN_B.docx",
            "Vitamin D3": "VITAMIN_D.docx",
        }
        return mapping.get(test_label)

    def _go_generate(self):
        self._show_page("generate")
        self.generate()

    def _go_print(self):
        self._show_page("generate")
        self.print_report()

    def _open_reports_dir(self):
        try:
            os.startfile(str(PDF_DIR))
        except Exception as e:
            self._log(f"Open folder failed: {e}")

    def _open_current_report(self):
        target = self.current_docx or self.current_pdf or self.current_pdf_print
        if not target:
            self._log("No report generated yet.")
            return
        try:
            os.startfile(target)
        except Exception as e:
            self._log(f"Open report failed: {e}")


def run_app():
    root = tb.Window(themename="litera")
    App(root)
    root.mainloop()
