# BOT strategy checks

BOT 40 and BOT 50 share the rules used by human input, cameras and online matches. Target selection and physical throwing accuracy are separate. A sensible aim can still miss, hit a neighbour or land in a different ring. The level names refer to complete 501 double-out averages; positional games and training drills do not have an equivalent points average.

Comparable tactical choices vary between games, players and visits. The same visible draft keeps the same intended target across redraws and controller handovers. Variation uses public match identity and thrown darts, without reading unrevealed ships or changing the score. A legal immediate win takes priority over variety.

| Game | Decision checks |
| --- | --- |
| X01 | Legal opening, direct finishes, checkout/setup routes, and varied high-scoring targets when no finish is available. Broad singles for straight-out finishes. |
| 121 | The X01 route logic follows the player's current remainder and available darts in the attempt. |
| Cricket | Build points, catch a deficit, deny opposing scoring routes and close the final target when the score permits a win. |
| Tactics | The same scoring/defence checks for its larger target set; Standard, Cut Throat and No Score are handled separately. A closing single is used when only one mark is needed. |
| Gotcha | Take a direct legal win, otherwise reset the most advanced reachable rival. Recompute a low-cost route after each dart and vary equally good routes. |
| 4 in a Row | Win before blocking; block an immediate opposing line before developing another line. Use marks from the current visit and avoid claimed cells. A single bull selects a useful available corner. |
| Killer | Select a varied unused number, build Killer status, finish vulnerable rivals and skip eliminated players. Reassess after every dart, including activation during the visit. Saved six-letter matches retain their rules. |
| Sea Battle | Ignore known water/destroyed cells unless another living fleet can still be damaged there. Finish exposed damage, follow observable ship orientation, stop hunting around sunk ships and vary useful searches. Prefer fresh exploration to repeating another player's unsuccessful search. Hidden enemy positions never influence the choice. |
| Scram | Stoppers close useful open targets; scorers attack open scoring numbers. Both account for targets closed earlier in the visit. Mandatory unused darts after the final target still follow the existing visit rules. |
| Bull / 41 | Bull phase collects bull marks, using the outer bull when one mark remains. Scoring phase attacks high-value numbers to exceed 41. |
| Dartgolf | Aim at the current hole. Best-of-three keeps the best stroke; last-dart mode banks a useful result unless it guarantees a loss on the final hole. |
| Shanghai | Complete the required single/double/triple combination while achievable, otherwise maximize points on the round's target. |
| 21 | Advance from the current target, use the triple-20 bonus and finish the bull stage with a broad bull. |
| Bob's 27 | All darts address the current double, including double bull. |
| Hitters Challenge | Follow the current player's required double/triple and finish at inner bull. Every physical dart is committed separately. |
| Vault Cracker | Recompute an exact reachable total from the pending darts and remaining slots. Prefer broad singles when possible, using doubles/triples only when useful. Both cooperative contributions and individual Battle progress use the same physical throw model. |
| Last Orders | Simulate the active 180 Hitters event after each dart. Prefer an immediate winning cap, then a cap, avoid overflow, use broad singles near the goal and steal from an imminent winner when useful. Recompute the fullest-glass victim and event restrictions; vary equally useful openings. |

The inner and outer bull have distinct aiming positions. Scattering uses the same geometric model on every game; strategy never converts a miss into a hit.

After at least nine human darts in scoring games, an average at least 10 above the selected base raises the BOT target to 5 below the human average (within the calibrated 40 to 100 range). Smaller differences retain the base. Cricket/Tactics use their MPR-to-skill reference; positional games and fixed-target drills keep base accuracy.

## Validation

- `tests/bot-audit.mjs`: varied opening distributions, public knowledge, ship hunting, single-bull corner choices and per-dart tactical invariants across all fifteen games, both levels and two to four players.
- `tests/bot-strategy.mjs`: targeted winning, blocking, elimination, scoring and banking fixtures, plus complete Sea Battle matches.
- `tests/bot-engine.mjs`: complete legal games and measured 501 averages over 1,500 legs per level.
- `tests/bot-adaptive.mjs`: scoring variants, human-skill adaptation, full Cricket/Tactics games and measured adaptive 501 averages.
- `tests/gotcha-bot.mjs`: reachable resets, preferred broad routes, direct wins and actual scatter.
- `tests/test_bots.py`: visible per-dart input, executor leases, reload, controller takeover and camera handover.
- `tests/vault-cracker.mjs`: legal exact routes for every possible code from 21 to 121, early claims/busts, camera parity and clock/result rules. `tests/test_vault_ui.py` checks visible BOT darts 1/2/3 with natural delays; `tests/test_vault_online_ui.py` covers two real isolated clients through the online relay.
- `tests/last-orders.mjs`: all fifteen house events, bull victim selection, early win, physical camera darts and complete BOT 40/50 games in all three modes. The matching UI and relay tests cover the full in-app rulebook, saved drafts, final PNGs, natural BOT darts and agreement between independent online clients.
