const $ = id => document.getElementById(id);
const baseMeta = document.querySelector('meta[name="stackbridge-base"]');
const BASE = (baseMeta?.content || '').replace(/\/$/, '');
const appUrl = path => BASE + (String(path || '').startsWith('/') ? String(path || '') : '/' + String(path || ''));
let progressTimer;

function progress(label) {
  clearInterval(progressTimer);
  $('progress').hidden = false;
  $('progress-label').textContent = label;
  let value = 8;
  $('progress-bar').style.width = value + '%';
  $('progress-value').textContent = value + ' %';
  progressTimer = setInterval(() => {
    value = Math.min(92, value + Math.max(1, (95 - value) * .08));
    $('progress-bar').style.width = value + '%';
    $('progress-value').textContent = Math.round(value) + ' %';
  }, 250);
}

function done() {
  clearInterval(progressTimer);
  $('progress-bar').style.width = '100%';
  $('progress-value').textContent = '100 %';
  setTimeout(() => $('progress').hidden = true, 250);
}

async function jsonRequest(url, options = {}, label) {
  progress(label);
  try {
    options.headers = new Headers(options.headers || {});
    options.headers.set('X-CSRFToken', document.querySelector('meta[name="csrf-token"]').content);
    const response = await fetch(appUrl(url), options);
    if (response.redirected) {
      location.href = response.url;
      return null;
    }
    const data = await response.json();
    if (!response.ok) throw new Error(data.message || 'Erreur serveur');
    return data;
  } finally {
    done();
  }
}

function updateCustomState() {
  $('custom-ai-fields').classList.toggle('disabled', !$('ai_custom_enabled').checked);
}

function updateOidcState() {
  $('oidc-fields').classList.toggle('disabled', !$('oidc_enabled').checked);
  $('oidc-state').textContent = $('oidc_enabled').checked ? 'Activé' : 'Désactivé';
  $('oidc-state').classList.toggle('ready', $('oidc_enabled').checked);
}

function validateCustomJson() {
  const status = $('json-status');
  if (!$('ai_request_json').value.trim()) {
    status.textContent = 'JSON vide';
    status.className = 'invalid';
    return false;
  }
  try {
    JSON.parse($('ai_request_json').value);
    status.textContent = 'JSON valide';
    status.className = 'valid';
    return true;
  } catch (error) {
    status.textContent = 'JSON invalide : ' + error.message;
    status.className = 'invalid';
    return false;
  }
}

$('ai_custom_enabled').onchange = updateCustomState;
$('ai_request_json').oninput = validateCustomJson;
$('oidc_enabled').onchange = updateOidcState;
updateCustomState();
updateOidcState();
if ($('ai_request_json').value.trim()) validateCustomJson();

$('ollama-preset').onclick = () => {
  $('ai_custom_enabled').checked = true;
  $('ai_endpoint').value = '/api/chat';
  $('ai_response_path').value = 'message.content';
  $('ai_request_json').value = JSON.stringify({
    model: '{{model}}',
    stream: false,
    messages: [
      {role: 'system', content: '{{system_prompt}}'},
      {role: 'user', content: '{{prompt}}'}
    ]
  }, null, 2);
  updateCustomState();
  validateCustomJson();
};

