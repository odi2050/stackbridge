/* Integration smoke test for the visual flow, RAG and concurrent editor. */
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
(async()=>{
  const browser=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM_EXECUTABLE_PATH||undefined,args:['--no-sandbox']});
  const errors=[];
  const contextA=await browser.newContext({viewport:{width:1440,height:1000}});
  const contextB=await browser.newContext({viewport:{width:1440,height:1000}});
  const a=await contextA.newPage(),b=await contextB.newPage();
  for(const p of [a,b])p.on('pageerror',e=>errors.push(e.message));
  const host='http://127.0.0.1:15050';
  async function login(p,user){
    await p.goto(host+'/auth/login');
    await p.locator('#username').fill(user);
    await p.locator('#password').fill('test-browser-password-123');
    await p.getByRole('button',{name:'Se connecter',exact:true}).click();
    await p.waitForURL(host+'/');
  }
  try{
    await login(a,'alice');await login(b,'bob');
    await a.evaluate(() => navigator.serviceWorker.ready);
    await a.reload();
    await a.waitForFunction(() => !!navigator.serviceWorker.controller);
    const manifest=await a.evaluate(async()=> {
      const response=await fetch(document.querySelector('link[rel="manifest"]').href);
      return response.json();
    });
    assert.equal(manifest.display,'standalone');
    assert.equal(manifest.scope,'/');
    assert.equal(await a.evaluate(async()=> (await caches.keys()).length),0);
    await contextA.setOffline(true);
    try {
      const offline=await a.goto(host+'/');
      assert.equal(offline.status(),503);
      await a.getByRole('heading',{name:'Serveur indisponible'}).waitFor();
    } finally { await contextA.setOffline(false); }
    await a.goto(host+'/');
    assert.equal(await a.evaluate(async()=> (await caches.keys()).length),0);
    console.log('PWA manifest, worker, offline message and zero Cache Storage OK');

    await a.waitForFunction(() => Array.from(document.querySelector('#book').options).some(option => option.value === '5'));
    await a.locator('#files').setInputFiles({name:'routeur.txt',mimeType:'text/plain',buffer:Buffer.from('contenu importé')});
    assert.equal(await a.locator('#import-options details').getAttribute('open'),null);
    await a.getByRole('button',{name:'Préparer les documents'}).click();
    await a.getByRole('heading',{name:'Vérifier les documents'}).waitFor();
    await a.getByRole('button',{name:'Aperçu',exact:true}).click();
    await a.locator('#preview').getByText('contenu importé').waitFor();
    await a.getByRole('dialog').getByRole('button',{name:'Fermer',exact:true}).click();
    await a.locator('#book').selectOption('5');
    await a.getByRole('button',{name:'Publier les pages sélectionnées'}).click();
    await a.getByText('1 page(s) publiée(s) dans BookStack.').waitFor();
    await a.goto(host+'/flow/builder/');
    await a.locator('#workflow-name').fill('Contrôle visuel');
    await a.locator('#add-node').click();
    await a.locator('#node-label').fill('Contrôle technique');
    assert.equal(await a.locator('.graph-node').count(),3);
    await a.getByRole('button',{name:'Enregistrer',exact:true}).click();
    await a.waitForURL(host+'/flow/');
    await a.locator('select[name=workflow]').selectOption({label:'Contrôle visuel'});
    await a.locator('select[name=document]').selectOption({label:'Procédure VLAN'});
    await a.getByRole('button',{name:'Démarrer',exact:true}).click();
    await a.getByRole('button',{name:'Valider et continuer'}).click();
    await a.getByText('Terminé',{exact:true}).waitFor();
    console.log('Visual workflow UI OK');
    await a.goto(host+'/intelligence/rag/');
    for(const checkbox of await a.locator('input[form=rag-question]').all())await checkbox.check();
    await a.getByRole('button',{name:/Indexer les documents cochés/}).click();
    await a.getByText('2/2 documents indexés.').waitFor();
    for(const checkbox of await a.locator('input[form=rag-question]').all())await checkbox.check();
    await a.locator('#rag-query').fill('VLAN 42');
    await a.getByRole('button',{name:'Interroger les documents cochés'}).click();
    await a.waitForURL(/\/intelligence\/rag\/\d+\//);
    await a.getByText('Sources transmises au modèle').waitFor();
    assert.equal(await a.locator('.module-stack article').count(),2);
    console.log('Multi-document RAG UI with local fixture OK');
    await a.goto(host+'/collaboration/');
    await a.locator('tr').filter({hasText:'Procédure VLAN'}).getByRole('link',{name:'Ouvrir la discussion'}).click();
    await a.locator('#recipient').fill('bob');
    await a.locator('input[name=can_edit]').check();
    await a.getByRole('button',{name:'Partager',exact:true}).click();
    await a.getByRole('button',{name:'Créer le brouillon'}).click();
    await a.waitForURL(/\/editor\//);
    await b.goto(a.url());
    await Promise.all([a,b].map(p=>p.waitForFunction(()=>document.querySelector('#draft-status')?.textContent.includes('Synchronisé'))));
    const base=await a.locator('#draft-text').inputValue(),expected=base.replace('alpha','ALPHA').replace('gamma','GAMMA');
    assert(base.includes('alpha beta gamma'));
    await Promise.all([a.locator('#draft-text').fill(base.replace('alpha','ALPHA')),b.locator('#draft-text').fill(base.replace('gamma','GAMMA'))]);
    await Promise.all([a,b].map(p=>p.waitForFunction(t=>document.querySelector('#draft-text').value===t,expected,{timeout:15000})));
    console.log('Two browser contexts merged independent edits');
    await Promise.all([a.locator('#draft-text').fill(expected.replace('beta','BETA-A')),b.locator('#draft-text').fill(expected.replace('beta','BETA-B'))]);
    await Promise.any([a,b].map(p=>p.locator('#conflict-panel').waitFor({state:'visible',timeout:15000})));
    const conflicted=await a.locator('#conflict-panel').isVisible()?a:b;
    assert((await conflicted.locator('#draft-text').inputValue()).includes(conflicted===a?'BETA-A':'BETA-B'));
    console.log('Overlapping changes detected; local text preserved');
    assert.deepEqual(errors,[]);
  }finally{await browser.close();}
})().catch(error=>{console.error(error);process.exit(1);});
