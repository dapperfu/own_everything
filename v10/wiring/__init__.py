"""Own Everything wiring: deterministic placement, routing, cable solids, schematic, cut list, carrier and assembly steps
for any enclosure. Input format: README.md. Entry point: wiring.solve.solve(design, out_dir)."""
from .solve import solve, VERSION  # noqa: F401
