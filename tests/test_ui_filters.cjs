const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const html=fs.readFileSync('app/ui/index.html','utf8');
const nodes=new Map();const $=key=>{if(!nodes.has(key))nodes.set(key,{checked:false,value:'0',textContent:'',disabled:false,hidden:false,events:{},addEventListener(event,fn){this.events[event]=fn}});return nodes.get(key)};
const S={filter_by_reviews:false,min_reviews:0};
const api=()=>({choose_folder:async()=>'/output',choose_browser:async()=>'/chrome',recent:async()=>[]});
const ctx=vm.createContext({$,S,api,BROWSERS:[],renderRecent:()=>{}});
const code=html.slice(html.indexOf('function readOptions()'),html.indexOf("$('#openDir').onclick"));
vm.runInContext(code,ctx);
(async()=>{
 $('#fReviews').checked=true;$('#fReviews').onchange();
 $('#fMinReviews').value='20';$('#fMinReviews').events.input();
 await $('#pickDir').onclick();
 assert.equal(S.filter_by_reviews,true);assert.equal(S.min_reviews,'20');
 assert.equal($('#fReviews').checked,true);assert.equal($('#fMinReviews').value,'20');
 $('#fReviews').checked=false;$('#fReviews').onchange();
 assert.equal(S.filter_by_reviews,false);assert.equal($('#fMinReviews').disabled,true);
 console.log('Filter survives folder selection and tracks checkbox/input: OK');
})().catch(err=>{console.error(err);process.exitCode=1});
