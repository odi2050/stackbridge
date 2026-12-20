const $ = id => document.getElementById(id);
const esc = value => String(value ?? '').replace(/[&<>"']/g, char => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
}[char]));
const baseMeta = document.querySelector('meta[name="stackbridge-base"]');
const BASE = (baseMeta?.content || '').replace(/\/$/, '');
const csrf = document.querySelector('meta[name=csrf-token]').content;
const appUrl = path => BASE + (String(path || '').startsWith('/') ? String(path || '') : '/' + String(path || ''));

let docs = [];
let cur = 0;
let progressTimer;
let droppedFiles = null;
let aiConfigured = false;
let bulkAiRunning = false;
let activePreviewVersion = 'original';

function notify(message, type = 'error') {
  const toast = document.createElement('div');
  toast.className = `notification ${type}`;
  toast.setAttribute('role', type === 'error' ? 'alert' : 'status');
  const icon = document.createElement('span');
  icon.className = 'notification-icon';
  icon.textContent = type === 'error' ? '!' : '✓';
  const text = document.createElement('div');
  text.textContent = message;
  const close = document.createElement('button');
  close.type = 'button';
  close.setAttribute('aria-label', 'Fermer');
  close.textContent = '×';
  close.onclick = () => toast.remove();
  toast.append(icon, text, close);
  $('notifications').appendChild(toast);
  requestAnimationFrame(() => toast.classList.add('show'));
  setTimeout(() => {
    toast.classList.remove('show');
    setTimeout(() => toast.remove(), 250);
  }, 6000);
}

function cfg() {
  const personal = $('personal-auth')?.checked;
  return {
    book_id: $('book').value,
    ...(personal ? {
      use_personal_token: true,
      token_id: $('user-token-id').value.trim(),
      token_secret: $('user-token-secret').value.trim()
    } : {})
  };
}

function validateCredentials() {
  if (!$('personal-auth')?.checked) return true;
  if (!$('user-token-id').value.trim() || !$('user-token-secret').value.trim()) {
    notify('Renseignez votre Token ID et votre Token Secret BookStack.');
    return false;
  }
  return true;
}

function setProgress(value, label, detail = 'Veuillez patienter') {
  $('progress').hidden = false;
  $('progress-label').textContent = label;
  $('progress-detail').textContent = detail;
  $('progress-bar').style.width = value + '%';
  $('progress-value').textContent = Math.round(value) + ' %';
}

function progress(label, detail) {
  clearInterval(progressTimer);
  let value = 6;
  setProgress(value, label, detail);
  progressTimer = setInterval(() => {
    value = Math.min(92, value + Math.max(1, (94 - value) * .07));
    setProgress(value, label, detail);
  }, 300);
}

function done() {
  clearInterval(progressTimer);
  setProgress(100, 'Terminé', 'Opération réussie');
  setTimeout(() => $('progress').hidden = true, 300);
}

function fail() {
  clearInterval(progressTimer);
  $('progress').hidden = true;
}

async function operationResult(status, data) {
  while (status === 202 && data.job_url) {
    await new Promise(resolve => setTimeout(resolve, 750));
    const response = await fetch(data.job_url, {cache: 'no-store'});
    const result = await response.json();
    if (response.status === 202) {
      $('progress-detail').textContent = result.phase || 'En attente du worker';
    } else {
      status = response.status;
      data = result;
    }
  }
  if (status >= 400 || data.success === false) {
    const error = new Error(data.message || 'Erreur serveur');
    error.results = data.results || [];
    throw error;
  }
  return data;
}

async function api(url, options = {}, label = 'Traitement en cours', detail = 'Veuillez patienter') {
  progress(label, detail);
  try {
    options.headers = new Headers(options.headers || {});
    options.headers.set("X-CSRFToken", csrf);
    const response = await fetch(appUrl(url), options);
    const data = await operationResult(response.status, await response.json());
    done();
    return data;
  } catch (error) {
    fail();
    throw error;
  }
}

let bookstackConfigured = false;
let bookRequest = 0;

function selectBooks(books) {
  const select = $('book');
  select.replaceChildren(new Option(books.length ? 'Choisir un livre' : 'Aucun livre accessible', ''));
  books.forEach(book => select.add(new Option(book.name, String(book.id))));
  select.disabled = !books.length;
  updatePublish();
}

function updatePublish() {
  $('import').disabled = !$('book').value || !docs.some(item => item.selected);
}

