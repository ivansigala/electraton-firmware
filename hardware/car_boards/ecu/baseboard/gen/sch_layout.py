"""How the schematic is drawn: the functional groups of each sheet, in reading order.

design.py stays the source of truth for the circuit. The groups are declared in the block files with kit.group();
they only say which parts are drawn together and in what order. sch.py turns each group into a wired drawing:

- parts with three or more pins and connectors are "anchors": drawn as symbols, in the order listed;
- the two-pin parts on an anchor pin's net are wired to that pin (shunt parts hang from the wire, series parts sit
  in it), so list them after their anchor;
- two-pin parts that reach no anchor pin in the group form their own wired chain, starting with a net label;
- parts between two rails (decoupling) are drawn as a row beside the anchor they are listed after.

Options per group: nodes = rails drawn as wired nodes inside this group (the power path), flip = anchors mirrored
so their pins face right, note = lines printed under the title.
"""
import design  # noqa: F401  (loads the block files)
from kit import GROUPS  # noqa: F401
