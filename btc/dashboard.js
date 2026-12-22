// Render provider-labelled data without conflating BTC dollars and contract cents.
const el = id => document.getElementById(id);
let samples = [], busy = false, failure = '';
const dollars = x => x == null ? 'Unavailable' : Number(x).toLocaleString('en-US', {style:'currency',currency:'USD'});
const cents = x => x == null ? 'Unavailable' : (100*Number(x)).toFixed(1)+'¢';
const stamp = x => x ? new Date(x).toISOString() : 'Unknown';
function render(){
 const row = samples.at(-1), start = Math.floor(Date.now()/900000)*900;
 const current = row?.market_slug === 'btc-updown-15m-'+start;
 const data = current ? row?.details : null;
 el('btc').textContent=current?dollars(row?.btc):'Unavailable';
 el('btc-change').textContent='Exchange spot only; not the Chainlink TWAP';
 el('up').textContent=cents(data?.books?.Up?.ask);
 el('down').textContent=cents(data?.books?.Down?.ask);
 el('target').textContent=dollars(data?.price_to_beat);
 el('market').textContent=data?.question || 'Waiting for the current market';
 el('window').textContent='Best bid: '+cents(data?.books?.Down?.bid);
 el('up-bid').textContent='Best bid: '+cents(data?.books?.Up?.bid);
 el('last').textContent='Captured UTC: '+stamp(row?.timestamp);
 const bookTimes=Object.entries(data?.books||{}).map(([s,b])=>s+' book UTC: '+(b.timestamp?stamp(Number(b.timestamp)):'unknown'));
 el('feed-errors').textContent=[failure,row?.btc_error,row?.market_error,...bookTimes].filter(Boolean).join(' | ');
 const stale=!row||Date.now()-Date.parse(row.timestamp)>20000;
 el('status').textContent=document.hidden?'Paused while hidden':failure?'Connection issue':stale?'Sample stale': 'Polling public books approximately every 5 seconds';
 el('dot').style.background=stale||failure?'#ff7f76':'#71e0a3';
 el('btc-source').textContent=row?.source_btc||'Unavailable';
 const body=el('rows');body.replaceChildren();
 for(const x of samples.slice(-60).reverse()){
  const tr=document.createElement('tr');
  const values=[stamp(x.timestamp),dollars(x.btc),dollars(x.details?.price_to_beat),cents(x.up),cents(x.down),x.market_source];
  for(const v of values){const td=document.createElement('td');td.textContent=v;tr.append(td)}body.append(tr);
 }
 draw(samples.filter(x=>x.market_slug==='btc-updown-15m-'+start&&x.details),start);
}
function draw(rows,start){
 const c=el('chart'),r=c.getBoundingClientRect(),dpr=devicePixelRatio||1;c.width=r.width*dpr;c.height=r.height*dpr;
 const ctx=c.getContext('2d');ctx.scale(dpr,dpr);ctx.font='12px system-ui';
 const w=r.width-65,h=r.height-40;
 for(let n=0;n<=100;n+=25){const y=10+h*(1-n/100);ctx.strokeStyle='#25312d';ctx.beginPath();ctx.moveTo(45,y);ctx.lineTo(w+45,y);ctx.stroke();ctx.fillStyle='#99aaa1';ctx.fillText(n+'¢',0,y+4)}
 for(const [side,color] of [['Up','#71e0a3'],['Down','#ff7f76']]){ctx.strokeStyle=color;ctx.beginPath();let previous=null;
  for(const row of rows){const value=row.details?.books?.[side]?.ask,t=Date.parse(row.timestamp);if(value==null){previous=null;continue}
   const x=45+w*(t/1000-start)/900,y=10+h*(1-value);
   if(previous==null||t-previous>20000)ctx.moveTo(x,y);else ctx.lineTo(x,y);previous=t;
  }ctx.stroke();
 }
}
async function poll(){if(busy||document.hidden)return;busy=true;try{const r=await fetch('/api/sample',{cache:'no-store'});if(!r.ok)throw Error('HTTP '+r.status);samples.push(await r.json());samples=samples.slice(-1080);failure=''}catch(e){failure=String(e)}finally{busy=false;render()}}
let pastStart=Math.floor(Date.now()/900000)*900-900;
async function loadPast(){el('past-status').textContent='Loading past markets…';try{
 const r=await fetch('/api/past?start='+pastStart);const markets=await r.json();if(!r.ok)throw Error(markets.error);
 el('past-rows').replaceChildren();for(const m of markets){const tr=document.createElement('tr');for(const v of [stamp(m.start*1000),dollars(m.price_to_beat),dollars(m.final_price),m.winner||(m.closed?'Closed; resolution unconfirmed':'Not resolved'),m.error||'']){const td=document.createElement('td');td.textContent=v;tr.append(td)}
 const td=document.createElement('td'),b=document.createElement('button');b.textContent='Load history';b.onclick=()=>loadHistory(m.start);td.append(b);tr.append(td);el('past-rows').append(tr)}el('past-status').textContent='Saved public metadata locally. Missing markets are shown explicitly.';
 }catch(e){el('past-status').textContent=String(e)}}
async function loadHistory(start){el('historical').textContent='Loading history…';try{const r=await fetch('/api/market-history?start='+start);const data=await r.json();if(!r.ok)throw Error(data.error);el('historical').textContent=JSON.stringify(data,null,2);
 const a=el('download');if(a.dataset.url)URL.revokeObjectURL(a.dataset.url);a.href=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));a.dataset.url=a.href;a.download='btc-market-'+start+'.json';a.hidden=false;
 }catch(e){el('historical').textContent=String(e)}}
el('refresh').onclick=poll;el('past-load').onclick=loadPast;el('older').onclick=()=>{pastStart-=16*900;loadPast()};
document.addEventListener('visibilitychange',()=>{render();if(!document.hidden)poll()});window.addEventListener('resize',render);
(async()=>{try{const r=await fetch('/api/history');if(r.ok)samples=await r.json()}catch{}render();poll();loadPast()})();
setInterval(poll,5000);setInterval(render,1000);
