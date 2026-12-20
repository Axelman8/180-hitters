# One-command NUC installation

For a dedicated Intel/AMD 64-bit NUC running Ubuntu 22.04+ or Debian 12+ with a desktop session. Run this in the normal desktop user's terminal, **without adding sudo before bash**:

```bash
curl -fsSL https://axelman8.github.io/180-hitters/install | bash
```

If curl is not installed yet, this remains a single copy-and-paste command:

```bash
(command -v curl >/dev/null || sudo apt-get install -y curl) && curl -fsSL https://axelman8.github.io/180-hitters/install | bash
```

Linux asks for that customer's administrator password. No developer password or account credential is included in the installer.

## What it installs and verifies

1. Finish an interrupted dpkg configuration when needed. Install the fixed 180 Hitters signing key only after checking its pinned fingerprint. Register its restricted APT source and let APT verify the repository and packages. Install or update `dartsapp`; confirm the installed and running versions agree.
2. Check the official stable AutoDarts headless manifest. Install or update through the official `autodarts.sh` installer only when needed. Existing AutoDarts configuration is backed up privately. The publisher handles migration from its older software. Start the user's headless service, enable it at boot with linger, and verify both its executable and ownership of the local API port 3180.
3. Configure the dedicated 180 Hitters startup, Bluetooth service and 50 Hz camera helper. Keep an existing custom 180 Hitters launcher, display orientation and browser profile. On GNOME/GDM NUCs, configure automatic login for the current desktop user and X11, matching the developer's dedicated NUC. Preserve the previous GDM file. Add camera group membership if required; reboot once after this initial session/group setup.
4. Preserve an already connected AutoDarts account and board. Otherwise open the board manager on the NUC. Choose **Sign in**, compare the displayed code on `https://auth.autodarts.com/link`, and approve **Link device** using the customer's own account. Select or create that customer's board. The installer waits for the connection and does not report account setup as complete until it is connected.
5. Open 180 Hitters if its window is not already open. Existing players, saved matches, location artwork, Wi-Fi settings and camera calibration are not replaced with the developer's private data.

For new hardware, select the customer's own cameras and complete calibration on an empty board before enabling camera scoring. The installer does not copy another board's geometry, silently recalibrate, approve a login or claim a board on the customer's behalf. These are the official [AutoDarts headless setup steps](https://docs.autodarts.com/getting-started/detection/headless-installation/).

An active unfinished scoring visit or calibration stops installation before any package changes. If another AutoDarts Desktop process still owns the cameras/API port, close it and repeat the command. Do not run two camera engines together.

## Run again to update

Use the **same command**. Current packages are kept; newer versions are installed. AutoDarts sign-in is retained when it is still connected. The headless preference also makes the in-app AutoDarts updater target the provisioned camera engine, even if an old unused Desktop AppImage remains on disk.

A read-only diagnostic is available:

```bash
curl -fsSL https://axelman8.github.io/180-hitters/install | bash -s -- --check
```

Over SSH, use `--no-browser` to keep the printed board-manager instructions and avoid launching a graphical window. The account flow can be completed in the official board interface. An incomplete account link exits with status 2; already installed software and configuration remain intact, and rerunning resumes the checks.

The downloadable standalone script is also a release asset: [180-Hitters-NUC-install.sh](https://github.com/Axelman8/180-hitters/releases/latest/download/180-Hitters-NUC-install.sh). GitHub Pages serves the exact released script at both `/install` and `/install.sh`.
