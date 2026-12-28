'use strict';
const el = (selector, root = document) => root.querySelector(selector);
const main = el('#main');
function esc(v) {
  return String(v ?? '').replace(/[&<>"']/g, c => ({
    '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;'
  })[c]);
}
const icon = name => `<svg aria-hidden="true"><use href="#${name}"/></svg>`;
const count = n => `<span class="count">${String(n).padStart(2,'0')}</span>`;
function workCard(v) {
  return `<article class="work">
    <a href="#work/${v.id}" title="${esc(v.title)}">
      <div class="still">${v.cover ? `<img src="${esc(v.cover)}" alt="">` : ''}<time>${esc(v.duration)}</time></div>
      <div class="name"><h2>${esc(v.name)}</h2></div>
      <div class="meta"><span>${esc(v.author)}</span><i></i><span>${esc(v.date.slice(0,4))}</span><i></i><span>${v.n} 条技巧</span></div>
    </a>
    <button class="bookmark" data-save="${v.id}" aria-label="收藏《${esc(v.short)}》" aria-pressed="${db.saved.includes(v.id)}">${icon('mark')}</button>
  </article>`;
}
function frameTile(f) {
  return `<a class="frame" href="#frame/${f.id}" title="${esc(f.name)}">
    <div class="still"><img decoding="sync" src="${esc(f.src)}" alt="${esc(f.name)}"></div>
    <div class="legend"><span>${esc(f.short)}</span><time>${esc(f.time)}</time></div>
  </a>`;
}
function renderHome() {
  const works = db.works.filter(w=>!author || w.author===author).sort((a,b)=>
    sort==='时长' ? b.length-a.length : sort==='技巧数量' ? b.n-a.n : b.date.localeCompare(a.date));
  const frames = highlights(works);
  main.innerHTML = `
    <section class="library">
      <div class="bar">
        <h1>${esc(author || '全部作品')}${count(works.length)}</h1>
        <div class="tools">
          ${select('author',db.works.map(w=>w.author),author,'全部博主')}
          ${select('sort',['发布日期','时长','技巧数量'],sort)}
          <span class="divider"></span>
          <div class="switch">
            <button aria-pressed="${view==='grid'}" aria-label="网格视图" data-view="grid">${icon('grid')}</button>
            <button aria-pressed="${view==='list'}" aria-label="列表视图" data-view="list">${icon('list')}</button>
          </div>
        </div>
      </div>
      <div class="works ${view}">${works.map(workCard).join('')}</div>
    </section>
    <section class="reference">
      <div class="bar">
        <h2>画面参考</h2>
        <div class="tools">
          <a class="all" href="#frames">查看全部 ${frames.length} 张 ${icon('arrow')}</a>
          <div class="steps">
            <button data-step="-1" aria-label="上一组画面">${icon('left')}</button>
            <button data-step="1" aria-label="下一组画面">${icon('right')}</button>
          </div>
        </div>
      </div>
      <div class="frames">${strip(frames)}</div>
    </section>`;
}

const dialog = el('#panel');
const notice = el('#notice');
let db, tech, frames, byId, author='', sort='发布日期', view='grid', offset=0;
let category='', stage='', topic='', query='', film='', timer, segment, busy=false;
const enc=encodeURIComponent;
const resolveProject = name => db.plans.find(p=>p.name===name);
const planUrl = (p,tab='') => '#plan/'+enc(p.name)+(tab?'/'+enc(tab):'');
function clock(value) {
  const ms=Math.round(value*1000), s=Math.floor(ms/1000);
  return [Math.floor(s/3600)||'',Math.floor(s/60)%60,s%60].filter(n=>n!=='')
    .map(n=>String(n).padStart(2,'0')).join(':')+
    (ms%1000 ? '.'+String(ms%1000).padStart(3,'0').replace(/0+$/,'') : '');
}
const select = (id, items, current, label) =>
  `<select id="${id}" aria-label="${esc(label||current)}">${label?`<option value="">${esc(label)}</option>`:''}${[...new Set(items)].filter(Boolean).map(v=>
  `<option ${v===current?'selected':''}>${esc(v)}</option>`).join('')}</select>`;
