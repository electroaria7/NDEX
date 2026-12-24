'use strict';

const studio = document.querySelector('#studio');
const dialog = document.querySelector('dialog');
const notice = document.querySelector('#notice');
const paths = {
  sliders: 'M3 6h4m4 0h10M3 12h11m4 0h3M3 18h5m4 0h9M11 6a2 2 0 1 1-4 0 2 2 0 1 1 4 0Zm7 6a2 2 0 1 1-4 0 2 2 0 1 1 4 0Zm-6 6a2 2 0 1 1-4 0 2 2 0 1 1 4 0Z',
  crop: 'M6 2v14a2 2 0 0 0 2 2h14M2 6h14a2 2 0 0 1 2 2v14',
  reset: 'M3 5v6h6M3.1 10.2A9 9 0 1 1 5 18',
  split: 'M12 2v20M9 5H4q-1 0-1 1v12q0 1 1 1h5m6 0h5q1 0 1-1V6q0-1-1-1h-5M6 12h3m6 0h3',
  level: 'M3 7h18v10H3zM7 7v4m5-4v2m5-2v4',
  swap: 'M3 8h17l-4-4M21 16H4l4 4',
  backup: 'M4 5a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2l2 10M4 5 2 15m3-2h14a3 3 0 0 1 3 3v2a3 3 0 0 1-3 3H5a3 3 0 0 1-3-3v-2a3 3 0 0 1 3-3Zm12 4h1m-5 0h.1',
  photos: 'M8 3h11q2 0 2 2v11q0 2-2 2H8q-2 0-2-2V5q0-2 2-2ZM6 14l4-4 4 4 3-3 4 4M3 7v11q0 3 3 3h11M16 7h.01',
  layers: 'm12 2 10 5-10 5L2 7ZM2 12l10 5 10-5M2 17l10 5 10-5',
  frame: 'M8 3H4q-1 0-1 1v4m13-5h4q1 0 1 1v4m0 8v4q0 1-1 1h-4m-8 0H4q-1 0-1-1v-4M7 7h10v10H7z',
  keyboard: 'M4 5h16a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2Zm2 4h.1m3.9 0h.1m3.9 0h.1m3.9 0h.1M6 12h.1m3.9 0h.1m3.9 0h.1m3.9 0h.1M8 15h8',
  history: 'M3 11a9 9 0 1 1 2 7M3 5v6h6m3-4v5l3 2',
  gear: 'M10 2h4l.6 2.5 2 .9 2.4-1.2 2.5 3.5-1.8 2 .2 2.7 2 1.6-1.8 4-2.6-.4-2.1 1.6-.4 2.5H9l-.5-2.5-2-1.6-2.6.4L2 14l2.1-1.6.2-2.7-1.8-2L5 4.2l2.4 1.2 2-.9ZM15.4 12a3.4 3.4 0 1 1-6.8 0 3.4 3.4 0 1 1 6.8 0Z',
  folder: 'M4 5h5l2 2h9a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V7q0-2 2-2Z',
  grid: 'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
  view: 'M4 4h16q1 0 1 1v14q0 1-1 1H4q-1 0-1-1V5q0-1 1-1ZM3 16l5-5 5 5 3-3 5 5M16 9h.1',
  compare: 'M3 5h7v14H3zm11 0h7v14h-7z',
  expand: 'M3 9V4a1 1 0 0 1 1-1h5m6 0h5a1 1 0 0 1 1 1v5m0 6v5a1 1 0 0 1-1 1h-5m-6 0H4a1 1 0 0 1-1-1v-5',
  plus: 'M5 12h14M12 5v14', minus: 'M5 12h14',
  left: 'm15 5-7 7 7 7', right: 'm9 5 7 7-7 7', down: 'm5 9 7 7 7-7',
  arrow: 'M4 12h16m-6-6 6 6-6 6', x: 'M5 5l14 14M5 19 19 5',
  more: 'M4.5 12h.1m7.4 0h.1m7.4 0h.1',
  pick: 'M5 21V4c5-5 9 4 15 0v11c-6 4-10-5-15 0',
  maybe: 'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0ZM12 7.5v5l3 1.5',
  reject: 'M5 5l14 14M5 19 19 5',
  star: 'm12 2 3.05 6.32 6.95.96-5.03 4.88L18.2 21 12 17.72 5.8 21l1.23-6.84L2 9.28l6.95-.96Z',
  camera: 'M4 7h3l2-3h6l2 3h3q2 0 2 2v9q0 2-2 2H4q-2 0-2-2V9q0-2 2-2Zm12 6a4 4 0 1 1-8 0 4 4 0 1 1 8 0Z',
  lens: 'M3 12a9 9 0 1 1 18 0 9 9 0 0 1-18 0Zm4 0a5 5 0 1 1 10 0 5 5 0 0 1-10 0Zm3 0q.1-1.5 1.8-2',
  sort: 'M4 5h10M4 10h7M4 15h4m10-9v14m-4-4 4 4 4-4',
  info: 'M3 12a9 9 0 1 1 18 0 9 9 0 0 1-18 0Zm9-1v5m0-9v.1',
  tick: 'm4 12 5 5L20 6',
  save: 'M12 3v12m-5-5 5 5 5-5M4 15v4q0 2 2 2h12q2 0 2-2v-4',
  undo: 'M9 5 3 11l6 6m-6-6h11q7 0 7 8',
  redo: 'M15 5l6 6-6 6m6-6H10q-7 0-7 8',
  card: 'M5 21V9l6-6h8v18ZM12 6v3m4-3v3',
  gridSmall: 'M5 6h14v12H5z',
  file: 'M5 3h9l5 5v13H5zM14 3v6h5M9 13h6m-6 4h6'
};
function icon(name, size = 18, filled = false) {
  return `<svg aria-hidden="true" class="i-${name}" width="${size}" height="${size}" viewBox="0 0 24 24"
    fill="${filled ? 'currentColor' : 'none'}" stroke="currentColor" stroke-width="${name === 'more' ? 3.6 : 1.75}"
    stroke-linecap="round" stroke-linejoin="round"><path d="${paths[name]}"/></svg>`;
}
function tool(action, name, label, active = false, disabled = false, size = 18) {
  return `<button class="tool${active ? ' active' : ''}" data-do="${action}" title="${label}" aria-label="${label}"
    ${disabled ? 'disabled' : ''}>${icon(name, size)}</button>`;
}
const steps = [
  ['backup', '백업', 'NDEX One'], ['photos', '사진 선별', 'Image Manager'],
  ['layers', 'RAW 추출', 'Auto Selector'], ['sliders', 'RAW 편집', 'NDEX RAW'],
  ['frame', '프레임', 'NDEX Frame']
];
const statuses = { all: '전체', pick: '선택', maybe: '보류', reject: '제외' };
const keys = { pick: 'P', maybe: 'M', reject: 'X' };
const photos = [
  [0, 'pick', 5, '08:14:26', 24, '8.0', 200, 100, '브라이에스 호수의 나룻배'],
  [1, '', 0, '09:03:54', 70, '5.6', 500, 200, '안개에 싸인 산봉우리'],
  [2, 'maybe', 3, '11:29:08', 35, '8.0', 400, 100, '초록 언덕 위 산장'],
  [3, '', 0, '14:27:19', 56, '5.6', 250, 200, '숲속 굽이진 길'],
  [9, 'pick', 4, '18:24:12', 35, '8.0', 250, 100, '카디니 산맥의 노을을 바라보는 등산객'],
  [5, 'pick', 5, '18:29:06', 28, '5.6', 320, 200, '해 질 녘 능선을 걷는 등산객'],
  [4, 'reject', 0, '18:35:42', 70, '2.8', 800, 400, '알파인아이벡스'],
  [7, '', 0, '18:43:51', 70, '4.0', 200, 200, '숲 앞 작은 교회'],
  [6, 'maybe', 3, '18:54:01', 66, '5.6', 160, 400, '분홍빛 하늘 아래 산등성이'],
  [8, 'pick', 4, '19:03:08', 24, '8.0', 80, 400, '호수에 비친 트레 치메']
].map(([tile, mark, stars, time, mm, f, speed, iso, alt], id) => ({
  id, tile, mark, stars, time, mm, f, speed, iso, alt,
  name: `DSC0${4821 + id}`, mb: +(47.2 + (id * 17 % 31) / 10).toFixed(1), size: 90, include: true
}));

