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
    HEADER_FIELDS, PREAMBLE_FIELDS, PAGE_1_FIELDS, PAGE_2_FIELDS, SEC10,
    LOAD_TEST_TABLE_ROWS, LOAD_TEST_TABLE_COLS,
    COUNTERWEIGHT_EXTRACT_FIELDS, LOAD_TEST_TABLE_EXTRACT_FIELDS,
)
from lift_report_autofill.extractor import render_pages_to_images, extract_fields
from lift_report_autofill.field_writer import (
    set_field_value, set_field_value_all_pages, set_table_cell, set_counterweight,
    find_section_table,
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

    @staticmethod
    def _make_entry(parent, value='', width=40, **pack_kwargs):
        """Create a tk.Entry bound to a StringVar, pink-highlighted while blank and
        turning white as soon as it has a value (from extraction or the user typing)
        - the visual "needs review" flag every extracted field uses. Returns the
        StringVar; the caller adds it to whichever tracking dict is appropriate
        (self.entries, self.counterweight_entries, self.table_entries)."""
        text = '' if value is None else str(value)
        var = tk.StringVar(value=text)
        entry = tk.Entry(parent, textvariable=var, width=width, bg='#ffe0e0' if not text else 'white')
        entry.pack(side='left', **pack_kwargs)
        var.trace_add('write', lambda *_, e=entry, v=var: e.config(bg='white' if v.get() else '#ffe0e0'))
        return var

    def _add_field_row(self, field, value):
        row = tk.Frame(self.form)
        row.pack(fill='x', pady=2)
        tk.Label(row, text=field['key'], width=32, anchor='w').pack(side='left')
        self.entries[field['key']] = self._make_entry(row, value, width=40)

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

        page2_raw, load_test_raw = {}, {}
        if len(self.page_images) >= 2:
            # Counterweight is bundled into the same page-2 call as everything else in
            # PAGE_2_FIELDS (small, 4-field addition, low risk). The Load Test table gets
            # its own dedicated call below instead - a 20-cell grid is a known weak spot
            # for the local vision model (row/column misalignment), and bundling it into
            # the ~30-field page-2 prompt would add noise on exactly the field type least
            # able to tolerate it (see spec's "Extraction call flow" section).
            page2_raw = self._extract_page(
                1, PAGE_2_FIELDS + COUNTERWEIGHT_EXTRACT_FIELDS, "page 2 (sections 5-10)")
            for field in PAGE_2_FIELDS:
                self._add_field_row(field, page2_raw.get(field['key'], ''))
            load_test_raw = self._extract_page(1, LOAD_TEST_TABLE_EXTRACT_FIELDS, "load test table (section 8)")

        tk.Label(self.form, text="Section 9 - Counterweight", font=('', 10, 'bold')).pack(anchor='w', pady=(10, 0))
        cw_row = tk.Frame(self.form)
        cw_row.pack(fill='x', pady=2)
        for name in ('weight1', 'count1', 'weight2', 'count2'):
            tk.Label(cw_row, text=name, width=8).pack(side='left')
            self.counterweight_entries[name] = self._make_entry(
                cw_row, page2_raw.get(f'cwt_{name}', ''), width=8, padx=(0, 8))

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
                self.table_entries[(load, col)] = self._make_entry(
                    row, load_test_raw.get(f'load_test_{load}_{col}', ''), width=14)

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

    @staticmethod
    def _cell_float(text):
        """Best-effort float parse of an existing table cell's text, used
        only to seed the chart series for a Load Test cell the user left
        blank (so the chart matches whatever value the base report's table
        cell already carries instead of a fabricated 0.0). Returns 0.0 for
        anything non-numeric rather than raising - by this point we're
        reading text that was never user-reviewed input, just whatever was
        already baked into the base report."""
        try:
            return float(text.strip())
        except (TypeError, ValueError):
            return 0.0

    def generate(self):
        if not self.base_docx_path:
            messagebox.showerror("Missing base report", "Choose a base report first.")
            return

        if not self.entries:
            messagebox.showerror("Nothing extracted", 'Run "3. Extract" first.')
            return

        # Validate and convert every numeric field up front, before touching
        # the filesystem, so a bad value (e.g. "N/A" typed over a blank/
        # illegible vision-model reading) shows a clear error dialog naming
        # the field and lets the user go back and fix it, rather than
        # crashing mid-generate with an uncaught ValueError after a
        # half-written file has already been created.
        try:
            counterweight_raw = [self.counterweight_entries[key].get() for key in ('weight1', 'count1', 'weight2', 'count2')]
            # weight1/weight2 are kg and are commonly decimals in real reports (e.g.
            # "8.9 kg" alongside "48 kg" blocks) - parse them as floats. count1/count2
            # are piece counts and are always whole numbers - parse them as ints.
            weights_and_counts = [
                self._parse_float("Section 9 Counterweight 'weight1'", counterweight_raw[0]),
                self._parse_int("Section 9 Counterweight 'count1'", counterweight_raw[1]),
                self._parse_float("Section 9 Counterweight 'weight2'", counterweight_raw[2]),
                self._parse_int("Section 9 Counterweight 'count2'", counterweight_raw[3]),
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

        # Everything from here through doc.save() (and the chart patch right
        # after it) assumes the base .docx has the exact section/table
        # structure the field schema expects (e.g. docx.Document(save_path)
        # succeeding, set_field_value finding each field['section'],
        # find_section_table locating the Load Test table, chart1.xml having
        # the expected <c:ser> shape). If the user picked the wrong file via
        # "1. Choose base report" (nothing upstream validates it's the right
        # template), any of these can raise (KeyError/IndexError/etc.).
        # docx.Document buffers everything in memory until doc.save() runs,
        # so on failure before doc.save() the file on disk is still just the
        # unmodified copy made above by shutil.copy - not a half-written/
        # corrupted file. A failure from patch_load_test_chart (which runs
        # after doc.save()) is different: the .docx on disk by then does have
        # the field/table writes applied, just not the chart patch - still
        # far better to report clearly here than let it surface as a bare
        # traceback, matching every other failure path in this module.
        not_written = []
        try:
            doc = docx.Document(save_path)

            for field in HEADER_FIELDS + PREAMBLE_FIELDS:
                var = self.entries.get(field['key'])
                if var is None:
                    continue
                value = var.get()
                if value:
                    n = set_field_value_all_pages(doc, field['anchor'], value, sep=field.get('sep', r'\.?\s*:?\s*'))
                    if n == 0:
                        not_written.append(field['key'])

            for field in PAGE_1_FIELDS + PAGE_2_FIELDS:
                if field['section'] is None:
                    continue  # header/preamble fields, already written above via set_field_value_all_pages
                var = self.entries.get(field['key'])
                if var is None:
                    continue  # e.g. page 2 was never extracted (1-page source)
                value = var.get()
                if value:
                    n = set_field_value(doc, field['anchor'], value, section=field['section'],
                                         sep=field.get('sep', r'\.?\s*:?\s*'),
                                         occurrence_index=field.get('occurrence_index', 0),
                                         value_occurrence=field.get('value_occurrence', 0),
                                         full_line_fallback=field.get('full_line_fallback', False))
                    if n == 0:
                        not_written.append(field['key'])

            # weight1/count1 are required; weight2/count2 are optional - a real
            # source PDF commonly has only one counterweight block size filled
            # in, with the second weight/count genuinely left blank on the
            # page (see set_counterweight's single-term mode). _parse_int/
            # _parse_float turn a blank entry into 0, so gating on the parsed
            # values (as an earlier version of this code did) could not tell
            # "genuinely zero" apart from "left blank" - gate on the raw
            # strings instead. Exactly one of weight2/count2 filled is
            # ambiguous (ambiguous fields it can't safely fill are left blank
            # rather than guessed - never a plausible wrong reading) and is
            # skipped, flagged via not_written, same as the "nothing at all"
            # case, so a partially-filled Counterweight section is never
            # silently wrong.
            weight1_raw, count1_raw, weight2_raw, count2_raw = counterweight_raw
            has_term2 = bool(weight2_raw) and bool(count2_raw)
            no_term2 = not weight2_raw and not count2_raw
            if weight1_raw and count1_raw and (has_term2 or no_term2):
                weight1, count1, weight2, count2 = weights_and_counts
                if has_term2:
                    n = set_counterweight(doc, weight1, count1, weight2, count2)
                else:
                    n = set_counterweight(doc, weight1, count1)
                if n == 0:
                    not_written.append('counterweight')
            else:
                not_written.append('counterweight')

            load_test_table = find_section_table(doc, SEC10)
            chart_up_currents = list(up_currents)
            chart_down_currents = list(down_currents)
            for i, load in enumerate(LOAD_TEST_LOADS):
                row = LOAD_TEST_TABLE_ROWS[load]
                up_val, up_volt, down_val, down_volt = table_values[load]
                up_col = LOAD_TEST_TABLE_COLS['up_current']
                down_col = LOAD_TEST_TABLE_COLS['down_current']
                if up_val:
                    set_table_cell(load_test_table, row, up_col, up_val)
                else:
                    # Blank entry: leave the base report's existing cell value
                    # alone, and use it (not a fabricated 0.0) for the chart
                    # series below so the chart doesn't contradict the table.
                    chart_up_currents[i] = self._cell_float(load_test_table.rows[row].cells[up_col].text)
                if up_volt:
                    set_table_cell(load_test_table, row, LOAD_TEST_TABLE_COLS['up_voltage'], up_volt)
                if down_val:
                    set_table_cell(load_test_table, row, down_col, down_val)
                else:
                    chart_down_currents[i] = self._cell_float(load_test_table.rows[row].cells[down_col].text)
                if down_volt:
                    set_table_cell(load_test_table, row, LOAD_TEST_TABLE_COLS['down_voltage'], down_volt)

            doc.save(save_path)

            if any(chart_up_currents) or any(chart_down_currents):
                patch_load_test_chart(save_path, chart_up_currents, chart_down_currents)
        except Exception as exc:
            messagebox.showerror(
                "Template mismatch",
                f"This base report doesn't match the expected template structure: {exc}")
            self.status.config(text="Failed to write the report - see error dialog.")
            return

        self.status.config(text=f"Saved: {save_path}")
        message = f"Report saved to:\n{save_path}\n\nProofread it before signing."
        if not_written:
            message += (
                f"\n\n{len(not_written)} field(s) could not be located in this base "
                f"report and were not written:\n" + ", ".join(not_written)
            )
        messagebox.showinfo("Done", message)


def main():
    App().mainloop()


if __name__ == '__main__':
    main()
