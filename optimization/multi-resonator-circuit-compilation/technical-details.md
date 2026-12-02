# Fixed assignments and the six-CZ validation case

## Reproducing the fixed resonator assignments

The preliminary schedule assigns a resonator to each routed CZ. A1 keeps that assignment, as does the comparison that allows concurrency alone. Stage 2 can choose a different loaded operand in either case.

1. Visit gates in routed order, respecting precedence and breaking ties by operation ID. Place a one-qubit gate with its state at its anchor. The construction fails if the state is still in a resonator.
2. For a CZ, try each compatible resonator and each operand as the state to load. Scan ahead in routed order, skipping gates already placed. Stop at a one-qubit gate on that state, a CZ on it that cannot use that resonator, or a CZ on two other qubits that requires the resonator. None of the 32 routed inputs has a retained barrier.
3. Among the next two CZs before that stopping point, count how many act on the proposed state and can use the proposed resonator. Choose the highest score. Break ties by favouring an assignment that already permits the current CZ, then fewer forced unloads, lower resonator ID and lower qubit ID.
4. Unload the chosen state from its old resonator if necessary, return its partner to its anchor, and empty the chosen resonator of any other state. Issue each required unload once. Load the chosen operand if needed, execute the CZ and record the resonator.
5. After a CZ, visit resident states in ascending qubit ID order, breaking ties by resonator ID. Apply the two-gate test from the last gate the state served. Keep it if a CZ in that window can reuse it. Otherwise unload it. After the last gate unload all remaining states in the same order.

Place newly generated operations in the order the rule produced them. For recorded layers, use layer order, then operation type (unload, load, CZ, one-qubit gate), then qubit, resonator, routed-gate and event IDs. Place each operation in its earliest feasible layer and replay the schedule before using its assignments. The benchmark verifier reconstructs and checks the assignments.

## Why the six-CZ example has minimum cost 16 at unit depth weight

The four vertices of a complete graph are resonators. Each edge carries one qubit, named by its two endpoints. The six commuting CZs have the following fixed assignments.

| Gate | Qubits | Resonator |
| --- | --- | --- |
| a | 12, 13 | 1 |
| b | 12, 14 | 1 |
| c | 13, 14 | 1 |
| d | 12, 23 | 2 |
| e | 12, 24 | 2 |
| f | 13, 23 | 3 |

There are no one-qubit gates. The safe scheduling horizon is 18. Each state must return to its anchor. This schedule uses eight MOVEs and eight layers.

| Layer | Resonator 1 | Resonator 2 | Resonator 3 |
| --- | --- | --- | --- |
| 0 | Load 12 | | Load 23 |
| 1 | b | | f |
| 2 | a | | Unload 23 |
| 3 | Unload 12 | | |
| 4 | | Load 12 | |
| 5 | Load 14 | d | |
| 6 | c | e | |
| 7 | Unload 14 | Unload 12 | |

The three CZ pairs on resonator 1 form a triangle. One resident state can serve at most two of those pairs, so at least two residencies are needed there. Resonators 2 and 3 need at least one apiece. Four residencies take at least eight MOVEs. The four distinct anchor–resonator pairs used by the schedule attain this bound. The two anchors 12 and 13 already meet every CZ pair, and edges (12, 24) and (13, 23) are disjoint. Thus the anchor-only vertex-cover number is two.

Resonator 1 needs at least seven layers for three CZs and four MOVEs. Since the MOVE count is even, a schedule cheaper than 16 would have exactly eight MOVEs and seven layers. Number those layers 0 through 6. The two residencies on resonator 1 must account for all seven layers. They last three and four layers in some order and hold different operands. Gates d and e must share one residency on resonator 2. Their only shared operand, 12, occupies that resonator for at least four consecutive layers including its load and unload.

- If resonator 1 holds 13 and 14, gates a and b run in different residencies and both need qubit 12 at its anchor. Their layers can only be {1, 4}, {1, 5} or {2, 5}. Every consecutive four-layer window includes at least one layer from each possible pair. One of those gates therefore conflicts with the residency of 12 on resonator 2.
- If resonator 1 holds 12, this residency lasts at least three layers and must be disjoint from the four layers on resonator 2. Together they fill the seven layers. The first residency can serve just one CZ. During the other residency on resonator 1, qubit 12 is unavailable, so only gate c can run. This leaves one of the three required CZs unscheduled.

Seven layers are impossible at eight MOVEs. The exhibited concurrent schedule therefore attains the minimum cost of 16. Under serialization the six CZs and at least eight MOVEs require at least 14 layers, for a cost of at least 22.
