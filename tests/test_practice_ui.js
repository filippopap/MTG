/* Lightweight DOM-contract checks without requiring a browser installation.
   Run from the project root with node tests/test_practice_ui.js. */
const assert=require("node:assert/strict"),fs=require("node:fs"),vm=require("node:vm");
class Node {
 constructor(tag,cls="",text=""){this.tag=tag;this.className=cls;this.textContent=text;this.children=[];this.hidden=false;this.classList={add:n=>{if(!this.className.split(" ").includes(n))this.className+=" "+n},remove:n=>{this.className=this.className.split(" ").filter(x=>x!==n).join(" ")},toggle:(n,on)=>on?this.classList.add(n):this.classList.remove(n)}}
 append(...c){this.children.push(...c.filter(x=>x!=null))}
 replaceChildren(...c){this.children=[];this.append(...c)}
 focus(){}
}
const main=new Node("main"),modal=new Node("dialog"),body=new Node("div");
function walk(node,fn){return [node,...node.children.filter(x=>x instanceof Node).flatMap(x=>walk(x,fn))].filter(fn)}
const byClass=(node,name)=>walk(node,x=>x.className.split(" ").includes(name));
const byText=(node,text)=>walk(node,x=>x.textContent===text);
let modalTitle="",calls=[];
const context={
 main,modal,deck:{id:1,name:"Test"},gameSelected:[],game:{turn:1,phase:"Main",player_life:40,ghost_life:40,library:91,mulligans:0,lanes:["Creature","Permanenti non creatura","Terre"],zones:{Campo:[],Mano:[{uid:1,card:{name:"Card",id:"c"},counters:{}}],Comando:[],Cimitero:[],Esilio:[]},mana:{W:0},log:[],options:{show_mana:false,show_actions:false}},
 el:(...args)=>new Node(...args),add:(parent,...children)=>(parent.append(...children),parent),
 button:(text,fn,cls="")=>{const b=new Node("button",cls,text);b.onclick=fn;return b},
 heading:(text)=>new Node("h1","",text),metric:(text)=>new Node("div","metric",text),image:()=>new Node("img"),
 setPage:()=>main.replaceChildren(),select:()=>new Node("select"),toast:()=>{},openModal:name=>{modalTitle=name;body.replaceChildren();return body},
 input:(type,value="")=>Object.assign(new Node("input"),{type,value}),label:(text,n)=>{const label=new Node("label","",text);label.append(n);return label},
 check:(name,checked)=>[new Node("label","",name),{checked}],Z:{Mazzo:"Main"},compareDialog:()=>{},openDeck:()=>{},
 api:async(path,method,payload)=>{calls.push({path,method,payload});return {recognized:[{name:"Card",quantity:1,zone:"Mazzo"}],missing:[]}},
 $:q=>q===".practice-board"?byClass(main,"practice-board")[0]:walk(main,n=>n.id===q.slice(1))[0]
};
vm.createContext(context);
vm.runInContext(fs.readFileSync("web/js/practice.js","utf8"),context);
vm.runInContext("renderPractice()",context);
assert.equal(byClass(main,"practice-mana").length,0);
assert.equal(byClass(main,"practice-action-bar").length,0);
const commands=byClass(main,"practice-commands")[0],tools=byClass(main,"practice-tools")[0];
for(const name of ["Pesca","STAP tutti","+ Pedina","Dado","Scarta random"])assert.equal(byText(commands,name).length,1);
for(const name of ["−","+","Adatta","Opzioni"])assert.equal(byText(tools,name).length,1);
const card=byClass(main,"practice-tile")[0].children[0];
card.onclick();
assert.equal(byText(main,"Azioni carta")[0].hidden,false);
card.oncontextmenu({preventDefault(){}});
assert.match(modalTitle,/Azioni carta/);
assert.equal(byText(body,"Gioca").length,1);
context.game.options.show_actions=true;context.game.options.show_mana=true;
vm.runInContext("renderPractice()",context);
assert.equal(byClass(main,"practice-mana").length,1);
assert.equal(byClass(main,"practice-action-bar").length,1);
assert.equal(byText(byClass(main,"practice-action-bar")[0],"Gioca").length,1);
byText(byClass(main,"practice-tools")[0],"+")[0].onclick();
assert.equal(byClass(main,"zoom-160").length,1);
byText(byClass(main,"practice-tools")[0],"Adatta")[0].onclick();
assert.equal(byClass(main,"zoom-auto").length,1);
vm.runInContext(fs.readFileSync("web/js/decks.js","utf8"),context);
(async()=>{
 vm.runInContext("importDialog('deck')",context);
 const footer=byClass(body,"import-footer")[0];
 assert.equal(byText(footer,"Verifica lista").length,1);
 await byText(footer,"Verifica lista")[0].onclick();
 assert.equal(byClass(body,"import-result").length,1);
 assert.equal(byText(footer,"Importa carte riconosciute").length,1);
 assert.equal(byText(footer,"Modifica lista").length,1);
 assert.equal(calls[0].payload.commit,false);
 console.log("Web DOM contract: optional bars, contextual actions, zoom and fixed import footer OK");
})().catch(err=>{console.error(err);process.exitCode=1});