const note = s => `<p class="empty">${esc(s)}</p>`;
const save = id => `<button class="btn" data-save="${id}" aria-pressed="${db.saved.includes(id)}">${icon('mark')}<span>${db.saved.includes(id)?'已收藏':'收藏'}</span></button>`;
const add = id => `<button class="btn" data-add="${id}">加入项目</button>`;
const tabLink = (href,label,active) => `<a href="${href}" ${active?'aria-current="page"':''}>${esc(label)}</a>`;
const titleBar = (title,tools='',extra='') => `<div class="bar heading"><h1>${esc(title)}${extra}</h1><div class="actions">${tools}</div></div>`;
const back = (href,title) => `<a class="back" href="${href}">${icon('left')}${esc(title)}</a>`;
function toast(msg) {
  notice.textContent=msg; notice.hidden=false;
  clearTimeout(timer); timer=setTimeout(()=>notice.hidden=true,3600);
}
async function api(url,body) {
  const r=await fetch('/api/'+url,body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{});
  const data=await r.json();
  if(!r.ok) throw new Error(data.error || '读取失败');
  return data;
}
async function refresh() {
  db=await api('data');
  tech=db.works.flatMap(w=>w.tech);
  frames=db.works.flatMap(w=>w.frames);
  byId=new Map([...db.works,...tech,...frames].map(x=>[x.id,x]));
}
function highlights(works) {
  const groups=works.map(w=>[...w.frames].sort((a,b)=>
    Number(byId.get(b.tech)?.技巧分类==='调色风格')-Number(byId.get(a.tech)?.技巧分类==='调色风格')));
  return Array.from({length:Math.max(0,...groups.map(g=>g.length))},(_,i)=>groups.map(g=>g[i])).flat().filter(Boolean);
}
function strip(list) {
  if(!list.length) return note('暂未归档画面');
  offset=(offset+list.length)%list.length;
  return [...list.slice(offset),...list.slice(0,offset)].slice(0,Math.min(list.length,4)).map(frameTile).join('');
}
function row(t,active=false) {
  const f=byId.get(t.frames[0]);
  const src=f?.src||byId.get(t.vid).cover;
  return `<a href="#clip/${t.id}" class="techrow" ${active?'aria-current="page"':''}>
    <div class="still">${src?`<img loading="lazy" src="${src}" alt="">`:''}</div>
    <div><div class="eyebrow">${esc(t.short)}　<time>${clock(t.start)} – ${clock(t.end)}</time>　${esc(techniqueGroups(t).join(' · '))}</div>
    <h3>${esc(t.技巧名称)}</h3><p>${esc(t.复用要点)}</p></div>${icon('right')}</a>`;
}
const techniqueGroups = t => [t.技巧分类, ...(t.关联手法 ? t.关联手法.split('｜') : [])];
const techTerms = new Map([['动效',['动画设计','字幕与版式']],['动效设计',['动画设计','字幕与版式']],
  ['vfx',['视觉特效']],['特效设计',['视觉特效']],['音效',['声音设计']],['运镜',['摄影与运镜']]]);
function matches(text,word) {
  const value=text.toLowerCase();
  return word.trim().toLowerCase().split(/\s+/).every(q=>value.includes(q) || techTerms.get(q)?.some(term=>value.includes(term)));
}
function categories(key) {
  return tech.flatMap(t=>t[key].split('｜'));
}
function showTech() {
  main.innerHTML=titleBar('技巧',select('category',tech.flatMap(techniqueGroups),category,'全部手法')+
    select('stage',categories('创作阶段'),stage,'全部阶段')+select('topic',categories('适用题材'),topic,'全部题材'),
    '<span class="count" id="total"></span>')+`<label class="searchbox">${icon('search')}<input type="search" value="${esc(query)}" id="query" placeholder="搜转场、特效、动画、场景或创作问题"></label><div id="results"></div>`;
  filterTech();
}
function filterTech() {
  const rows=tech.filter(t=>(!category||techniqueGroups(t).includes(category)) && t.创作阶段.includes(stage) &&
    t.适用题材.includes(topic) && matches(Object.values(t).join(' '),query));
  el('#total').textContent=String(rows.length).padStart(2,'0');
  el('#results').innerHTML=rows.map(t=>row(t)).join('')||note('没有匹配的技巧，试试放宽筛选条件。');
}
function renderCollection(ids,editable=false) {
  const items=ids.map(id=>byId.get(id)).filter(Boolean);
  const works=items.filter(x=>x.doc!==undefined);
  const techniques=items.filter(x=>x.fit);
  const stills=items.filter(x=>x.src);
  return (works.length?`<div class="works">${works.map(workCard).join('')}</div>`:'')+
    (techniques.length?`<section class="section"><h2>技巧${count(techniques.length)}</h2>${techniques.map(t=>row(t)).join('')}</section>`:'')+
    (stills.length?`<section class="section"><h2>画面${count(stills.length)}</h2><div class="frames">${stills.map(frameTile).join('')}</div></section>`:'')+
    (ids.length!==items.length?note('部分编号已失效，请核对原档案。'):'')+
    (editable&&ids.length?`<button class="btn manage" data-manage>整理项目参考</button>`:'');
}

