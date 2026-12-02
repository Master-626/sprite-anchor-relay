const $ = id => document.getElementById(id), show = (id,s) => $(id).textContent=s;
const setMessage=(s,bad=false)=>{show('msg',s);$('msg').classList.toggle('error',bad)};
const option=(value,label=value)=>new Option(label,String(value));
const num=i=>String(i).padStart(2,'0'), point=v=>v?v.join(', '):'—';
let pair=null,report=null,bitmap=null,overrides={},requested='',stamp=0,chosen=-1,step=0,previous=null,playing=false,raf=0,clock=0,label='';
const all=()=>({name:'All source frames',direction:'source order',sequence:report.frames.map(f=>f.index)});
const state=()=>report.tags[chosen]||all();
const frame=()=>report.frames[state().sequence[step]];
function stop(){playing=false;cancelAnimationFrame(raf);show('play','Play state')}
function invalidate(){stamp++;stop();report=null;$('approve').checked=false;$('approve').disabled=true;$('export').disabled=true;return stamp}
const b64=buffer=>{const a=new Uint8Array(buffer);let pieces='';for(let i=0;i<a.length;i+=24576)pieces+=String.fromCharCode(...a.subarray(i,i+24576));return btoa(pieces)};
async function api(path,body){const r=await fetch('/api/'+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});const t=await r.text();let obj;try{obj=JSON.parse(t)}catch{throw Error(t||r.statusText)}if(!r.ok)throw Error(obj.error||r.statusText);return obj}
const payload=()=>({...pair,slice:requested,overrides:{...overrides}});
function save(zip){const a=document.createElement('a');const url=URL.createObjectURL(new Blob([Uint8Array.from(atob(zip.data),c=>c.charCodeAt(0))],{type:'application/zip'}));a.href=url;a.download=zip.filename;document.body.append(a);a.click();a.remove();requestAnimationFrame(()=>URL.revokeObjectURL(url))}
async function plan(reviewed=null){
 const token=invalidate();setMessage('Reviewing original inputs…');
 try{const r=reviewed||await api('plan',payload());if(token!==stamp)return;report=r;requested=r.slice_name||'';chosen=Math.min(chosen,r.tags.length-1);step=Math.min(step,state().sequence.length-1);$('workspace').hidden=false;
 $('slice').replaceChildren(option('','Choose a named slice…'),...r.available_slices.map(s=>option(s)));$('slice').value=requested;
 $('tag').replaceChildren(...r.tags.map((t,i)=>option(i,t.name+' / '+t.direction)),option(-1,'All source frames'));$('tag').value=String(chosen);
 show('asset',label);show('sheetSize',r.source.sheet_size.join(' × ')+' px   /   '+r.frames.length+' source frames');show('reviewState',r.ready?'REVIEW OPEN':'ACTION REQUIRED');show('digest', 'Review '+r.review_id.slice(0,16));
 $('approve').disabled=!r.ready;$('export').disabled=true;setMessage(r.ready?'':r.blockers.join(' '),!r.ready);ledger();strip();display();
 }catch(e){if(token!==stamp)return;$('workspace').hidden=true;$('import').hidden=false;setMessage('Cannot review this pair: '+e.message,true)}
}
async function openPair(demo){
 pair=null;previous=null;chosen=0;step=0;bitmap?.close();bitmap=null;const token=invalidate();$('workspace').hidden=true;setMessage('Reading the original source pair…');
 try{let json,png;
 if(demo){const base='/examples/lantern-courier/courier.';[json,png]=await Promise.all(['json','png'].map(async ext=>{const r=await fetch(base+ext);if(!r.ok)throw Error('Demo '+ext+' is unavailable');return r.arrayBuffer()}));label='Lantern Courier';}
 else{const j=$('jsonFile').files[0],p=$('pngFile').files[0];if(!j||!p)throw Error('Select both the JSON and the atlas PNG.');if(j.size>1048576||p.size>8388608)throw Error('Use JSON ≤1 MiB and PNG ≤8 MiB.');[json,png]=await Promise.all([j.arrayBuffer(),p.arrayBuffer()]);label=j.name+' + '+p.name}
 if(token!==stamp)return;
 // Only the bounded engine-verified atlas is decoded for display, never before its review.
 pair={sheet_b64:b64(json),atlas:b64(png)};requested=demo?'foot':'';overrides={};
 const input=pair;const reviewed=await api('plan',payload());if(token!==stamp||pair!==input)return;
 const image=await createImageBitmap(new Blob([png],{type:'image/png'}));if(token!==stamp){image.close();return}
 bitmap=image;requested=reviewed.slice_name||'';$('import').hidden=true;await plan(reviewed)
 }catch(e){if(token!==stamp)return;$('workspace').hidden=true;$('import').hidden=false;setMessage('Cannot open pair: '+e.message,true)}
}
function ledger(){const r=report;const rows=r.frames.map(f=>{const tr=document.createElement('tr'),td=document.createElement('td'),btn=document.createElement('button');btn.textContent='#'+num(f.index)+' '+f.name;btn.onclick=()=>inspect(f.index);td.append(btn);tr.append(td);
 for(const value of [f.duration_ms+' ms',point(f.trim.slice(0,2))+' · '+f.trim.slice(2).join('×'),point(f.anchor),f.anchor_kind+(f.from_key!=null?' @ '+f.from_key:''),point(f.paste)]){const cell=document.createElement('td');cell.textContent=value;tr.append(cell)}return tr});$('rows').replaceChildren(...rows);$('overrideFrame').replaceChildren(...r.frames.map(f=>option(f.index,'#'+num(f.index)+' '+f.name)))}
