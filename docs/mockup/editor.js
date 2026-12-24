'use strict';

const raw = (() => {
  const light = {
    exposure:['노출',-3,3,.05], contrast:['대비'], highlights:['하이라이트'],
    shadows:['어두운 영역'], whites:['흰색 계열'], blacks:['검정 계열']
  };
  const color = { temperature:['색온도',2500,9500,50], tint:['색조'], saturation:['채도'] };
  const initial = { exposure:0, contrast:0, highlights:0, shadows:0, whites:0, blacks:0, temperature:5500, tint:0, saturation:0 };
  const full = { x:0, y:0, w:1, h:1, angle:0, ratio:'free' };
  const defaults = { ...initial, ...full };
  const styles = {
    natural: ['기본',initial],
    vivid: ['선명하게',{ ...initial, exposure:.15, contrast:18, highlights:-28, shadows:12, blacks:-10, temperature:6050, tint:4, saturation:23 }],
    film: ['필름',{ ...initial, contrast:10, highlights:-34, shadows:5, blacks:30, temperature:4900, tint:-9, saturation:-24 }],
    mono: ['흑백',{ ...initial, contrast:26, shadows:15, blacks:-12, saturation:-100 }]
  };
  const aspects = {free:'자유',native:'원본','3:2':'3:2','4:5':'4:5','1:1':'1:1','16:9':'16:9'};
  const sessions = photos.map(() => ({ values:{...defaults}, past:[], future:[] }));
  const session = () => sessions[state.id];
  const settings = (p = current()) => sessions[p.id].values;
  const clamp = (x, lo = 0, hi = 1) => Math.max(lo,Math.min(hi,x));
  const nativeRatio = p => p.tile === 9 ? 1586/992 : 1.5;
  const same = (a,b) => Object.keys(b).every(key => a[key] === b[key]);
  // The editor opens on a sample adjustment. Starting from selection uses clean originals.
  const demo = state.step === 3;
  if (demo) Object.assign(settings(),styles.vivid[1]);
  let crop = false, split = demo, divider = 48, leveling = false;

  // SVG transfer tables preview tonal changes on local images without file access.
  function filter(id, v) {
    const warmth = (v.temperature-5500)/4000;
    const cast = v.tint/100;
    const gains = [1 + warmth*.28 + cast*.10, 1 - cast*.2, 1 - warmth*.32 + cast*.10];
    const tone = Array.from({length:65},(_,i) => {
      const t = i/64, shadow = 1-t;
      const levels = (t * 2**(v.exposure/2.2) - .45) * (1+v.contrast*.006) + .45;
      return levels + (v.highlights*t*t*shadow + v.shadows*t*shadow*shadow)*.013 +
        (v.whites*t**4 + v.blacks*shadow**4)*.0025;
    });
    return `<filter id="${id}" color-interpolation-filters="sRGB" x="0" y="0" width="100%" height="100%">
      <feComponentTransfer>${['R','G','B'].map((channel,i) =>
        `<feFunc${channel} type="table" tableValues="${tone.map(x => clamp(x*gains[i]).toFixed(4)).join(' ')}"/>`
      ).join('')}</feComponentTransfer>
      <feColorMatrix type="saturate" values="${1+v.saturation/100}"/>
    </filter>`;
  }
  function definitions(list) {
    const presets = state.step === 3 ? Object.entries(styles).map(([key,[,v]]) => filter(key,v)).join('') : '';
    return `<svg class="rawDefs" aria-hidden="true" width="0" height="0"><defs>${presets}
      ${list.map(p => filter('grade'+p.id,settings(p))).join('')}</defs></svg>`;
  }
  function position(v) {
    return `left:${v.x*100}%;top:${v.y*100}%;width:${v.w*100}%;height:${v.h*100}%`;
  }
  function rotation(v,r) {
    const a = Math.abs(v.angle)*Math.PI/180;
    // Grow the rotated source just enough to keep all four corners covered.
    const scale = Math.cos(a) + Math.sin(a)*Math.max(r,1/r);
    return `rotate(${v.angle}deg) scale(${scale})`;
  }
  function art(p, mode = 'result') {
    const v = settings(p), r = nativeRatio(p);
    const area = mode === 'crop' ? full : v;
    const layer = `<span class="negative" style="${position({x:-area.x/area.w,y:-area.y/area.h,w:1/area.w,h:1/area.h})}">
      <span class="rotated" style="transform:${rotation(v,r)}">${photo(p)}</span></span>`;
    return `<div class="rawArt" style="--aspect:${r*area.w/area.h}">
      <div class="grade" style="filter:url(#grade${p.id})">${layer}</div>
      ${mode === 'split' ? `<div class="original">${layer}</div>
        <span class="tag before">보정 전</span><span class="tag after">보정 후</span>
        <span class="divider">${icon('left',14)}${icon('right',14)}</span>
        <input class="wipe" type="range" min="0" max="100" value="${divider}" aria-label="보정 전후 비교 위치">` : ''}
      ${mode === 'crop' ? `<div class="cropBounds ${leveling ? 'drawing' : ''}">
        <div class="cropRect" style="${position(v)}" tabindex="0" aria-label="크롭 영역, 방향키로 이동">
          ${['nw','ne','se','sw'].map(dir=>`<span data-handle="${dir}"></span>`).join('')}
        </div><span class="guide"></span></div>` : ''}
    </div>`;
  }
  function thumbnail(p) {
    return same(settings(p),defaults) ? photo(p) : `<span class="adjusted">${art(p)}<span>${icon('sliders',12)}</span></span>`;
  }

  function display(key,n) {
    if (key === 'temperature') return n.toLocaleString('en-US')+' K';
    const value = key === 'exposure' ? n.toFixed(2) : key === 'angle' ? n.toFixed(1)+'°' : n;
    return (n>0 ? '+' : '') + value;
  }
  function sliders(group) {
    return Object.entries(group).map(([key,[name,min=-100,max=100,step=1]]) => {
      const value = settings()[key];
      return `<label class="adjust ${key}"><span>${name}</span>
        <input type="range" data-adjust="${key}" min="${min}" max="${max}" step="${step}" value="${value}"
          aria-label="${name}" title="${name} · 더블클릭으로 초기화">
        <output>${display(key,value)}</output></label>`;
    }).join('');
  }
  function normalPanel(p) {
    const presets = Object.entries(styles).map(([key,[name,values]]) => `
      <button data-do="edit-${key}" aria-pressed="${same(settings(),values)}">
      <span style="filter:url(#${key})">${photo(p)}</span>${name}</button>`).join('');
    return `<section class="looks"><div class="sectionTitle"><b>프리셋</b></div><div>${presets}</div></section>` +
      section('light','빛',sliders(light),tool('edit-light','reset','빛 초기화',false,false,15)) +
      section('color','색상',sliders(color),tool('edit-color','reset','색상 초기화',false,false,15));
  }
  function cropPanel() {
    const chosen = settings().ratio;
    const choices = {...aspects};
    if (!choices[chosen]) choices[chosen] = chosen;
    return `<section class="cropOptions"><div class="sectionTitle"><b>크롭 비율</b>
      ${tool('edit-flip','swap','가로 · 세로 전환',false,chosen==='1:1')}</div>
      <div class="aspectOptions">${Object.entries(choices).map(([key,title]) =>
        `<button data-do="edit-${key}" aria-pressed="${chosen === key}">${title}</button>`).join('')}</div>
      <p>모서리를 끌어 크기를 바꾸고, 안쪽을 드래그해 위치를 조절하세요.</p>
      </section>
      <section class="straighten"><div class="sectionTitle"><b>수평 맞추기</b>
      ${tool('edit-zero','reset','각도 초기화',false,false,15)}</div>
      ${sliders({angle:['각도',-45,45,.1]})}
      <button class="secondary" data-do="edit-level" aria-pressed="${leveling}">${icon('level',17)}${leveling ? '기준선 그리기 취소' : '기준선 그리기'}</button>
      <p>사진에서 수평으로 맞출 선을 따라 드래그하세요.</p>
      </section>
      <section class="cropActions"><button data-do="edit-clearCrop">크롭 초기화</button>
      <button class="secondary" data-do="edit-adjust">${icon('tick',16)}완료</button></section>`;
  }
  function page(list) {
    const p = current(), emptyList = !list.length;
    return `<div class="workspace rawWorkspace">
      <div class="desk">
        <div class="toolbar"><div class="folder">${icon('file',17)}<b>${emptyList ? 'RAW 편집' : p.name+'.ARW'}</b></div>
          <i></i><span class="position"><b>${list.indexOf(p)+1}</b> / ${list.length}</span>
          ${emptyList ? '' : `<div class="tools">
            ${tool('edit-undo','undo','편집 실행 취소 (Ctrl+Z)',false,!session().past.length)}
            ${tool('edit-redo','redo','편집 다시 실행 (Ctrl+Y)',false,!session().future.length)}<i></i>
            <button class="compareButton" data-do="edit-split" aria-pressed="${split && !crop}" title="보정 전후 비교 (Y)">
            ${icon('split',17)}전후 비교</button>
            ${tool('edit-reset','reset','모든 편집 초기화')}</div>`}
        </div>
        ${emptyList ? empty() : `<div class="stage">
          ${tool('prev','left','이전 사진',false,list.length < 2,25)}
          <div class="viewport" style="--split:${divider}%">${art(p,crop ? 'crop' : split ? 'split' : 'result')}</div>
          ${tool('next','right','다음 사진',false,list.length < 2,25)}
        </div>`}
        ${strip(list)}
      </div>
      <aside><div class="inspect">
        ${emptyList ? '' : `<div class="editTabs">
          <button data-do="edit-adjust" aria-pressed="${!crop}">${icon('sliders',16)}기본 보정</button>
          <button data-do="edit-crop" aria-pressed="${crop}">${icon('crop',17)}크롭 · 수평</button>
        </div>${crop ? cropPanel() : normalPanel(p)}`}
      </div><div class="continue">${action('프레임으로 이동','step-4',emptyList)}</div></aside>
    </div>`;
  }

  function record(previous) {
    if (same(settings(),previous)) return;
    const {past,future} = session();
    past.push(previous);
    if (past.length>80) past.shift();
    future.length = 0;
  }
  function aspect(ratio) {
    const v = settings(), r = nativeRatio(current());
    if (ratio === 'free') { v.ratio = ratio; return; }
    const [a,b] = ratio.split(':').map(Number);
    const k = ratio === 'native' ? 1 : (a/b)/r;
    const w = Math.min(1,k), h = Math.min(1,1/k);
    Object.assign(v,{ratio,w,h,x:clamp(v.x+(v.w-w)/2,0,1-w),y:clamp(v.y+(v.h-h)/2,0,1-h)});
  }
  function command(key) {
    if (!matches().length) return;
    const {values:v,past,future} = session(), previous = {...v};
    leveling = key === 'level' && !leveling;
    switch (key) {
      case 'undo': case 'redo': {
        const [source,destination] = key==='undo' ? [past,future] : [future,past];
        if (!source.length) return;
        destination.push(previous);
        Object.assign(v,source.pop());
        break;
      }
      case 'split': split = crop || !split; crop = false; break;
      case 'crop': crop = true; split = false; break;
      case 'adjust': crop = false; break;
      case 'reset': Object.assign(v,defaults); break;
      case 'clearCrop': Object.assign(v,full); break;
      case 'zero': v.angle=0; break;
      case 'light': case 'color':
        for (const name of Object.keys(key==='light' ? light : color)) v[name] = defaults[name];
        break;
      case 'flip':
        if (v.ratio.includes(':')) aspect(v.ratio.split(':').reverse().join(':'));
        else {
          const r = nativeRatio(current());
          const width = v.w*r, height = v.h;
          const scale = Math.min(r/height,1/width);
          const w = height*scale/r, h = width*scale;
          Object.assign(v,{ratio:'free',w,h,x:(1-w)/2,y:(1-h)/2});
        }
        break;
      default:
        if (styles[key]) Object.assign(v,styles[key][1]);
        else if (key in aspects || key.includes(':')) aspect(key);
    }
    if (key !== 'undo' && key !== 'redo') record(previous);
    render();
    if (['adjust','crop','split'].includes(key)) studio.querySelector('.inspect').scrollTop = 0;
  }
  function updateButtons() {
    const {past,future} = session();
    studio.querySelector('[data-do="edit-undo"]').disabled = !past.length;
    studio.querySelector('[data-do="edit-redo"]').disabled = !future.length;
  }
  // Keep the range input mounted throughout a drag so focus and pointer capture survive.
  function refresh(input) {
    const v = settings(), p = current();
    input.nextElementSibling.value = display(input.dataset.adjust,+input.value);
    if (input.dataset.adjust === 'angle') {
      studio.querySelector('.viewport .rotated').style.transform = rotation(v,nativeRatio(p));
    } else {
      const id = 'grade'+p.id;
      document.getElementById(id).outerHTML = filter(id,v);
      for (const [key,[,values]] of Object.entries(styles))
        studio.querySelector(`[data-do="edit-${key}"]`).setAttribute('aria-pressed',same(v,values));
    }
    const tile = studio.querySelector('.film .selected .tile');
    tile.querySelector(':scope > .adjusted, :scope > .photo').outerHTML = thumbnail(p);
  }
  studio.addEventListener('input', e => {
    const el = e.target, key = el.dataset.adjust;
    if (el.matches('.wipe')) {
      divider = +el.value;
      el.closest('.viewport').style.setProperty('--split',divider+'%');
    }
    if (!key) return;
    el.beforeEdit ??= {...settings()};
    settings()[key] = +el.value;
    refresh(el);
  });
  studio.addEventListener('change', e => {
    if (!e.target.beforeEdit) return;
    record(e.target.beforeEdit);
    delete e.target.beforeEdit;
    updateButtons();
  });
  studio.addEventListener('dblclick', e => {
    const input = e.target.closest('.adjust')?.querySelector('input');
    if (!input) return;
    input.value = defaults[input.dataset.adjust];
    input.dispatchEvent(new Event('input',{bubbles:true}));
    input.dispatchEvent(new Event('change',{bubbles:true}));
  });
  // All coordinates are fractions of the auto-fitted, rotated image.
  function resize(original,handle,dx,dy) {
    const west = handle.includes('w'), north = handle.includes('n');
    const anchorX = original.x+(west ? original.w : 0);
    const anchorY = original.y+(north ? original.h : 0);
    const maxW = west ? anchorX : 1-anchorX, maxH = north ? anchorY : 1-anchorY;
    let w = clamp(original.w+(west ? -dx : dx),.08,maxW);
    let h = clamp(original.h+(north ? -dy : dy),.08,maxH);
    if (original.ratio!=='free') {
      const k = original.w/original.h;
      w = clamp(Math.abs(dx)>Math.abs(dy*k) ? w : h*k, Math.max(.08,.08*k), Math.min(maxW,maxH*k));
      h = w/k;
    }
    return {w,h,x:anchorX-(west ? w : 0),y:anchorY-(north ? h : 0)};
  }
  function moveCrop(start,dx,dy) {
    return {x:clamp(start.x+dx,0,1-start.w), y:clamp(start.y+dy,0,1-start.h)};
  }
  studio.addEventListener('pointerdown', e => {
    const bounds = e.target.closest('.cropBounds');
    if (!bounds || e.button!==0 || !e.isPrimary) return;
    const rect = bounds.querySelector('.cropRect'), guide = bounds.querySelector('.guide');
    const handle = e.target.dataset.handle, size = bounds.getBoundingClientRect();
    const v = settings(), start = {...v};
    bounds.setPointerCapture(e.pointerId);
    const drag = event => {
      const x = event.clientX-e.clientX, y = event.clientY-e.clientY;
      const dx = x/size.width, dy = y/size.height;
      if (leveling) {
        guide.style.cssText = `left:${e.clientX-size.left}px;top:${e.clientY-size.top}px;
          width:${Math.hypot(x,y)}px;transform:rotate(${Math.atan2(y,x)}rad)`;
        return;
      }
      Object.assign(v,handle ? resize(start,handle,dx,dy) : moveCrop(start,dx,dy));
      rect.style.cssText = position(v);
    };
    bounds.onpointermove = drag;
    bounds.onpointerup = event => {
      drag(event);
      if (leveling) {
        const x = event.clientX-e.clientX, y = event.clientY-e.clientY;
        if (Math.hypot(x,y)>6) {
          const angle = Math.atan2(y,x)*180/Math.PI;
          v.angle = clamp(Math.round((start.angle-(angle-90*Math.round(angle/90)))*10)/10,-45,45);
        }
        leveling = false;
      }
      record(start);
      render();
    };
    bounds.onpointercancel = () => { Object.assign(v,start); render(); };
  });
  function help() {
    modal('RAW 편집 단축키',`<dl>
      <dt>이전 · 다음 사진</dt><dd><kbd>←  →</kbd></dd>
      <dt>전후 비교</dt><dd><kbd>Y</kbd></dd>
      <dt>크롭 · 수평</dt><dd><kbd>R</kbd></dd>
      <dt>크롭 완료</dt><dd><kbd>Enter</kbd></dd>
      <dt>실행 취소 · 다시 실행</dt><dd><kbd>Ctrl Z / Ctrl Y</kbd></dd>
    </dl><p>슬라이더를 더블클릭하면 해당 값만 초기화됩니다.</p>`);
  }
  function shortcut(e) {
    if (e.altKey) return;
    const key = e.key.toLowerCase();
    let action;
    if (e.ctrlKey || e.metaKey) {
      action = {z:e.shiftKey?'edit-redo':'edit-undo',y:'edit-redo'}[key];
    } else if (key.startsWith('arrow')) {
      if (e.target.matches('input')) return;
      if (e.target.matches('.cropRect')) {
        const start = {...settings()};
        const [x,y] = {arrowleft:[-1,0],arrowright:[1,0],arrowup:[0,-1],arrowdown:[0,1]}[key];
        Object.assign(settings(),moveCrop(start,x*.01,y*.01));
        e.target.style.cssText = position(settings());
        record(start);
        updateButtons();
        e.preventDefault();
        return;
      }
      action = {arrowleft:'prev',arrowright:'next'}[key];
    } else {
      action = {y:'edit-split',r:crop?'edit-adjust':'edit-crop','?':'keys'}[key];
      if (key==='escape') action = leveling ? 'edit-level' : crop ? 'edit-adjust' : split ? 'edit-split' : null;
      if (key==='enter' && crop && !e.target.closest('button')) action = 'edit-adjust';
    }
    if (action) { e.preventDefault(); run(action); }
  }
  return {page,art,thumbnail,definitions,command,help,shortcut};
})();
