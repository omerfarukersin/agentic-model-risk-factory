"""I-110: edits made at G1 reach inventory.json, which the Inventory page reads."""

from mrf.stages import discover


class _Ctx:
    def __init__(self) -> None:
        self.written: dict = {}

    def write_json(self, name: str, data: dict) -> None:
        self.written[name] = data


def test_g1_edits_are_written_to_the_inventory_file() -> None:
    ctx = _Ctx()
    state = {"inventory": {"owner": "OWNER INPUT", "purpose": "PD"}}
    out = discover.on_approve(state, {"edits": {"owner": "Retail Credit Risk"}}, {"ctx": ctx})
    assert out["inventory"]["owner"] == "Retail Credit Risk"
    assert ctx.written["inventory.json"]["owner"] == "Retail Credit Risk"


def test_no_edits_leave_the_file_alone() -> None:
    ctx = _Ctx()
    discover.on_approve({"inventory": {"owner": "x"}}, {"edits": {}}, {"ctx": ctx})
    assert ctx.written == {}
