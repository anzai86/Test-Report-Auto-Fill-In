import shutil
import zipfile
import re
from lift_report_autofill.chart_patch import patch_load_test_chart

FIXTURE = r"tests/fixtures/T890 L1.docx"


def test_patch_load_test_chart_updates_both_series(tmp_path):
    target = tmp_path / "patched.docx"
    shutil.copy(FIXTURE, target)

    patch_load_test_chart(str(target), up_currents=[1.1, 2.2, 3.3, 4.4, 5.5],
                           down_currents=[6.6, 7.7, 8.8, 9.9, 10.1])

    with zipfile.ZipFile(target) as z:
        chart_xml = z.read('word/charts/chart1.xml').decode('utf-8')

    ser_blocks = re.findall(r'<c:ser>.*?</c:ser>', chart_xml, re.S)
    assert len(ser_blocks) == 2
    up_vals = re.findall(r'<c:v>([^<]*)</c:v>', re.search(r'<c:yVal>(.*?)</c:yVal>', ser_blocks[0], re.S).group(1))
    down_vals = re.findall(r'<c:v>([^<]*)</c:v>', re.search(r'<c:yVal>(.*?)</c:yVal>', ser_blocks[1], re.S).group(1))
    assert up_vals == ['1.1', '2.2', '3.3', '4.4', '5.5']
    assert down_vals == ['6.6', '7.7', '8.8', '9.9', '10.1']
