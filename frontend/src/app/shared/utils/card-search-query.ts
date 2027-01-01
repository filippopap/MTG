export interface CardSearchCriteria {
  query: string; name: string; set: string; oracle: string; type: string;
  colors: string; colorMode: string; identity: string; identityMode: string;
  mv: string; mvOp: string; mana: string; power: string; powerOp: string;
  toughness: string; toughnessOp: string; loyalty: string; loyaltyOp: string;
  order: string; direction: string;
}
export interface CardSearchRequest { query: string; order: string; direction: string; }
export function newCardSearch(query = '', order = 'name', direction = 'asc'): CardSearchCriteria {
  return {query,name:'',set:'',oracle:'',type:'',colors:'',colorMode:'>=',identity:'',identityMode:'<=',
    mv:'',mvOp:'=',mana:'',power:'',powerOp:'=',toughness:'',toughnessOp:'=',loyalty:'',loyaltyOp:'=',order,direction};
}
const quote = (s: string) => '"' + s.trim().replace(/["\\]/g, ' ').trim() + '"';
export function cardSearchRequest(f: CardSearchCriteria): CardSearchRequest {
  const tokens: string[] = [];
  if (f.query.trim()) tokens.push('(' + f.query.trim() + ')');
  for(const [key,value] of [['name',f.name],['s',f.set],['o',f.oracle],['t',f.type],['m',f.mana]]) {
    if(value.trim()) {
      if(key==='o' && !value.includes('"')) {
        // Unquoted oracle words can occur in any order.
        for(const word of value.trim().split(/\s+/)) tokens.push('o:'+quote(word));
      } else tokens.push(key+':'+quote(value));
    }
  }
  for(const [key,value,op] of [['c',f.colors,f.colorMode],['id',f.identity,f.identityMode]]) {
    if(value) tokens.push(key+(value==='C'?'=':op)+value.toLowerCase());
  }
  for(const [key,value,op] of [['mv',f.mv,f.mvOp],['pow',f.power,f.powerOp],['tou',f.toughness,f.toughnessOp],['loyalty',f.loyalty,f.loyaltyOp]]) {
    if(value != null && String(value).trim() && Number.isFinite(Number(value))) tokens.push(key+op+Number(value));
  }
  return {query:tokens.join(' '),order:f.order,direction:f.direction};
}
