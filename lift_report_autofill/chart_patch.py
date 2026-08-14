"""Patches the cached data series inside the Load Test scatter chart
(word/charts/chart1.xml) so the chart visually agrees with the Load Test
table's values.

Verified interactively against the real fixture (tests/fixtures/T890 L1.docx):
  - word/charts/chart1.xml contains exactly 2 <c:ser> blocks.
  - Series 0 has <c:tx><c:v>Up</c:v></c:tx> (c:idx=0, c:order=0); series 1 has
    <c:tx><c:v>Down</c:v></c:tx> (c:idx=1, c:order=1) - series order in the XML
    matches Up-then-Down, so series_index 0/1 map directly to up/down without
    any reordering. Cross-checked against the Load Test table (doc.tables[10]):
    series 0's cached y-values (9.2, 3.9, 1.3, 6.6, 11.7) exactly match the
    table's "UP / Current (A)" column, and series 1's (11.6, 6.5, 1.2, 3.9, 9)
    match the "DOWN / Current (A)" column - confirming the Up/Down mapping is
    not just name-based but also value-based.
  - Each series' <c:yVal><c:numRef><c:numCache> holds exactly 5
    <c:pt idx="N"><c:v>VALUE</c:v></c:pt> entries (idx 0-4, in ascending order),
    and the real XML's formatting matches the regex below exactly (double-quoted
    idx attribute, no whitespace inside the pt/v tags, no self-closing variants).
  - The x-axis (<c:xVal>) 5 points (0, 0.25, 0.5, 0.75, 1 - i.e. 0%/25%/50%/75%/100%)
    are template-fixed and are never touched by this module (the regex below only
    ever operates on the content between <c:yVal> and </c:yVal> of a given <c:ser>
    block, and "yVal" is not a substring of "xVal" so there is no risk of the two
    being confused).
  - Manually inspected the full patched chart1.xml after running the test in
    tests/test_chart_patch.py: only the 10 numeric <c:v> values inside the two
    <c:yVal> blocks changed; the <c:xVal> categories, series names/colors,
    axis titles, and every other part of the document were byte-identical to
    the original.

The embedded workbook backing "Edit Data in Excel" is intentionally left
unpatched - out of scope, since it only affects an Excel-editing interaction,
not what the saved report displays.
"""
import re
import shutil
import tempfile
import zipfile
import os

_SER_RE = re.compile(r'<c:ser>.*?</c:ser>', re.S)
_YVAL_RE = re.compile(r'<c:yVal>(.*?)</c:yVal>', re.S)
_PT_RE = re.compile(r'(<c:pt idx="(\d+)"><c:v>)([^<]*)(</c:v></c:pt>)')


def _replace_numcache_values(chart_xml, series_index, new_values):
    ser_blocks = list(_SER_RE.finditer(chart_xml))
    if series_index >= len(ser_blocks):
        raise ValueError(
            f"chart1.xml has only {len(ser_blocks)} <c:ser> block(s); "
            f"cannot patch series index {series_index}"
        )
    ser = ser_blocks[series_index]
    yval_match = _YVAL_RE.search(ser.group(0))
    if yval_match is None:
        raise ValueError(f"<c:ser> block {series_index} has no <c:yVal> section")
    yval_content = yval_match.group(1)

    pts = list(_PT_RE.finditer(yval_content))
    # Fail loudly rather than silently mispatching: zip() would otherwise
    # truncate to the shorter of pts/new_values, leaving trailing cached
    # points stale (if the real XML ever had a different point count than
    # the caller's data) without any error - exactly the kind of silent
    # corruption this module must never produce.
    if len(pts) != len(new_values):
        raise ValueError(
            f"<c:ser> block {series_index}'s <c:yVal> has {len(pts)} cached "
            f"point(s), expected {len(new_values)} to match the supplied values"
        )

    new_yval_content = yval_content
    for pt, value in zip(reversed(pts), reversed(new_values)):
        start, end = pt.span()
        replacement = f'{pt.group(1)}{value}{pt.group(4)}'
        new_yval_content = new_yval_content[:start] + replacement + new_yval_content[end:]

    new_ser = ser.group(0).replace(yval_content, new_yval_content)
    start, end = ser.span()
    return chart_xml[:start] + new_ser + chart_xml[end:]


def patch_load_test_chart(docx_path, up_currents, down_currents):
    """Rewrite the two cached data series in word/charts/chart1.xml inside the
    .docx at docx_path so the Load Test chart matches the given Up/Down
    current readings (5 values each, in table order: 0%, 25%, 50%, 75%, 100%).
    Rewrites the file in place."""
    assert len(up_currents) == 5 and len(down_currents) == 5

    tmp_fd, tmp_path = tempfile.mkstemp(suffix='.docx')
    os.close(tmp_fd)
    try:
        with zipfile.ZipFile(docx_path, 'r') as zin:
            chart_xml = zin.read('word/charts/chart1.xml').decode('utf-8')
            chart_xml = _replace_numcache_values(chart_xml, 0, up_currents)
            chart_xml = _replace_numcache_values(chart_xml, 1, down_currents)

            with zipfile.ZipFile(tmp_path, 'w', zipfile.ZIP_DEFLATED) as zout:
                for item in zin.infolist():
                    data = chart_xml.encode('utf-8') if item.filename == 'word/charts/chart1.xml' else zin.read(item.filename)
                    zout.writestr(item, data)
        shutil.move(tmp_path, docx_path)
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
