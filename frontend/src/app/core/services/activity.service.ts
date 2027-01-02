import { Injectable, computed, signal } from '@angular/core';

export interface ActivityTask {
  key: string;
  label: string;
  state: 'running' | 'queued';
  detail?: string;
  count: number;
}
interface RequestTask extends ActivityTask { background: boolean }

@Injectable({providedIn: 'root'})
export class ActivityService {
  private sequence = 0;
  readonly requests = signal<RequestTask[]>([]);
  readonly server = signal<ActivityTask[]>([]);
  readonly unavailable = signal(false);
  readonly tasks = computed(() => [...this.server(), ...this.requests().filter(t=>t.label!=='Simulazione mana' || !this.server().some(s=>s.key==='mana-simulation'))]);
  readonly count = computed(() => this.tasks().reduce((n,t) => n+t.count,0));

  start(path: string, method: string, background: boolean): () => void {
    const route = path.split('?')[0];
    // Monitoring requests must not create self-perpetuating activity.
    if (route === '/activity' || (method === 'GET' && /(?:\/status$|\/spellbook\/(?:batch|catalog)$)/.test(route))) return () => {};
    const label = this.label(route, method);
    const key = 'request-'+(++this.sequence);
    this.requests.update(tasks => [...tasks,{key,label,state:'running',background,count:1}]);
    return () => this.requests.update(tasks => tasks.filter(t => t.key!==key));
  }
  clearServer() { this.server.set([]); this.unavailable.set(false); }
  private label(path: string, method: string): string {
    if (path === '/cards/prices/visible') return 'Aggiornamento prezzi Cardmarket';
    if (path === '/cards/refresh') return 'Aggiornamento dati carte';
    if (path.endsWith('/details')) return 'Dettagli e ruling carta';
    if (path.endsWith('/salt')) return 'Salt score EDHREC';
    if (path.endsWith('/printings')) return 'Stampe e illustrazioni';
    if (path.endsWith('/combo-collection')) return 'Verifica combo nella collezione';
    if (path.includes('/combo-')) return 'Dati carte delle combo';
    if (path.endsWith('/mana-simulation')) return 'Simulazione mana';
    if (path.endsWith('/analysis')) return 'Analisi combo e bracket';
    if (path.endsWith('/power')) return 'Calcolo power esterno';
    if (path.includes('/spellbook/')) return 'Avvio elaborazione Spellbook';
    if (path.includes('/catalog/')) return 'Aggiornamento catalogo';
    if (path.startsWith('/decks')) return method==='GET'?'Caricamento mazzi':'Operazione sul mazzo';
    if (path.startsWith('/practice')) return 'Tavolo di prova';
    if (path.startsWith('/collection')) return 'Collezione';
    if (path.startsWith('/research') || path.startsWith('/cards')) return 'Ricerca e dati carte';
    if (path.startsWith('/typical') || path.startsWith('/edhrec')) return 'Caricamento EDHREC';
    if (path==='/session' || path==='/login' || path==='/logout' || path==='/register') return 'Sessione utente';
    return 'Richiesta applicazione';
  }
}