const state = {
  step: location.hash === '#select' ? 1 : 3, id: 4, mode: 'view', filter: 'all', sort: 'time', zoom: 0,
  compare: 5, focus: false, advance: true, badges: true, scale: 100, scroll: null, directJpg: false,
  folds: new Set(), channel: 'RGB', ratio: '3:4', color: '#ffffff', format: 'JPEG',
  xmp: true, verify: '파일 크기', duplicate: '건너뛰기'
};
const undo = [], redo = [], jobs = [];
const current = () => photos[state.id];
const picked = () => photos.filter(p => p.mark === 'pick');
const matches = () => picked().filter(p => p.include);
const frames = () => state.directJpg ? picked() : matches();
const zoomLevels = ['맞춤', '125%', '150%', '200%'];
const sorts = { time: '촬영 시간순', reverse: '최신순', rating: '별점 높은 순' };

function visible() {
  if (state.step === 0) return photos;
  if (state.step === 4) return frames();
  if (state.step === 3) return matches();
  if (state.step === 2) return picked();
  const list = photos.filter(p => state.filter === 'all' || p.mark === state.filter);
  if (state.sort === 'rating') list.sort((a,b) => b.stars - a.stars);
  if (state.sort === 'reverse') list.reverse();
  return list;
}

// Use a single contact sheet for the nine supporting shots.
function photo(p) {
  const pos = p.tile === 9 ? 'hero' : 'sheet';
  return `<span class="photo ${pos}" role="img" aria-label="${p.alt}"
    style="--x:${p.tile % 3 * 50}%;--y:${Math.floor(p.tile / 3) * 50}%"></span>`;
}
function header() {
  return `<header>
    <button class="brand" data-do="home" aria-label="NDEX 작업 홈" title="작업 홈"><span></span></button>
    <nav aria-label="작업 단계">${steps.map(([name, label], i) => `
      ${i ? icon('right', 13) : ''}
      <button data-do="step-${i}" ${state.step === i ? 'aria-current="step"' : ''}>
        ${icon(name,19)}<span>${label}</span>
      </button>`).join('')}</nav>
    <div class="utilities">
      ${tool('keys','keyboard','단축키 (?)')}${tool('history','history','작업 기록')}
      ${tool('settings','gear','환경 설정',false,false,19)}
    </div></header>`;
}
function toolbar(list) {
  const browse = state.step === 1;
  const viewer = browse && state.mode === 'view';
  return `<div class="toolbar">
    <button data-do="album" class="folder" title="촬영 폴더 정보">
      ${icon('folder',19)}<b>Dolomites 2026</b>${icon('down',14)}
    </button>
    <i></i><span class="position"><b>${list.indexOf(current()) + 1}</b> / ${list.length}</span>
    <div class="tools">
      ${browse ? `<div class="modes">
        ${tool('grid', 'grid', '격자 보기 (G)', state.mode === 'grid',false,16)}
        ${tool('view', 'view', '한 장 보기', viewer)}
        ${tool('compare', 'compare', '두 장 비교 (C)', state.mode === 'compare', list.length < 2)}
      </div>` : ''}
      ${viewer ? `<i></i><div class="zoom">
        ${tool('out','minus','축소',false,!state.zoom,15)}
        <button data-do="fit" title="화면에 맞춤">${zoomLevels[state.zoom]}</button>
        ${tool('in','plus','확대',false,state.zoom === 3,15)}
      </div>` : ''}
      ${browse ? `<i></i>${tool('focus','expand','집중 모드 (F)',false,!list.length)}` : ''}
    </div>
  </div>`;
}
function thumb(p, grid = false) {
  const marked = state.badges && p.mark;
  const active = state.id === p.id;
  const description = `${p.name} · ${statuses[p.mark] || '미분류'} · 별 ${p.stars}개`;
  return `<button class="thumb ${active ? 'selected' : ''}" aria-pressed="${active}" data-do="photo-${p.id}"
    title="${description}" aria-label="${description}">
    <span class="tile">${state.step >= 3 && !state.directJpg ? raw.thumbnail(p) : photo(p)}
      ${marked ? `<span class="badge ${p.mark}">${icon(p.mark,13,p.mark === 'pick')}</span>` : ''}
      ${state.badges && p.stars ? `<span class="tinyStars">${icon('star',10,true).repeat(p.stars)}</span>` : ''}
    </span>${grid ? `<span class="caption">${p.name}</span>` : ''}
  </button>`;
}
function strip(list) {
  const select = state.step === 1;
  return `<footer>
    <div class="stripControls">
      ${select ? `<div class="filters">${Object.entries(statuses).map(([key,label]) => `
        <button class="${key}" data-do="filter-${key}" aria-pressed="${state.filter === key}">
          ${key === 'all' ? '' : icon(key,15,key === 'pick')}${label}
          <span>${key === 'all' ? photos.length : photos.filter(p => p.mark === key).length}</span>
        </button>`).join('')}</div>` : `<b>선택한 사진 <span>${list.length}</span></b>`}
      <div class="sort">${select ? `<label>${icon('sort',16)}<select aria-label="사진 정렬" data-change="sort">
        ${options(sorts,state.sort)}</select>${icon('down',12)}</label><i></i>` : ''}
        ${icon('gridSmall',14)}<input type="range" aria-label="썸네일 크기" data-change="scale" min="80" max="165" value="${state.scale}">${icon('gridSmall',21)}
      </div>
    </div>
    <div class="film">${list.map(p => thumb(p)).join('')}</div>
  </footer>`;
}
function empty() {
  if (state.step >= 3 && picked().length) return `<div class="empty">${icon('layers',36)}<b>추출할 사진을 체크해 주세요</b>
    <button class="secondary" data-do="step-2">RAW 추출로 이동</button></div>`;
  return `<div class="empty">${icon('photos',36)}<b>${state.step === 1 ? '조건에 맞는 사진이 없습니다' : '선택한 사진이 없습니다'}</b>
    <button class="secondary" data-do="reset-filter">${state.step === 1 ? '전체 사진 보기' : '사진 선별로 이동'}</button></div>`;
}
function preview(list) {
  if (!list.length) return empty();
  const p = current();
  if (state.mode === 'grid' && !state.focus) return `<div class="grid">${list.map(p => thumb(p, true)).join('')}</div>`;
  const comparison = state.mode === 'compare' && !state.focus;
  const content = comparison ? [photos[state.compare], p].map((item,i) => `
    <div class="pair"><div class="imageBox">${photo(item)}</div>
      <button data-do="swap" title="기준 사진 바꾸기">${i ? '비교' : '기준'} · ${item.name}</button></div>`).join('') :
    `<div class="imageBox${state.zoom ? ' zoomed' : ''}" style="--zoom:${state.zoom ? parseInt(zoomLevels[state.zoom])/100 : 1}">${photo(p)}</div>`;
  return `<div class="stage ${comparison ? 'comparison' : ''}">
    ${tool('prev','left','이전 사진 (←)',false,list.length < 2,25)}
    <div class="viewport">${content}</div>
    ${tool('next','right','다음 사진 (→)',false,list.length < 2,25)}
  </div>`;
}

