# Last Orders — 180 Hitters rulebook v1

This is the **180 Hitters variant**, independently designed from the supplied game's broad premise. The bull amounts, cap reset and fifteen events below are our own rules. They are not represented as the official AutoDarts rules.

## Players and winning

Play with two to four players, including BOT 40 or BOT 50 seats. Choose who starts. Everyone starts with an empty glass and no golden caps. Players alternate visits of three darts. The first player to collect **three golden caps wins immediately**, including halfway through a visit. A rematch starts with empty glasses and no caps, using the same players and selected mode; choose the starter again.

## Filling, caps and overflow

- A single adds its number in millilitres; doubles add twice and triples three times the number. A miss adds nothing.
- After each dart that adds at least 1 ml, check the throwing player's glass. **170–200 ml inclusive earns one cap immediately**. Empty that glass to 0 ml and continue with any darts remaining in the visit. Existing caps are permanent.
- **More than 200 ml is overflow:** no cap, and that glass returns to **100 ml**. The visit continues; earlier darts, caps and attacks are retained.
- Example: from 145 ml, S20 leaves 165; S5 then earns a cap and resets the glass to 0. A remaining T20 leaves 60 ml toward the next cap.
- Example: from 160 ml, T20 overflows to 100. A following T20 leaves 160; S20 then earns a cap.

## Bull stealing

Outer bull adds **25 ml plus up to 15 ml stolen**. Inner bull adds **50 ml plus up to 30 ml stolen**. Steal from the opponent currently holding the most beer, recalculated for each dart. Ties go to the first tied opponent after the thrower in throwing order. Never steal more than that glass contains; an empty opponent gives nothing. Stealing never takes a cap.

Remove the stolen amount from that opponent, then add the base score and stolen amount to the thrower's glass. That combined amount can earn a cap or cause overflow. For example, outer bull from 140 ml against a 100 ml opponent adds 40 ml, earns a cap, resets the thrower to 0 and leaves the opponent at 85 ml.

## Modes and event selection

- **Classic:** the base rules only, without events.
- **Party:** one event is selected for rounds 1, 3, 5 and so on. It applies to each player's visit in that round. Even-numbered rounds have no event. A round means every player has had one visit.
- **Mayhem:** select an event at the start of every visit, applying only to the thrower for that visit.
- Choose randomly from the fifteen events below, avoiding the previously selected event. Selection is stored with the match, so all devices, cameras, bots, corrections and replays use the same event.
- Events do not stack. Only the displayed event applies. Events never remove golden caps.

## Fifteen events

| Event | Exact effect |
| --- | --- |
| 1. Happy Hour | Double each dart's base pour. Stolen beer is added afterward and is not doubled. |
| 2. Halfvolle glazen | Halve each base pour, rounding down. Stolen beer is unaffected. |
| 3. Extra scheut | Add 20 ml to the first non-miss scoring dart in the visit. A miss does not consume this bonus. |
| 4. Singles only | Only singles and outer bull add beer. Doubles, triples and inner bull count as thrown darts but add nothing and steal nothing. |
| 5. Dubbel voordeel | A double adds an extra 20 ml. Inner bull counts as a double for this event. |
| 6. Triplefeest | A triple adds an extra 30 ml. |
| 7. Bevroren glas | The first dart in the visit has no pouring or stealing effect, even if it is a miss. Darts two and three work normally. |
| 8. Lek glas | Remove up to 20 ml from the thrower's glass at the start of the visit, before the first dart. |
| 9. Rondje wisselen | Before the first dart, swap the thrower's beer volume with the opponent holding the most beer. Use the same tie-break as bull stealing. Caps do not move. The swap itself cannot earn a cap. |
| 10. Vangnet | The first overflow in the visit returns the glass to 140 ml instead of 100. Later overflows in that visit return to 100. |
| 11. Exploderend vat | Every overflow in this visit empties the glass to 0 ml instead of 100. |
| 12. Lange vingers | Double the bull stealing limits to 30 ml for outer bull and 60 ml for inner bull. Base bull scores remain 25/50 ml. |
| 13. Eerlijke ronde | Bulls give only their normal 25/50 ml; no beer is stolen during this visit. |
| 14. Spetterfeest | After each dart that adds beer, also remove up to 5 ml from every opponent. This applies after a cap or overflow too. |
| 15. Laatste ronde | This visit's cap window is 150–200 ml instead of 170–200. The dart must still add at least 1 ml; a miss or the initial event effect cannot award a cap. |

## Order of resolving a dart

1. Apply any visit-opening leak or swap once, before the first dart.
2. Record the physical dart, including misses or a frozen/invalid-for-event dart.
3. Calculate the base pour with the active event's multiplier, restriction or bonus.
4. Choose the bull victim from the current glasses and remove the actual stolen amount.
5. Add base pour plus stolen beer to the thrower's glass.
6. Resolve a cap and reset, or overflow. A cap only follows a dart adding at least 1 ml.
7. Resolve Spetterfeest, if active.
8. If the third cap was won, stop immediately. Otherwise continue the visit or advance after dart three.

Manual entry, camera scoring and bots follow this same order. Corrections replay the saved darts and stored random selection; they do not generate a new event. Online play uses the dart lane's shared state as the authority, rather than choosing an event independently on each device.
