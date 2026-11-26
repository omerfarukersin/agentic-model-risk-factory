"""Parity engine (BLUEPRINT C10): literal port, L0–L4 comparison, gotcha detectors, Run A and Run B.

Modules:

* :mod:`mrf.parity.porter`: deterministic literal port of the legacy SAS program (D-015), plus the
  corrected variant used after the G1 fix is approved at Gate 3.
* :mod:`mrf.parity.engine`: tolerances from ``config/parity.yaml``, row alignment, L0–L4, and
  ``decisions_reversed``.
* :mod:`mrf.parity.detectors`: G1, G4, G5, G7 and G9 detectors and ``diagnose``.
* :mod:`mrf.parity.runs`: Run A (frozen coefficients) and Run B (re-estimation), and the
  ``parity.json`` content.
* :mod:`mrf.parity.baseline`: loading and checksum-verifying a frozen legacy baseline.
* :mod:`mrf.parity.sas_runtime`: SAS DATA-step semantics shared by the engine and generated code.
"""

from mrf.parity.detectors import Diagnosis, diagnose
from mrf.parity.engine import Comparison, DecisionReversal, Tolerances, decisions_reversed, load_tolerances
from mrf.parity.porter import PortedModule, PortError, PortVariant, corrected_port, literal_port, port_diff
from mrf.parity.runs import ParityInputs, RunOutcome, build_parity_json, load_inputs, run_a, run_b

__all__ = [
    "Comparison",
    "DecisionReversal",
    "Diagnosis",
    "ParityInputs",
    "PortError",
    "PortVariant",
    "PortedModule",
    "RunOutcome",
    "Tolerances",
    "build_parity_json",
    "corrected_port",
    "decisions_reversed",
    "diagnose",
    "literal_port",
    "load_inputs",
    "load_tolerances",
    "port_diff",
    "run_a",
    "run_b",
]
