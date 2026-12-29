'use strict';
const assert=require('node:assert/strict');
const tags=require('../web/tag-completion.js');
let checks=0;
function type(before,data='>',tail='',extra={}) {
  const start=before.length+data.length;
  return tags.complete({value:before+data+tail,start,end:start,inputType:'insertText',data,beforeValue:before+tail,beforeStart:before.length,beforeEnd:before.length,...extra});
}
function closes(before,name,tail='') {
  const result=type(before,'>',tail);assert.equal(result?.value,before+'></'+name+'>'+tail,before);assert.equal(result.start,before.length+1);assert.equal(result.end,result.start);checks++;
}
function skips(before,data='>',tail='',extra={}){assert.equal(type(before,data,tail,extra),null,before);checks++;}
closes('<div','div');closes('<div><div','div');closes('<MyComponent','MyComponent');closes('<my-widget','my-widget');
closes('<template>\n  <MyComponent :value="a > b" @click="count++"','MyComponent');
closes("<div title='a > b' data-other=\"<test>\"",'div');
for(const name of ['template','script','style'])closes('<'+name,name);
for(const name of 'area base br col embed hr img input link meta param source track wbr'.split(' '))skips('<'+name);
skips('<IMG');skips('<MyComponent /');skips('<div/');skips('</div');skips('<!doctype html');skips('<!-- <div');
skips('<div title="hello');skips("<div @click='a ");skips('{{ "<div');skips('{{ `hello <span');
skips('<script>const text="<div');skips('<script>// <div');skips('<script>/* <div');
skips('<style>.a::after { content:"<div');skips('<style>/* <div');skips('<textarea><div');
closes('<script>const text="<div>";</script><div','div');
closes('<style>/* <div> */</style><template><section','section');
closes('{{ ">" }}<p','p');closes('<!-- <span> --><div','div');
skips('<div','>','</div>');skips('<div','>','\n  </DIV>');
closes('<div><div','div','</div>');
skips('<div><div','>','</div></div>');
closes('<div><div><div','div','</div></div>');
skips('<div><div','>','</div><div></div></div>');
closes('<main><div><div','div','</div></main><div></div>');
closes('<div><div','div','</div><script>"</div>"</script>');
closes('<div><div','div','</div><!-- </div> -->');
skips('<div><section><div','>','</div></section></div>');
closes('<div','div','<span></span>');closes('<div','div','<div></div>');
skips('<div','>','',{inputType:'insertFromPaste'});skips('<div','>','',{inputType:'insertCompositionText'});skips('<div','>','',{isComposing:true});
skips('<div','>','',{beforeValue:'different'});
const nested=type('<div><MyComponent><','/');assert.equal(nested.value,'<div><MyComponent></MyComponent>');assert.equal(nested.start,nested.value.length);checks++;
skips('<','/');skips('<script>const a="<','/');skips('<div title="<','/');skips('{{ "<','/');
skips('<div><','/','div>');skips('<div><','/','</div>');skips('<div><','/','>');
function enter(value,start,expected,caret) {
  const result=tags.enter({value,start,end:start});assert.equal(result?.value,expected);assert.equal(result?.start,caret);checks++;
}
enter('<div></div>',5,'<div>\n  \n</div>',8);
enter('  <MyComponent></MyComponent>',15,'  <MyComponent>\n    \n  </MyComponent>',20);
enter('<script></script>',8,'<script>\n  \n</script>',11);
for(const [value,start] of [['<script>"<div></div>"</script>',13],['<style>/*<div></div>*/</style>',13],['<div>x</div>',5],['<!-- <div></div> -->',10]]) {
  assert.equal(tags.enter({value,start,end:start}),null);checks++;
}
console.log(`Tag completion: ${checks} checks passed`);