async function loadBooks() {
  const ticket = ++bookRequest;
  const personal = $('personal-auth').checked;
  selectBooks([]);
  $('retry-books').hidden = true;
  if (!personal && !bookstackConfigured) {
    $('books-status').textContent = 'Aucune connexion BookStack par défaut. Utilisez votre jeton personnel.';
    return;
  }
  if (!validateCredentials()) return;
  $('books-status').textContent = 'Chargement des livres BookStack…';
  try {
    const response = await fetch(appUrl('/api/books'), {
      method: 'POST',
      headers: {'Content-Type': 'application/json', 'X-CSRFToken': csrf},
      body: JSON.stringify(cfg())
    });
    const data = await response.json();
    if (!response.ok || !data.success) throw new Error(data.message || 'Impossible de charger les livres.');
    if (ticket !== bookRequest) return;
    selectBooks(data.books);
    $('books-status').textContent = data.books.length ? '' : 'Aucun livre accessible avec ce jeton.';
  } catch (error) {
    if (ticket !== bookRequest) return;
    $('books-status').textContent = error.message;
    $('retry-books').hidden = false;
  }
}

fetch(appUrl('/api/settings'))
  .then(response => response.json())
  .then(data => {
    bookstackConfigured = data.configured.bookstack;
    aiConfigured = data.configured.ai;
    $('ai-state').textContent = aiConfigured ? 'IA disponible' : 'IA non configurée';
    $('ai-state').classList.toggle('ready', aiConfigured);
    $('aion').disabled = !aiConfigured;
    $('aion').checked = aiConfigured;
    render();
    if (!$('personal-auth').checked) loadBooks();
  })
  .catch(() => { $('books-status').textContent = 'Impossible de charger la configuration.'; });

$('personal-auth').onchange = () => {
  const enabled = $('personal-auth').checked;
  $('personal-auth-fields').hidden = !enabled;
  if (enabled) {
    bookRequest++;
    selectBooks([]);
    $('retry-books').hidden = true;
    $('books-status').textContent = 'Renseignez votre jeton pour charger vos livres.';
  } else {
    $('user-token-id').value = '';
    $('user-token-secret').value = '';
    loadBooks();
  }
};

for (const id of ['user-token-id', 'user-token-secret']) {
  $(id).addEventListener('input', () => {
    bookRequest++;
    selectBooks([]);
    $('retry-books').hidden = true;
    $('books-status').textContent = 'Chargez vos livres avec ce jeton.';
  });
}

$('connect').onclick = loadBooks;
$('retry-books').onclick = loadBooks;
if ($('reload-books')) $('reload-books').onclick = loadBooks;
$('book').onchange = updatePublish;

function selectedFiles() {
  return droppedFiles ? [...droppedFiles] : [...$('files').files];
}

function formData() {
  const form = new FormData();
  if ($('image-only')?.checked) form.append('image_only', 'true');
  form.append('structure', $('structure').checked ? 'true' : 'false');
  form.append('structure_mode', $('mode').value);
  selectedFiles().forEach(file => { form.append('files', file, file.name); form.append('relative_paths', file.webkitRelativePath || file.name); });
  return form;
}

function updateFileSummary(source) {
  const files = selectedFiles();
  const hasZip = files.some(file => file.name.toLowerCase().endsWith('.zip') || file.webkitRelativePath);
  $('file-summary').hidden = !files.length;
  $('import-options').hidden = !files.length;
  const count = files.length;
  $('structure').disabled = !hasZip;
  $('structure').checked = hasZip;
  $('drop-zone').classList.toggle('has-files', count > 0);
  $('file-summary').classList.toggle('ready', count > 0);
  $('file-status-icon').textContent = count ? '✓' : '○';
  $('file-status-title').textContent = count ? `${count} document${count > 1 ? 's' : ''} prêt${count > 1 ? 's' : ''} à être analysé${count > 1 ? 's' : ''}` : 'Aucun document sélectionné';
  if (count) {
    const names = files.slice(0, 3).map(file => file.name).join(' • ');
    const more = count > 3 ? ` • +${count - 3} autre${count - 3 > 1 ? 's' : ''}` : '';
    $('file-status-detail').textContent = `Ajouté${count > 1 ? 's' : ''} via ${source} : ${names}${more}`;
    $('upload-icon').textContent = '✓';
    $('upload-title').textContent = `${count} fichier${count > 1 ? 's' : ''} chargé${count > 1 ? 's' : ''}`;
    $('upload-subtitle').textContent = 'Vous pouvez cliquer ou déposer de nouveaux fichiers pour remplacer cette sélection.';
  } else {
    $('file-status-detail').textContent = 'Ajoutez des fichiers avant de lancer l’analyse.';
    $('upload-icon').textContent = '＋';
    $('upload-title').textContent = 'Glissez-déposez vos fichiers ici';
    $('upload-subtitle').textContent = 'ou cliquez pour choisir des DOCX, PDF, Markdown, HTML, TXT ou ZIP.';
  }
}