function toggle(key, text) {
  return `<label class="toggle"><span>${text}</span><input type="checkbox" role="switch" aria-label="${text}"
    data-change="${key}" ${state[key] ? 'checked' : ''}></label>`;
}
function marking(p) {
  return `<div class="marks">
    ${Object.entries(keys).map(([key,k]) => `<button class="${key}" data-do="mark-${key}"
      aria-pressed="${p.mark === key}" title="${statuses[key]} (${k})">${icon(key,16,p.mark === 'pick' && key === 'pick')}${statuses[key]}</button>`).join('')}
  </div>
  <div class="rating"><b>별점</b><div class="stars">${[1,2,3,4,5].map(n => `
    <button data-do="star-${n}" aria-label="별 ${n}개" title="별 ${n}개 (${n})" class="${p.stars >= n ? 'lit' : ''}">
      ${icon('star',21,true)}</button>`).join('')}</div></div>`;
}
function chart(p) {
  const samples = atob(histograms[p.tile]);
  const channels = ['R','G','B'];
  return `<svg class="chart" role="img" aria-label="${p.name} ${state.channel} 히스토그램" viewBox="0 0 256 256" preserveAspectRatio="none">
    ${channels.map((color,c) => {
      if (!['RGB',color].includes(state.channel)) return '';
      let d = 'M0 256';
      for (let i=0;i<256;i++) d += `L${i} ${256 - samples.charCodeAt(c*256+i)}`;
      return `<path class="${color}" d="${d}L256 256Z" vector-effect="non-scaling-stroke"/>`;
    }).join('')}</svg>`;
}
function section(id,title,inside,extra = '') {
  const open = !state.folds.has(id);
  return `<section class="${id}">
    <div class="sectionTitle">
      <button data-do="fold-${id}" aria-expanded="${open}">${title}${icon('down',15)}</button>${extra}
    </div>${open ? inside : ''}
  </section>`;
}
function info(p) {
  return `<div class="meta">${icon('camera',17)}Sony α7 IV</div>
    <div class="meta">${icon('lens',17)}FE 24-70mm F2.8 GM II</div>
    <div class="exposure"><span>${p.mm} mm</span><span>f/${p.f}</span><span>1/${p.speed} s</span><span>ISO ${p.iso}</span></div>
    <dl><dt>해상도</dt><dd>7,008 × 4,672</dd><dt>파일 크기</dt><dd>${p.mb.toFixed(1)} MB</dd></dl>`;
}
function details(p) {
  return `<div class="fileTitle"><div><h2>${p.name}</h2><span class="type">RAW + JPG</span>
      ${tool('actions','more','사진 작업')}</div>
    <time>2026. 09. 18. <span>·</span> ${p.time}</time></div>
    <section class="cull">
      <div class="sectionTitle"><b>사진 선별</b>${toggle('advance','자동 이동')}</div>
      ${marking(p)}
    </section>
    ${section('hist','히스토그램',chart(p),`<label class="channel">
      <select aria-label="히스토그램 채널" data-change="channel">
        ${options({RGB:'RGB',R:'Red',G:'Green',B:'Blue'},state.channel)}</select>${icon('down',12)}</label>`)}
    ${section('exif','촬영 정보',info(p))}`;
}
function action(label, action, disabled = false) {
  return `<button class="primary" data-do="${action}" ${disabled ? 'disabled' : ''}>${label}${icon('arrow',18)}</button>`;
}
function inspector(list) {
  return `<aside><div class="inspect">${list.length ? details(current()) : ''}</div>
    <div class="continue">${action(`선택한 ${picked().length}장 RAW 추출`, 'step-2', !picked().length)}</div>
  </aside>`;
}
function selection(list) {
  if (state.focus) return `<div class="focus">
    <div class="focusTop">${current().name} · ${list.indexOf(current())+1} / ${list.length}
      ${tool('focus','x','집중 모드 닫기 (Esc)')}</div>${preview(list)}
    <div class="focusBottom">${marking(current())}</div></div>`;
  return `<div class="workspace">
    <div class="desk">${toolbar(list)}${preview(list)}${strip(list)}</div>
    ${inspector(list)}
  </div>`;
}
function options(values, selected) {
  return Object.entries(values).map(([key, val]) =>
    `<option value="${key}" ${key === selected ? 'selected' : ''}>${val}</option>`).join('');
}
function field(label,key,choices) {
  return `<label class="field">${label}<select data-change="${key}">${options(choices, state[key])}</select></label>`;
}
function destination(label, path, symbol = 'folder') {
  return `<div class="destination">${icon(symbol,19)}<div><small>${label}</small><strong>${path}</strong></div></div>`;
}
function transfer(list) {
  const backup = state.step === 0;
  const count = backup ? list.length : matches().length;
  const content = backup ? `
    ${destination('원본 · SD 카드','SONY A7 IV (E:)','card')}
    ${destination('백업 폴더','D:&#92;Photos&#92;2026&#92;09&#92;0918','backup')}
    ${field('복사 검증','verify',{'파일 크기':'파일 크기','SHA-256':'SHA-256'})}
    ${field('중복 파일','duplicate',{'건너뛰기':'건너뛰기','이름 변경':'이름 변경'})}` : `
    ${destination('원본 폴더','D:&#92;Photos&#92;2026&#92;09&#92;0918')}
    ${destination('추출 폴더','D:&#92;Work&#92;Dolomites')}
    ${toggle('xmp','별점과 선택 정보 저장 (XMP)')}`;
  const rows = list.map(p => `<label class="match">
    ${backup ? '' : `<input type="checkbox" data-change="include" data-id="${p.id}" aria-label="${p.name} 추출" ${p.include ? 'checked' : ''}>`}
    ${photo(p)}<span>${p.name}${backup ? '' : '.JPG'}<small>${p.time}</small></span>
    <span class="matchType">${backup ? 'RAW + JPG' : icon('arrow',16)+p.name+'.ARW'}</span>
    <span class="matchSize">${p.mb.toFixed(1)} MB</span><span class="ok">${icon('tick',14)}${backup ? '준비됨' : '일치'}</span></label>`).join('');
  return `<div class="workspace">
    <div class="transfer"><div class="pageHeading"><h1>${backup ? '카드 백업' : 'RAW 원본 추출'}</h1>
      <span>${backup ? `Dolomites 2026 · 사진 ${count}장 · 파일 ${count*2}개` : `선택한 JPG ${list.length}장 · RAW ${list.length}장 일치`}</span></div>
      ${list.length ? `<div class="rows">${rows}</div>` : empty()}</div>
    <aside><div class="inspect"><section class="config"><h2>${backup ? '백업' : '추출'} 설정</h2>
      ${content}</section></div><div class="continue">${action(`${count}장 ${backup ? '백업' : '추출'}하기`, 'confirm', !count)}</div></aside>
  </div>`;
}
function dimensions() {
  const [w,h] = state.ratio.split(':').map(Number);
  return `1,080 × ${(1080*h/w).toLocaleString('en-US')}`;
}
function framing(list) {
  const p = current();
  const colors = {'#ffffff':'흰색', '#e1e1e1':'밝은 회색', '#818181':'회색', '#121212':'검은색'};
  return `<div class="workspace">
    <div class="desk">${toolbar(list)}
      ${list.length ? `<div class="stage framed">
        ${tool('prev','left','이전 사진',false,list.length < 2,25)}
        <div class="viewport"><div class="paper" style="--ratio:${state.ratio.replace(':','/')};background:${state.color}">
          ${state.directJpg ? photo(p) : raw.art(p)}</div></div>
        ${tool('next','right','다음 사진',false,list.length < 2,25)}
      </div>` : empty()}${strip(list)}</div>
    <aside><div class="inspect">
      <div class="fileTitle"><h2>프레임 · 내보내기</h2><time>${state.directJpg ? 'JPG' : 'RAW 편집본'} 미리보기 · ${list.length}장</time></div>
      ${list.length ? `<section class="config">
        <b>캔버스 비율</b><div class="ratios">
        ${['3:4','4:5','1:1'].map(r => `<button data-do="ratio-${r}" aria-pressed="${r === state.ratio}">${r}</button>`).join('')}</div>
        <b>배경색</b><div class="colors">
        ${Object.entries(colors).map(([c,n]) => `<button data-do="color-${c}" style="background:${c}"
          title="${n}" aria-label="${n}" aria-pressed="${state.color === c}"></button>`).join('')}</div>
        <label class="size">사진 크기 <output>${p.size}%</output><input type="range" data-change="size" min="50" max="100" value="${p.size}"></label>
        <button class="secondary" data-do="apply">모든 사진에 크기 적용</button>
      </section>
      <section class="config">
        ${field('출력 형식','format',{JPEG:'JPEG',PNG:'PNG',WebP:'WebP'})}
        <span class="spec">${dimensions()} px · sRGB</span>
        ${destination('저장 위치','D:&#92;Exports&#92;Dolomites')}
      </section>` : ''}</div>
      <div class="continue">${action(`${list.length}장 내보내기`,'confirm',!list.length)}</div>
    </aside></div>`;
}