function workDetail(w,key,at) {
  const selected=byId.get(key);
  const t=selected?.fit?selected:null;
  if(!w) return missing();
  const prefix='#work/'+w.id;
  const active=t?'clip':key||'list';
  const tabs=`<div class="tabs">
    ${tabLink(prefix,'技巧目录  '+w.n,active==='list')}
    ${tabLink(prefix+'/overview','全片拆解',active==='overview')}
    ${w.summary?tabLink(prefix+'/author','博主风格',active==='author'):''}</div>`;
  let panel=t?`<div class="detail">
    ${back(prefix,'全部技巧 · '+w.n)}
    <div class="eyebrow">${esc(techniqueGroups(t).join(' · '))}　${esc(t.id)}　<time>${clock(t.start)} – ${clock(t.end)}</time></div>
    <h2>${esc(t.技巧名称)}</h2>
    <p class="lead">${esc(t.能解决什么问题)}</p>
    <div class="tags">${[t.适用题材,t.适用类型,t.适用场景,t.使用环节].filter(Boolean).map(x=>`<span>${esc(x)}</span>`).join('')}</div>
    <div class="actions">${save(t.id)}${add(t.id)}</div>
    <article class="markdown">${t.html}</article></div>` :
    tabs+(active==='overview'||active==='author'?`<article class="markdown">${active==='author'?w.summary:w.doc}</article>`:w.tech.map(x=>row(x)).join(''));
  const poster=w.cover ? `poster="${w.cover}"`:'';
  main.innerHTML=`${back('#works','作品')}
    ${titleBar(w.name,save(w.id)+add(w.id))}
    <div class="studio">
    <div class="viewer">
    ${w.source?`<video controls preload="metadata" playsinline ${poster} src="/video/${w.id}"></video>
      <div class="transport">
      ${t?`<button data-play class="btn primary">播放片段</button>
      <button class="btn" data-loop aria-pressed="false">循环</button>
      <button class="btn" data-context aria-pressed="false">前后 5 秒</button>`:''}
      <span class="range">${t?clock(t.start)+' – '+clock(t.end):w.duration}</span>
      ${select('speed',['0.5×','0.75×','1×','1.25×','1.5×','2×'],'1×')}</div>`:
      `${w.cover?`<img src="${w.cover}" alt="">`:''}${note('原片离线，请核对拆解中的本地素材路径。仍可浏览关键帧和技巧。')}`}
    <div class="meta">${esc(w.author)}<i></i>${esc(w.date)}<i></i>${w.duration}<i></i>${w.frames.length} 张关键帧</div>
    <div class="filmstrip">${w.frames.map(f=>`<a href="#frame/${f.id}" title="${esc(f.name)}" ${f.tech===t?.id?'aria-current="page"':''}><img src="${f.src}" alt="${esc(f.name)}"><time>${f.time}</time></a>`).join('')}</div>
    ${t?`<div class="clipnav">${[-1,1].map(dir=>{
       const next=w.tech[w.tech.indexOf(t)+dir];
       return next?`<a href="#clip/${next.id}">${dir===1?'下一条':'上一条'}　${esc(next.技巧名称)}</a>`:'<span></span>';
    }).join('')}</div>`:''}
    </div><aside>${panel}</aside></div>`;
  const video=el('video');
  if(!video) return;
  segment={video,t,pad:0,loop:false,enabled:!!t};
  video.onerror=()=>{el('.transport').innerHTML=note('当前浏览器无法解码，请核对本地文件或使用支持该编码的浏览器。');};
  const seek=()=>{video.currentTime=Number.isFinite(at)?at:(t?.start||0);};
  if(video.readyState) seek(); else video.onloadedmetadata=seek;
  video.onseeking=()=>{
    if(t && (video.currentTime<t.start-segment.pad-.2 || video.currentTime>t.end+segment.pad+.4)) {
      segment.enabled=false;
      el('[data-loop]').setAttribute('aria-pressed','false');segment.loop=false;
    }
  };
  video.ontimeupdate=()=>{
    if(t && segment.enabled && !video.paused && video.currentTime>=t.end+segment.pad){
      if(segment.loop) video.currentTime=Math.max(0,t.start-segment.pad);
      else video.pause();
    }
  };
  video.onplay=()=>{
    if(t && segment.enabled && video.currentTime>=t.end+segment.pad-.05) video.currentTime=Math.max(0,t.start-segment.pad);
  };
}
function playClip() {
  const {video,t,pad}=segment;
  segment.enabled=true;
  video.currentTime=Math.max(0,t.start-pad);
  video.play().catch(err=>{
    if(segment?.video===video && err.name!=='AbortError') toast('请在播放器中点播放');
  });
}
function framePage(first,second) {
  if(!first) return missing();
  const columns=[first,second].filter(Boolean);
  const detail=f=>`<article><img src="${f.src}" alt="${esc(f.name)}">
    <div class="frameinfo"><span>${esc(f.short)}　<time>${f.time}</time></span><h2>${esc(f.name)}</h2></div>
    <div class="actions"><a class="btn" href="${f.tech?'#clip/'+f.tech:'#work/'+f.vid+'/list'}/${f.at}">回看片段</a>${save(f.id)}${add(f.id)}</div>
    ${f.tech?`<p class="lead">${esc(byId.get(f.tech)?.复用要点)}</p>`:''}</article>`;
  main.innerHTML=back('#frames','画面')+titleBar(second?'画面对照':'画面参考',
    second?`<a class="btn" href="#frame/${first.id}">退出对照</a>`:'')+
    `<div class="compare ${second?'double':''}">${columns.map(detail).join('')}</div>
    <section class="reference"><div class="bar"><h2>${second?'更换右侧画面':'选择一张画面进行对照'}</h2></div>
    <div class="frames">${frames.filter(f=>!columns.includes(f)).map(f=>frameTile(f).replace('#frame/','#frame/'+first.id+'/')).join('')}</div></section>`;
}
function showFrames() {
  const list=frames.filter(f=>!film||byId.get(f.vid).name===film);
  main.innerHTML=titleBar('画面',select('film',db.works.map(w=>w.name),film,'全部作品'),count(list.length))+
    `<div class="frames">${list.map(frameTile).join('')}</div>`;
}

