"""50 calculations with hand-worked answers, checked in Python AND in the Excel formula (LibreOffice)."""
import shutil
import subprocess

import openpyxl
import pytest

from friday import calc
from friday.bench import Bench

V = "V"
CASES = [
    ("thevenin_resistance_loaded", dict(voc="10 V", vload="5 V", rload="1 kohm"), 1000),
    ("thevenin_resistance_loaded", dict(voc="12 V", vload="8 V", rload="2 kohm"), 1000),
    ("thevenin_resistance_loaded", dict(voc="9 V", vload="6 V", rload="470 ohm"), 235),
    ("thevenin_resistance_loaded", dict(voc="5 V", vload="4 V", rload="10 kohm"), 2500),
    ("thevenin_resistance_loaded", dict(voc="3.3 V", vload="1.1 V", rload="100 ohm"), 200),
    ("thevenin_resistance_short", dict(voc="10 V", isc="10 mA"), 1000),
    ("thevenin_resistance_short", dict(voc="5 V", isc="2 A"), 2.5),
    ("thevenin_resistance_short", dict(voc="9 V", isc="4.5 mA"), 2000),
    ("power_vi", dict(v="12 V", i="0.5 A"), 6),
    ("power_vi", dict(v="3.3 V", i="20 mA"), 0.066),
    ("power_vi", dict(v="5 volts", i="2 milliamps"), 0.01),
    ("power_vr", dict(v="10 V", r="100 ohm"), 1),
    ("power_vr", dict(v="12 V", r="1 kΩ"), 0.144),
    ("power_vr", dict(v="5 V", r="50 ohms"), 0.5),
    ("power_ir", dict(i="2 A", r="5 ohm"), 20),
    ("power_ir", dict(i="10 mA", r="1 k"), 0.1),
    ("power_ir", dict(i="100 uA", r="1 Mohm"), 0.01),
    ("ohms_voltage", dict(i="1 mA", r="4.7 kohm"), 4.7),
    ("ohms_voltage", dict(i="2 A", r="3 ohm"), 6),
    ("ohms_current", dict(v="12 V", r="4 kilohms"), 0.003),
    ("ohms_current", dict(v="5 V", r="220 ohm"), 0.022727272727),
    ("ohms_resistance", dict(v="3.3 V", i="1 mA"), 3300),
    ("ohms_resistance", dict(v="12 V", i="240 mA"), 50),
    ("percent_error", dict(measured="5.2 V", expected="5 V"), 4),
    ("percent_error", dict(measured="4.75 V", expected="5 V"), 5),
    ("percent_error", dict(measured="1.05 kohm", expected="1 kohm"), 5),
    ("percent_error", dict(measured="990 mV", expected="1 V"), 1),
    ("percent_error", dict(measured="-5.5 V", expected="-5 V"), 10),
    ("divider_output", dict(vin="10 V", r1="1 kohm", r2="1 kohm"), 5),
    ("divider_output", dict(vin="12 V", r1="10 kohm", r2="2 kohm"), 2),
    ("divider_output", dict(vin="5 V", r1="1 kohm", r2="4 kohm"), 4),
    ("divider_output", dict(vin="9 V", r1="200 ohm", r2="100 ohm"), 3),
    ("series_resistance", dict(r1="1 kohm", r2="2.2 kohm"), 3200),
    ("series_resistance", dict(r1="470 ohm", r2="330 ohm"), 800),
    ("parallel_resistance", dict(r1="1 kohm", r2="1 kohm"), 500),
    ("parallel_resistance", dict(r1="3 kohm", r2="6 kohm"), 2000),
    ("parallel_resistance", dict(r1="100 ohm", r2="400 ohm"), 80),
    ("rc_time_constant", dict(r="1 kohm", c="1 uF"), 0.001),
    ("rc_time_constant", dict(r="100 kohm", c="10 microfarads"), 1),
    ("rc_cutoff", dict(r="1 kohm", c="1 uF"), 159.15494309),
    ("rc_cutoff", dict(r="10 kohm", c="10 nF"), 1591.5494309),
    ("led_resistor", dict(vs="5 V", vf="2 V", i="10 mA"), 300),
    ("led_resistor", dict(vs="12 V", vf="3 V", i="20 mA"), 450),
    ("sqrt(p*r)", dict(p="4 W", r="100 ohm"), 20),
    ("average(a,b,c)", dict(a="1 V", b="2 V", c="6 V"), 3),
    ("max(a,b)-min(a,b)", dict(a="4.9 V", b="5.2 V"), 0.3),
    ("20*log10(vout/vin)", dict(vout="10 V", vin="1 V"), 20),
    ("c*v**2/2", dict(c="100 uF", v="10 V"), 0.005),
    ("(v1-v2)/r", dict(v1="5 V", v2="3.3 V", r="170 ohm"), 0.01),
    ("r0*(1+a*dt)", dict(r0="100 ohm", a="0.004", dt="50"), 120),
]


