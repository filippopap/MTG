/* DOM contract for EDHREC's three views, without network/browser dependencies. */
const assert=require("node:assert/strict"),fs=require("node:fs"),vm=require("node:vm");
class Node{
 constructor(tag,cls="",text=""){this.tagName=tag.toUpperCase();this.className=cls;this.textContent=text;this.children=[];this.dataset={};this.attributes={};this.classList={toggle:(n,on)=>{this.className=this.className.split(" ").filter(x=>x&&x!==n).concat(on?[n]:[]).join(" ")}}}
 append(...c){this.children.push(...c.filter(x=>x!=null))}
 replaceChildren(...c){this.children=[];this.append(...c)}
 setAttribute(name,value){this.attributes[name]=value}
}
const walk=(n,fn)=>[n,...n.children.flatMap(x=>walk(x,fn))].filter(fn);
const byText=(n,t)=>walk(n,x=>x.textContent===t)[0],byClass=(n,t)=>walk(n,x=>x.className.split(" ").includes(t));
const body=new Node("div"),calls=[];
const r={name:"Green",card:{id:"g",name:"Green",type:"Creature",price_eur:2,game_changer:false},pct:75,lift:1.2,synergy:null,num:120,owned:2,in_deck:0,group:"Creatures"};
const payload={source:"cache",total:160,views:{comparison:"Elenco",suggestions:"Griglia"},comparison:[{...r}],suggestions:[{...r}]};
const context={
 deck:{id:1,metrics:{total:99,lands:35,avg:3,covered:40,curve:{},types:{}},value:{price:"10 €"}},
 el:(...args)=>new Node(...args),add:(n,...c)=>(n.append(...c),n),button:(t,fn,c="")=>Object.assign(new Node("button",c,t),{onclick:fn}),
 image:c=>new Node("img","",c.name),price:c=>c?.price_eur==null?"—":c.price_eur+" €",money:c=>new Node("span","money",c?.price_eur+" €"),
 select:(values,value)=>Object.assign(new Node("select"),{values,value}),input:(type,value)=>Object.assign(new Node("input"),{type,value}),label:(t,n)=>{let l=new Node("label","",t);l.append(n);return l},
 metric:()=>new Node("div"),layouts:{view:["Elenco","Griglia","Griglia dettagliata"]},openModal:()=>body,renderDeck:()=>{},toast:()=>{},compareDialog:()=>{},renderDetails:(panel,e)=>panel.append(new Node("h2","",e.card.name)),
 api:async(path,method,payload_)=>{calls.push({path,method,payload:payload_});return path.endsWith("/edhrec")?payload:path.endsWith("/view")?{}:context.deck}
};
vm.createContext(context);vm.runInContext(fs.readFileSync("web/js/statistics.js","utf8"),context);
(async()=>{
 vm.runInContext("statsDialog()",context);
 await byText(body,"EDHREC confronto").onclick();
 assert.equal(byClass(body,"edhrec-row").length,1);
 let view=byText(body,"Vista").children[0];view.value="Griglia";await view.onchange();
 let tile=byClass(body,"edhrec-tile")[0];assert.equal(tile.children.length,1);assert.equal(tile.children[0].tagName,"IMG");
 tile.onclick();assert.equal(tile.attributes["aria-pressed"],"true");
 assert.equal(byText(body,"Dettagli carta").disabled,false);
 view.value="Griglia dettagliata";await view.onchange();
 assert.ok(byText(body,"Inclusione: 75.0%"));assert.ok(byText(body,"Cardmarket: 2 €"));
 await byText(body,"EDHREC suggerimenti").onclick();
 tile=byClass(body,"edhrec-tile")[0];assert.equal(tile.children.length,1);
 tile.onclick();await byText(body,"+ Aggiungi al Main").onclick();
 assert.ok(byText(body,"Nessuna carta da visualizzare"));
 assert.equal(calls.find(x=>x.path.endsWith("/entries")).payload.card_id,"g");
 assert.equal(calls.filter(x=>x.path.endsWith("/view")).length,2);
 console.log("EDHREC DOM contract: three views, separate preferences, selection and add OK");
})().catch(err=>{console.error(err);process.exitCode=1});