function showPlans() {
  const item=p=>`<a class="planrow" href="${planUrl(p)}">
    <div><h2>${esc(p.name)}</h2><p>${esc(p.coverage)}　·　${p.refs.length} 项参考</p></div>
    <div>${esc(p.status)} ${icon('right')}</div></a>`;
  main.innerHTML=titleBar('创作项目','<button class="btn primary" data-new>新建项目</button>',count(db.plans.length))+
    (db.plans.length?db.plans.map(item).join(''):`<section class="intro">
     <div><div class="eyebrow">拍摄之前</div><h2>先想好要拍的几个瞬间</h2>
     <p>在对话里说说要去哪里、想拍什么。AI 会从库里找出合适的片段，写下镜头、口播、环境声和转场提示。</p>
     <a class="all" href="#tech">先找拍摄思路 ${icon('arrow')}</a></div>
     <div><div class="eyebrow">拍摄之后</div><h2>用实拍素材比较剪法</h2>
     <p>把实拍目录交给 AI 盘点、审看和审听。方案写好后，可以在这里对比每种剪法的依据，记录选择和调整。</p>
     <a class="all" href="#works">回看参考作品 ${icon('arrow')}</a></div></section>`);
}
function referenceLinks(ids) {
  return ids.filter(id=>byId.has(id)).map(id=>{
    const x=byId.get(id);
    return `<a class="refjump" href="#${x.src?'frame':'clip'}/${id}">${esc(x.short)} · ${esc(x.技巧名称||x.name)} ${icon('arrow')}</a>`;
  }).join('');
}
function proposal(p,doc) {
  const ready=doc.options.length>=2&&!doc.draft;
  return `<article class="markdown">${doc.html}</article>
    <div class="alternatives">${doc.options.map(o=>`<article>
    <div class="eyebrow">方向 ${esc(o.code)}</div><h2>${esc(o.name)}</h2>
    <article class="markdown">${o.html}</article>
    ${referenceLinks(o.refs)}
    ${ready?`<button class="btn primary" data-choose="${o.code}">选用 ${o.code} 方案</button>`:''}</article>`).join('')}</div>
    ${ready?'':note('方案还在整理中，至少两个完整方向可供比较后再选择。')}`;
}
function showPlan(p,requested) {
  if(!p) return missing();
  const tabs=['项目','拍摄方案','剪辑方案','参考','剪辑记录','复盘'];
  const key=requested||(p.docs.剪辑方案?'剪辑方案':p.docs.拍摄方案&&!p.docs.拍摄方案.draft?'拍摄方案':'项目');
  const doc=p.docs[key];
  let body;
  if(key==='参考') body=renderCollection(p.refs,true)||note('从作品、技巧或画面中点击「加入项目」，在这里集中回看。');
  else if(!doc) body=note(key==='拍摄方案'?'可在对话中告诉 AI 场景、设备和想拍的内容，写好方案后刷新。':'先在对话中交给 AI 实拍素材目录。逐项审看后，剪辑方向会显示在这里。');
  else if(key==='剪辑方案') body=proposal(p,doc);
  else if(key==='拍摄方案'&&doc.draft) body=note('已建拍摄草稿。告诉 AI 这次的场景、题材和限制，填好具体镜头后就能在这里逐项勾选。');
  else body=`<div class="readcol"><article class="markdown">${doc.html}</article>${referenceLinks(doc.refs)}</div>`;
  const choice=p.choice&&p.choice.版本!==p.docs.剪辑方案?.version?
    `<p class="warn">原选择　${esc(p.choice.主方向)} · ${esc(p.choice.方案)}　${esc(p.choice.调整)}</p>`:'';
  main.innerHTML=back('#plans','创作项目')+titleBar(p.name,`<button class="btn" data-refresh>刷新项目</button><a class="btn" href="#tech">查找参考</a>`)+
    `<div class="planmeta"><p>${esc(p.coverage)}</p><p>${esc(p.status)}</p></div>${choice}
    <div class="tabs">${tabs.filter(k=>p.docs[k]||!['剪辑记录','复盘'].includes(k)).map(k=>tabLink(planUrl(p,k),
      ({项目:'项目进展',拍摄方案:'拍摄清单',剪辑方案:'剪辑比选',参考:'项目参考  '+p.refs.length})[k]||k,k===key)).join('')}</div>
    <section class="planbody" data-project="${esc(p.name)}">${body}</section>`;
}
function missing() {
  main.innerHTML=back('#home','回到镜头手记')+note('没有找到这条记录，请刷新页面或核对编号。');
}
function route() {
  if(dialog.open) dialog.close();
  notice.hidden=true;
  if(segment) {
    const old=segment.video;
    old.ontimeupdate=old.onseeking=old.onloadedmetadata=old.onerror=old.onplay=null;
    old.pause();old.removeAttribute('src');old.load();segment=null;
  }
  let [key,id,sub,at]=location.hash.slice(1).split('/').map(decodeURIComponent);
  if(!key||key==='home') {
    key=db.plans.length?'plan':db.works.length?'works':'plans';
    id=db.plans[0]?.name;
  }
  const active=({plan:'plans',work:'works',clip:'tech',frame:'frames'})[key]||key;
  for(const a of document.querySelectorAll('nav a,.saved')) {
    if(a.hash==='#'+active) a.setAttribute('aria-current','page');
    else a.removeAttribute('aria-current');
  }
  switch(key) {
    case 'works': renderHome();break;
    case 'work': workDetail(byId.get(id),sub,Number(at));break;
    case 'tech': showTech();break;
    case 'clip': workDetail(byId.get(byId.get(id)?.vid),id,Number(sub));break;
    case 'frame': framePage(byId.get(id),byId.get(sub));break;
    case 'frames': showFrames();break;
    case 'plans': showPlans();break;
    case 'plan': showPlan(resolveProject(id),sub);break;
    case 'saved': main.innerHTML=titleBar('收藏','',count(db.saved.length))+
      (renderCollection(db.saved)||note('还没有收藏。点击作品、技巧或画面旁的书签即可保存。'));break;
    default: missing();
  }
  if(db.issues.length) main.insertAdjacentHTML('afterbegin',`<details class="warn"><summary>有 ${db.issues.length} 条记录需要核对</summary>${db.issues.map(esc).join('<br>')}</details>`);
  document.title=(el('h1')?.firstChild?.textContent||'首页')+' · 镜头手记';
  window.scrollTo(0,0);
}
function modal(title,body) {
  dialog.innerHTML=`<div class="bar"><h2>${esc(title)}</h2><button data-close aria-label="关闭">×</button></div>${body}`;
  if(!dialog.open) dialog.showModal();
  el('input,textarea',dialog)?.focus();
}
function newProject(ref='') {
  modal('新建项目',`<form id="create" data-ref="${ref}">
    <label>项目名称<input required name="name" maxlength="100" placeholder="日期与项目名"></label>
    <label>题材与目标<input name="topic" maxlength="300" placeholder="希望观众记住什么"></label>
    <label>场景与时间<input name="location" maxlength="300" placeholder="地点、天气、可拍时段"></label>
    <label class="task"><input type="checkbox" name="post">已经拍完，从素材盘点开始</label>
    <button class="btn primary">建立项目${ref?'并加入参考':''}</button></form>`);
}
function projectPicker(id) {
  if(!db.plans.length) return newProject(id);
  modal('加入项目',db.plans.map(p=>`<button class="option" data-ref="${id}" data-name="${esc(p.name)}" ${p.refs.includes(id)?'disabled':''}>${esc(p.name)}<span>${p.refs.includes(id)?'已加入':'加入'}</span></button>`).join('')+`<button class="btn" data-new="${id}">新建项目</button>`);
}
function chooseForm(p,code) {
  const opt=p.docs.剪辑方案.options.find(x=>x.code===code);
  modal('选用 '+code+' · '+opt.name,`<form id="choice" data-code="${code}"><label>补充调整<textarea name="note" rows="4" maxlength="1600" placeholder="例如保留 A 的调色，开头再短一点"></textarea></label>
    <p>保存后，AI 可在对话中读取你的选择。这里不会自动启动剪辑。</p><button class="btn primary">保存选择</button></form>`);
}
function searchFor(word) {
  const results=[...db.works,...tech,...frames].filter(x=>matches(x.fit?[x.text,...Object.values(x)].join(' '):[x.id,x.title,x.name,x.author,x.short].join(' '),word));
  const group=db.plans.filter(p=>matches(p.name,word)).map(p=>`<a href="${planUrl(p)}"><span>项目</span>${esc(p.name)}</a>`).join('');
  el('#hits').innerHTML=(group+results.map(x=>
    `<a href="#${x.fit?'clip':x.src?'frame':'work'}/${x.id}"><span>${x.fit?'技巧':x.src?'画面':'作品'}</span>${esc(x.技巧名称||x.name)}<time>${x.fit?clock(x.start):x.time||''}</time></a>`).join(''))||note('没有匹配的记录');
}
function searchPanel() {
  modal('搜索镜头手记','<input type="search" id="lookup" placeholder="输入场景、创作问题、片名或编号"><div id="hits"></div>');
  searchFor('');
}
function current() {return resolveProject(el('[data-project]')?.dataset.project);}
async function action(e) {
  const b=e.target.closest('button');
  if(!b) return;
  const d=b.dataset;
  if('close' in d) dialog.close();
  if('refresh' in d) {
    busy=true;
    await refresh();route();toast('已重新读取本地项目');
  }
  if(b.matches('.find')) searchPanel();
  if(d.view) {view=d.view;renderHome();}
  if(d.step) {
    offset+=4*Number(d.step);
    el('.frames').innerHTML=strip(highlights(db.works.filter(w=>!author||w.author===author)));
  }
  if('new' in d) newProject(d.new);
  if(d.add) projectPicker(d.add);
  if(d.choose) chooseForm(current(),d.choose);
  if('play' in d) playClip();
  if('loop' in d) {
    segment.loop=!segment.loop;
    b.setAttribute('aria-pressed',String(segment.loop));
    if(segment.loop && (!segment.enabled||segment.video.paused)) playClip();
  }
  if('context' in d) {
    segment.pad=segment.pad?0:5;
    const {t,pad,video}=segment;
    el('.range').textContent=clock(Math.max(0,t.start-pad))+' – '+clock(Math.min(video.duration||Infinity,t.end+pad));
    b.setAttribute('aria-pressed',String(!!pad));
    playClip();
  }
  if('manage' in d) {
    const p=current();
    modal('整理项目参考',p.refs.map(id=>`<button class="option" data-ref="${esc(id)}" data-name="${esc(p.name)}" data-remove>${esc(byId.get(id)?.技巧名称||byId.get(id)?.name||id)}<span>移出项目</span></button>`).join(''));
  }
  if(d.save) {
    busy=true;
    const enabled=!db.saved.includes(d.save);
    db.saved=(await api('save',{id:d.save,enabled})).ids;
    b.setAttribute('aria-pressed',String(enabled));
    if(el('span',b)) el('span',b).textContent=enabled?'已收藏':'收藏';
    if(location.hash==='#saved') route();
    toast(enabled?'已收藏':'已取消收藏');
  }
  if(d.ref) {
    busy=true;
    const enabled=!('remove' in d);
    const p=resolveProject(d.name);
    p.refs=(await api('ref',{id:d.ref,name:p.name,enabled})).ids;
    dialog.close();
    if(!enabled) route();
    toast(enabled?'已加入 '+p.name:'已移出项目');
  }
}
async function submit(e) {
  e.preventDefault();
  busy=true;
  const form=e.target, values=Object.fromEntries(new FormData(form));
  if(form.id==='create') {
    const {name}=await api('create',values);
    if(form.dataset.ref) await api('ref',{id:form.dataset.ref,name,enabled:true});
    await refresh();
    location.hash=planUrl(resolveProject(name),form.dataset.ref?'参考':'项目');
  } else if(form.id==='choice') {
    const p=current();
    const result=await api('choose',{name:p.name,code:form.dataset.code,note:values.note,version:p.docs.剪辑方案.version});
    await refresh();route();toast(result.status);
  }
}
async function change(e) {
  const b=e.target;
  switch(b.id) {
    case 'category':category=b.value;filterTech();break;
    case 'stage':stage=b.value;filterTech();break;
    case 'topic':topic=b.value;filterTech();break;
    case 'author':author=b.value;offset=0;renderHome();break;
    case 'sort':sort=b.value;renderHome();break;
    case 'film':film=b.value;showFrames();break;
    case 'speed':segment.video.playbackRate=parseFloat(b.value);break;
  }
  if(b.hasAttribute('data-check')) {
    const p=current(), doc=p.docs.拍摄方案;
    const boxes=main.querySelectorAll('[data-check]');
    boxes.forEach(x=>x.disabled=true);
    try {
      const r=await api('check',{name:p.name,index:b.dataset.check,enabled:b.checked,version:doc.version});
      doc.version=r.version;
      b.defaultChecked=b.checked;
      doc.html=el('.readcol .markdown').innerHTML.replaceAll('disabled=""','');
    } catch(err) {b.checked=!b.checked;throw err;}
    finally {boxes.forEach(x=>x.disabled=false);}
  }
}
function handle(fn) {
  return async e=>{
    if(busy && fn!==change) {e.preventDefault();return;}
    try { await fn(e); }
    catch(err) {
      if(dialog.open) {
        el('.warn',dialog)?.remove();
        dialog.insertAdjacentHTML('beforeend',`<p class="warn">${esc(err.message)}</p>`);
      } else toast(err.message);
    } finally { if(fn!==change) busy=false; }
  };
}
document.addEventListener('click',handle(action));
document.addEventListener('submit',handle(submit));
document.addEventListener('change',handle(change));
document.addEventListener('input',e=>{
  if(e.target.id==='lookup') searchFor(e.target.value);
  if(e.target.id==='query') {query=e.target.value;filterTech();}
});
document.addEventListener('keydown',e=>{
  if(e.key==='/'&&!dialog.open&&!e.target.matches('input,textarea,select')) {
    e.preventDefault();searchPanel();
  }
  if(dialog.open&&e.key==='Enter'&&e.target.id==='lookup') el('#hits a')?.click();
});
dialog.addEventListener('click',e=>{if(e.target.closest('a')) dialog.close();});
window.addEventListener('hashchange',route);
refresh().then(route).catch(err=>{
  main.innerHTML=note(location.protocol==='file:'?'请从 scripts/server.py 启动镜头手记。':'无法加载镜头手记。'+err.message);
});
