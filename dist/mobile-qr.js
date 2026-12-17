// The NUC connection is Bluetooth-only. The screen keeps one QR code solely
// for installing the Android app; wifi is used by the NUC for updates only.
const installUrl = 'https://github.com/Axelman8/180-hitters/releases/latest/download/180-Hitters.apk';
const install = document.getElementById('install-app');
const target = document.getElementById('install-app-code');
const title = install?.querySelector('strong');
const note = install?.querySelector('p');

if (target) {
  const image = window.qrcode(0, 'M');
  image.addData(installUrl); image.make();
  target.innerHTML = image.createSvgTag({cellSize: 4, margin: 16, scalable: true});
  target.href = installUrl;
  const svg = target.querySelector('svg');
  svg?.setAttribute('role', 'img');
  svg?.setAttribute('aria-label', 'Installeer de nieuwste 180 Hitters Android-app via GitHub');
}
if (title) title.textContent = 'Installeer de app';
if (note) note.textContent = 'Scan voor de nieuwste Android-versie. Verbinden met de NUC gaat uitsluitend via Bluetooth.';

// Remove the former wifi and browser-control codes from older HTML bundles.
document.getElementById('club-wifi')?.remove();
document.querySelector('#mobile-dock .mobile-dock-copy')?.remove();
document.getElementById('mobile-qr-link')?.remove();
document.getElementById('mobile-dock')?.classList.add('bluetooth-only');

// Keep the shortcut in the NUC header; open a scan-sized code only on demand.
const dock = document.getElementById('mobile-dock');
const params = new URLSearchParams(location.search);
const nuc = !window.DartsAndroid && !params.has('android') && params.get('remote') !== '1' &&
  ['127.0.0.1', 'localhost', '::1'].includes(location.hostname);
const brand = document.querySelector('header .brand');
if (nuc && brand && install) {
  const group = document.createElement('div');
  group.id = 'nuc-brand-connect';
  brand.before(group);
  group.append(brand);
  brand.querySelector('small')?.remove();
  document.body.classList.add('nuc-connect-header');

  const popup = document.createElement('dialog');
  popup.id = 'nuc-connect-dialog';
  popup.className = 'app-dialog';
  popup.setAttribute('aria-labelledby', 'nuc-connect-title');
  popup.innerHTML = '<h2 id="nuc-connect-title">Verbind met NUC</h2><p>Scan de QR-code om 180 Hitters op je telefoon te installeren. Open daarna de app en verbind via Bluetooth met deze NUC.</p><p class="nuc-connect-existing">Heb je de app al? Open <strong>NUC &amp; verbinding</strong> in de app en kies de NUC bij Bluetooth.</p><button id="nuc-connect-close" type="button" class="wide">Sluiten</button>';
  popup.querySelector('.nuc-connect-existing').before(install);
  document.body.append(popup);
  const toggle = document.createElement('button');
  toggle.type = 'button';
  toggle.id = 'nuc-connect-toggle';
  toggle.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M3 3h6v6H3zM15 3h6v6h-6zM3 15h6v6H3zM13 13h3v3h-3zM19 13h2v3M13 19v2h3M19 19h2v2h-2z"/></svg><span>Verbind met NUC</span>';
  toggle.setAttribute('aria-haspopup', 'dialog');
  toggle.setAttribute('aria-controls', popup.id);
  toggle.setAttribute('aria-expanded', 'false');
  toggle.onclick = () => {
    if (!popup.open) popup.showModal();
    toggle.setAttribute('aria-expanded', 'true');
  };
  popup.querySelector('#nuc-connect-close').onclick = () => popup.close();
  popup.addEventListener('close', () => toggle.setAttribute('aria-expanded', 'false'));
  group.append(toggle);
}
dock?.remove();