function syncOverride(){if(!report)return;const f=report.frames[Number($('overrideFrame').value)];$('ox').value=f.anchor?.[0]??'';$('oy').value=f.anchor?.[1]??'';$('clearOverride').disabled=!Object.hasOwn(overrides,String(f.index))}
function inspect(index){stop();let at=state().sequence.indexOf(index);if(at<0){chosen=-1;$('tag').value='-1';strip();at=index}setStep(at)}
function strip(){const t=state();$('scrub').max=t.sequence.length-1;$('strip').replaceChildren(...t.sequence.map((ix,i)=>{const f=report.frames[ix],b=document.createElement('button'),c=document.createElement('canvas'),s=document.createElement('span');c.width=c.height=52;const g=c.getContext('2d');g.imageSmoothingEnabled=false;const [x,y,w,h]=f.atlas,z=Math.min(46/w,46/h);g.drawImage(bitmap,x,y,w,h,(52-w*z)/2,(52-h*z)/2,w*z,h*z);b.className='thumb';b.dataset.index=String(ix);b.setAttribute('aria-label','Inspect frame '+ix+', '+f.duration_ms+' milliseconds');s.textContent='#'+num(ix)+' / '+f.duration_ms+' ms';b.append(c,s);b.onclick=()=>{stop();setStep(i)};return b}))}
function board(id,f,baked){const c=$(id),b=c.getBoundingClientRect(),W=Math.max(100,Math.floor(b.width)),H=Math.max(100,Math.floor(b.height)),d=Math.min(2,devicePixelRatio||1);if(c.width!==Math.round(W*d)||c.height!==Math.round(H*d)){c.width=Math.round(W*d);c.height=Math.round(H*d)}const g=c.getContext('2d');g.setTransform(d,0,0,d,0,0);g.imageSmoothingEnabled=false;
 const colors=baked?['#c5cdb7','#cdd4bf']:['#dadacb','#e0dfd1'];g.fillStyle=colors[0];g.fillRect(0,0,W,H);const tile=13;g.fillStyle=colors[1];for(let y=0;y<H;y+=tile)for(let x=((y/tile)%2)*tile;x<W;x+=tile*2)g.fillRect(x,y,tile,tile);
 const size=baked?report.canvas:f.source_size;if(!size){g.fillStyle='#343b30';g.font='bold 13px monospace';g.textAlign='center';g.fillText('Resolve missing anchors',W/2,H/2);return}
 const max=(axis)=>Math.max(...report.frames.map(fr=>fr.source_size[axis]),report.canvas?.[axis]||0);
 const zoom=Math.min((W-18)/max(0),(H-22)/max(1)),z=zoom>=1?Math.floor(zoom):zoom,dx=Math.round((W-size[0]*z)/2),dy=Math.round((H-size[1]*z)/2);
 g.fillStyle=baked?'#e1e7ce':'#f2eddb';g.fillRect(dx,dy,size[0]*z,size[1]*z);g.strokeStyle='#92977f';g.lineWidth=1;g.strokeRect(dx+.5,dy+.5,size[0]*z,size[1]*z);
 function draw(fr,a){const pos=baked?fr.paste:fr.trim;if(!pos)return;const [x,y,w,h]=fr.atlas;g.globalAlpha=a;g.drawImage(bitmap,x,y,w,h,dx+pos[0]*z,dy+pos[1]*z,w*z,h*z);g.globalAlpha=1}
 if($('ghost').checked&&previous!=null&&previous!==f.index)draw(report.frames[previous],.27);draw(f,1);
 if($('paths').checked)line(g,tracePoints(baked),p=>[dx+(p[0]+.5)*z,dy+(p[1]+.5)*z],baked?report.origin:f.anchor,1.5);
 if(!$('guides').checked)return;
 function cross(pt,ref){if(!pt)return;const x=dx+(pt[0]+.5)*z,y=dy+(pt[1]+.5)*z;g.strokeStyle=ref?'#ae563e':'#176b4c';g.lineWidth=ref?1.5:1;g.setLineDash(ref?[3,4]:[]);g.beginPath();if(ref){g.moveTo(dx,y);g.lineTo(dx+size[0]*z,y);g.moveTo(x,dy);g.lineTo(x,dy+size[1]*z)}else{g.moveTo(x-9,y);g.lineTo(x+9,y);g.moveTo(x,y-9);g.lineTo(x,y+9)}g.stroke();g.setLineDash([]);if(!ref){g.strokeRect(x-3.5,y-3.5,7,7)}}
 cross(baked?report.origin:report.frames[0].anchor,true);cross(baked?report.origin:f.anchor,false)
}
function display(){if(!report)return;const t=state(),f=frame();board('raw',f,false);board('fixed',f,true);traceCard('raw',f,false);traceCard('fixed',f,true);show('ordinal','Frame #'+num(f.index)+' · '+f.name);show('dwell',f.duration_ms+' ms hold');show('coords','Source anchor ('+point(f.anchor)+')');show('anchorInfo',f.anchor_kind==='slice'?'Slice key '+f.from_key+' supplies this pose.':f.anchor_kind==='override'?'An explicit coordinate supplies this pose.':'No active pivot. Review an override below.');show('rawFoot','TRIM '+point(f.trim.slice(0,2))+'   /   SOURCE '+f.source_size.join('×'));show('fixedFoot',report.ready?'PASTE '+point(f.paste)+'   /   ORIGIN '+point(report.origin):'BLOCKED / NO BAKE');show('timelineLabel',t.name+' · '+t.direction+'  /  '+(step+1)+' of '+t.sequence.length);$('scrub').value=step;
 [...$('strip').children].forEach((b,i)=>b.setAttribute('aria-pressed',i===step?'true':'false'));$('overrideFrame').value=String(f.index);syncOverride()}