$('save').onclick = async () => {
  if ($('ai_custom_enabled').checked && !validateCustomJson()) {
    $('result').textContent = 'Corrigez le JSON personnalisé avant d’enregistrer';
    $('result').className = 'error-text';
    return;
  }
  const fields = [
    'bookstack_url', 'token_id', 'token_secret', 'ai_url', 'ai_model',
    'ai_api_key', 'ai_chunk_tokens', 'ai_parallel_chunks', 'ai_endpoint',
    'ai_request_json', 'ai_response_path', 'oidc_issuer', 'oidc_client_id',
    'oidc_client_secret', 'oidc_scopes', 'oidc_display_name', 'oidc_admin_role',
    'instance_name', 'retention_days', 'module_token_id', 'module_token_secret'
  ];
  const body = Object.fromEntries(fields.map(id => [id, $(id).value]));
  body.ai_custom_enabled = $('ai_custom_enabled').checked;
  body.send_images_to_ai = $('send_images_to_ai').checked;
  body.verify_tls = $('verify_tls').checked;
  body.debug_logs = $('debug_logs').checked;
  body.oidc_enabled = $('oidc_enabled').checked;
  body.retain_documents = $('retain_documents').checked;
  body.restrict_core = $('restrict_core').checked;
  body.oidc_local_fallback = $('oidc_local_fallback').checked;
  try {
    const data = await jsonRequest('/api/admin/settings', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(body)
    }, 'Enregistrement de la configuration');
    if (!data) return;
    $('result').textContent = '✓ Paramètres enregistrés';
    $('result').className = 'success';
    $('token_secret').value = '';
    $('ai_api_key').value = '';
    $('oidc_client_secret').value = '';
    $('module_token_secret').value = '';
    document.querySelectorAll('.stitch-brand strong').forEach(element => { element.textContent = data.settings.instance_name || 'StackBridge'; });
  } catch (error) {
    $('result').textContent = 'Erreur : ' + error.message;
    $('result').className = 'error-text';
  }
};

$('test-oidc').onclick = async () => {
  const result = $('oidc-test-result');
  result.textContent = '';
  try {
    const body = {issuer: $('oidc_issuer').value, verify_tls: $('verify_tls').checked};
    const data = await jsonRequest('/api/admin/oidc/test', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(body)
    }, 'Test de la configuration OIDC');
    result.textContent = `✓ OIDC détecté — ${data.issuer}`;
    result.className = 'success';
  } catch (error) {
    result.textContent = 'Erreur : ' + error.message;
    result.className = 'error-text';
  }
};

$('models').onclick = async () => {
  try {
    const data = await jsonRequest('/api/admin/models', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({ai_url: $('ai_url').value, ai_api_key: $('ai_api_key').value})
    }, 'Recherche des modèles IA');
    $('model-list').innerHTML = data.models.map(model => `<option value="${model.replace(/"/g, '&quot;')}"></option>`).join('');
    $('model-result').textContent = data.models.length ? `${data.models.length} modèle(s) disponible(s).` : 'Aucun modèle retourné par le serveur.';
    if (data.models.length && !$('ai_model').value) $('ai_model').value = data.models[0];
  } catch (error) {
    $('model-result').textContent = 'Erreur : ' + error.message;
  }
};

$('refresh-logs').onclick = async () => {
  try {
    const data = await jsonRequest('/api/admin/logs', {}, 'Chargement des journaux');
    $('logs').textContent = data.logs || 'Aucun journal disponible.';
    $('logs').scrollTop = $('logs').scrollHeight;
  } catch (error) {
    $('logs').textContent = 'Erreur : ' + error.message;
  }
};

if ($('change-password')) $('change-password').onclick = async () => {
  const result = $('password-result');
  const body = {
    current_password: $('current_password').value,
    new_password: $('new_password').value,
    confirm_password: $('confirm_password').value
  };
  if (body.new_password.length < 12) {
    result.textContent = 'Le nouveau mot de passe doit contenir au moins 12 caractères';
    result.className = 'error-text';
    return;
  }
  if (body.new_password !== body.confirm_password) {
    result.textContent = 'Les deux nouveaux mots de passe ne correspondent pas';
    result.className = 'error-text';
    return;
  }
  try {
    const data = await jsonRequest('/api/admin/password', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(body)
    }, 'Modification du mot de passe');
    result.textContent = data.message;
    result.className = 'success';
    setTimeout(() => location.href = appUrl('/auth/login'), 900);
  } catch (error) {
    result.textContent = 'Erreur : ' + error.message;
    result.className = 'error-text';
  }
};

$('retain_documents').onchange = () => { $('retention-period').hidden = !$('retain_documents').checked; };
$('retain_documents').onchange();
