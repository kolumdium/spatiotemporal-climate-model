## True Dynamic Routing

Practical shape here: sun is already snapped to a 1° (az, alt) grid. A ~30 min walk moves the sun ~7–8°, so only a handful of cells. A solid approach would be: for the OD time window, stamp each edge’s shade fraction per relevant sun cell, then run TD Dijkstra where edge cost = CoolWalks weight for the cell at arrival time. Work estimate: ~1–2 days (custom search or NetworkX with time-augmented state, caching unions per cell, tests near sunrise/sunset). Iterative “route → re-stamp along path → re-route” is smaller (~half day) but heuristic / can oscillate.
Recommendation: do not build TD pathfinding now. Second-level accuracy is unnecessary for walking; static/departure stamps already drive sensible shade/sun routes. Ship evaluation + preference first.