function setStep(i){if(!report)return;previous=frame().index;const n=state().sequence.length;step=((i%n)+n)%n;display()}
function playTick(now){if(!playing||!report)return;let span=now-clock;while(span>=frame().duration_ms){const dt=frame().duration_ms;clock+=dt;span-=dt;setStep(step+Number($('direction').value));if(span>2000){clock=now;break}}raf=requestAnimationFrame(playTick)}
$('play').onclick=()=>{if(!report||$('still').checked)return;if(playing)return stop();playing=true;clock=performance.now();show('play','Pause state');raf=requestAnimationFrame(playTick)};
$('next').onclick=()=>{stop();setStep(step+1)};$('prev').onclick=()=>{stop();setStep(step-1)};$('scrub').oninput=()=>{stop();setStep(Number($('scrub').value))};
$('tag').onchange=()=>{if(!report)return;stop();previous=frame().index;chosen=Number($('tag').value);step=0;strip();display()};
$('slice').onchange=()=>{requested=$('slice').value;overrides={};previous=null;plan()};for(const id of ['ghost','guides','paths'])$(id).onchange=display;
$('overrideFrame').onchange=()=>inspect(Number($('overrideFrame').value));
function edit(remove){if(!report)return;show('mappingState','');const i=String($('overrideFrame').value);if(remove)delete overrides[i];else{const x=$('ox').valueAsNumber,y=$('oy').valueAsNumber,[w,h]=report.frames[+i].source_size;if(!Number.isInteger(x)||!Number.isInteger(y)||x<0||x>w||y<0||y>h){show('mappingState','Enter integer source coordinates within 0…'+w+' and 0…'+h+'.');$('ox').focus();return}overrides[i]=[x,y]}plan()}
$('setOverride').onclick=()=>edit(false);$('clearOverride').onclick=()=>edit(true);
function disapprove(){$('approve').checked=false;$('export').disabled=true;if(report)show('reviewState',report.ready?'REVIEW OPEN':'ACTION REQUIRED')}
for(const id of ['ox','oy'])$(id).oninput=disapprove;
$('approve').onchange=()=>{$('export').disabled=!($('approve').checked&&report?.ready);show('reviewState',$('export').disabled?'REVIEW OPEN':'MAPPING APPROVED')};
$('export').onclick=async()=>{if(!report?.ready||!$('approve').checked)return;const token=stamp;$('export').disabled=true;try{const zip=await api('export',{...payload(),review:report});if(token!==stamp||!$('approve').checked)return;save(zip);setMessage('Reviewed Godot project downloaded. Extract the ZIP and open project.godot.')}catch(e){setMessage('Export refused: '+e.message,true)}finally{if(token===stamp)$('export').disabled=!$('approve').checked}};
$('restore').onclick=async()=>{const f=$('recoverFile').files[0];$('restore').disabled=true;try{if(!f||f.size>16777216)throw Error('Select a complete project ZIP (up to 16 MiB).');const zip=await api('restore',{project:b64(await f.arrayBuffer())});save(zip);show('restoreStatus','Verified and downloaded recovered-sources.zip.');$('restoreStatus').classList.remove('error')}catch(e){show('restoreStatus','Recovery refused: '+e.message);$('restoreStatus').classList.add('error')}finally{$('restore').disabled=false}};
$('mappingGo').onclick=()=>{$('mapping').open=true;$('mapping').scrollIntoView({block:'start'})};
$('sourceToggle').onclick=()=>{$('import').hidden=!$('import').hidden};$('closeSource').onclick=()=>{$('import').hidden=true};$('demo').onclick=()=>openPair(true);$('load').onclick=()=>openPair(false);
for(const id of ['jsonFile','pngFile'])$(id).onchange=()=>{invalidate();$('workspace').hidden=true;setMessage('Source files changed. Load the pair to start a new review.')};
for(const id of ['ox','oy','overrideFrame'])document.getElementById(id).addEventListener('focus',stop);document.addEventListener('visibilitychange',()=>{if(document.hidden)stop()});new ResizeObserver(()=>{if(report){board('raw',frame(),false);board('fixed',frame(),true)}}).observe($('raw'));function tracePoints(baked){return state().sequence.map(i=>baked?(report.frames[i].paste?report.origin:null):report.frames[i].anchor)}
function line(g,pts,toXY,active,scale){let last=false;g.save();g.strokeStyle='#326681';g.lineWidth=scale;g.setLineDash([]);g.beginPath();for(const pt of pts){if(!pt){last=false;continue}const [x,y]=toXY(pt);if(last)g.lineTo(x,y);else g.moveTo(x,y);last=true}g.stroke();for(const pt of pts){if(!pt)continue;const [x,y]=toXY(pt);g.beginPath();g.arc(x,y,scale+1,0,2*Math.PI);g.fillStyle='#326681';g.fill()}if(active){const [x,y]=toXY(active);g.beginPath();g.arc(x,y,scale+3,0,2*Math.PI);g.strokeStyle='#137048';g.stroke()}g.restore()}
function traceCard(id,f,baked){
 const pts=tracePoints(baked),raw=tracePoints(false).filter(Boolean),t=state(),cur=baked?(f.paste?report.origin:null):f.anchor,refId=previous??t.sequence[(step-1+t.sequence.length)%t.sequence.length],old=baked?(report.frames[refId]?.paste?report.origin:null):report.frames[refId]?.anchor;
 const xys=raw.length?raw:[[0,0]],xs=xys.map(p=>p[0]),ys=xys.map(p=>p[1]),x0=Math.min(...xs),x1=Math.max(...xs),y0=Math.min(...ys),y1=Math.max(...ys);
 const c=$(id+'Track'),g=c.getContext('2d'),W=c.width,H=c.height;g.clearRect(0,0,W,H);g.strokeStyle='#c9ceba';g.lineWidth=1;for(let x=6;x<W;x+=12){g.beginPath();g.moveTo(x,0);g.lineTo(x,H);g.stroke()}for(let y=0;y<H;y+=12){g.beginPath();g.moveTo(0,y);g.lineTo(W,y);g.stroke()}
 const factor=Math.min(20,(W-22)/Math.max(1,x1-x0),(H-14)/Math.max(1,y1-y0)),cx=baked?report.origin?.[0]:(x0+x1)/2,cy=baked?report.origin?.[1]:(y0+y1)/2;
 if($('paths').checked)line(g,pts,p=>[W/2+(p[0]-cx)*factor,H/2+(p[1]-cy)*factor],cur,2);
 const delta=cur&&old?[cur[0]-old[0],cur[1]-old[1]]:null;
 show(id+'Delta',delta?'Δ from #'+num(refId)+': '+delta.join(', ')+' px':'Δ pending coordinates');
 const coords=pts.map(p=>p?p.join(','):'?').join(' → ');c.setAttribute('aria-label',id+' ordered anchor coordinates: '+coords);c.dataset.points=JSON.stringify(pts);
}
const reduced=matchMedia('(prefers-reduced-motion: reduce)');
function motion(still){$('still').checked=still;stop();$('play').disabled=still;show('motionNote',still?'Static: arrow buttons and scrub remain available.':'')}
$('still').onchange=()=>motion($('still').checked);reduced.addEventListener('change',e=>motion(e.matches));motion(reduced.matches);

openPair(true);
