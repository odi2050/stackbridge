(() => {
  const root=document.getElementById('collab-workspace');if(!root)return;
  const $=id=>document.getElementById(id), field=$('draft-text'), initial=JSON.parse($('draft-initial').textContent);
  const csrf=document.querySelector('meta[name=csrf-token]')?.content;
  let revision=initial.revision, base=initial.text, dirty=false, busy=false, conflict=null, debounce=null, stopped=false, canEdit=root.dataset.edit==='1';
  field.value=base;
  const status=(text,error=false)=>{$('draft-status').textContent=text;$('draft-status').classList.toggle('error',error);};
  function controls(){
    $('draft-revision').textContent='Révision '+revision;
    field.readOnly=!canEdit;
    const save=$('draft-save');if(save)save.disabled=!canEdit||busy||Boolean(conflict);
    for(const form of document.querySelectorAll('.draft-version-form')){
      form.querySelector('input[name=revision]').value=revision;
      form.querySelectorAll('button').forEach(button=>button.disabled=busy||dirty||Boolean(conflict));
    }
  }
  function showPeople(data){
    if(!Array.isArray(data))return;
    const el=$('draft-people');el.replaceChildren();for(const p of data){const span=document.createElement('span');span.className='tag';span.textContent=p.name+(p.self?' (vous)':'');el.append(span);}
  }
  function applyRemote(data){
    const from=field.selectionStart,to=field.selectionEnd;
    base=data.text;revision=data.revision;
    field.value=base;
    if(document.activeElement===field)field.setSelectionRange(Math.min(from,base.length),Math.min(to,base.length));
    dirty=false;
  }
  function showConflict(data){
    conflict={revision:data.revision,text:data.text};
    $('remote-text').value=data.text;$('conflict-panel').hidden=false;
    dirty=true;status('Conflit détecté. Votre saisie locale est conservée.',true);controls();
  }
  function schedule(){clearTimeout(debounce);debounce=setTimeout(()=>sync(true),800);}
  async function sync(save=false){
    if(busy||stopped||conflict)return;
    const saving=save&&dirty&&canEdit,sent=field.value;
    busy=true;controls();
    try{
      const payload={revision};if(saving)payload.text=sent;
      const response=await fetch(root.dataset.sync,{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json','X-CSRFToken':csrf},body:JSON.stringify(payload)});
      if(response.redirected||response.status===403||response.status===404){
        stopped=true;canEdit=false;status('Accès ou session expiré. Votre texte local reste disponible pour copie.',true);return;
      }
      const data=await response.json();
      if(response.status===409&&data.conflict){showConflict(data);return;}
      if(!response.ok||!data.success)throw new Error(data.error||'Synchronisation impossible');
      showPeople(data.people);canEdit=Boolean(data.can_edit);
      if(saving){
        if(field.value===sent){applyRemote(data);status('Enregistré et synchronisé.');}
        else if(data.text===sent){base=data.text;revision=data.revision;dirty=field.value!==base;status('Enregistrement des modifications suivantes…');}
        else {showConflict(data);return;}
      }else if(!dirty&&typeof data.text==='string'&&data.revision!==revision){applyRemote(data);status('Modifications distantes reçues.');}
      else if(dirty){status('Modifications locales en attente…');}
      else status(canEdit?'Synchronisé · sauvegarde automatique':'Synchronisé · lecture seule');
      if(!canEdit&&dirty){stopped=true;status('Accès d’édition retiré. Copiez votre texte local avant de quitter.',true);}
      if(dirty&&!stopped)schedule();
    }catch(error){status('Synchronisation interrompue : '+error.message+'. Le texte local est conservé.',true);}
    finally{busy=false;controls();}
  }
  field.addEventListener('input',()=>{dirty=field.value!==base;controls();if(!conflict&&canEdit)schedule();});
  $('draft-save')?.addEventListener('click',()=>sync(true));
  $('accept-remote').addEventListener('click',()=>{if(!conflict||!confirm('Remplacer votre saisie locale par la version reçue ?'))return;applyRemote(conflict);conflict=null;$('conflict-panel').hidden=true;status('Version serveur adoptée.');controls();sync(false);});
  $('save-merge').addEventListener('click',()=>{if(!conflict||!canEdit||!confirm('Confirmez que votre texte combine les modifications à conserver.'))return;base=conflict.text;revision=conflict.revision;dirty=field.value!==base;conflict=null;$('conflict-panel').hidden=true;controls();sync(true);});
  window.addEventListener('beforeunload',event=>{if(dirty||conflict){event.preventDefault();event.returnValue='';}});
  controls();sync(false);
  setInterval(()=>{if(!stopped&&!conflict)sync(dirty);},2500);
})();