$('files').onchange = () => {
  droppedFiles = null;
  updateFileSummary('la sélection de fichiers');
};

const dropZone = $('drop-zone');
$('browse-files').onclick = () => $('files').click();
$('browse-folder').onclick = () => $('folder-files').click();
$('folder-files').onchange = () => { droppedFiles = [...$('folder-files').files].filter(file => /\.(docx|pdf|md|markdown|html|htm|txt|zip|png|jpg|jpeg|webp)$/i.test(file.name)); updateFileSummary('le dossier'); };
const allowed = /\.(docx|pdf|md|markdown|html|htm|txt|zip|png|jpg|jpeg|webp)$/i;
['dragenter', 'dragover'].forEach(event => dropZone.addEventListener(event, e => {
  e.preventDefault();
  e.stopPropagation();
  dropZone.classList.add('drag-over');
  if (e.dataTransfer) e.dataTransfer.dropEffect = 'copy';
}));
['dragleave', 'drop'].forEach(event => dropZone.addEventListener(event, e => {
  e.preventDefault();
  e.stopPropagation();
  dropZone.classList.remove('drag-over');
}));
dropZone.addEventListener('drop', event => {
  const files = [...(event.dataTransfer?.files || [])];
  const valid = files.filter(file => allowed.test(file.name));
  if (!valid.length) return notify('Aucun fichier compatible détecté.');
  if (valid.length !== files.length) notify(`${files.length - valid.length} fichier(s) non compatible(s) ignoré(s).`);
  droppedFiles = valid;
  $('files').value = '';
  updateFileSummary('le glisser-déposer');
  notify(`${valid.length} fichier(s) ajouté(s)`, 'success');
});
dropZone.addEventListener('keydown', event => {
  if (event.key === 'Enter' || event.key === ' ') {
    event.preventDefault();
    $('files').click();
  }
});

$('analyze').onclick = () => {
  const files = selectedFiles();
  if (!files.length) return notify('Sélectionnez ou glissez-déposez des fichiers');
  const xhr = new XMLHttpRequest();
  xhr.open('POST', appUrl('/api/analyze'));
  xhr.setRequestHeader('X-CSRFToken', csrf);
  setProgress(2, 'Envoi des documents', 'Préparation du transfert');
  xhr.upload.onprogress = event => {
    if (event.lengthComputable) setProgress(Math.min(45, event.loaded / event.total * 45), 'Envoi des documents', `${Math.round(event.loaded / 1024 / 1024)} Mo sur ${Math.round(event.total / 1024 / 1024)} Mo`);
  };
  xhr.upload.onload = () => {
    let value = 48;
    progressTimer = setInterval(() => {
      value = Math.min(94, value + 1);
      setProgress(value, 'Conversion et OCR', `Analyse de ${files.length} fichier(s)`);
    }, 350);
  };
  xhr.onerror = () => {
    fail();
    notify('Échec du transfert');
  };
  xhr.onload = async () => {
    clearInterval(progressTimer);
    try {
      const initial = JSON.parse(xhr.responseText);
      if (xhr.status === 202) setProgress(48, 'Conversion et OCR', 'En attente du worker');
      const data = await operationResult(xhr.status, initial);
      docs = data.items.map(item => ({...item, selected: true}));
      $('workspace-flow').hidden = false;
      $('recent-documents').hidden = true;
      $('version-all').value = 'original';
      render();
      done();
      notify(`${docs.length} document(s) analysé(s)`, 'success');
      $('review').scrollIntoView({behavior: 'smooth', block: 'start'});
    } catch (error) {
      fail();
      notify(error.message);
    }
  };
  xhr.send(formData());
};

function updateBulkControls() {
  if (!$('ai-all')) return;
  $('ai-all').disabled = !aiConfigured || !docs.length || bulkAiRunning || !$('aion').checked;
  $('version-all').disabled = !docs.length;
  const aiOption = $('version-all').querySelector('option[value="ai"]');
  if (aiOption) aiOption.disabled = !docs.length || !docs.every(item => item.ai);
}

