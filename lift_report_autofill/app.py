"""Tkinter GUI wiring extraction (extractor.py), review, and fill
(field_writer.py / chart_patch.py) together for the Lift Test Report
auto-fill workflow.

This is UI wiring, not business logic - it is verified by manually running
the app (see Task 11), not by automated tests.
"""
import tkinter as tk
from tkinter import filedialog, messagebox
from PIL import ImageTk
import shutil
import docx

from lift_report_autofill.field_schema import (
    HEADER_FIELDS, PAGE_1_FIELDS, PAGE_2_FIELDS,
    LOAD_TEST_TABLE_INDEX, LOAD_TEST_TABLE_ROWS, LOAD_TEST_TABLE_COLS,
)
from lift_report_autofill.extractor import render_pages_to_images, extract_fields
from lift_report_autofill.field_writer import (
    set_field_value, set_field_value_all_pages, set_table_cell, set_counterweight,
)
from lift_report_autofill.chart_patch import patch_load_test_chart

LOAD_TEST_LOADS = [0, 25, 50, 75, 100]
LOAD_TEST_COLUMNS = ['up_current', 'up_voltage', 'down_current', 'down_voltage']


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Lift Test Report Auto-Fill")
        self.geometry("1200x800")
        self.base_docx_path = None
        self.source_path = None
        self.page_images = []
        self.entries = {}          # field key -> StringVar, for HEADER_FIELDS/PAGE_1/PAGE_2
        self.table_entries = {}    # (load, column) -> StringVar
        self.counterweight_entries = {}  # 'weight1'/'count1'/'weight2'/'count2' -> StringVar

        top = tk.Frame(self)
        top.pack(fill='x', padx=8, pady=8)
        tk.Button(top, text="1. Choose base report (.docx)", command=self.choose_base).pack(side='left')
        tk.Button(top, text="2. Choose handwritten source (PDF/photo)", command=self.choose_source).pack(side='left', padx=8)
        tk.Button(top, text="3. Extract", command=self.run_extraction).pack(side='left')

        self.status = tk.Label(self, text="Pick a base report and a handwritten source to begin.")
        self.status.pack(fill='x', padx=8)

        body = tk.Frame(self)
        body.pack(fill='both', expand=True, padx=8, pady=8)

        self.image_label = tk.Label(body, text="(page image will appear here)")
        self.image_label.pack(side='left', fill='both', expand=True)

        form_container = tk.Frame(body)
        form_container.pack(side='left', fill='both', expand=True)
        canvas = tk.Canvas(form_container)
        scrollbar = tk.Scrollbar(form_container, orient='vertical', command=canvas.yview)
        self.form = tk.Frame(canvas)
        self.form.bind('<Configure>', lambda e: canvas.configure(scrollregion=canvas.bbox('all')))
        canvas.create_window((0, 0), window=self.form, anchor='nw')
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side='left', fill='both', expand=True)
        scrollbar.pack(side='right', fill='y')

        tk.Button(self, text="4. Generate report", command=self.generate).pack(pady=8)

    def choose_base(self):
        path = filedialog.askopenfilename(filetypes=[("Word documents", "*.docx")])
        if path:
            self.base_docx_path = path
            self.status.config(text=f"Base report: {path}")

    def choose_source(self):
        path = filedialog.askopenfilename(
            filetypes=[("Handwritten source", "*.pdf *.jpg *.jpeg *.png")])
        if path:
            self.source_path = path
            self.status.config(text=f"Source: {path}")

    def _add_field_row(self, field, value):
        row = tk.Frame(self.form)
        row.pack(fill='x', pady=2)
        tk.Label(row, text=field['key'], width=32, anchor='w').pack(side='left')
        var = tk.StringVar(value=value)
        entry = tk.Entry(row, textvariable=var, width=40, bg='#ffe0e0' if not value else 'white')
        entry.pack(side='left')
        var.trace_add('write', lambda *_, e=entry, v=var: e.config(bg='white' if v.get() else '#ffe0e0'))
        self.entries[field['key']] = var

    def _extract_page(self, page_index, fields, label):
        self.status.config(text=f"Reading {label} with local vision model (this may take a while)...")
        self.update()
        try:
            return extract_fields(self.page_images[page_index], fields)
        except RuntimeError as exc:
            messagebox.showerror("Extraction failed", str(exc))
            self.status.config(text="Extraction failed - see error dialog.")
            return {field['key']: '' for field in fields}

    def run_extraction(self):
        if not self.base_docx_path or not self.source_path:
            messagebox.showerror("Missing files", "Choose both a base report and a handwritten source first.")
            return
        self.status.config(text="Rendering pages...")
        self.update()
        try:
            self.page_images = render_pages_to_images(self.source_path)
        except Exception as exc:
            messagebox.showerror("Could not read source file", str(exc))
            self.status.config(text="Failed to read the source file - see error dialog.")
            return

        if len(self.page_images) < 2:
            messagebox.showwarning(
                "Fewer pages than expected",
                f"Expected at least 2 pages (sections 1-10 live on pages 1-2) but found "
                f"{len(self.page_images)}. Extraction will only cover the page(s) present.")

        for widget in self.form.winfo_children():
            widget.destroy()
        self.entries = {}
        self.table_entries = {}
        self.counterweight_entries = {}

        page1_raw = self._extract_page(0, PAGE_1_FIELDS, "page 1 (sections 1-4)")
        for field in PAGE_1_FIELDS:
            self._add_field_row(field, page1_raw.get(field['key'], ''))

        if len(self.page_images) >= 2:
            page2_raw = self._extract_page(1, PAGE_2_FIELDS, "page 2 (sections 5-10)")
            for field in PAGE_2_FIELDS:
                self._add_field_row(field, page2_raw.get(field['key'], ''))

        tk.Label(self.form, text="Section 9 - Counterweight", font=('', 10, 'bold')).pack(anchor='w', pady=(10, 0))
        cw_row = tk.Frame(self.form)
        cw_row.pack(fill='x', pady=2)
        for name in ('weight1', 'count1', 'weight2', 'count2'):
            tk.Label(cw_row, text=name, width=8).pack(side='left')
            var = tk.StringVar()
            tk.Entry(cw_row, textvariable=var, width=8).pack(side='left', padx=(0, 8))
            self.counterweight_entries[name] = var

        tk.Label(self.form, text="Section 10 - Load Test table", font=('', 10, 'bold')).pack(anchor='w', pady=(10, 0))
        header_row = tk.Frame(self.form)
        header_row.pack(fill='x')
        tk.Label(header_row, text="Load", width=8).pack(side='left')
        for col in LOAD_TEST_COLUMNS:
            tk.Label(header_row, text=col, width=14).pack(side='left')
        for load in LOAD_TEST_LOADS:
            row = tk.Frame(self.form)
            row.pack(fill='x')
            tk.Label(row, text=f"{load}%", width=8).pack(side='left')
            for col in LOAD_TEST_COLUMNS:
                var = tk.StringVar()
                tk.Entry(row, textvariable=var, width=14).pack(side='left')
                self.table_entries[(load, col)] = var

        if self.page_images:
            preview = self.page_images[0].copy()
            preview.thumbnail((500, 700))
            self._preview_imgtk = ImageTk.PhotoImage(preview)
            self.image_label.config(image=self._preview_imgtk, text='')

        self.status.config(text="Review every value against the source image, correct anything wrong, then Generate.")

    @staticmethod
    def _parse_int(label, raw):
        """Convert a counterweight entry's text to int, treating a blank
        entry as 0 (matching the "skip counterweight if any field is blank"
        rule below). Raises ValueError with a message naming the offending
        field/value on anything else non-numeric (e.g. stray text typed by
        a user correcting a bad vision-model reading), so the caller can
        show it in a dialog instead of letting the exception crash the app."""
        try:
            return int(raw or 0)
        except ValueError:
            raise ValueError(f"{label} must be a whole number - got {raw!r}.") from None

    @staticmethod
    def _parse_float(label, raw):
        """Convert a Load Test table entry's text to float, treating a blank
        entry as 0.0. Raises ValueError with a message naming the offending
        field/value on anything non-numeric, for the same reason as
        _parse_int above."""
        if not raw:
            return 0.0
        try:
            return float(raw)
        except ValueError:
            raise ValueError(f"{label} must be a number - got {raw!r}.") from None

    def generate(self):
        if not self.base_docx_path:
            messagebox.showerror("Missing base report", "Choose a base report first.")
            return

        # Validate and convert every numeric field up front, before touching
        # the filesystem, so a bad value (e.g. "N/A" typed over a blank/
        # illegible vision-model reading) shows a clear error dialog naming
        # the field and lets the user go back and fix it, rather than
        # crashing mid-generate with an uncaught ValueError after a
        # half-written file has already been created.
        try:
            weights_and_counts = [
                self._parse_int(f"Section 9 Counterweight '{key}'", self.counterweight_entries[key].get())
                for key in ('weight1', 'count1', 'weight2', 'count2')
            ]
            table_values = {}
            up_currents, down_currents = [], []
            for load in LOAD_TEST_LOADS:
                up_val = self.table_entries[(load, 'up_current')].get()
                up_volt = self.table_entries[(load, 'up_voltage')].get()
                down_val = self.table_entries[(load, 'down_current')].get()
                down_volt = self.table_entries[(load, 'down_voltage')].get()
                table_values[load] = (up_val, up_volt, down_val, down_volt)
                up_currents.append(self._parse_float(f"Load Test table {load}% Up Current", up_val))
                down_currents.append(self._parse_float(f"Load Test table {load}% Down Current", down_val))
        except ValueError as exc:
            messagebox.showerror("Invalid value", str(exc))
            self.status.config(text="Invalid value - see error dialog.")
            return

        save_path = filedialog.asksaveasfilename(defaultextension='.docx',
                                                   filetypes=[("Word documents", "*.docx")])
        if not save_path:
            return
        shutil.copy(self.base_docx_path, save_path)

        # Everything from here through doc.save() assumes the base .docx has
        # the exact section/table structure the field schema expects (e.g.
        # docx.Document(save_path) succeeding, set_field_value finding each
        # field['section'], doc.tables[LOAD_TEST_TABLE_INDEX] existing with
        # enough rows/cols). If the user picked the wrong file via "1. Choose
        # base report" (nothing upstream validates it's the right template),
        # any of these can raise (KeyError/IndexError/etc.). docx.Document
        # buffers everything in memory until doc.save() runs, so on failure
        # here the file on disk is still just the unmodified copy made above
        # by shutil.copy - not a half-written/corrupted file - so this is
        # purely about surfacing a clear message instead of an unhandled
        # traceback, matching every other failure path in this module.
        try:
            doc = docx.Document(save_path)

            for field in HEADER_FIELDS:
                value = self.entries[field['key']].get()
                if value:
                    set_field_value_all_pages(doc, field['anchor'], value, sep=field.get('sep', r'\.?\s*:?\s*'))

            for field in PAGE_1_FIELDS + PAGE_2_FIELDS:
                value = self.entries[field['key']].get()
                if value:
                    set_field_value(doc, field['anchor'], value, section=field['section'],
                                     sep=field.get('sep', r'\.?\s*:?\s*'),
                                     occurrence_index=field.get('occurrence_index', 0))

            if all(weights_and_counts):
                set_counterweight(doc, *weights_and_counts)

            for load in LOAD_TEST_LOADS:
                row = LOAD_TEST_TABLE_ROWS[load]
                up_val, up_volt, down_val, down_volt = table_values[load]
                if up_val:
                    set_table_cell(doc.tables[LOAD_TEST_TABLE_INDEX], row, LOAD_TEST_TABLE_COLS['up_current'], up_val)
                if up_volt:
                    set_table_cell(doc.tables[LOAD_TEST_TABLE_INDEX], row, LOAD_TEST_TABLE_COLS['up_voltage'], up_volt)
                if down_val:
                    set_table_cell(doc.tables[LOAD_TEST_TABLE_INDEX], row, LOAD_TEST_TABLE_COLS['down_current'], down_val)
                if down_volt:
                    set_table_cell(doc.tables[LOAD_TEST_TABLE_INDEX], row, LOAD_TEST_TABLE_COLS['down_voltage'], down_volt)

            doc.save(save_path)
        except Exception as exc:
            messagebox.showerror(
                "Template mismatch",
                f"This base report doesn't match the expected template structure: {exc}")
            self.status.config(text="Failed to write the report - see error dialog.")
            return

        if any(up_currents) or any(down_currents):
            patch_load_test_chart(save_path, up_currents, down_currents)

        self.status.config(text=f"Saved: {save_path}")
        messagebox.showinfo("Done", f"Report saved to:\n{save_path}\n\nProofread it before signing.")


def main():
    App().mainloop()


if __name__ == '__main__':
    main()
