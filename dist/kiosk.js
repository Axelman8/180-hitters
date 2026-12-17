const button = document.getElementById('open-kiosk');
const status = document.getElementById('kiosk-status');
const localNuc = ['127.0.0.1', 'localhost', '::1', '[::1]'].includes(location.hostname) && !window.DartsAndroid;
const remoteAndroid = !!window.DartsAndroid && window.DartsAndroid.isLocalMode?.() !== true;
const controlHeaders = () => {
  try { const token=window.DartsAndroid?.getControlToken?.(); return token?{'X-Darts-Control':token}:{}; }
  catch { return {}; }
};
button.addEventListener('click', async () => {
  button.disabled = true;
  status.textContent = 'App openen op de NUC…';
  try {
    const response = await fetch('/api/kiosk/open', {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: '{}', signal: AbortSignal.timeout(15000)
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || 'Openen mislukt.');
    status.textContent = result.message;
  } catch (error) {
    status.textContent = error instanceof TypeError || error.name === 'TimeoutError'
      ? 'Geen antwoord van de NUC. Controleer het scherm en de Bluetooth-verbinding.' : error.message;
  } finally {
    button.disabled = false;
  }
});

if (localNuc || remoteAndroid) {
  // De browser-fullscreenknop vraagt om Escape en is daardoor onbruikbaar op
  // een NUC met alleen een muis. Gebruik de echte kioskbediening hieronder.
  if (localNuc) document.getElementById('fullscreen').hidden = true;
  const modeButton = document.createElement('button');
  modeButton.id = 'kiosk-mode-toggle';
  modeButton.type = 'button';
  modeButton.dataset.menuStayOpen = 'true';
  modeButton.textContent = 'Kioskstatus ophalen…';
  document.getElementById('top-actions').append(modeButton);
  let kiosk = null, busy = false;
  const feedback = document.createElement('p');
  feedback.className = 'kiosk-mode-message';
  feedback.setAttribute('role', 'status');
  feedback.hidden = true;
  const explain = (message = '', error = false) => {
    const card = modeButton.closest('.navigation-action');
    if (card && feedback.parentElement !== card) card.append(feedback);
    feedback.textContent = message;
    feedback.dataset.error = String(error);
    feedback.hidden = !message;
  };
  const label = () => { modeButton.textContent = kiosk ? 'Kioskmodus verlaten' : 'Kioskmodus starten'; };
  const refresh = async () => {
    if (busy) return;
    busy = true; modeButton.disabled = true;
    try {
      const response = await fetch('/api/kiosk/status', {cache:'no-store',headers:controlHeaders(),signal:AbortSignal.timeout(8000)});
      const data = await response.json();
      if (!response.ok || typeof data.kiosk !== 'boolean') throw new Error(data.error || 'Kioskstatus niet beschikbaar.');
      kiosk = data.kiosk;
      label();
      explain();
    } catch (error) {
      kiosk = null;
      modeButton.textContent = 'Kioskstatus opnieuw ophalen';
      explain(error.message, true);
    } finally { busy = false; modeButton.disabled = false; }
  };
  modeButton.onclick = async () => {
    if (busy) return;
    if (kiosk === null) { await refresh(); return; }
    const target = !kiosk;
    busy = true; modeButton.disabled = true;
    modeButton.textContent = kiosk ? 'Kioskmodus verlaten?' : 'Kioskmodus starten?';
    explain();
    try {
      const response = await fetch('/api/kiosk/mode', {
        method:'POST', headers:{'Content-Type':'application/json',...controlHeaders()},
        body:JSON.stringify({kiosk:target}), signal:AbortSignal.timeout(15000)
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || 'Kioskstand wijzigen is mislukt.');
      kiosk = typeof data.kiosk === 'boolean' ? data.kiosk : target;
      explain(data.message);
    } catch (error) { explain(error.message, true); }
    finally { label(); busy = false; modeButton.disabled = false; }
  };
  document.addEventListener('click', event => {
    if (event.target.closest('#toggle-toolbar,.navigation-category[data-menu="nuc"]')) void refresh();
  });
  void refresh();
}