function render(reveal = true) {
  const list = visible();
  if (list.length && !list.includes(current())) state.id = list[0].id;
  if (!list.length) state.focus = false;
  if (state.step === 1 && state.mode === 'compare') {
    if (list.length < 2) state.mode = 'view';
    else if (!list.includes(photos[state.compare]) || state.id === state.compare)
      state.compare = list[(list.indexOf(current()) + 1) % list.length].id;
  }
  const sameStep = studio.classList.contains('step' + state.step);
  const gridTop = studio.querySelector('.grid')?.scrollTop || 0;
  const panelTop = studio.querySelector('.inspect')?.scrollTop || 0;
  const tableTop = studio.querySelector('.transfer')?.scrollTop || 0;
  const focused = document.activeElement.dataset.do;
  const page = [transfer, selection, transfer, raw.page, framing][state.step];
  studio.className = `studio step${state.step}${state.focus ? ' cinema' : ''}`;
  studio.style.setProperty('--scale',state.scale/100);
  studio.innerHTML = (state.focus ? '' : header()) + page(list) +
    (state.step >= 3 && !state.directJpg ? raw.definitions(list) : '');
  if (focused) studio.querySelector(`[data-do="${focused}"]`)?.focus({preventScroll:true});
  if (sameStep && studio.querySelector('.inspect')) studio.querySelector('.inspect').scrollTop = panelTop;
  if (sameStep && studio.querySelector('.transfer')) studio.querySelector('.transfer').scrollTop = tableTop;
  const film = studio.querySelector('.film');
  if (film) {
    const thumb = film.querySelector('.selected');
    if (thumb && state.scroll === null) state.scroll = Math.max(0,thumb.offsetLeft - (film.clientWidth-thumb.offsetWidth)/2);
    film.scrollLeft = state.scroll || 0;
    film.onscroll = () => { state.scroll = film.scrollLeft; };
    film.onwheel = e => {
      if (film.scrollWidth > film.clientWidth && e.deltaY) {
        e.preventDefault();
        film.scrollLeft += e.deltaY;
      }
    };
  }
  const grid = studio.querySelector('.grid');
  if (grid) grid.scrollTop = gridTop;
  if (reveal) {
    for (const root of [film,grid]) {
      const selected = root?.querySelector('.selected');
      if (!selected) continue;
      if (!root.clientWidth) continue;
      if (root === grid) {
        const top = selected.offsetTop, bottom = top + selected.offsetHeight;
        if (top < root.scrollTop || bottom > root.scrollTop + root.clientHeight)
          root.scrollTop = top - 12;
      } else {
        const left = selected.offsetLeft, right = left + selected.offsetWidth;
        if (left < root.scrollLeft || right > root.scrollLeft + root.clientWidth)
          root.scrollLeft = left - (root.clientWidth-selected.offsetWidth)/2;
      }
    }
  }
  if (state.step === 4) studio.style.setProperty('--size', `${current().size}%`);
}
let noticeTimer;
function tell(message) {
  clearTimeout(noticeTimer);
  notice.textContent = message;
  noticeTimer = setTimeout(() => { notice.textContent = ''; }, 1900);
}
function modal(title,content) {
  dialog.innerHTML = `<div class="dialogTop"><h2 id="dialog-title">${title}</h2>${tool('close','x','닫기')}</div>${content}`;
  if (!dialog.open) dialog.showModal();
}
function entry(id, symbol, label, right = '', disabled = false) {
  return `<button class="entry" data-do="${id}" ${disabled ? 'disabled' : ''}>${icon(symbol)}${label}<small>${right}</small></button>`;
}
function startJob(kind) {
  const count = kind === 'xmp' ? picked().length : [photos.length,0,matches().length,0,frames().length][state.step];
  const label = kind === 'xmp' ? 'XMP 저장' : ['백업','','RAW 추출','','내보내기'][state.step];
  const detail = kind === 'xmp' ? '별점과 선별 정보를 XMP에 기록' :
    [`RAW + JPG · ${state.verify} 검증 · 중복 ${state.duplicate}`, '',
     `RAW 원본${state.xmp ? ' + XMP' : ''} · 일치한 파일만 복사`, '', `${state.format} · ${dimensions()} px · sRGB`][state.step];
  if (kind.startsWith('finish')) {
    jobs.unshift(`${label} · ${count}장`);
    modal(`${label} 미리보기 완료`, `<p>${count}장 · ${detail}</p><p>목업에서는 파일을 저장하지 않습니다.</p>
      ${action(['선별로 이동','','RAW 편집으로 이동','','확인'][state.step], ['step-1','','step-3','','close'][state.step])}`);
  } else {
    modal(`${count}장 ${label}`, `<p>${detail}</p><p>샘플 작업입니다. 실제 파일은 변경되지 않습니다.</p>
      ${action(`${label} 미리보기`,kind === 'xmp' ? 'finishXmp' : 'finish')}`);
  }
}
function showPanel(cmd) {
  switch (cmd) {
    case 'home':
      modal('NDEX 작업 홈', `<div class="session">${photo(current())}<div>Dolomites 2026<small>2026. 09. 18. · 10장</small></div></div>` +
        steps.map(([symbol,title,app],i) => entry(`step-${i}`,symbol,title,app)).join(''));
      break;
    case 'album':
      modal('촬영 폴더', `<div class="session">${photo(current())}<div>Dolomites 2026<small>2026. 09. 18. · 10장 · RAW + JPG</small></div></div>
        <p>D:&#92;Photos&#92;2026&#92;09&#92;0918</p>
        ${entry('step-0','backup','백업 보기')}${entry('home','photos','작업 홈')}`);
      break;
    case 'keys':
      if (state.step === 3) { raw.help(); break; }
      modal('사진 선별 단축키', `<dl>${[
        ['이전 · 다음 사진','←  →'],['선택 · 보류 · 제외','P  M  X'],['표시 해제','U'],['별점','0 – 5'],
        ['격자 · 두 장 비교','G  C'],['집중 모드','F'],['실행 취소 · 다시 실행','Ctrl Z  /  Ctrl Y'],
        ['닫기','Esc']].map(([label,key]) => `<dt>${label}</dt><dd><kbd>${key}</kbd></dd>`).join('')}</dl>`);
      break;
    case 'history':
      modal('작업 기록', jobs.length ? jobs.map(j => `<p>${j} · 미리보기 완료</p>`).join('') :
        '<p>아직 완료한 작업이 없습니다.</p><p>백업, 추출, 내보내기 미리보기를 마치면 여기에 표시됩니다.</p>');
      break;
    case 'settings':
      modal('환경 설정', `${toggle('advance','선별 후 다음 사진으로 자동 이동')}${toggle('badges','썸네일에 선별 표시와 별점 보기')}
        <p>샘플 사진으로 체험하는 목업입니다. 새로고침하면 처음 상태로 돌아갑니다.</p>`);
      break;
    case 'actions':
      modal('사진 작업', entry('undo','undo','실행 취소','Ctrl Z', !undo.length) + entry('redo','redo','다시 실행','Ctrl Y',!redo.length) +
        entry('xmp','file','선택한 사진 XMP 저장',`${picked().length}장`, !picked().length) +
        entry('step-3','sliders','RAW 편집에서 열기',`${matches().length}장`, !matches().length) +
        entry('jpg','frame','프레임에서 JPG 열기',`${picked().length}장`, !picked().length));
      break;
    case 'apply':
      modal('사진 크기 일괄 적용',`<p>선택한 ${frames().length}장의 크기를 모두 ${current().size}%로 맞춥니다.</p>${action('모두 적용','applyAll')}`);
      break;
    default: return false;
  }
  return true;
}
function move(delta) {
  const list = visible();
  if (list.length < 2) return;
  let index = list.indexOf(current());
  index = (index+delta+list.length)%list.length;
  if (state.mode === 'compare' && !state.focus && state.step === 1 && list.length > 2 && list[index].id === state.compare)
    index = (index+delta+list.length)%list.length;
  state.id = list[index].id;
}
function mark(field, value, advance) {
  const p = current(), list = visible();
  if (!list.length) return;
  if (p[field] !== value) {
    undo.push({id:p.id, field, before:p[field], after:value});
    redo.length = 0;
    p[field] = value;
  }
  if (!visible().includes(p)) {
    const rest = visible();
    if (rest.length) state.id = rest[list.indexOf(p) % rest.length].id;
  } else if (state.advance && advance && p !== list.at(-1)) move(1);
}
function restore(backward) {
  const change = (backward ? undo : redo).pop();
  if (!change) return;
  (backward ? redo : undo).push(change);
  const p = photos[change.id];
  p[change.field] = backward ? change.before : change.after;
  state.id = p.id;
  if (!visible().includes(p)) state.filter = 'all';
  tell(`${p.name} · ${backward ? '실행 취소' : '다시 실행'}`);
}
function run(action, keyboard = false) {
  const [cmd,value] = action.split('-');
  if (showPanel(cmd)) return;
  if (cmd === 'finishXmp') {
    jobs.unshift(`XMP 저장 · ${picked().length}장`);
    modal('XMP 저장 미리보기 완료','<p>목업에서는 파일을 저장하지 않습니다.</p>');
    return;
  }
  if (['confirm','finish','xmp'].includes(cmd)) return startJob(cmd);
  if (dialog.open) dialog.close();
  switch (cmd) {
    case 'close': return;
    case 'edit': return raw.command(value);
    case 'jpg':
    case 'step':
      state.directJpg = cmd === 'jpg';
      state.step = state.directJpg ? 4 : +value;
      state.zoom = 0;
      state.scroll = null;
      state.focus = false;
      if (state.step === 1) state.filter = 'all';
      break;
    case 'photo':
      if (state.mode === 'grid' && state.step === 1 && state.id === +value) state.mode = 'view';
      if (state.mode === 'compare' && state.compare === +value) state.compare = state.id;
      state.id = +value;
      break;
    case 'next': case 'prev': move(cmd === 'next' ? 1 : -1); break;
    case 'filter': state.filter = value; state.scroll = 0; break;
    case 'reset': state.step = 1; state.filter = 'all'; break;
    case 'fold':
      if (state.folds.has(value)) state.folds.delete(value);
      else state.folds.add(value);
      break;
    case 'compare':
      if (visible().length < 2) return;
      if (state.mode === 'compare') { state.mode = 'view'; break; }
      state.compare = state.id;
      move(1);
      state.mode = cmd;
      break;
    case 'grid': case 'view': state.mode = cmd; break;
    case 'swap': [state.compare,state.id] = [state.id,state.compare]; break;
    case 'focus': state.focus = !state.focus; break;
    case 'in': case 'out': state.zoom = Math.max(0, Math.min(3,state.zoom + (cmd === 'in' ? 1 : -1))); break;
    case 'fit': state.zoom = 0; break;
    case 'star': mark('stars', !keyboard && current().stars === +value ? 0 : +value,keyboard); break;
    case 'mark': mark('mark', !keyboard && current().mark === value ? '' : value,!!value); break;
    case 'undo': case 'redo': restore(cmd === 'undo'); break;
    case 'ratio': case 'color': state[cmd] = value; break;
    case 'applyAll': frames().forEach(p => p.size = current().size); tell('사진 크기를 모두 맞췄습니다'); break;
    default: return;
  }
  render(true);
}
// Keep the enlarged area inside the frame when panning with a mouse or touch.
studio.addEventListener('pointerdown', e => {
  const box = e.target.closest('.zoomed');
  if (!box) return;
  const magnification = parseInt(zoomLevels[state.zoom]) / 100 - 1;
  const startX = parseFloat(box.style.getPropertyValue('--cx') || '50');
  const startY = parseFloat(box.style.getPropertyValue('--cy') || '50');
  const origin = (initial, diff, length) => Math.max(0, Math.min(100, initial - 100*diff/(length*magnification))) + '%';
  box.setPointerCapture(e.pointerId);
  box.onpointermove = event => {
    box.style.setProperty('--cx',origin(startX,event.clientX-e.clientX,box.clientWidth));
    box.style.setProperty('--cy',origin(startY,event.clientY-e.clientY,box.clientHeight));
  };
  box.onlostpointercapture = () => { box.onpointermove = null; };
});
document.addEventListener('click', e => {
  const button = e.target.closest('button[data-do]');
  if (button) run(button.dataset.do);
});
document.addEventListener('input', e => {
  const control = e.target;
  const key = control.dataset.change;
  if (!key) return;
  if (key === 'size') {
    current().size = +control.value;
    studio.style.setProperty('--size',`${control.value}%`);
    studio.querySelector('output').value = `${control.value}%`;
  } else if (key === 'scale') {
    state.scale = +control.value;
    studio.style.setProperty('--scale',state.scale/100);
  } else {
    if (key === 'include') photos[control.dataset.id].include = control.checked;
    else state[key] = control.type === 'checkbox' ? control.checked : control.value;
    render(true);
    if (!dialog.open) studio.querySelector(`[data-change="${key}"]${key === 'include' ? `[data-id="${control.dataset.id}"]` : ''}`)?.focus({preventScroll:true});
  }
});
document.addEventListener('keydown', e => {
  if (!dialog.open && state.step === 3) return raw.shortcut(e);
  if (dialog.open || e.altKey || e.target.matches('select, input[type=range]')) return;
  const key = e.key.toLowerCase();
  const shortcuts = {
    arrowleft:'prev', arrowright:'next', arrowup:'prev', arrowdown:'next',
    p:'mark-pick', m:'mark-maybe', x:'mark-reject', u:'mark-',
    g:state.mode === 'grid' ? 'view' : 'grid', c:state.mode === 'compare' ? 'view' : 'compare',
    f:'focus', escape:state.focus ? 'focus' : 'view', '?':'keys'
  };
  const command = e.ctrlKey || e.metaKey ? ({z:e.shiftKey ? 'redo' : 'undo',y:'redo'})[key] :
    (/^[0-5]$/.test(key) ? `star-${key}` : shortcuts[key]);
  if (command && (state.step === 1 || (state.step === 4 && ['prev','next'].includes(command)))) {
    e.preventDefault();
    run(command,true);
  }
});
window.addEventListener('resize', () => {
  const film = studio.querySelector('.film');
  const thumb = film?.querySelector('.selected');
  if (thumb) film.scrollLeft = thumb.offsetLeft - (film.clientWidth-thumb.offsetWidth)/2;
});
