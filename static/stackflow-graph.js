(() => {
  const initial = document.getElementById('initial-graph');
  if (!initial) return;
  const $ = id => document.getElementById(id);
  const names = {start:'Départ',end:'Fin',manual:'Validation humaine',summary:'Résumé IA',keywords:'Mots-clés IA',question:'Question IA',condition:'Condition automatique',decision:'Décision humaine'};
  const glyphs = {start:'▶',end:'■',manual:'✓',summary:'✦',keywords:'#',question:'?',condition:'◇',decision:'◇'};
  const defaults = JSON.parse(initial.textContent);
  const nodes = (defaults.nodes || []).filter(n => n && typeof n.id === 'string' && Object.hasOwn(names,n.type)).map(n => ({
    id:n.id,type:n.type,label:String(n.label||names[n.type]).slice(0,150),
    x:Math.max(0,Math.min(2600,Math.round(Number(n.x)||0))),y:Math.max(0,Math.min(1500,Math.round(Number(n.y)||0))),
    prompt:String(n.prompt||'').slice(0,500),source:n.source==='last_ai'?'last_ai':'document'
  }));
  let edges = (defaults.edges || []).filter(e => e && nodes.some(n=>n.id===e.source) && nodes.some(n=>n.id===e.target) && ['next','yes','no'].includes(e.port));
  const graph = {nodes,edges};
  let selected = nodes.find(n=>n.type==='start')?.id || nodes[0]?.id, connect = null, serial = 0;
  const ns = 'http://www.w3.org/2000/svg';
  const ports = n => ['condition','decision'].includes(n.type) ? ['yes','no'] : n.type==='end' ? [] : ['next'];
  const nodeById = id => nodes.find(n=>n.id===id);
  const portName = p => ({yes:'Oui',no:'Non',next:'Suite'}[p]);
  const status = text => {$('graph-status').textContent=text;};
  function serialize() { graph.edges=edges; $('graph-data').value=JSON.stringify(graph); }
  function setEdge(source,port,target) {
    if(target===source || nodeById(target)?.type==='start'){status('Choisissez un bloc cible différent du départ.');return;}
    edges=edges.filter(e=>!(e.source===source&&e.port===port));
    if(target) edges.push({source,port,target});
    connect=null; serialize(); render();
  }
  function choose(id) {
    if(connect){const c=connect;setEdge(c.source,c.port,id);return;}
    selected=id; render();
  }
  function svg(tag, attrs, value) {
    const element=document.createElementNS(ns,tag);
    Object.entries(attrs).forEach(([k,v])=>element.setAttribute(k,String(v)));
    if(value)element.textContent=value;
    return element;
  }
  function draw() {
    const root=$('graph-lines');root.replaceChildren();
    const defs=svg('defs',{});
    for(const [id,color] of [['next','#94a3b8'],['yes','#16a34a'],['no','#dc2626']]){
      const marker=svg('marker',{id:'head-'+id,viewBox:'0 0 10 10',refX:9,refY:5,markerWidth:6,markerHeight:6,orient:'auto-start-reverse'});
      marker.append(svg('path',{d:'M0 0L10 5L0 10Z',fill:color}));defs.append(marker);
    }
    root.append(defs);
    for(const e of edges){
      const a=nodeById(e.source),b=nodeById(e.target);if(!a||!b)continue;
      const x=a.x+184,y=a.y+(e.port==='yes'?43:e.port==='no'?67:55),tx=b.x,ty=b.y+55;
      const delta=Math.max(55,Math.abs(tx-x)*.47);
      const color=e.port==='yes'?'#16a34a':e.port==='no'?'#dc2626':'#94a3b8';
      const path=svg('path',{d:`M${x} ${y} C${x+delta} ${y}, ${tx-delta} ${ty}, ${tx} ${ty}`,fill:'none',stroke:color,'stroke-width':2.5,'marker-end':'url(#head-'+e.port+')'});
      root.append(path);
      if(e.port!=='next')root.append(svg('text',{x:(x+tx)/2,y:(y+ty)/2-8,fill:color,'font-size':12,'font-weight':700,'text-anchor':'middle'},portName(e.port)));
    }
  }
  function renderNodes() {
    const root=$('graph-nodes');root.replaceChildren();
    for(const n of nodes){
      const div=document.createElement('button');div.type='button';div.className='graph-node '+n.type+(n.id===selected?' selected':'');div.style.left=n.x+'px';div.style.top=n.y+'px';
      div.setAttribute('aria-label',n.label+' — '+names[n.type]);div.setAttribute('aria-pressed',String(n.id===selected));
      const kind=document.createElement('span');kind.className='graph-node-kind';kind.textContent=glyphs[n.type]+' '+names[n.type];
      const label=document.createElement('strong');label.textContent=n.label;div.append(kind,label);
      let drag=null,moved=false;
      div.addEventListener('pointerdown',e=>{if(e.button!==0||connect)return;drag={x:e.clientX,y:e.clientY,nx:n.x,ny:n.y};moved=false;div.setPointerCapture(e.pointerId);});
      div.addEventListener('pointermove',e=>{if(!drag)return;const dx=e.clientX-drag.x,dy=e.clientY-drag.y;if(Math.abs(dx)+Math.abs(dy)>4)moved=true;if(!moved)return;n.x=Math.max(0,Math.min(2600,Math.round(drag.nx+dx)));n.y=Math.max(0,Math.min(1500,Math.round(drag.ny+dy)));div.style.left=n.x+'px';div.style.top=n.y+'px';draw();});
      div.addEventListener('pointerup',()=>{drag=null;if(moved){selected=n.id;serialize();inspect();}});
      div.addEventListener('pointercancel',()=>{drag=null;serialize();});
      div.addEventListener('click',()=>{if(moved){moved=false;render();return;}choose(n.id);});
      div.addEventListener('keydown',e=>{const delta={ArrowLeft:[-20,0],ArrowRight:[20,0],ArrowUp:[0,-20],ArrowDown:[0,20]}[e.key];if(!delta)return;e.preventDefault();n.x=Math.max(0,Math.min(2600,n.x+delta[0]));n.y=Math.max(0,Math.min(1500,n.y+delta[1]));div.style.left=n.x+'px';div.style.top=n.y+'px';serialize();draw();});
      root.append(div);
    }
    draw();
  }
  function inspect(){
    const n=nodeById(selected);if(!n)return;
    $('graph-type').textContent=names[n.type];$('node-label').value=n.label;
    $('prompt-fields').hidden=!['question','condition'].includes(n.type);
    $('prompt-label').textContent=n.type==='condition'?'Texte à rechercher (ignorer la casse)':'Question pour le modèle';
    $('node-prompt').value=n.prompt;$('source-fields').hidden=n.type!=='condition';$('node-source').value=n.source;
    $('remove-node').disabled=n.type==='start';
    const panel=$('graph-ports');panel.replaceChildren();
    for(const p of ports(n)){
      const wrap=document.createElement('div');wrap.className='graph-port';
      const label=document.createElement('label');label.textContent='Sortie : '+portName(p);
      const select=document.createElement('select');select.setAttribute('aria-label','Cible de '+portName(p));const blank=document.createElement('option');blank.value='';blank.textContent='Non connectée';select.append(blank);
      for(const other of nodes.filter(v=>v.id!==n.id&&v.type!=='start')){const option=document.createElement('option');option.value=other.id;option.textContent=other.label;select.append(option);}
      select.value=edges.find(e=>e.source===n.id&&e.port===p)?.target||'';
      select.addEventListener('change',()=>setEdge(n.id,p,select.value));
      const btn=document.createElement('button');btn.type='button';btn.className='secondary';btn.textContent='Relier sur le graphe';
      btn.addEventListener('click',()=>{connect={source:n.id,port:p};status('Cliquez sur le bloc cible pour la sortie '+portName(p)+'. Échap pour annuler.');});
      wrap.append(label,select,btn);panel.append(wrap);
    }
  }
  function render(){renderNodes();inspect();serialize();}
  $('node-label').addEventListener('input',e=>{const n=nodeById(selected);if(n){n.label=e.target.value;renderNodes();serialize();}});
  $('node-prompt').addEventListener('input',e=>{const n=nodeById(selected);if(n){n.prompt=e.target.value;serialize();}});
  $('node-source').addEventListener('change',e=>{const n=nodeById(selected);if(n){n.source=e.target.value;serialize();}});
  $('add-node').addEventListener('click',()=>{
    if(nodes.length>=25){status('25 blocs maximum.');return;}
    const type=$('add-kind').value,old=nodeById(selected),id='n-'+Date.now().toString(36)+'-'+serial++;
    const node={id,type,label:names[type],prompt:'',source:'document',x:Math.min(2600,(old?.x||30)+220),y:Math.min(1500,(old?.y||90)+140)};
    nodes.push(node);
    const outgoing=old&&ports(old).length===1?edges.find(e=>e.source===old.id&&e.port==='next'):null;
    if(outgoing&&ports(node).length===1){
      edges=edges.filter(e=>e!==outgoing);edges.push({source:old.id,target:id,port:'next'},{source:id,target:outgoing.target,port:'next'});
    }
    selected=id;render();$('graph-viewport').scrollTo({left:Math.max(0,node.x-150),top:Math.max(0,node.y-120)});status('Bloc ajouté. Connectez ses sorties avant d’enregistrer.');
  });
  $('remove-node').addEventListener('click',()=>{const n=nodeById(selected);if(!n||n.type==='start')return;nodes.splice(nodes.indexOf(n),1);edges=edges.filter(e=>e.source!==n.id&&e.target!==n.id);selected=nodes[0]?.id;render();});
  document.addEventListener('keydown',e=>{if(e.key==='Escape'){connect=null;status('Connexion annulée.');}});
  $('graph-form').addEventListener('submit',()=>serialize());
  render();
})();