def recalculated(path, out):
    subprocess.run(["soffice", "--headless", f"-env:UserInstallation=file://{out}/lo", "--convert-to", "xlsx",
                    "--outdir", str(out / "calc"), str(path)], check=True, capture_output=True, timeout=120)
    return openpyxl.load_workbook(out / "calc" / path.name, data_only=True)


def test_there_are_50():
    assert len(CASES) == 50


def test_50_known_answers_in_python(tmp_path):
    b = Bench(tmp_path)
    misses = []
    for i, (formula, inputs, want) in enumerate(CASES, 1):
        got = b.calculate(formula, inputs)["value"]
        if got != pytest.approx(want, rel=1e-8):
            misses.append((i, formula, got, want))
    assert not misses


@pytest.mark.skipif(not shutil.which("soffice"), reason="LibreOffice not installed")
def test_50_excel_formulas_agree(tmp_path):
    b = Bench(tmp_path)
    for formula, inputs, _ in CASES:
        b.calculate(formula, inputs)
    ws = recalculated(b.project.path, tmp_path)["Calculations"]
    results = [ws.cell(r, 6).value for r in range(2, 52)]
    assert results == pytest.approx([c[2] for c in CASES], rel=1e-8)


@pytest.mark.skipif(not shutil.which("soffice"), reason="LibreOffice not installed")
def test_formulas_on_saved_readings_recalculate_and_survive_sorting(tmp_path):
    b = Bench(tmp_path)
    for name, value, unit in (("open circuit", 10, "V"), ("loaded", 5000, "mV"), ("load", 1, "kohm")):
        b.stage_reading(1, name, value, unit)
        b.confirm_reading()
    rth = b.calculate("thevenin_resistance_loaded", dict(voc="V_open_circuit", vload="V_loaded", rload="R_load"))
    assert rth["value"] == pytest.approx(1000)
    err = b.calculate("percent_error", dict(measured=rth["id"], expected="800 ohm"))
    assert err["value"] == pytest.approx(25)
    again = b.calculate("error * 200", dict(error=err["id"]))  # a percent reused as a fraction
    assert again["value"] == pytest.approx(50)
    avg = b.average_last(2)
    assert avg["value"] == pytest.approx(7.5)
    b.view("V")
    # Reverse his Readings rows by hand, as Excel's sort button would.
    wb = openpyxl.load_workbook(b.project.path)
    ws = wb["Readings"]
    data = [[c.value for c in row] for row in ws.iter_rows(min_row=2)]
    for r, row in enumerate(reversed(data), start=2):
        for c, value in enumerate(row, start=1):
            ws.cell(r, c).value = f"=D{r}*{'0.001' if row[4] == 'mV' else '1000' if row[4] == 'kohm' else '1'}" \
                if c == 6 else value
    wb.save(b.project.path)
    out = recalculated(b.project.path, tmp_path)
    assert [out["Calculations"].cell(r, 6).value for r in range(2, 6)] == pytest.approx([1000, 25, 50, 7.5])
    assert [out["Sort 1"].cell(r, 4).value for r in (2, 3)] == pytest.approx([5, 10])


@pytest.mark.parametrize("expression", ["__import__('os')", "a.real", "a[0]", "open('x')", "9**9**9", "a+b",
                                        "1/0", "exp(a)", "lambda: 1"])
def test_bad_expressions_are_refused(expression):
    with pytest.raises(ValueError):
        calc.evaluate(expression, {"a": (1.0, "V", "A1"), "b": (1.0, "A", "A2")})


def test_units():
    assert calc.parse_quantity("3 mohm") == pytest.approx((0.003, "Ω"))
    assert calc.parse_quantity("3 Mohm") == (3e6, "Ω")
    with pytest.raises(ValueError):
        calc.parse_unit("bananas")
    with pytest.raises(ValueError):
        calc.run("power_vi", {"v": (1, "A", ""), "i": (1, "A", "")})
    assert calc.pretty(0.0227272, "A") == "22.73 mA"