function render() {
  $('doc-count').textContent = `${docs.length} document${docs.length > 1 ? 's' : ''}`;
  $('items').innerHTML = docs.length ? docs.map((item, index) => `
    <div class="item">
      <input type="checkbox" ${item.selected ? 'checked' : ''} aria-label="Sélectionner ${esc(item.title)}" onchange="docs[${index}].selected=this.checked;updatePublish()">
      <div class="file-icon">${esc(item.file.split('.').pop().toUpperCase())}</div>
      <div class="grow"><strong>${esc(item.title)}</strong><small>${esc(item.file)}${item.chapter ? ' • Chapitre : ' + esc(item.chapter) : ''}${item.meta.pages ? ' • ' + item.meta.pages + ' pages' : ''} • ${item.meta.images || 0} image(s)${item.meta.ocr ? ' • OCR ' + item.meta.ocr_pages : ''}</small></div>
      <select aria-label="Version à importer" onchange="docs[${index}].version=this.value">
        <option value="original" ${item.version === 'original' ? 'selected' : ''}>Original</option>
        <option value="ai" ${item.ai ? '' : 'disabled'} ${item.version === 'ai' ? 'selected' : ''}>Version IA</option>
      </select>
      <button class="secondary" onclick="pv(${index})">Aperçu</button>
      ${$('aion').checked ? `<button onclick="doai(${index})">✨ Améliorer</button>` : ''}
    </div>`).join('') : '<div class="empty"><strong>Aucun document analysé</strong></div>';
  updateBulkControls();
  updatePublish();
}

function renderRevisionChat(revisions = []) {
  const chat = $('revision-chat');
  chat.innerHTML = '';
  if (!revisions.length) {
    const empty = document.createElement('div');
    empty.className = 'chat-empty';
    empty.textContent = 'Aucun commentaire envoyé.';
    chat.appendChild(empty);
    return;
  }
  revisions.forEach(revision => {
    const bubble = document.createElement('div');
    bubble.className = 'chat-message ' + (revision.role === 'user' ? 'user' : 'assistant');
    const label = document.createElement('strong');
    label.textContent = revision.role === 'user' ? 'Votre demande' : 'StackBridge';
    const message = document.createElement('p');
    message.textContent = revision.message;
    bubble.append(label, message);
    chat.appendChild(bubble);
  });
  chat.scrollTop = chat.scrollHeight;
}

function updateModalActions() {
  const item = docs[cur];
  if (!item) return;
  const hasAi = Boolean(item.ai);
  $('download-version').hidden = !hasAi;
  $('download-version').href = hasAi ? appUrl(`/api/download/${item.id}?version=ai`) : '#';
  document.querySelector('.revision-panel').hidden = !hasAi || !aiConfigured;
  document.querySelector('.tabs button[data-v=ai]').hidden = !hasAi;
  $('revise-ai').disabled = !hasAi || !aiConfigured;
  document.querySelectorAll('.tabs button').forEach(button => button.classList.toggle('active', button.dataset.v === activePreviewVersion));
}

async function loadPreview(version) {
  const item = docs[cur];
  if (!item) return;
  if (version === 'ai' && !item.ai) {
    notify('Générez d’abord la version IA de ce document.');
    version = 'original';
  }
  activePreviewVersion = version;
  try {
    const data = await api(`/api/preview/${item.id}?version=${version}`, {}, 'Chargement de l’aperçu', item.title);
    $('preview').innerHTML = data.html || '';
    item.revisions = data.revisions || item.revisions || [];
    renderRevisionChat(item.revisions);
    updateModalActions();
  } catch (error) {
    notify(error.message);
  }
}

window.pv = async index => {
  cur = index;
  activePreviewVersion = docs[index].version;
  $('modal').style.display = 'block';
  $('mtitle').textContent = docs[index].title;
  $('revision-comments').value = '';
  await loadPreview(activePreviewVersion);
};

document.querySelectorAll('.tabs button').forEach(button => button.onclick = () => loadPreview(button.dataset.v));
$('close').onclick = () => $('modal').style.display = 'none';
$('modal').addEventListener('click', event => {
  if (event.target === $('modal')) $('modal').style.display = 'none';
});
document.addEventListener('keydown', event => {
  if (event.key === 'Escape') $('modal').style.display = 'none';
});

async function improveOne(index, showPreview = true) {
  const response = await fetch(appUrl('/api/ai/' + docs[index].id), {
    method: 'POST',
    headers: {'Content-Type': 'application/json', 'X-CSRFToken': csrf},
    body: JSON.stringify({level: $('level').value})
  });
  const data = await operationResult(response.status, await response.json());
  docs[index].ai = true;
  docs[index].version = 'ai';
  docs[index].revisions = data.revisions || [];
  render();
  if (showPreview) await window.pv(index);
  return data;
}

window.doai = async index => {
  progress('Amélioration par l’IA', docs[index].title);
  try {
    await improveOne(index, true);
    done();
    notify('Version IA générée', 'success');
  } catch (error) {
    fail();
    notify(error.message);
  }
};

