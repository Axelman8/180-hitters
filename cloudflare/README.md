# 180 Hitters Online

This Cloudflare Worker provides private, temporary online dart lanes for the
180 Hitters X01, Cricket, Tactics, Four in a Row, Killer, Zeeslag Darts, Dartgolf, Shanghai, Vault Cracker and Last Orders games. Each lane is backed by a SQLite Durable Object,
uses unguessable player keys, validates turn ownership on the server and
broadcasts state changes through hibernatable WebSockets.

## Deployment

```sh
npm install
npm run check
npm run deploy
```

The production endpoint is:

`https://180-hitters-online.180-hitters-online.workers.dev`

The Android app, tablet interface and NUC client use the same endpoint. A lane
expires automatically eight hours after its last activity.

After a game finishes, any participant can select **Opnieuw spelen** and choose
the starting player. The server creates a fresh game with the same settings,
keeps the lane code and participant keys, and broadcasts the new state. A
revision check serializes simultaneous requests; opponents' new Sea Battle
fleets remain private. Existing clients must update for the replay controls.

## Club access

Online play uses a small private club registry in a SQLite Durable Object. A
player enters the shared club code, the administrator approves the request,
and the device receives its own access token. Registration is limited per IP
address and both pending and approved account totals are capped.

Set the two Worker secrets before deploying:

```sh
npx wrangler secret put CLUB_CODE
npx wrangler secret put ADMIN_SETUP_CODE
```

The first secret is shared with club members. The second is only used by the
administrator to activate the approval screen on a device.

## Verification

Use an isolated local Wrangler instance without production club secrets. The default test endpoint is `http://127.0.0.1:8787`. Run:

```sh
python test/integration.py
node test/websocket.mjs
node test/killer.mjs
node test/party.mjs
```

The tests cover two-to-four-player lane creation, capacity enforcement, turn
ownership, a winning turn and real-time WebSocket broadcasts.

Killer turn validation replays the submitted visit with the same rule engine used
by manual entry, AutoDarts and bots. Tests cover agreed starters, unique number
assignment, per-dart drafts, eliminated-player skipping and the final winning dart.
Existing six-letter saved matches remain compatible; new matches use three-hit
activation and three lives. Joining Killer requires an updated client.

The three new games require version 1.9.40 or newer. Visits are replayed with
the shared game engine. Zeeslag fleets are generated and stored on the relay:
each player receives only their own fleet and previously struck enemy cells.
The active player's per-dart reveal request is validated against the current
visit, dart slot and hidden fleet; repeated requests are idempotent. Full fleets
are revealed after the match ends. WebSocket messages are filtered for each
player role, and tests cover privacy, per-dart updates and complete games with
two, three and four players.

## Classic online matches (1.9.82+)

X01, Cricket and Tactics use the same local rule engine, with two to four individual human players. Creation validates settings and generates fresh player scores. Every score submission is replayed against the authoritative state; active-role and revision checks reject stale or forged visits. X01 supports live total entry and per-dart entry, opening/finishing rules and bull values. Cricket/Tactics support Standard, Cut Throat and No Score.

Legs, sets, free play and round limits retain their local behavior. `/next-leg` and `/finish` serialize leg transitions and broadcast the result to every participant. Classic score and draft submissions are also serialized so concurrent inputs cannot replace a completed visit. Either participant may advance a completed leg. The NUC's `/api/online/relay` forwards approved lane actions for paired Bluetooth controllers to this fixed service, allowing the controller to use the NUC's internet connection.

Run `node test/classic-online.mjs` for protocol and concurrency checks, and `python tests/test_classic_online_ui.py` from the repository root for two independent app screens and a paired controller. Tests create isolated local lanes only.


Device linking uses the existing ClubRegistry Durable Object; no storage migration or new binding is needed. The `/club/devices/register|list|code|claim|revoke` POST endpoints retain existing profile credentials for old clients and issue separate revocable device credentials to updated clients. Pairing codes expire after ten minutes, work once, and failed claims are rate limited. Registry operations are serialized, including concurrent claims. `/club/players` exposes device names/types/recent foreground activity without credentials. `/club/invite` accepts an optional `deviceId`; both foreground inboxes and the existing Android background endpoint filter targeted invitations by authenticated device. Untargeted invitations preserve compatibility. A background poll does not mark a closed app as active. Run `node test/club-devices.mjs` and `python ../tests/test_profile_devices.py` for protocol and isolated browser coverage.
