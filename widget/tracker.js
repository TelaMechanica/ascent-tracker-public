const viewTheme = document.querySelector('#view-theme');
viewTheme.addEventListener('change', () => {
  document.documentElement.dataset.theme = viewTheme.value;
});

const statusLine = document.querySelector('#status');
const table = document.querySelector('#sources');
const body = table.querySelector('tbody');
const protocols = {cot: 'CoT', mav: 'MAVLink', crsf: 'CRSF'};

function render({state, sources}) {
  const visible = state === 'observed' && sources.length > 0;
  const description = visible ? '' : {
    observed: 'Waiting for sources',
    stale: 'Source feed is stale',
    waiting_for_clock: 'Receiver clock is invalid. Tracker is waiting for valid time.',
    unavailable: 'Source feed unavailable',
  }[state] || 'Source feed unavailable';
  if (statusLine.textContent !== description) statusLine.textContent = description;
  statusLine.hidden = visible;
  table.hidden = !visible;
  body.replaceChildren(...(visible ? sources.map(source => {
    const row = document.createElement('tr');
    for (const value of [source.name, protocols[source.protocol], source.last_seen_seconds + ' s']) {
      row.insertCell().textContent = value;
    }
    return row;
  }) : []));
}

async function refresh() {
  try {
    const response = await fetch('/status', {signal: AbortSignal.timeout(3000)});
    if (!response.ok) throw new Error('Status request failed');
    render(await response.json());
  } catch {
    render({state: 'unavailable', sources: []});
  } finally {
    setTimeout(refresh, 1000);
  }
}

const theme = document.querySelector('#aat-theme');
const preview = document.querySelector('#aat-preview');
function updatePreview() {
  preview.dataset.theme = theme.value;
}
theme.addEventListener('change', updatePreview);
updatePreview();

const flashForm = document.querySelector('#aat-flash');
const flashControls = flashForm.querySelector('fieldset');
const flashStatus = document.querySelector('#aat-flash-status');
const target = document.querySelector('#aat-target');

async function checkFlashAvailability() {
  try {
    const response = await fetch('/aat/flash', {signal: AbortSignal.timeout(3000)});
    if (!response.ok) return;
    const info = await response.json();
    if (!info.available) return;
    document.querySelector('#aat-image').textContent = info.image_name;
    flashForm.hidden = false;
  } catch {
    // The source view remains available with older or read-only servers.
  }
}

flashForm.addEventListener('submit', async event => {
  event.preventDefault();
  if (flashControls.disabled) return;
  const fields = Object.fromEntries(new FormData(flashForm));
  fields.model = target.value;
  flashControls.disabled = true;
  flashStatus.textContent = 'Backing up and flashing the selected CrowPanel…';
  try {
    const response = await fetch('/aat/flash', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(fields),
    });
    if (!response.ok) {
      flashStatus.textContent = ({
        400: 'The selected CrowPanel or firmware could not be verified.',
        409: 'A firmware write is already in progress.',
      })[response.status] || 'Flash failed. Check the recovery folder.';
      return;
    }
    const receipt = await response.json();
    flashStatus.textContent = receipt.readback_verified && receipt.reset_requested
      ? 'Firmware readback verified. Board reset requested.'
      : 'Firmware result could not be verified.';
  } catch {
    flashStatus.textContent = 'Flash status unavailable. Check the recovery folder before retrying.';
  } finally {
    flashControls.disabled = false;
  }
});

checkFlashAvailability();

refresh();

const buildPanel = document.querySelector('#aat-build');
const buildButton = document.querySelector('#aat-build-candidate');
const buildStatus = document.querySelector('#aat-build-status');
fetch('/aat/build').then(response => response.json()).then(result => {
  buildPanel.hidden = result.available !== true;
}).catch(() => { buildPanel.hidden = true; });
buildButton.addEventListener('click', async () => {
  buildButton.disabled = true;
  buildStatus.textContent = 'Building AAT candidate…';
  try {
    const response = await fetch('/aat/build', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: '{}',
    });
    if (!response.ok) {
      buildStatus.textContent = response.status === 409
        ? 'Another AAT operation is active. Try again after it completes.'
        : 'Build failed. Check the local build output.';
      return;
    }
    const candidate = await response.json();
    buildStatus.textContent = `Candidate verified offline. SHA-256 ${candidate.sha256}. Flash approval is required.`;
  } catch {
    buildStatus.textContent = 'Build result unavailable. Check the local build output.';
  } finally {
    buildButton.disabled = false;
  }
});