$('revise-ai').onclick = async () => {
  const item = docs[cur];
  const comments = $('revision-comments').value.trim();
  if (!item?.ai) return notify('Générez d’abord une version IA.');
  if (!comments) return notify('Ajoutez vos commentaires avant de renvoyer le document.');
  try {
    const data = await api(`/api/ai/${item.id}/revise`, {
      method: 'POST',
      headers: {'Content-Type': 'application/json', 'X-CSRFToken': csrf},
      body: JSON.stringify({comments, level: $('level').value})
    }, 'Révision du document par l’IA', item.title);
    item.ai = true;
    item.version = 'ai';
    item.revisions = data.revisions || [];
    $('revision-comments').value = '';
    render();
    await loadPreview('ai');
    notify('Nouvelle version IA générée à partir de vos commentaires', 'success');
  } catch (error) {
    notify(error.message);
  }
};

$('ai-all').onclick = async () => {
  if (!docs.length) return notify('Analysez d’abord des documents');
  if (!aiConfigured) return notify('L’IA n’est pas configurée');
  bulkAiRunning = true;
  updateBulkControls();
  const targets = docs.map((item, index) => ({item, index})).filter(({item}) => !item.ai);
  const total = targets.length;
  if (!total) {
    bulkAiRunning = false;
    updateBulkControls();
    return notify('Tous les documents possèdent déjà une version IA', 'success');
  }
  let success = 0;
  const errors = [];
  try {
    for (let position = 0; position < targets.length; position++) {
      const {item, index} = targets[position];
      setProgress(Math.max(2, position / total * 100), `Amélioration IA ${position + 1}/${total}`, item.title);
      try {
        await improveOne(index, false);
        success++;
      } catch (error) {
        errors.push(`${item.title}: ${error.message}`);
      }
      setProgress((position + 1) / total * 100, `Amélioration IA ${position + 1}/${total}`, item.title);
    }
    $('version-all').value = errors.length ? 'original' : 'ai';
    if (!errors.length) docs.forEach(item => item.version = 'ai');
    render();
    done();
    if (errors.length) notify(`${success}/${total} fichier(s) amélioré(s). ${errors.length} erreur(s).`);
    else notify(`${success} fichier(s) amélioré(s) avec succès`, 'success');
  } finally {
    bulkAiRunning = false;
    updateBulkControls();
  }
};

$('version-all').onchange = () => {
  const version = $('version-all').value;
  if (version === 'ai' && !docs.every(item => item.ai)) {
    notify('La version IA doit être générée pour tous les fichiers avant de la sélectionner.');
    $('version-all').value = 'original';
    return;
  }
  docs.forEach(item => item.version = version);
  render();
  notify(version === 'ai' ? 'Version IA sélectionnée pour tous les fichiers' : 'Version originale sélectionnée pour tous les fichiers', 'success');
};

$('aion').onchange = () => {
  render();
  updateBulkControls();
};

function removePublished(results) {
  const published = new Set(results.map(item => item.id));
  docs = docs.filter(item => !published.has(item.id));
  render();
}

$('import').onclick = async () => {
  if (!$('book').value) return notify('Choisissez un livre avant de lancer l’import');
  if (!validateCredentials()) return;
  const selected = docs.filter(item => item.selected);
  if (!selected.length) return notify('Sélectionnez au moins un document');
  try {
    const data = await api('/api/import', {
      method: 'POST',
      headers: {'Content-Type': 'application/json', 'X-CSRFToken': csrf},
      body: JSON.stringify({...cfg(), items: docs.map(item => ({id: item.id, selected: item.selected, version: item.version}))})
    }, 'Import dans BookStack', `${selected.length} page(s) à créer`);
    removePublished(data.results);
    $('result').textContent = `${data.results.length} page(s) publiée(s) dans BookStack.`;
    $('result').className = 'success';
    notify(`${data.results.length} page(s) importée(s) avec succès`, 'success');
  } catch (error) {
    if (error.results?.length) removePublished(error.results);
    $('result').textContent = error.message;
    $('result').className = 'error-text';
    notify(error.message);
  }
};

const resume = new URLSearchParams(location.search).get('document');
if (resume) {
  fetch(appUrl('/api/documents?id=' + encodeURIComponent(resume)))
    .then(async r => { const data = await r.json(); if (!r.ok) throw new Error(data.message); return data; })
    .then(data => { docs = data.items.map(item => ({...item, selected:true})); $('workspace-flow').hidden = false; $('recent-documents').hidden = true; render(); $('review').scrollIntoView(); })
    .catch(error => notify(error.message));
}
