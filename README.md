# 180 Hitters

Offline darts scoring and training for Android phones, Android tablets, Linux NUC displays and Windows. Developed by [Axelman8](https://github.com/axelman8).

Play independently on your device or control a shared Linux NUC over Bluetooth. Local play needs no account, subscription, internet connection or cameras. Optional AutoDarts camera scoring and private online lanes for **X01, Cricket, Tactics, 4 in a Row, Killer, Zeeslag Darts, Dartgolf, Shanghai, Vault Cracker and Last Orders** are available. The app interface and narrated tutorial videos are currently in Dutch; repository documentation is in English.

## Downloads

| Device | Latest installer | Requirements |
| --- | --- | --- |
| Android phone / modern tablet | [180-Hitters.apk](https://github.com/Axelman8/180-hitters/releases/latest/download/180-Hitters.apk) | Android 8+. Open the APK and allow installation from its source when Android asks. |
| Dedicated old tablet | [Android 4.2 tablet APK](https://github.com/Axelman8/180-hitters/releases/latest/download/180-Hitters-Tablet-Android-4.apk) | Separate legacy launcher and browser-compatible client. |
| Linux install, update or recovery | [Graphical Linux installer](https://github.com/Axelman8/180-hitters/releases/latest/download/180-Hitters-Linux-Installer.deb) | Install this small helper, then open **180 Hitters installeren en herstellen** from the applications menu. Works alongside an older installed app. |
| Linux NUC / desktop | [Ubuntu/Debian installer](https://github.com/Axelman8/180-hitters/releases/latest/download/DartsApp-Ubuntu-Debian-amd64.deb) | Ubuntu 22.04+ / Debian 12+, Intel/AMD 64-bit and systemd. Open with Software Install. |
| Linux NUC with cameras | [NUC camera installer](https://github.com/Axelman8/180-hitters/releases/latest/download/180-Hitters-NUC-Cameras-Ubuntu-amd64.deb) | Includes camera setup and calibration tools. |
| Windows 10/11 | [Windows installer](https://github.com/Axelman8/180-hitters/releases/latest/download/DartsApp-Setup-Windows-x64.exe) | Intel/AMD 64-bit. Python is included. |

All packages and SHA-256 checksums are in [GitHub Releases](https://github.com/Axelman8/180-hitters/releases/latest). Linux installs dependencies through the distribution's package manager and may request your administrator password. The Windows installer does not have a publisher certificate.

The Linux installer also installs the **180 Hitters signed APT source** at `https://axelman8.github.io/180-hitters/apt/`. Its public key is restricted to that source using `Signed-By`; it is not added to Linux's global trust store. APT verifies the repository signature, package index and installer checksum before accepting packages. The index is refreshed after successful releases and weekly. The signing fingerprint is `8DB3 7E73 1BD2 63FA B214 B31B 6391 D983 5B3A 1B4A`.

On a new NUC, opening the official `.deb` and approving its installation with the Linux administrator password is still required once. Neither a downloaded script nor a self-issued signature can grant itself trust on an unknown computer. Signing the APT source does not make an arbitrary downloaded `.sh` or `.desktop` file executable or pre-approved. Once the package source is installed, Linux can verify subsequent packages through its normal software tools. The app's existing GitHub updater remains available. See [Linux trust and installation help](packaging/LINUX-TRUST.md).

Advanced packages: `180-Hitters-Linux-x64.tar.gz` and `180-Hitters-Windows-x64.zip`. Linux source installation uses `sudo bash setup-linux.sh`; manual per-user installation uses `bash install-linux.sh`. Use one dartserver installation per NUC. See [installation and recovery help](packaging/INSTALLER-HELP.txt).

For a dedicated Ubuntu/Debian Intel/AMD NUC with cameras, paste this in the normal desktop user's terminal:

```bash
curl -fsSL https://axelman8.github.io/180-hitters/install | bash
```

This installs or updates 180 Hitters through its signed APT source and installs or updates official AutoDarts **headless**. It sets up the background service and dedicated NUC startup, checks an existing account/board connection, and opens the official code-linking flow when needed. The customer approves their own code and sets up their own board/cameras. Existing player data, sign-in and calibration are retained. Run the same command again for updates. See [NUC installation, prerequisites and first boot](docs/nuc-installation.md).

Ubuntu App Center may label a downloaded `.deb` **Potentially unsafe / Unknown publisher** because it is a third-party package. This notice alone does not mean installation failed. App Center also has a [reported local-package update issue](https://github.com/ubuntu/app-center/issues/2190): **Installed** can stay gray even when the downloaded package is newer. If App Center says **Something went wrong**, use [the GDebi alternative](packaging/LINUX-TRUST.md#if-app-center-says-something-went-wrong) to install the helper, then open **180 Hitters installeren en herstellen**. Its own **Installeren / bijwerken / herstellen** button refreshes the Ubuntu/Debian package lists, verifies the signed source, installs or repairs the current app, and confirms that the updated server is actually running. Linux requests administrator approval through its normal dialog. The helper provides copyable diagnostics; it does not remove Ubuntu's notice or disable verification.

Game boards, player cards and dart inputs update in place after each dart. Measured board sizes, keyboard focus and touch controls remain stable while new scores arrive. The same rendering path is used on Android, the legacy tablet and NUC/desktop browsers.

Every end screen offers **Opnieuw spelen** (Play again) at the top, beside **TERUG**. Choose the starting player to replay the same game with the same players, teams, symbols, BOT levels and rules. Scores and visit history reset. The NUC and modern Android app retain the previous result in **Mijn partijen**; connected tablet controllers use the NUC archive. Four in a Row generates a new grid and Sea Battle places new fleets. Online replays retain the lane and participant connections and send the selected starter and fresh board to every player.

Camera calibration can be completed directly on the NUC with a mouse or touchscreen, without a phone or Bluetooth connection. Open **NUC & verbinding > Camera’s > Camera’s kalibreren op deze NUC**. This menu entry stays available while camera scoring is off, so an unfinished test can be reopened. The NUC header also shows the camera switch and **Kalibreren** shortcut. The wizard can start the cameras, requests confirmation of an empty illuminated board, runs AutoDarts calibration and displays three test darts without adding them to the match. After checking the measurements, remove the darts and explicitly resume camera scoring. Opening the wizard or switching cameras on does not recalibrate the board.

## Menus

**NUC & verbinding > Camera’s > AutoDarts updater** checks the official stable AutoDarts release and installs it on the NUC. The same menu is available on an Android phone connected to the NUC; it is hidden during local mobile play. Check for an update first, confirm that the board is empty, then select **AutoDarts installeren / bijwerken**. Updates continue on the NUC if the controller disconnects. Camera scoring remains paused afterwards until the user checks AutoDarts and enables camera input again.

The updater detects the existing per-user headless or Desktop installation and uses the publisher's HTTPS stable index and official installer. The old third-party GitHub Desktop distribution is archived; 180 Hitters distributes its updater through GitHub rather than redistributing an obsolete AutoDarts package. No sudo password is stored in the APK, source or request. The installed NUC broker starts only a fixed updater job as the signed-in desktop user, so the resulting AutoDarts files remain writable by that user. Private backups include the previous installation, board settings and calibration; failed installations attempt to restore them. Legacy system-wide services require migration first, to avoid competing camera owners. AutoDarts may require the user to sign in again after a vendor upgrade.

The updater works within the packaged Linux service's filesystem restrictions. It waits for the previous board's local API port to be released before starting the new version, avoiding an apparently running board that cannot be reached. The owner’s Ubuntu NUC was upgraded from AutoDarts 2.1.1 to 3.0.1 with the saved match, player list, archive and calibration/settings files preserved. Calibration status supports both the earlier board-level flag and Detection 3's individual camera flags; an unfinished or failed camera fit does not count as ready.

**The Desktop program and headless camera engine are separate update targets.** If the version shown in the separate AutoDarts window is old, select **AutoDarts-programma (Desktop)** in the updater, then check and install. Automatic detection prefers an installed Desktop AppImage; **Camera-engine (headless)** explicitly selects the background engine. The dialog identifies which component and installed file were checked. Headless verification also checks that the active service executes that binary and owns the local camera API socket.

Desktop updates read the version from the AppImage's embedded metadata without opening the cameras, verify the installed version and official Ubuntu application-menu entry, and back up both Desktop and headless settings. A successful installer exit with an unchanged image or incorrect launcher is rejected and recovery is attempted. A current image with a broken menu entry can be repaired. The result explicitly requires closing the old Desktop window completely, including its tray process, and reopening **Autodarts Desktop** from Ubuntu's application menu. An old pinned shortcut may still open an old installation. The updater does not claim that an already-open Desktop window is running the new version. The official Desktop installer was tested as an ordinary Linux user in an isolated home directory, including old 1.0.7 metadata, current stable installation and retained settings.

The app starts at its main menu while keeping the current match. The version is centered in the top bar. On the NUC, **Verbind met NUC** replaces the DARTS subtitle beside the brand: the actual Android installation QR code stays visible beside the Bluetooth connection instructions, without clicking or opening a menu. No installation card covers the playing field. Player names, latest-visit text and team legs use separate rows so long names remain readable. **TERUG** (Back) is at the top of app menus, dialogs and the match wizard, including long reports. Back restores the immediately preceding menu, including its section and scroll position. Nested dialogs return one level at a time. Android Back follows the same app navigation on modern phones; the legacy tablet uses the same behavior for its on-screen and touch controls. Back returns to the immediately preceding screen or menu section, preserving its scroll position and form state. Nested access screens and Android Bluetooth pickers return one level at a time; Android Back and Escape follow the same navigation where available.

Every human player has a name field and a player-list selector directly inside their player card, including when another player is a BOT. Choose a NUC player, a player saved on the current phone/tablet, or an approved online friend, or type a name for the match. List synchronization preserves typing focus and the on-screen keyboard. This applies to all seventeen games and the selected members of teams.

| App menu | Contents |
| --- | --- |
| **Spelen** (Play) | Start or change a match, show screen input, browse saved games and resume unfinished matches. |
| **Online darten** (Online darts) | Create or join a dart lane, send invitations, browse online friends and manage access. |
| **Spelers & teams** (Players and teams) | NUC players, personal players, online friends, team order, substitutes and replacements. |
| **NUC & verbinding** (NUC and connection) | Connect, take control, transfer a match, remote mouse, NUC display, Bluetooth and cameras. |
| **App-instellingen** (App settings) | Local display options, updates and application information. |

**Spelers & teams** shows three separate sources with the same list layout: **NUC-spelers** (NUC players), **Mijn spelers** (personal names) and **Online vrienden** (approved online friends). The Online friends item under Online darts opens that same list. Friend names are available in match and team selectors without copying them into the NUC or personal roster. Previously fetched names remain selectable for local play during an internet outage; online access still requires approval. Online lane forms, invitations and access screens use the main menu's dark panels, lime action buttons, responsive cards and top Back control. Registration, approvals, notification preferences and device linking are under **Online darten > Mijn profiel & apparaten** (My profile and devices).

**NUC & verbinding** uses the same dark panels, lime actions and top Back control throughout its connection status, NUC management, display, mouse and network screens. Native Android connection menus share this palette. NUC management groups connections separately from software and power, with the active radio state highlighted. Device settings remain open while live match revisions arrive.

The NUC connection, diagnostics, mouse, display and management screens share the main menu's dark panels, lime actions and touch-sized controls. Native Android mode/Bluetooth choosers use the same palette. NUC management separates connection switches from software and power actions, and highlights the active connection state. Incoming match updates keep these settings screens open.

NUC-only controls appear when connected. The connection indicator shows whether the device controls the NUC. Android system settings and installer screens use Android's own navigation.

On connected phones and tablets, a single camera toggle appears beside **Menu** in the top bar: green **Camera aan** when camera input is active, red **Camera uit** when it is off or detection has stopped. **Kalibreren** sits immediately beside it and is gray and disabled while camera input is off or the detector connection is unavailable. Both controls are hidden during local play and when the Bluetooth connection is lost. The NUC display keeps the same controls together under **NUC & verbinding**. If the connection is lost or another device has control, a recovery button reconnects to the selected NUC, takes control and confirms the current match before scoring resumes. Recovery never discards a match. Starting a new match from a connected device also acquires control before opening the setup wizard. If an online dart lane is still active, **Nieuwe partij** explains this and offers to leave it before opening game selection. An unavailable online relay cannot trap the player; the NUC connection stays available and the previous match is preserved until a new match is started. The NUC display and its controllers refresh their shared online status so leaving on one device releases the controls on the others.

## Graphical games and online game discovery

All fifteen game-selection cards have original arcade emblems: a skull for Killer, a ship for Sea Battle, connected tokens for Four in a Row, and distinct symbols for every scoring game and drill. The selected emblem also appears as a subtle, non-interactive watermark behind settings and player selection. Inline SVG keeps the artwork sharp and available offline on phones, tablets and NUC displays without emoji fonts or image downloads.

**App-instellingen > Weergave > Weergave aanpassen** provides device-local presentation controls with a live preview and **Standaard herstellen**. Choose automatic layout, compact controls for more board space, or larger touch controls. Pick which relevant supplementary statistics appear on player cards: average/MPR, legs/sets, best visit, darts thrown and the last visit. Current scores, targets, lives and the 121 training level remain available.

Player recognition offers custom colours for four seats, optional shape/number markers and stronger active-player emphasis. Four in a Row keeps the match's actual symbols so names and claimed cells agree. Round dartboards offer the current theme, classic colours or a calm style. **Rustig speelscherm** hides descriptive text and optional clutter during play while retaining Menu, connection recovery and scoring controls. Explicitly selected scoreboard data remains visible.

Preferences are stored on the device, independently of local, Bluetooth and online match data. Changing or resetting them does not write scores, rename players or change another controller or the NUC display.

Graphical games put scores and player names above the playfield. Boards use the actual remaining viewport after the score strip and input panel, and resize when the device rotates or a Fold screen changes. Score controls sit in a compact band between player scores and the playfield, wrapping on narrow screens. NUC screens with input collapsed devote the remaining space to the playfield. **X01, 121, Gotcha and Hitters Challenge retain their earlier score-entry layouts**, with readable player cards, numerical input or dedicated hit/miss controls as appropriate.

Sea Battle follows the most recent attack automatically and explicitly labels each fleet owner. Select a fleet manually or use **Aanval volgen** to resume following shots. All twenty cells show a readable status: unknown, water, hit, destroyed section or sunk ship. Destroyed sections and sunk ships name the shooter, including when viewing older saved games. Larger cell labels improve viewing from a distance.

Every game keeps each player's latest visit on that player's card. The BOT level appears inside the active player's card instead of a separate score strip above the players. Significant actions identify the attacker and opponent; consecutive impact effects queue, and the final hit's effect remains visible over the winner screen. Reduced-motion preferences and touch controls remain supported. Cricket/Tactics retain the measured board element while marks update, avoiding a temporary size jump.

Gotcha keeps progress and opponent-reset actions inside the player cards. Cricket and Tactics show a dartboard with dot indicators and a player-coloured goal table with traditional slash, cross and circled-cross marks. Phones start with the readable table and compact dart controls; the board button switches views, and expanded turn controls retain correction and total-entry options. Bob's 27 highlights the current double and shows progress through D1-D20 and bull. Existing scoring variants, team members, bots and correction rules remain available.

Menu, version and connection state have separate positions in the top bar. The modern Android app keeps its content within the usable screen edges, including system bars, display cutouts and the on-screen keyboard.

**Hitters Challenge** has a portrait dartboard that highlights the current double, triple or inner bull. It uses the free space inside the target panel and follows hits, misses, BOT turns and corrections. Landscape retains the existing score-entry layout. The guide stays hidden if a small window leaves too little room; scores and input controls keep their space. Standard, classic and calm board styles also apply to this guide.

Short impact animations mark ships sinking and fleets being eliminated in Sea Battle, Killer activation/lost lives/elimination, Gotcha opponent resets, claimed Four in a Row cells, and elimination in Bob's 27 or Hitters Challenge. They appear on NUC displays and phone/tablet controllers, with the player's name and an event-specific vector icon. Pending dart updates can show the event before visit confirmation; confirmation does not replay it. Animations let touches pass through, respect reduced-motion settings and never change scores. Corrections and history navigation do not replay effects. Existing X01 high-score effects and winner screens remain available.

Three new games support up to four players, BOT 40/50, camera scoring, saved reports and sharing:

- **Zeeslag Darts (Sea Battle)** is an original variant. Each player has randomly placed ships of 3, 2 and 2 cells on the numbers 1-20. Each ship cell has two life points. A single inflicts one damage and a double or triple up to two on that cell; bull and water do no damage. A shot attacks all opponents on the same number, while fleet tabs only change the view. Eliminated players are skipped and the final sinking dart ends the game immediately. For online play, unhit enemy positions remain on the relay; only the struck cells are revealed.
- **Dartgolf** offers 9 or 18 holes. Double = 1 stroke, triple = 2, single = 3, other number/miss = 5. Choose best of three or last dart; with last dart, use **Hole afronden** to stop early. Fewest total strokes wins; equal totals are a draw. This is the [best/last-dart golf variant](https://thedarts.app/guides/golf-darts).
- **Shanghai** offers rounds 1-7 or 1-20. Only the round's target scores. A single, double and triple of that target in one visit wins immediately; otherwise the highest total after all rounds wins. Equal totals are a draw. See [AutoDarts' Shanghai rules](https://docs.autodarts.com/game-modes/party/shanghai/).

The game picker labels the ten supported online games **Online mogelijk**, and their settings screen includes **Online dartbaan maken**. That opens lane creation with the chosen game and settings; it does not create or invite anyone automatically. Online play needs internet and approved access. Local play and Bluetooth NUC control remain available without internet.

## Android connection recovery

Bluetooth connection loss keeps device menus, local screens and the connection-mode chooser responsive. Status checks never wait for a Bluetooth read, pending connection attempts can be cancelled, and remote requests have a bounded queue. Choose **NUC & verbinding** to reconnect or switch to local play. Failed remote actions are not automatically replayed; recovery retrieves the NUC's current match before score input resumes.

Android JSON requests preserve UTF-8 player names and symbols. The NUC repairs decorative markers damaged by older Android versions, including undo/redo snapshots, without changing scores or history. The original current-match file is retained as `match-before-symbol-repair.json` before the repair is saved.

## NUC kiosk controls

Under **NUC & verbinding**, **Kioskmodus verlaten** opens the dedicated browser with desktop/mouse controls; **Kioskmodus starten** restores kiosk mode. The same browser profile and saved games are retained. The Linux installer includes `wmctrl` to apply the actual fullscreen/maximized window state when Chromium does not honor its startup flags. The controls refresh their status when opened, keep errors visible in the menu and allow retrying a failed request.

The Linux web service retains `ProtectHome`, `PrivateTmp` and `ProtectSystem`. Its root broker enters the host mount namespace only for the three allowlisted kiosk actions, so the active player's display and authority are reachable without exposing the web service to the desktop filesystem. This fixes the incorrect ?Meld de NUC eerst aan op het bureaublad? error from an already logged-in NUC.

## Vault Cracker

Crack five random codes by scoring each exact total in one visit of up to three darts. Singles, doubles and triples count normally; no double finish is required. Reaching a code ends the visit immediately. Going over it ends the attempt without opening the lock; an unsuccessful visit starts again from zero. The supplied reference shows difficulty bands **Easy 21–60**, **Medium 40–85** and **Hard 40–121**.

**Samenwerken** (Collab) gives one to four players a shared vault and countdown. Each opened code records who cracked it. **Battle** gives two to four players the same codes and separate time budgets: in this implementation, a player's clock runs only during their own turn. Every player can finish their attempt; the lowest active playing time among players opening all five locks wins. If nobody opens all five, there is no winner.

The default is five minutes, as in [AutoDarts' public announcement](https://www.reddit.com/r/winmauautodarts/comments/1yhqja1/autodarts_party_games_are_here/). Optional three- and ten-minute settings are 180 Hitters additions. These are independently implemented rules and original vector artwork, not a copy of AutoDarts software or assets. Both modes support online lanes for two to four players, per-dart synchronization, a server-controlled clock, existing invitations, reports, image sharing and rematches. All participants need version **1.9.79 or newer**. BOT 40/50 plan exact reachable totals and retain the standard throw accuracy model. The same controls support manual and camera input.

## Last Orders — 180 Hitters rulebook

Our independently designed Last Orders variant supports two to four players, BOT 40/50, manual input, camera scoring and online lanes. Everyone starts at 0 ml. Reach 170–200 ml to earn a golden cap and reset to 0; overflow above 200 returns the glass to 100. Continue any unused darts. The third cap wins immediately. Outer bull adds 25 ml and steals up to 15 ml; inner bull adds 50 and steals up to 30. The victim is the opponent with the fullest glass, with throwing order breaking ties.

**Classic** has no events. **Party** shares one event for each odd-numbered round; even rounds have none. **Mayhem** selects an event each visit. All fifteen events, including precise bonuses, freezes, swapping, spilling and overflow effects, are defined in the [English rulebook](docs/last-orders-rules.md) and [Dutch player rulebook](docs/nl/last-orders-reglement.md). The full Dutch explanation also opens from the new-match wizard and the golden-cap target button during play.

These are explicitly **180 Hitters rules**, including our own bull amounts, cap reset and events. They are not represented as the official AutoDarts rules. Event selection is stored and replayable, and the online relay verifies each visit from its authoritative state. Every online participant needs **1.9.81 or newer**. The original glass artwork, live volume/cap display, end-of-game report, shared final-board image and rematches use the common app features. A narrated Last Orders video has not been added yet.

The active Last Orders event and its instruction use three times the previous text size. Compact screens show equivalent short instructions; the full rulebook stays available from the golden-cap button. Compact visit captions reclaim space for the glasses, and the keypad adapts to folding screens. Very small portrait screens scroll instead of clipping the enlarged text or input.

## Killer: a board built for four players

Killer now has a responsive, original SVG dartboard with each player's number in their own colour. Four player cards show names, target numbers, three-hit KILLER progress and three lives. The active player and target are highlighted, and each pending dart previews its effect. On all devices, a compact input band follows the player cards and the board fills the remaining area below. Larger NUC screens show the player cards across the top and the largest board that fits below them. New matches use three hits to become Killer and three lives per player. Singles count once, doubles twice and triples three times. The winning dart ends play immediately. Saved six-letter matches retain their original rules.

When creating an online dart lane, choose **X01**, **Cricket**, **Tactics**, **4 in a Row**, **Killer**, **Zeeslag Darts**, **Dartgolf**, **Shanghai**, **Vault Cracker** or **Last Orders**, with two to four players. Invitations, the public lane list and the agreed starting player work for all ten games. Killer synchronizes the initial number selection and each dart, skips eliminated players and shows the winner on every device. All participants need version 1.9.39 or newer to join Killer, 1.9.40 or newer for Zeeslag/Golf/Shanghai, 1.9.79 or newer for Vault Cracker, and 1.9.81 or newer for Last Orders. Existing 4 in a Row lanes remain compatible. X01, Cricket and Tactics require **1.9.82 or newer** on every participant. Online lanes use two to four individual human players; local BOTs and teams remain available for local matches. X01 retains start score, in/out rules and bull value. Cricket and Tactics retain Standard, Cut Throat and No Score. Legs, sets, free play and round limits are shared across the lane. Live darts and X01 total entry are visible to the opponent; only the active player can score. Either participant can advance a completed leg, once, for everyone.

The picker starts with X01, Cricket and Tactics. Vault Cracker and Last Orders are adjacent. The online lane picker uses the same order. A phone or tablet paired to the NUC over Bluetooth can use the NUC?s internet connection for online lane actions; the local Bluetooth link itself does not require Wi-Fi.

## All games and tutorial videos

All seventeen games support up to four player seats, including **BOT 40** and **BOT 50**. Games that require opponents need at least two participants; a bot can fill a seat. Supported match games also offer temporary teams with up to five members each.

Every game has a written explanation. The fifteen established games also have **Bekijk uitlegvideo** (Watch tutorial) in the new-match wizard; Vault Cracker and Last Orders currently have written instructions only. The video player streams the Dutch narrated MP4 directly from GitHub, without first saving it to Downloads. Streaming needs internet access.

| Game | Objective | Tutorial MP4 |
| --- | --- | --- |
| X01 | Count down to zero with straight, double or master opening/finishing rules. | [X01](https://github.com/Axelman8/180-hitters/releases/latest/download/180-Hitters-X01-uitleg.mp4) |
| Cricket | Close 15-20 and bull; Standard, Cut Throat or No Score. | [Cricket](https://github.com/Axelman8/180-hitters/releases/latest/download/180-Hitters-Cricket-uitleg.mp4) |
| Tactics | Close 10-20 and bull, with the same scoring variants. | [Tactics](https://github.com/Axelman8/180-hitters/releases/latest/download/180-Hitters-Tactics-uitleg.mp4) |
| 121 | Finish within nine darts; multiplayer participants alternate three-dart visits. | [121](https://github.com/Axelman8/180-hitters/releases/latest/download/180-Hitters-121-uitleg.mp4) |
| Gotcha | Reach the target exactly and reset opponents whose scores you match. | [Gotcha](https://github.com/Axelman8/180-hitters/releases/latest/download/180-Hitters-Gotcha-uitleg.mp4) |
| Bob's 27 | Doubles training from D1 through D20 and bull, starting at 27. | [Bob's 27](https://github.com/Axelman8/180-hitters/releases/latest/download/180-Hitters-Bobs-27-uitleg.mp4) |
| Hitters Challenge | Progress through double or triple targets while managing lives and attempts. | [Hitters Challenge](https://github.com/Axelman8/180-hitters/releases/latest/download/180-Hitters-Hitters-Challenge-uitleg.mp4) |
| 4 in a Row | Claim cells on a randomized 5x5 dartboard grid and connect four. | [4 in a Row](https://github.com/Axelman8/180-hitters/releases/latest/download/180-Hitters-4-op-een-rij-uitleg.mp4) |
| Zeeslag Darts | Sink opposing fleets on a numbered ocean grid. | [Zeeslag Darts](https://github.com/Axelman8/180-hitters/releases/latest/download/180-Hitters-Zeeslag-Darts-uitleg.mp4) |
| Dartgolf | Score the fewest strokes over 9 or 18 numbered holes. | [Dartgolf](https://github.com/Axelman8/180-hitters/releases/latest/download/180-Hitters-Dartgolf-uitleg.mp4) |
| Shanghai | Score on the round target or finish with its single-double-triple combination. | [Shanghai](https://github.com/Axelman8/180-hitters/releases/latest/download/180-Hitters-Shanghai-uitleg.mp4) |
| Scram | Alternate stopping numbers and scoring on those still open. | [Scram](https://github.com/Axelman8/180-hitters/releases/latest/download/180-Hitters-Scram-uitleg.mp4) |
| Killer | Choose unique numbers, build KILLER and eliminate opponents. | [Killer](https://github.com/Axelman8/180-hitters/releases/latest/download/180-Hitters-Killer-uitleg.mp4) |
| Bull / 41 | Alternate bull marks and scoring the part of a visit above 41. | [Bull / 41](https://github.com/Axelman8/180-hitters/releases/latest/download/180-Hitters-Bull-41-uitleg.mp4) |
| 21 | Move through targets 1 to bull using singles, doubles and triples. | [21](https://github.com/Axelman8/180-hitters/releases/latest/download/180-Hitters-21-uitleg.mp4) |
| Vault Cracker | Open five exact-total codes together or race with separate active-turn clocks. | Written instructions in the game wizard; video pending. |
| Last Orders | Earn three golden caps with the 180 Hitters Classic/Party/Mayhem rules. | Full in-app rulebook; video pending. |

The [online darts tutorial](https://github.com/Axelman8/180-hitters/releases/latest/download/180-Hitters-Online-darten-uitleg.mp4) covers dart-lane creation and invitations.

### Scoring and bots

X01 offers visit-total and per-dart entry. Rules that depend on individual segments, such as double-in, require per-dart input. In solo Cricket/Tactics, excess hits after closing a target earn personal points; No Score counts marks only. Multiplayer Standard and Cut Throat keep their opponent-based scoring rules.

Bob's 27 uses only **MIS** (miss) and **RAAK** (hit) for the current double or bull. Each press records one dart; the third dart saves the visit automatically. Restored visits use the same controls to correct a selected dart. Gotcha puts an **op 0** reset button directly on each opponent's score card, including bots, so it remains reachable with screen input collapsed. Resetting an opponent preserves the current player's pending darts.

In 4 in a Row, a number needs three marks in one visit; unclaimed marks expire. Single bull and double bull each claim their cell with one dart. With AutoDarts cameras, available single-bull corners glow until the player chooses a cell. Darts two and three continue to register immediately. Multiple bull choices can be completed during or after throwing, including after removing the darts; the visit completes once its choices are resolved. Double bull still maps directly to the center cell. The game ends on the winning dart. Scram, Killer, Bull / 41 and 21 adapt games 1, 6, 8 and 13 from [Sonny's dart games](https://sonnysdarts.wordpress.com/21-dart-spellen/), with fair role rotation for multiplayer games.

Choose a human, BOT 40 or BOT 50 for each seat. Bots throw separate darts with varied, natural pauses. The original aiming model uses board geometry and two-dimensional scatter, including neighbouring segments and misses. No third-party bot implementation is bundled.

The selected level targets a three-dart average over complete 501 straight-in/double-out legs, including checkouts and busts. Individual matches vary. Each other game uses a strategy suited to its objective.

Bots re-evaluate their plan after each dart. Zeeslag avoids known water and wrecks, ignores eliminated fleets and uses only observed enemy positions; its banner distinguishes a planned search from finishing a damaged cell. Shanghai switches to point scoring when a combination is no longer reachable, last-dart Golf banks useful strokes and Killer uses a single when one hit is enough. See the [strategy review for all seventeen games](docs/bot-strategies.md), including scoring variants and regression checks. Natural misses remain possible on both levels.

Comparable choices vary between matches, players and visits. Killer chooses varied unused numbers; Sea Battle varies useful search cells, follows observable ship orientation and prefers fresh exploration over repeating another player's unsuccessful search. Immediate wins, defensive blocks and required training targets retain priority. Single and double bull have distinct physical aiming positions, and single-bull choices in 4 in a Row select a useful corner. Intended targets stay stable during display updates and controller handovers.

After nine human darts in X01, 121 or Gotcha, the bot increases only when a human averages at least 10 above its selected base, then targets 5 below that human: BOT 40 against averages of 50 or 70 targets 45 or 65. Below that threshold it keeps the base, and adaptation stays within the calibrated 40 to 100 range. The strongest human provides the reference, without bots feeding back into one another. Cricket/Tactics use marks-per-round references and actively address point deficits, scoring opportunities and legal finishes. Other drills retain base accuracy. The active player card shows the current target and base.

Bot turns are coordinated across the NUC and controllers to prevent duplicates. Camera input waits during bot turns. Online lanes currently use human participants.

In Gotcha, BOT 40 and BOT 50 deliberately aim to match an opponent's score and reset it to zero. They plan routes using up to three remaining darts, prefer broad singles where practical and recalculate after every hit or miss. A legal one-dart win takes priority; otherwise the highest-scoring reachable opponent is targeted, including near the finish. The BOT banner displays its intended segment and opponent. Physical accuracy and natural misses remain governed by the selected skill level.

Hitters Challenge saves each bot dart immediately while retaining the three visible dart slots across state updates. A new three-dart group or a change of player starts again at slot 1; reconnecting reconstructs the visible group from the shared recorded history.

## Saved matches, corrections and reports

**Spelen > Mijn partijen** lists saved games newest first in a table with game, players, last played date and status. Resume an unfinished match or open its report. NUC mode uses the shared NUC match and report; standalone mode uses local data.

Large checkboxes select individual games or all search results. **Verwijderen** asks for confirmation and identifies whether the selected games are stored on the NUC or on this device. Deleting the current game also ends it; other games and player lists remain available. Deleted games stay deleted after a restart, including their recovery copies. Update the NUC as well as the Android app to enable deletion in shared mode.

The result screen shows the winner, a full-resolution picture of the final board and a game-specific report with timestamps, total darts, scores, tables and charts. Sharing includes the final-board PNG first, followed by readable statistics and detail pages. The picture is reconstructed from the saved match, so archived games and matches retrieved from a NUC work without changing the current game. In-progress reports show a clearly labelled interim board. Android opens its share sheet; browsers without image sharing download the PNG files. Long detail tables are split into separate images.

**Laatste beurt herstellen** restores the recorded input. Select a dart, enter the correct hit and confirm. Other darts stay filled in. Matches recorded only as visit totals restore that total; individual darts cannot be reconstructed from a total. Undo/redo and X01 history correction preserve the later timeline where the game rules permit replay.

## Standalone, Bluetooth and NUC control

Standalone Android runs a complete match on the device. Linux and Windows can also run independently. Wi-Fi loss does not stop local play.

In shared mode, the Linux NUC owns the match, confirmed history and synchronized draft. Android phones and the dedicated tablet use Bluetooth for score control. One device controls input at a time; another can take over under **NUC & verbinding**. The NUC display remains usable. Revision checks reject stale writes.

A connection loss blocks shared scoring until the current state can be verified; return controls remain available. Connection tools can transfer a local match to the NUC, with a backup before replacing a match.

The NUC needs its own Ethernet or Wi-Fi connection for updates, online play and streamed tutorials. Bluetooth control does not share phone internet. NUC network settings are separate from Android score control. Advanced Linux setup provides NetworkManager controls and an optional fallback hotspot. Windows supports local play and browser control over the local network; Bluetooth NUC services require Linux.

## Players, teams and venue setup

The NUC has a venue player list and mobile devices have separate personal lists. Names synchronize for selection without replacing the other list. Removing a saved player does not change an active match.

Temporary teams contain up to five members. During a match, change their order, add a substitute or replace a member. The active member is highlighted and the team shares one score.

Under **NUC & verbinding > Locatie & presentatie**, configure the venue name, city, player-list label, logo, screensaver and background. Large background images are omitted from Bluetooth updates to keep transfers small. Venue configuration and local winner artwork survive application updates. Private venue artwork is excluded from public releases.

## Online darts

Private dart lanes support two to four human participants. Create or join a lane, invite a club member or share an invitation, and choose the starting player after participants arrive. Individual darts, turns and results synchronize. Hosts can clear a lane for a new game; participants can leave and return to game selection.

Incoming invitations appear as an accessible dialog above open menus and settings, including on NUC displays without Android notifications. Open **Online darten > Uitnodigingen van online vrienden** to check the inbox even when it is empty. The visible app checks every ten seconds and immediately after reconnecting, returning to the app or refreshing account access. Match updates preserve open online forms; once all participants arrive, the lane opens its starting-player choice. Each NUC/browser needs approved online access, either through its original registration or by linking it to an approved player profile. The release checks invitation delivery, joining and live scoring with two independent NUC browsers and an isolated Cloudflare registry.

Club access uses a club code, an access request and administrator approval for the player profile. Android notifications require user permission. See [the Cloudflare service documentation](cloudflare/README.md) for hosting and access configuration. The game picker labels supported online games.

## Updates and recovery

Linux NUC: use **App-instellingen > Update > Controleren en bijwerken** or **NUC & verbinding > NUC beheren > NUC bijwerken**. Both show progress, tolerate the restart and verify the running version before success. The screen refreshes when an update starts from another device or the background timer.

The updater verifies SHA-256 checksums, retains previous app files and preserves matches, player lists, venue settings and local artwork. Update between matches because the server restarts briefly.

For **1.8.22 or a broken older updater**, install [the Linux package](https://github.com/Axelman8/180-hitters/releases/latest/download/DartsApp-Ubuntu-Debian-amd64.deb) once over the existing version, confirm with the Linux administrator password and restart the NUC. The installer retires the old per-user server to prevent competition for port 8765. It imports players and saved games while preserving an existing system match. Legacy backups remain in `/var/lib/dartsapp/legacy-backups`.

Android checks GitHub before downloading a newer APK, then opens the installer. Modern Android and the dedicated Android 4.2 tablet use separate packages. NUC updates run independently; updating a phone does not update the NUC. Windows offers a newer installer to download, run and relaunch.

Data locations: `/var/lib/dartsapp` for Linux system installs, `~/.local/share/oche-darts` for older per-user installs, `%LOCALAPPDATA%/180 Hitters` for Windows, and private app storage on Android. Removing a desktop package preserves game data.

## Optional AutoDarts cameras

180 Hitters is independent of AutoDarts accounts and its online platform. It can consume local camera detections from an optional AutoDarts installation on the Linux NUC. Manual scoring works without cameras.

Use the red/green **Camera uit / Camera aan** toggle to turn camera input on or off. Its label and color show the current state; pressing it switches to the other state. Camera input follows each game's rules, including misses and early winning darts. A single bull in 4 in a Row asks the controller which free corner to claim.

**Camera aan reuses the saved board calibration.** Turn it on before selecting the adjacent **Kalibreren** button. The calibration dialog also offers **Detectie herstarten**, which clears the current detection visit after confirmation and reuses the existing calibration. To request a new AutoDarts automatic board calibration, empty the board and turn on its lighting first. The app saves the available board calibration on the NUC, pauses score input and provides a read-only view of test darts. If AutoDarts refuses the legacy calibration settings read with HTTP 403, 180 Hitters uses the permitted local runtime calibration status instead. Each snapshot records its source and identifies unavailable settings; it never includes the runtime interface's account/configuration data. A refused calibration command remains an error. Confirm that three known test throws were detected correctly, then resume camera input with an empty board. Closing the dialog does not resume scoring automatically. USB mapping and anti-flicker frequency remain unchanged; use the desktop helper below when those need repair. Phone/tablet calibration controls appear only when using the NUC connection.

If the NUC's AutoDarts also refuses runtime status or the calibration command with HTTP 401/403, the NUC wizard offers **AutoDarts-kalibratie openen**. Confirm the empty board first. 180 Hitters checks for unfinished input, pauses camera scoring and opens the official local Board Manager inside a separate view with its own Back control. Calibrate and verify three test throws in AutoDarts, return to 180 Hitters, confirm that the measurements are correct and the board is empty, then explicitly resume camera input. This uses AutoDarts' own browser interface and session; it does not bypass the refused API or report it as successful. The standard local Board Manager is `http://127.0.0.1:3180/`; see [AutoDarts' Board Manager guide](https://docs.autodarts.com/getting-started/detection/autodarts-desktop/#board-manager).

Both native Detection messages with flat segment fields/lowercase visit states and nested segment messages are supported. When the detector omits a throw counter, the app derives it from the validated throw list; conflicting explicit counters and failed detections remain blocked for manual review.

The camera installer provides graphical setup and **Camera's 50 Hz + kalibreren**. The helper expects three USB capture cameras, backs up configuration, repairs stale device locations, applies anti-flicker settings and requests calibration. Keep identical cameras in marked hub ports; software cannot reliably identify physically swapped devices with identical serial numbers.

An existing compatible NUC can install the standalone helper with:

```bash
curl -fsSL https://raw.githubusercontent.com/Axelman8/180-hitters/main/install-calibreer-cameras.sh | sudo sh
sudo calibreer-cameras
```

## Development and validation

The shared UI is HTML/CSS/JavaScript. The local server uses Python's standard library. The modern Android wrapper is Java; the dedicated old tablet uses a legacy browser-compatible bundle. Linux system actions use narrowly scoped helpers.

Start `python3 server.py` (Windows: `python server.py`) and open <http://127.0.0.1:8765>. Rule tests are in `dist/tests/engine.test.js`; browser/integration tests are in `tests/`. Coverage includes all seventeen games, bots, cameras, corrections, responsive layouts, reports, shared control and update recovery. Release validation also tests migration from a user server occupying port 8765.

Build Android with `build-android.ps1`, or use the signed GitHub release. Signing keys and passwords are excluded from version control. Use the local server on trusted networks: local input ownership coordinates devices and is not public internet authentication. Club approval controls access to the private online service.

## Assets and references

See [IMAGE-SOURCES.txt](IMAGE-SOURCES.txt) for image references. Third-party venue photos without confirmed redistribution rights are excluded. NUC updates preserve installed `winner-stage*.jpg`, `winner-stage*.jpeg` and `winner-trophy.jpg` files.

Game-setting references include official [AutoDarts X01 documentation](https://docs.autodarts.com/game-modes/x01/) and [Cricket/Tactics documentation](https://docs.autodarts.com/game-modes/cricket-tactics/). These are functional references rather than an affiliation with AutoDarts.


### One player profile, multiple devices

Open **Online darten > Mijn profiel & apparaten** on an approved device. Existing approved installations register their current device automatically. Give it a recognizable name and select Mobile, Tablet, NUC or Computer. Choose **Ander apparaat koppelen** to generate a single-use code valid for ten minutes. On the other device, open the same menu, enter the code under **Ik heb al een spelersprofiel**, and choose **Dit apparaat aan mijn profiel koppelen**. The second device uses the same player profile without a duplicate registration or another approval. Each device receives its own credential; administrator access is not copied. Up to eight devices can be linked and individually unlinked.

After creating a lane, choose **Online vriend uitnodigen**, select the player, then **Ontvangen op**: a named Mobile/Tablet/NUC/Computer or **Alle gekoppelde apparaten**. A targeted invitation appears only on the chosen device. Older installations remain reachable through an untargeted invitation; update and open the app once to make a device individually selectable. **App actief** means that the app was seen recently; it does not guarantee that its user is available. Invitations remain queued while an app is offline. NUC notifications require 180 Hitters to be open. Visible apps check every ten seconds; Android background checks use the existing scheduled notification worker, subject to notification permission and Android battery restrictions, rather than guaranteed instant push delivery. New clients and the hosted relay both need the device-linking update.
