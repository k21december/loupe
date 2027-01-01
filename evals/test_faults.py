"""10 circuits with one planted fault each. Readings are hand-worked (not from the solver), ~1% noise."""
import pytest

from friday import circuit


def part(name, kind, a, b, value):
    return dict(name=name, type=kind, a=a, b=b, value=value)


def divider(v=10):
    return [part("V1", "V", "in", "gnd", v), part("R1", "R", "in", "out", 1000), part("R2", "R", "out", "gnd", 1000)]


LADDER = [part("V1", "V", "in", "gnd", 12), part("R1", "R", "in", "a", 1000), part("R2", "R", "a", "b", 1000),
          part("R3", "R", "b", "gnd", 1000)]
LED = [part("V1", "V", "in", "gnd", 5), part("R1", "R", "in", "a", 330), part("D1", "D", "a", "gnd", 2.0)]
TWIN = [part("V1", "V", "in", "gnd", 9), part("R1", "R", "in", "x", 2000), part("R2", "R", "x", "gnd", 1000),
        part("R3", "R", "in", "y", 1000), part("R4", "R", "y", "gnd", 2000)]

# (circuit, measured volts, planted fault)
FAULTS = [
    (divider(), {"in": 10.02, "out": 9.96}, "R2 open"),
    (LADDER, {"a": 11.95, "b": 0.01}, "R2 open"),
    (LADDER, {"a": 11.96, "b": 11.93}, "R3 open"),
    (LADDER, {"in": 12.05, "a": 0.0, "b": 0.0}, "R1 open"),
    (LADDER, {"a": 6.03, "b": 6.02}, "R2 shorted"),
    (LADDER, {"a": 11.04, "b": 10.02}, "R3 is 10x too big"),
    (LADDER, {"a": 6.31, "b": 5.69}, "R2 is 10x too small"),
    (LED, {"in": 5.01, "a": 4.97}, "D1 installed backwards"),
    (divider(), {"in": 0.0, "out": 0.0}, "V1 supply dead or unplugged"),
    (TWIN, {"x": 3.02, "y": 0.0}, "R4 shorted"),
]


@pytest.mark.parametrize("netlist,measured,planted", FAULTS)
def test_planted_fault_is_among_the_answers(netlist, measured, planted):
    out = circuit.diagnose(netlist, measured)
    assert not out["matches_design"]
    assert planted in out["faults_that_fit"]


def test_healthy_circuits_raise_no_fault():
    for netlist, measured in ((divider(), {"out": 5.03}), (LADDER, {"a": 7.96, "b": 4.02}),
                              (LED, {"a": 2.01}), (TWIN, {"x": 2.98, "y": 6.04})):
        out = circuit.diagnose(netlist, measured)
        assert out["matches_design"] and out["faults_that_fit"] == []


if __name__ == "__main__":  # honest scoreboard: found vs. pinned down to one answer
    found = unique = 0
    for netlist, measured, planted in FAULTS:
        fits = circuit.diagnose(netlist, measured)["faults_that_fit"]
        found += planted in fits
        unique += fits == [planted]
        print(f"{planted:30} fits: {fits}")
    print(f"found {found}/10, uniquely identified {unique}/10")
