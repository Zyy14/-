'use strict';
(() => {
  const startHTML = '<div id="app">\n  <h1>Hello World!</h1>\n</div>';
  const startSFC = '<template>\n  <h1>Hello World!</h1>\n</template>';
  const starters = () => ({'composition-html':startHTML,'options-html':startHTML,'composition-sfc':startSFC,'options-sfc':startSFC});
  const initial = {version:3, sources:starters(), previousSources:null, api:'composition', format:'html', ratio:48, width:'', background:'dark', sidebarCollapsed:false};
  let state = {...initial, sources:starters()}, booted = false, composing = false, loading = false;
  let timer, saveTimer, generation = 0, activeToken = '';
  let miniMode = false, miniEditing = true, pinned = false;
  const $ = id => document.getElementById(id);
  const native = (action, value) => window.webkit?.messageHandlers?.native?.postMessage({action, value});
  const escapeScript = text => text.replace(/<\/script/gi, '<\\/script');
  const key = () => state.api + '-' + state.format;
  const capture = () => { if (!loading) state.sources[key()] = $('code').value; };
  let histories = new Map(), shownKey = '', pendingInput = null, compositionBefore = null, interaction = 0, previewFocus = null;
  const editorSnapshot = () => {
    const editor=$('code');
    return {value:editor.value,start:editor.selectionStart,end:editor.selectionEnd,direction:editor.selectionDirection,top:editor.scrollTop,left:editor.scrollLeft};
  };
  const baseline = value => ({value,start:0,end:0,direction:'none',top:0,left:0});
  function historyFor(name=key()) {
    if(!histories.has(name))histories.set(name,{entries:[baseline(state.sources[name])],index:0,group:null});
    return histories.get(name);
  }
  function historyButtons() {
    const history=historyFor();
    $('undo').disabled=history.index===0; $('redo').disabled=history.index===history.entries.length-1;
  }
  function rememberSelection() {
    if(shownKey!==key())return;
    const history=historyFor(), snapshot=editorSnapshot();
    if(history.entries[history.index].value===snapshot.value)history.entries[history.index]=snapshot;
  }
  function trimHistory() {
    let bytes=()=>Array.from(histories.values()).reduce((sum,h)=>sum+h.entries.reduce((n,s)=>n+s.value.length*2+96,0),0);
    for(const history of histories.values())while(history.entries.length>100&&history.index>0){history.entries.shift();history.index--;}
    while(bytes()>8*1024*1024){
      const history=Array.from(histories.values()).find(h=>h.index>0);
      if(history){history.entries.shift();history.index--;continue;}
      const redo=Array.from(histories.values()).find(h=>h.entries.length>1);
      if(!redo)break;redo.entries.pop();
    }
  }
  function recordEdit(snapshot,type='programmatic',before=null,name=key(),now=Date.now()) {
    const history=historyFor(name), current=history.entries[history.index];
    if(current.value===snapshot.value){history.entries[history.index]=snapshot;historyButtons();return;}
    const typing=type==='insertText'&&before&&before.start===before.end&&snapshot.start===snapshot.end;
    const group=typing&&history.group&&now>=history.group.time&&now-history.group.time<=600&&history.group.end===before.start&&history.index===history.entries.length-1;
    if(before&&before.value===current.value&&!group)history.entries[history.index]=before;
    history.entries.splice(history.index+1);
    if(group)history.entries[history.index]=snapshot;
    else {history.entries.push(snapshot);history.index++;}
    history.group=typing?{time:now,end:snapshot.end}:null;
    trimHistory();historyButtons();
  }
  function restoreSelection(snapshot) {
    const editor=$('code');editor.setSelectionRange(snapshot.start,snapshot.end,snapshot.direction);
    editor.scrollTop=snapshot.top;editor.scrollLeft=snapshot.left;numbers();
  }
  function focusEditor() {
    if(miniMode&&!miniEditing){miniEditing=true;setMini(true);}
    $('code').focus({preventScroll:true});return true;
  }
  function travelHistory(direction) {
    if(composing)return false;
    const history=historyFor(), index=history.index+direction;
    if(index<0||index>=history.entries.length)return false;
    focusEditor();
    rememberSelection();history.group=null;history.index=index;
    const snapshot=history.entries[index];$('code').value=snapshot.value;restoreSelection(snapshot);
    pendingInput=null;edited();historyButtons();return true;
  }
  const undo=()=>travelHistory(-1), redo=()=>travelHistory(1);
  function replaceSource(name,value) {
    if(name===shownKey)rememberSelection();
    recordEdit(baseline(value),'programmatic',null,name);state.sources[name]=value;
  }
  function numbers() {
    const editor = $('code'), before = editor.value.slice(0, editor.selectionStart).split('\n');
    $('lines').textContent = Array.from({length:editor.value.split('\n').length}, (_,i) => i+1).join('\n');
    $('lines').scrollTop = editor.scrollTop;
    $('position').textContent = `${before.length}:${before[before.length-1].length+1}`;
  }
  function showEditor() {
    for (const button of document.querySelectorAll('[data-tab]')) {
      button.hidden = button.dataset.tab !== state.format;
      button.setAttribute('aria-selected', !button.hidden); button.tabIndex = button.hidden ? -1 : 0;
    }
    for (const button of document.querySelectorAll('[data-api]')) button.setAttribute('aria-pressed', button.dataset.api === state.api);
    for (const button of document.querySelectorAll('[data-format]')) button.setAttribute('aria-pressed', button.dataset.format === state.format);
    $('apiChoice').value = state.api; $('formatChoice').value = state.format;
    const changed=shownKey!==key();
    if(changed||$('code').value!==state.sources[key()]){
      $('code').value=state.sources[key()];
      restoreSelection(historyFor().entries[historyFor().index]);
    }
    shownKey=key();historyButtons();
    $('code').setAttribute('aria-label', state.format === 'sfc' ? 'App.vue 单文件组件代码' : 'index.html 完整页面代码');
    $('hint').textContent = state.format === 'html'
      ? 'index.html · HTML、style 和 script 写在同一文件；支持从 vue 导入。'
      : state.api === 'composition' ? 'App.vue · 组合式使用 <script setup>，从 vue 导入。' : 'App.vue · 选项式使用 <script> 与 export default。';
    $('previousDraft').hidden = !state.previousSources;
    numbers();
  }
  function save() {
    if (!booted) return;
    capture(); $('saveStatus').textContent = '保存中…'; native('save',JSON.stringify(state));
  }
  function chooseMode(type, value) {
    capture();rememberSelection();historyFor().group=null;state[type] = value; showEditor(); run(); save();
  }
  function loadStarter() {
    capture(); state.previousSources = {...state.sources};
    replaceSource(key(),state.format === 'html' ? startHTML : startSFC);
    showEditor(); run(); save();
  }
  function swapPrevious() {
    if (!state.previousSources) return;
    capture(); const previous = state.previousSources; state.previousSources = {...state.sources};
    for(const name of Object.keys(previous))replaceSource(name,previous[name]);
    showEditor(); run(); save();
  }
  function documentHTML(snapshot, token = '') {
    const palette = {dark:['#303030','#eeeeee','dark'],light:['#e5e5e5','#242424','light'],white:['#fff','#242424','light']};
    const colors = palette[snapshot.background] || palette.dark;
    const source = snapshot.sources[snapshot.api+'-'+snapshot.format];
    let body, head = '', scripts = [];
    if (snapshot.format === 'html') {
      const compiled = window.StudioHTML.compile(source);
      body = compiled.bodyHTML; head = compiled.headHTML; scripts = compiled.scripts;
    } else {
      const compiled = window.StudioSFC.compile(source);
      body = '<div id="app"></div>'; head = `<style>${compiled.css.replace(/<\/style/gi,'<\\/style')}</style>`;
      scripts = [{code:`Vue.createApp(${compiled.componentCode}).mount('#app');`,module:true}];
    }
    const report = `window.__previewError='';window.__studioReport=(type,message)=>{if(type==='error')window.__previewError=String(message);parent.postMessage({studioToken:${JSON.stringify(token)},type,message:String(message)},'*')};window.addEventListener('error',e=>__studioReport('error',e.message));window.addEventListener('unhandledrejection',e=>__studioReport('error',e.reason));const __originalCreateApp=Vue.createApp;Vue.createApp=(...args)=>{const app=__originalCreateApp(...args);app.config.errorHandler=e=>__studioReport('error',e);app.config.warnHandler=m=>__studioReport('error',m);return app};`;
    const scriptTags = scripts.map(script => {
      const executable = script.module ? `(async()=>{try{\n${script.code}\n}catch(e){__studioReport('error',e)}})()` : script.code;
      return `<script>${escapeScript(executable)}<\/script>`;
    }).join('\n');
    const override = snapshot.background === 'code' ? '' : `html,body{background:${colors[0]} !important;color-scheme:${colors[2]};min-height:100%;}`;
    return `<!doctype html><html lang="zh-CN"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline' 'unsafe-eval'; style-src 'unsafe-inline'; img-src data: https:; font-src data: https:; connect-src 'none'; form-action 'none'; base-uri 'none'"><style>html{color-scheme:${colors[2]}}body{background:${colors[0]};color:${colors[1]};font-family:Arial,sans-serif}</style>${head}<style>${override}</style></head><body>${body}<script>${escapeScript(window.VUE_SOURCE)}<\/script><script>${escapeScript(report)}<\/script>${scriptTags}<script>setTimeout(()=>__studioReport('ready',''),0)<\/script></body></html>`;
  }
  function showError(message) { $('error').hidden=false; $('error').textContent=message; $('renderStatus').textContent='请检查代码'; }
  function run() {
    capture(); activeToken = `${++generation}-${Math.random().toString(36).slice(2)}`;
    previewFocus=document.activeElement===$('code')?{snapshot:editorSnapshot(),interaction,token:activeToken}:null;
    $('error').hidden=true; $('error').textContent=''; $('renderStatus').textContent='更新中…';
    try { $('preview').srcdoc=documentHTML(state,activeToken); } catch(error) { showError(error.message || String(error)); }
  }
  function protectEditorFocus() {
    const guard=previewFocus,editor=$('code');
    if(!guard||guard.token!==activeToken||guard.interaction!==interaction||document.activeElement!==$('preview')||(miniMode&&!miniEditing))return;
    const current=editorSnapshot(),saved=guard.snapshot;
    if(current.value===saved.value&&current.start===saved.start&&current.end===saved.end){editor.focus({preventScroll:true});restoreSelection(saved);}
  }
  $('preview').addEventListener('load',protectEditorFocus);
  $('preview').addEventListener('pointerenter',()=>{interaction++;});
  window.addEventListener('message',event=>{
    if(event.source!==$('preview').contentWindow || event.data?.studioToken!==activeToken)return;
    if(event.data.type==='error')showError(event.data.message); else if($('error').hidden)$('renderStatus').textContent='已更新';
    protectEditorFocus();
  });
  function resize(ratio) { state.ratio=Math.min(75,Math.max(25,ratio)); $('editorPane').style.height=state.ratio+'%'; $('splitter').setAttribute('aria-valuenow',Math.round(state.ratio)); }
  function applyWidth(value,persist=true) {
    let width='';
    if(String(value).trim()!==''){
      const number=Math.round(Number(value));
      if(!Number.isFinite(number)||number<240||number>3840){$('width').setCustomValidity('请输入 240 到 3840 之间的像素宽度，或留空。');$('width').reportValidity();return false;}
      width=String(number);
    }
    $('width').setCustomValidity('');state.width=width;$('width').value=width;$('preview').style.width=width?width+'px':'100%';
    $('widthHint').textContent=width?`${width} px · 超出窗口可横向滚动`:'留空填满窗口';if(persist)save();return true;
  }
  function setSidebar(collapsed,persist=true){
    state.sidebarCollapsed=collapsed;$('sidebar').classList.toggle('collapsed',collapsed);$('toggleSidebar').setAttribute('aria-expanded',!collapsed);
    const label=collapsed?'展开左侧栏':'收起左侧栏';$('toggleSidebar').setAttribute('aria-label',label);$('toggleSidebar').title=label;if(persist)save();
  }
  function setMini(enabled) {
    const editorFocused=document.activeElement===$('code');
    capture(); miniMode = enabled === true;
    document.body.classList.toggle('mini-mode', miniMode);
    document.body.classList.toggle('mini-editing', miniMode && miniEditing);
    $('miniEdit').setAttribute('aria-pressed', miniEditing);
    const editLabel = miniEditing ? '收起编辑区' : '展开编辑区';
    $('miniEdit').setAttribute('aria-label', editLabel); $('miniEdit').title = editLabel;
    if(editorFocused&&miniMode&&!miniEditing)$('miniEdit').focus({preventScroll:true});
  }
  function toggleMini() {
    if (window.webkit?.messageHandlers?.native) native('toggleMini', '');
    else setMini(!miniMode);
  }
  function setPinned(enabled) {
    pinned = enabled === true;
    $('miniPin').setAttribute('aria-pressed', pinned);
    $('miniPin').setAttribute('aria-label', pinned ? '取消窗口置顶' : '窗口置顶');
    $('miniPin').title = pinned ? '取消窗口置顶' : '窗口置顶';
  }
  function legacySources(draft) {
    const result=starters(), template=typeof draft.html==='string'?draft.html:startHTML, css=typeof draft.css==='string'?draft.css:'';
    const setup=typeof draft.js==='string'?draft.js:'return {};';
    const options=(typeof draft.optionsJS==='string'?draft.optionsJS:'return {};').replace(/\bexport\s+default\s+/,'return ');
    for(const api of ['composition','options']){
      const component=api==='composition'?`{setup(){\n${setup}\n}}`:`(function(){\n${options}\n})()`;
      result[api+'-html']=`<script type="module">\nimport * as Vue from 'vue'\nconst { createApp } = Vue\ncreateApp(${component}).mount('#app')\n<\/script>\n\n<div id="app">\n${template}\n</div>\n\n<style>\n${css}\n</style>`;
      const sfc=api==='composition'?draft.sfcComposition:draft.sfcOptions;
      result[api+'-sfc']=typeof sfc==='string'&&sfc?sfc:`<script>\nexport default ${component}\n<\/script>\n\n<template>\n${template}\n</template>\n\n<style>\n${css}\n</style>`;
    }
    return result;
  }
  function validSources(value){return value&&typeof value==='object'&&Object.keys(starters()).every(name=>typeof value[name]==='string');}
  function restoreState(draft){
    const next={...initial,sources:starters()};
    if(draft&&typeof draft==='object'){
      if(['composition','options'].includes(draft.api))next.api=draft.api;if(['html','sfc'].includes(draft.format))next.format=draft.format;
      if(typeof draft.ratio==='number'&&Number.isFinite(draft.ratio))next.ratio=draft.ratio;
      const width=String(draft.width||'').replace(/px$/,'');if(Number(width)>=240&&Number(width)<=3840)next.width=width;
      if(['dark','light','white','code'].includes(draft.background))next.background=draft.background;next.sidebarCollapsed=draft.sidebarCollapsed===true;
      if(validSources(draft.sources)){next.sources={...draft.sources};if(validSources(draft.previousSources))next.previousSources={...draft.previousSources};}
      else if(typeof draft.html==='string'){
        const migrated=legacySources(draft);
        const oldExample=draft.html.includes('MY LITTLE PLAYGROUND')||draft.html=== '<div class="hello">\n  <h1>{{ title }}</h1>\n  <p>上方写内容，下方看样式。</p>\n  <button @click="count++">点一点 · {{ count }}</button>\n</div>';
        if(oldExample)next.previousSources=migrated;else next.sources=migrated;
      }
    }
    return next;
  }
  $('toggleSidebar').addEventListener('click',()=>setSidebar(!state.sidebarCollapsed));
  $('miniMode').addEventListener('click', toggleMini); $('miniRestore').addEventListener('click', toggleMini);
  $('miniEdit').addEventListener('click',()=>{miniEditing=!miniEditing;setMini(miniMode);if(miniEditing)$('code').focus({preventScroll:true});});
  $('miniPin').addEventListener('click',()=>{if(window.webkit?.messageHandlers?.native)native('togglePin','');else setPinned(!pinned);});
  for (const action of ['windowMinimize','windowMaximize','windowClose']) $(action).addEventListener('click',()=>native(action,''));
  $('apiChoice').addEventListener('change',()=>chooseMode('api',$('apiChoice').value));
  $('formatChoice').addEventListener('change',()=>chooseMode('format',$('formatChoice').value));
  $('starter').addEventListener('click',loadStarter);$('previousDraft').addEventListener('click',swapPrevious);
  $('splitter').addEventListener('pointerdown',event=>{$('splitter').setPointerCapture(event.pointerId);$('preview').style.pointerEvents='none';});
  $('splitter').addEventListener('pointermove',event=>{if(!$('splitter').hasPointerCapture(event.pointerId))return;const rect=$('workspace').getBoundingClientRect();resize((event.clientY-rect.top)/rect.height*100);});
  $('splitter').addEventListener('pointerup',event=>{$('splitter').releasePointerCapture(event.pointerId);$('preview').style.pointerEvents='';save();});
  $('splitter').addEventListener('lostpointercapture',()=>{$('preview').style.pointerEvents='';});
  $('splitter').addEventListener('keydown',event=>{if(['ArrowUp','ArrowDown','Home','End'].includes(event.key)){event.preventDefault();resize(event.key==='Home'?25:event.key==='End'?75:state.ratio+(event.key==='ArrowUp'?-3:3));save();}});
  for(const button of document.querySelectorAll('[data-api]'))button.addEventListener('click',()=>chooseMode('api',button.dataset.api));
  for(const button of document.querySelectorAll('[data-format]'))button.addEventListener('click',()=>chooseMode('format',button.dataset.format));
  function edited(){capture();numbers();clearTimeout(saveTimer);saveTimer=setTimeout(save,180);if(composing)return;clearTimeout(timer);timer=setTimeout(run,300);}
  $('code').addEventListener('beforeinput',event=>{
    if(event.inputType==='historyUndo'||event.inputType==='historyRedo'){event.preventDefault();(event.inputType==='historyUndo'?undo:redo)();return;}
    if(!composing){rememberSelection();pendingInput=editorSnapshot();}
  });
  $('code').addEventListener('input',event=>{
    if(!composing&&!event.isComposing){
      const editor=$('code'),completion=pendingInput&&window.StudioTags.complete({value:editor.value,start:editor.selectionStart,end:editor.selectionEnd,inputType:event.inputType,data:event.data,beforeValue:pendingInput.value,beforeStart:pendingInput.start,beforeEnd:pendingInput.end});
      if(completion){editor.value=completion.value;editor.setSelectionRange(completion.start,completion.end);}
      recordEdit(editorSnapshot(),completion?'autoTag':event.inputType||'input',pendingInput);
    }
    pendingInput=null;edited();
  });
  $('code').addEventListener('compositionstart',()=>{rememberSelection();historyFor().group=null;compositionBefore=editorSnapshot();composing=true;clearTimeout(timer);});
  $('code').addEventListener('compositionend',()=>{composing=false;recordEdit(editorSnapshot(),'composition',compositionBefore);compositionBefore=null;pendingInput=null;edited();});
  $('code').addEventListener('select',rememberSelection);
  $('code').addEventListener('scroll',()=>{$('lines').scrollTop=$('code').scrollTop;});$('code').addEventListener('keyup',numbers);$('code').addEventListener('click',numbers);
  $('code').addEventListener('keydown',event=>{
    if(event.key==='Enter'&&!composing&&!event.isComposing&&!event.metaKey&&!event.ctrlKey&&!event.altKey&&!event.shiftKey){
      const before=editorSnapshot(),completion=window.StudioTags.enter(before);
      if(completion){event.preventDefault();const editor=$('code');editor.value=completion.value;editor.setSelectionRange(completion.start,completion.end);pendingInput=null;recordEdit(editorSnapshot(),'autoTag',before);edited();return;}
    }
    if(event.key==='Tab'&&!composing){
      event.preventDefault();const before=editorSnapshot(),editor=$('code');
      editor.setRangeText('  ',editor.selectionStart,editor.selectionEnd,'end');
      recordEdit(editorSnapshot(),'insertTab',before);edited();
    }
  });
  document.addEventListener('keydown',event=>{
    if(event.key==='Tab')interaction++;
    if(document.activeElement!==$('code')||event.isComposing||composing||event.altKey||!(event.metaKey||event.ctrlKey))return;
    const command=event.key.toLowerCase();
    if(command==='z'||(command==='y'&&event.ctrlKey&&!event.metaKey)){
      event.preventDefault();(command==='y'||event.shiftKey?redo:undo)();
    }
  });
  const focusActions=new Set(['undo','redo','miniPin','miniMode','miniRestore','miniEdit','run','starter','previousDraft','export','toggleSidebar']);
  document.addEventListener('pointerdown',event=>{
    interaction++;
    if(document.activeElement===$('code')&&focusActions.has(event.target.closest('button')?.id))event.preventDefault();
  },true);
  $('undo').addEventListener('click',()=>{focusEditor();undo();});$('redo').addEventListener('click',()=>{focusEditor();redo();});
  $('run').addEventListener('click',run);$('width').addEventListener('change',()=>applyWidth($('width').value));$('width').addEventListener('input',()=>$('width').setCustomValidity(''));
  $('width').addEventListener('keydown',event=>{if(event.key==='Enter'){event.preventDefault();applyWidth($('width').value);}});
  $('background').addEventListener('change',()=>{state.background=$('background').value;run();save();});
  function exportHTML(){capture();try{native('export',documentHTML(state));}catch(error){showError('无法导出：'+error.message);}}
  $('export').addEventListener('click',exportHTML);
  window.studio={
    run,save,exportHTML,setMini,setPinned,undo,redo,focusEditor,
    saved(ok){$('saveStatus').textContent=ok?'已保存到本机':'保存失败，请导出备份';},
    restore(draft){
      if(booted)return;loading=true;state=restoreState(draft);histories=new Map();shownKey='';showEditor();resize(state.ratio);applyWidth(state.width,false);setSidebar(state.sidebarCollapsed,false);$('background').value=state.background;
      loading=false;booted=true;$('saveStatus').textContent=draft?'已恢复本机草稿':'本机草稿 · 自动保存';run();
    },
    async selfTest(){
      const checks=[],before=JSON.parse(JSON.stringify(state)),historyBefore=histories,shownBefore=shownKey,selectionBefore=editorSnapshot(),miniBefore=miniMode,editingBefore=miniEditing,check=(name,passed,detail='')=>checks.push({name,passed:!!passed,...(passed?{}:{detail})});
      const probe=(source,format,expression,extra={})=>new Promise(resolve=>{
        const token='test-'+Math.random(),frame=document.createElement('iframe');frame.sandbox='allow-scripts';frame.hidden=true;let done=false;
        const finish=result=>{if(done)return;done=true;clearTimeout(timeout);window.removeEventListener('message',receive);frame.remove();resolve(result);};
        const receive=event=>{if(event.source===frame.contentWindow&&event.data?.probe===token)finish(event.data);};window.addEventListener('message',receive);
        const timeout=setTimeout(()=>finish({ok:false,error:'preview timeout'}),3500);
        const test=`setTimeout(async()=>{try{${expression};parent.postMessage({probe:${JSON.stringify(token)},ok:true},'*')}catch(e){parent.postMessage({probe:${JSON.stringify(token)},ok:false,error:String(e)},'*')}},100)`;
        const snapshot={...initial,...extra,format,sources:{...starters(),['composition-'+format]:source},api:'composition'};
        try{const html=documentHTML(snapshot);const end=html.lastIndexOf('</body>');frame.srcdoc=html.slice(0,end)+`<script>${escapeScript(test)}<\/script>`+html.slice(end);document.body.append(frame);}catch(error){finish({ok:false,error:String(error)});}
      });
      const verify=async(name,source,format,expression,extra)=>{const result=await probe(source,format,expression,extra);check(name,result.ok,result.error);};
      await verify('官方开始 HTML 原样渲染',startHTML,'html',`if(document.querySelector('h1').textContent!=='Hello World!')throw Error('Hello World');if(document.querySelector('article'))throw Error('custom demo remained')`);
      const composition='<script type="module">import { createApp, ref } from "vue";createApp({setup(){const count=ref(0);return {count}}}).mount("#app")<\/script><div id="app"><button @click="count++">{{count}}</button></div>';
      await verify('官方 HTML 组合式导入与挂载',composition,'html',`const b=document.querySelector('button');b.click();await Vue.nextTick();if(b.textContent!=='1')throw Error('reactivity')`);
      const options='<script type="module">import {createApp} from "vue";createApp({data(){return {title:"Options"}}}).mount("#app")<\/script><div id="app"><h1>{{title}}</h1></div>';
      await verify('官方 HTML 选项式 data',options,'html',`if(document.querySelector('h1').textContent!=='Options')throw Error('data')`);
      const setupSFC='<script setup>import { ref } from "vue";const count=ref(1)<\/script><template><button class="test" @click="count++">{{count}}</button></template><style scoped>.test{padding:17px}</style>';
      await verify('标准 script setup 与 scoped 样式',setupSFC,'sfc',`const b=document.querySelector('button');b.click();await Vue.nextTick();if(b.textContent!=='2'||getComputedStyle(b).paddingTop!=='17px')throw Error('setup or scoped')`);
      await verify('标准单文件选项式','<script>export default {data(){return {title:"Options"}}}<\/script><template><h1>{{title}}</h1></template>','sfc',`if(document.querySelector('h1').textContent!=='Options')throw Error('SFC')`);
      await verify('同文件 HTML CSS 与底色覆盖','<style>body{background:white!important;color:#123456}h1{padding:19px}</style>'+startHTML,'html',`if(getComputedStyle(document.body).backgroundColor!=='rgb(48, 48, 48)'||getComputedStyle(document.querySelector('h1')).paddingTop!=='19px')throw Error('style')`);
      await verify('白底切换保留文字色','<style>body{color:#123456}</style>'+startHTML,'html',`if(getComputedStyle(document.body).backgroundColor!=='rgb(255, 255, 255)'||getComputedStyle(document.body).color!=='rgb(18, 52, 86)')throw Error('palette')`,{background:'white'});
      await verify('跟随代码背景','<style>body{background:#123456}</style>'+startHTML,'html',`if(getComputedStyle(document.body).backgroundColor!=='rgb(18, 52, 86)')throw Error('source background')`,{background:'code'});
      await verify('模块运行错误提示','<script type="module">throw Error("test failure")<\/script>'+startHTML,'html',`if(!window.__previewError.includes('test failure'))throw Error('error missing')`);
      await verify('预览来源隔离',startHTML,'html',`let blocked=false;try{void parent.document.body}catch(e){blocked=true}if(!blocked)throw Error('parent access')`);
      state={...initial,sources:starters()};histories=new Map();shownKey='';showEditor();check('HTML 仅显示 index.html',!$('tab-html').hidden&&$('tab-sfc').hidden&&document.querySelectorAll('[data-tab]:not([hidden])').length===1);
      $('code').value='<h1>我的代码</h1>';capture();chooseMode('format','sfc');check('单文件显示 App.vue',!$('tab-sfc').hidden&&$('tab-html').hidden&&$('code').value===startSFC);
      chooseMode('api','options');check('四种模式初始内容与网页一致',$('code').value===startSFC);chooseMode('format','html');chooseMode('api','composition');check('切换模式保留手写内容',$('code').value==='<h1>我的代码</h1>');
      loadStarter();check('开始示例为 Hello World',$('code').value===startHTML);swapPrevious();check('可恢复之前的草稿',$('code').value==='<h1>我的代码</h1>');
      const migrated=restoreState({html:'<h1>{{title}}</h1>',js:'return {title:"旧稿"}',css:'h1{color:red}'});check('旧版编辑内容转换为完整 HTML',migrated.sources['composition-html'].includes(".mount('#app')")&&migrated.sources['composition-html'].includes('旧稿'));
      const legacyDefault=restoreState({html:'<article>MY LITTLE PLAYGROUND</article>',js:'return {}'});check('旧默认示例替换且保留恢复副本',legacyDefault.sources['composition-html']===startHTML&&!!legacyDefault.previousSources);
      applyWidth('414',false);check('自定义预览宽度',$('preview').style.width==='414px');applyWidth('',false);check('自适应预览宽度',$('preview').style.width==='100%');
      setSidebar(true,false);check('侧栏收起',$('toggleSidebar').getAttribute('aria-expanded')==='false');setSidebar(false,false);check('侧栏展开',$('toggleSidebar').getAttribute('aria-expanded')==='true');
      check('导出内置离线 Vue',documentHTML({...initial,sources:starters()}).includes('Vue.createApp'));
      const sourceBeforeMini=$('code').value, sourcesBeforeMini=JSON.stringify(state.sources), frameBeforeMini=$('preview'), generationBeforeMini=generation;
      miniEditing=true;setMini(true);check('迷你模式默认显示编辑区',document.body.classList.contains('mini-mode')&&getComputedStyle($('editorPane')).display!=='none');
      check('迷你模式无标题栏文字',getComputedStyle(document.querySelector('.previewPane .sectionbar')).display==='none'&&!document.querySelector('.miniBrand'));
      check('窗口操作均为右上角图标',Array.from(document.querySelectorAll('.actionIcons button')).every(button=>!!button.querySelector('svg')&&!button.textContent.trim()&&!!button.getAttribute('aria-label')));
      setPinned(true);check('置顶图标反馈状态',$('miniPin').getAttribute('aria-pressed')==='true');setPinned(false);
      $('miniEdit').click();check('迷你窗口可收起编辑',getComputedStyle($('editorPane')).display==='none');$('miniEdit').click();check('迷你窗口可展开编辑',getComputedStyle($('editorPane')).display!=='none');
      setMini(false);check('迷你切换保留代码与原始预览',$('code').value===sourceBeforeMini&&JSON.stringify(state.sources)===sourcesBeforeMini&&$('preview')===frameBeforeMini&&generation===generationBeforeMini);
      setMini(true);if(!miniEditing)$('miniEdit').click();
      const miniToken='mini-edit-'+Math.random();
      const miniRendered=new Promise(resolve=>{
        const timeout=setTimeout(()=>{window.removeEventListener('message',receive);resolve(false);},2200);
        const receive=event=>{if(event.source===$('preview').contentWindow&&event.data?.miniEditTest===miniToken){clearTimeout(timeout);window.removeEventListener('message',receive);resolve(event.data.text==='迷你编辑成功');}};
        window.addEventListener('message',receive);
      });
      state.format='html';showEditor();
      $('code').value=`<h1>迷你编辑成功</h1><script>parent.postMessage({miniEditTest:${JSON.stringify(miniToken)},text:document.querySelector('h1').textContent},'*')<\/script>`;
      $('code').dispatchEvent(new Event('input',{bubbles:true}));
      check('迷你窗口输入代码后实时更新预览',await miniRendered);
      clearTimeout(timer);clearTimeout(saveTimer);
      miniEditing=true;setMini(false);state={...initial,sources:starters()};histories=new Map();shownKey='';showEditor();focusEditor();
      const editor=$('code'), input=(text,type='insertText')=>{
        editor.dispatchEvent(new InputEvent('beforeinput',{bubbles:true,cancelable:true,inputType:type,data:text}));
        editor.setRangeText(text,editor.selectionStart,editor.selectionEnd,'end');
        editor.dispatchEvent(new InputEvent('input',{bubbles:true,inputType:type,data:text}));
      };
      editor.setSelectionRange(3,3);input('a');input('b');
      check('连续输入合并并恢复撤销光标',undo()&&editor.value===startHTML&&editor.selectionStart===3);
      check('重做恢复输入和光标',redo()&&editor.value===startHTML.slice(0,3)+'ab'+startHTML.slice(3)&&editor.selectionStart===5);
      input('PASTE','insertFromPaste');undo();check('粘贴为独立历史',editor.value.includes('ab')&&!editor.value.includes('PASTE'));
      input('x');check('分支编辑清除重做',!redo()&&$('redo').disabled);
      const compositionStart=editor.value;
      editor.dispatchEvent(new CompositionEvent('compositionstart',{bubbles:true}));
      input('中','insertCompositionText');input('文','insertCompositionText');
      editor.dispatchEvent(new CompositionEvent('compositionend',{bubbles:true,data:'中文'}));
      undo();check('输入法整次组合只撤销一步',editor.value===compositionStart);redo();check('输入法可重做',editor.value.includes('中文'));
      const selection=editor.selectionStart;showEditor();check('相同内容显示不重置光标',editor.selectionStart===selection);
      const historyLength=historyFor().entries.length, snapshot=editorSnapshot();
      recordEdit({...snapshot,value:snapshot.value+'1',start:snapshot.end+1,end:snapshot.end+1},'insertText',snapshot,key(),1000);
      const timed=historyFor().entries[historyFor().index];
      recordEdit({...timed,value:timed.value+'2',start:timed.end+1,end:timed.end+1},'insertText',timed,key(),1701);
      check('超过600毫秒输入分组',historyFor().entries.length===historyLength+2);
      // Return the textarea to the synthetic history's current snapshot before exercising UI actions.
      editor.value=historyFor().entries[historyFor().index].value;capture();focusEditor();
      const pinDown=new PointerEvent('pointerdown',{bubbles:true,cancelable:true});$('miniPin').dispatchEvent(pinDown);setPinned(true);
      check('置顶操作保留编辑焦点',pinDown.defaultPrevented&&document.activeElement===editor);setPinned(false);
      setMini(true);setMini(false);check('布局切换保留编辑焦点',document.activeElement===editor);
      const source=editor.value;chooseMode('format','sfc');chooseMode('format','html');undo();
      check('模式切换保留独立历史',editor.value!==source);redo();
      const beforeStarter=editor.value;loadStarter();undo();check('载入开始示例可撤销',editor.value===beforeStarter);
      const widthEvent=new KeyboardEvent('keydown',{key:'z',ctrlKey:true,bubbles:true,cancelable:true});$('width').focus();$('width').dispatchEvent(widthEvent);
      check('宽度输入保留原生撤销键',!widthEvent.defaultPrevented);
      const tagSeed=(value,caret=value.length)=>{state.sources[key()]=value;histories.delete(key());showEditor();focusEditor();editor.setSelectionRange(caret,caret);};
      tagSeed('<section');input('>');
      check('输入右尖括号自动补齐标签并保留中间光标',editor.value==='<section></section>'&&editor.selectionStart===9&&editor.selectionEnd===9);
      check('自动标签与右尖括号一次撤销',undo()&&editor.value==='<section'&&editor.selectionStart===8);
      check('自动标签重做恢复内容与光标',redo()&&editor.value==='<section></section>'&&editor.selectionStart===9);
      const enterTag=new KeyboardEvent('keydown',{key:'Enter',bubbles:true,cancelable:true});editor.dispatchEvent(enterTag);
      check('空标签对回车插入子级缩进',enterTag.defaultPrevented&&editor.value==='<section>\n  \n</section>'&&editor.selectionStart===12);
      check('标签回车一次撤销重做',undo()&&editor.value==='<section></section>'&&editor.selectionStart===9&&redo()&&editor.value==='<section>\n  \n</section>'&&editor.selectionStart===12);
      tagSeed('<MyComponent @click="count > 0"');input('>');check('Vue 组件和含比较符属性补齐',editor.value==='<MyComponent @click="count > 0"></MyComponent>');
      tagSeed('<div');input('>','insertFromPaste');check('粘贴右尖括号不补齐',editor.value==='<div>');
      tagSeed('<div');editor.dispatchEvent(new CompositionEvent('compositionstart',{bubbles:true}));input('>','insertCompositionText');editor.dispatchEvent(new CompositionEvent('compositionend',{bubbles:true,data:'>'}));check('输入法提交不触发标签补齐',editor.value==='<div>');
      for(const prefix of ['<script>const text="<div','<style>/* <div']){tagSeed(prefix);input('>');check(prefix.startsWith('<script>')?'脚本字符串不补齐标签':'CSS 注释不补齐标签',editor.value===prefix+'>');}
      tagSeed('<div');input('>');input('child');undo();check('标签后的文字保持独立撤销',editor.value==='<div></div>');
      clearTimeout(timer);clearTimeout(saveTimer);pendingInput=null;composing=false;
      miniEditing=editingBefore;setMini(miniBefore);state=before;histories=historyBefore;shownKey=shownBefore;showEditor();restoreSelection(selectionBefore);resize(state.ratio);applyWidth(state.width,false);setSidebar(state.sidebarCollapsed,false);$('background').value=state.background;run();return {passed:checks.every(item=>item.passed),checks};
    }
  };
  native('ready','');if(!window.webkit?.messageHandlers?.native)window.studio.restore(null);
})();
