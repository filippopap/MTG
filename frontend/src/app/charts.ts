import {Component,Input} from '@angular/core';
import {CommonModule} from '@angular/common';

const COLORS:Record<string,string>={W:'#eee0b3',U:'#64a9e3',B:'#a28bbf',R:'#e37d73',G:'#68bc93',C:'#a9bdc9','?':'#73808e'};
export function chartRows(data:any,keys:string[],colors=false){return keys.map(k=>({label:k,value:Number(data?.[k]||0),color:colors?COLORS[k]:undefined}))}
@Component({selector:'studio-chart-bars',standalone:true,imports:[CommonModule],template:`
 <div class="studio-chart" [class.chart-vertical]="vertical" role="group" [attr.aria-label]="label">
 @for(r of rows;track r.label){<div class="chart-column" [attr.aria-label]="r.label+': '+r.value"><span class="chart-label">{{r.label}}</span><div class="chart-track"><div class="chart-fill" [style.height.%]="vertical?100*r.value/max:null" [style.width.%]="vertical?100:100*r.value/max" [style.background]="r.color||'var(--accent)'"></div></div><b>{{r.value}}</b></div>}
 </div>`})
export class ChartBars{
 @Input() rows:{label:string;value:number;color?:string}[]=[];@Input() vertical=false;@Input() scaleMax=0;@Input() label='';
 get max(){return Math.max(1,this.scaleMax,...this.rows.map(r=>r.value))}
}
