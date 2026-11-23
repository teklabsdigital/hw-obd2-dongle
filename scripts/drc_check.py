"""What counts as a clean KiCad DRC report for this board (used by gen_pcb.py and gen_fab.py).

The bench board's J1 is a 5-pin header standing in for the 16-pin J1962 plug, so the
schematic-parity check reports one "No pad found for pin" note per unused J1962 pin
of footprint J1.  Those are expected; every other item is a problem.
"""


def split_parity(report):
    """(expected J1 notes, other schematic-parity items) of a kicad-cli DRC JSON report."""
    parity = report.get("schematic_parity", [])
    bench = [v for v in parity if "No pad found for pin" in v["description"]
             and v["items"][0]["description"] == "Footprint J1"]
    other = [v for v in parity if v not in bench]
    return bench, other


def problems(report):
    """Every item that makes the board unfit to build: violations, unconnected items and
    schematic-parity items other than the expected J1 notes."""
    return (report.get("violations", []) + report.get("unconnected_items", [])
            + split_parity(report)[1])
