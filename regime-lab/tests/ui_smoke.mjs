// Node standard-library DOM-contract test against the running local app.
// This exercises rendering paths and API shapes, not visual browser layout.
import fs from 'node:fs/promises';
import vm from 'node:vm';
import assert from 'node:assert/strict';

const root = new URL('../', import.meta.url);
const html = await fs.readFile(new URL('web/index.html', root), 'utf8');
const source = await fs.readFile(new URL('web/app.js', root), 'utf8');
const elements = new Map();
const graphics = new Proxy({}, {get: (target,key) => target[key] ?? (()=>{}), set: (t,k,v)=>(t[k]=v,true)});
function element(id='',dataset={}) {
  return {id,dataset,innerHTML:'',textContent:'',value:'0',hidden:false,disabled:false,
    clientWidth:650,clientHeight:235,classList:{toggle(){}},events:{},
    addEventListener(name,fn){this.events[name]=fn;},getContext(){return graphics;},scrollIntoView(){}};
}
for (const match of html.matchAll(/\bid="([^"]+)"/g)) elements.set(match[1],element(match[1]));
const assets=['japan225','natgas'].map(asset=>element('',{asset}));
const views=['live','research','history'].map(view=>element('',{view}));
const document={hidden:false,addEventListener(){},
  getElementById(id){assert(elements.has(id),'Missing HTML id: '+id);return elements.get(id);},
  querySelectorAll(selector){
    if(selector==='[data-asset]')return assets;
    if(selector==='[data-view]')return views;
    if(selector==='.view')return ['live','research','history'].map(x=>elements.get('view-'+x));
    throw new Error('Unrecognized DOM query: '+selector);
  }};
const base='http://127.0.0.1:8766';
const context=vm.createContext({document,window:{devicePixelRatio:1,addEventListener(){}},
  console,setTimeout(){},fetch:(url,options={})=>fetch(base+url,{...options,headers:{...options.headers,Origin:base}})});
try {
  await new vm.Script(source).runInContext(context);
  assert.equal(elements.get('global-error').textContent,'');
  for(const item of assets){
    await item.events.click();
    for(const tab of views)tab.events.click();
    assert.match(elements.get('metric-rows').innerHTML,/Market baseline/);
    assert.match(elements.get('audit-discussion').innerHTML,/supervisor/);
    assert.match(elements.get('history-rows').innerHTML,/Response #/);
  }
  await elements.get('history-rows').events.click({target:{closest(){return {dataset:{history:'1'}};}}});
  assert.equal(elements.get('history-detail').hidden,false);
  await new vm.Script("report={results:{natgas:{status:'insufficient_data',eligible:4,needed:64}}}; renderResearch();").runInContext(context);
  assert.equal(elements.get('research-content').hidden,true);
  assert.match(elements.get('research-empty').textContent,/insufficient_data/);
  await elements.get('collect').events.click();
  assert.equal(elements.get('collect').textContent,'Resume collection');
  assert.equal(elements.get('global-error').textContent,'');
  console.log('PASS: both assets, three tabs, audit replay, archive detail, insufficient data, pause control; no render errors');
} finally {
  await fetch(base+'/api/heartbeat',{method:'POST',headers:{Origin:base,'Content-Type':'application/json'},body:JSON.stringify({active:false})});
}
