'use strict';
(function(root) {
  const voids=new Set('area base br col embed hr img input link meta param source track wbr'.split(' '));
  const rawNames=new Set(['script','style','textarea','title']);
  const nameStart=c=>!!c&&/[A-Za-z]/.test(c);
  const namePart=c=>!!c&&/[\w:.-]/.test(c);
  function interpolationEnd(value,start,limit) {
    let quote='',comment='';
    for(let i=start+2;i<limit;i++) {
      const c=value[i],next=value[i+1];
      if(comment==='line'){if(c==='\n')comment='';continue;}
      if(comment==='block'){if(c==='*'&&next==='/'){comment='';i++;}continue;}
      if(quote){if(c==='\\')i++;else if(c===quote)quote='';continue;}
      if(c==='"'||c==="'"||c==='`'){quote=c;continue;}
      if(c==='/'&&next==='/'){comment='line';i++;continue;}
      if(c==='/'&&next==='*'){comment='block';i++;continue;}
      if(c==='}'&&next==='}')return i+2;
    }
    return -1;
  }
  // Read markup only. Raw element contents and Vue expressions never become tags.
  function scan(value,limit,from=0,ancestors=[],onTag=null) {
    const stack=ancestors.slice();let i=from,last=null;
    while(i<limit) {
      const raw=stack.length&&rawNames.has(stack[stack.length-1].lower)?stack[stack.length-1]:null;
      if(raw) {
        const close=new RegExp('</'+raw.lower+'(?=[\\s>])','ig');close.lastIndex=i;
        const match=close.exec(value);
        if(!match||match.index>=limit)return {stack,last,blocked:true};
        i=match.index;
      } else if(value.startsWith('{{',i)) {
        const end=interpolationEnd(value,i,limit);
        if(end<0)return {stack,last,blocked:true};i=end;continue;
      }
      if(value[i]!=='<'){i++;continue;}
      const tokenStart=i;
      if(value.startsWith('<!--',i)) {
        const end=value.indexOf('-->',i+4);
        if(end<0||end+3>limit)return {stack,last,blocked:true};i=end+3;continue;
      }
      if(value.startsWith('<![CDATA[',i)) {
        const end=value.indexOf(']]>',i+9);
        if(end<0||end+3>limit)return {stack,last,blocked:true};i=end+3;continue;
      }
      const declaration=value[i+1]==='!'||value[i+1]==='?';
      const closing=value[i+1]==='/';let j=i+(closing?2:1);
      if(!declaration&&!nameStart(value[j])) {
        if(closing&&j===limit)return {stack,last,closingStart:i,blocked:false};
        i++;continue;
      }
      const nameFrom=j;while(j<limit&&namePart(value[j]))j++;
      const name=value.slice(nameFrom,j),lower=name.toLowerCase();
      if(!declaration&&j<limit&&!/[\s/>]/.test(value[j])){i++;continue;}
      let quote='',end=-1;
      for(;j<limit;j++) {
        const c=value[j];
        if(quote){if(c===quote)quote='';continue;}
        if(c==='"'||c==="'"){quote=c;continue;}
        if(c==='>'){end=j+1;break;}
        if(c==='<')break;
      }
      if(end<0)return {stack,last,blocked:true};
      i=end;
      if(declaration)continue;
      const selfClosing=/\/\s*>$/.test(value.slice(tokenStart,end));
      last={name,lower,start:tokenStart,end,closing,selfClosing};
      if(onTag)onTag(last,stack);
      if(closing) {
        const index=stack.map(tag=>tag.lower).lastIndexOf(lower);
        if(index>=0)stack.length=index;
      } else if(!selfClosing&&!voids.has(lower))stack.push(last);
    }
    return {stack,last,blocked:false};
  }
  function followingClose(value,start,name,ancestors=null) {
    const match=/^\s*<\/([\w:.-]+)\s*>/.exec(value.slice(start));
    const lower=name.toLowerCase();
    if(!match||match[1].toLowerCase()!==lower)return false;
    if(!ancestors)return true;
    // A single following </div> may already belong to an outer <div>.
    // Count explicit closes for the existing lineage, excluding new siblings.
    const needed=ancestors.filter(tag=>tag.lower===lower).length;let found=0;
    scan(value,value.length,start,ancestors,(tag,stack)=>{
      if(!tag.closing||tag.lower!==lower)return;
      const index=stack.map(open=>open.lower).lastIndexOf(lower);
      if(index>=0&&stack[index].start<start)found++;
    });
    return found>=needed;
  }
  function complete(options) {
    const {value,start,end,inputType,data,beforeValue,beforeStart,beforeEnd,isComposing}=options;
    if(isComposing||inputType!=='insertText'||start!==end||!['>','/'].includes(data)||value[start-1]!==data)return null;
    if(typeof beforeValue==='string') {
      const from=beforeStart??start-1,to=beforeEnd??from;
      if(value!==beforeValue.slice(0,from)+data+beforeValue.slice(to)||start!==from+1)return null;
    }
    const parsed=scan(value,start);
    if(data==='/') {
      if(parsed.blocked||parsed.closingStart!==start-2||!parsed.stack.length)return null;
      const tag=parsed.stack[parsed.stack.length-1];
      if(followingClose(value,start,tag.name)||/^[\w:.>/-]/.test(value.slice(start)))return null;
      const suffix=tag.name+'>';
      return {value:value.slice(0,start)+suffix+value.slice(start),start:start+suffix.length,end:start+suffix.length};
    }
    const tag=parsed.last;
    if(parsed.blocked||!tag||tag.end!==start||tag.closing||tag.selfClosing||voids.has(tag.lower)||followingClose(value,start,tag.name,parsed.stack))return null;
    return {value:value.slice(0,start)+'</'+tag.name+'>'+value.slice(start),start,end:start};
  }
  function enter({value,start,end,indent='  ',isComposing}) {
    if(isComposing||start!==end)return null;
    const parsed=scan(value,start),tag=parsed.last;
    if(parsed.blocked||!tag||tag.end!==start||tag.closing||tag.selfClosing||voids.has(tag.lower))return null;
    const close=/^<\/([\w:.-]+)\s*>/.exec(value.slice(start));
    if(!close||close[1].toLowerCase()!==tag.lower)return null;
    const parent=/^[\t ]*/.exec(value.slice(value.lastIndexOf('\n',start-1)+1,start))[0];
    const child=parent+indent,insertion='\n'+child+'\n'+parent,caret=start+1+child.length;
    return {value:value.slice(0,start)+insertion+value.slice(start),start:caret,end:caret};
  }
  const api={complete,enter};
  if(typeof module==='object'&&module.exports)module.exports=api;
  if(root)root.StudioTags=api;
})(typeof window==='object'?window:null);
