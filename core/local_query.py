"""Local Scryfall-style deck search. AND by whitespace, OR, groups, negation."""
import re,operator,shlex
from core.layout import card_color
from core.catalog import norm
OPS={":":operator.eq,"=":operator.eq,">":operator.gt,"<":operator.lt,">=":operator.ge,"<=":operator.le,"!=":operator.ne}
def compile_query(query, allow_commander=False):
    lex=shlex.shlex(query,posix=True,punctuation_chars="()");lex.whitespace_split=True;lex.commenters=""
    tokens=[v for t in lex for v in (list(t) if t and set(t)<=set("()") else [t])]
    i=0
    def term(t):
        m=re.fullmatch(r"([a-zA-Z]+)(:|>=|<=|!=|=|>|<)(.+)",t)
        if not m:return lambda c:norm(t) in norm(c.get("name","")+" "+c.get("type",""))
        f,op,v=m.groups();f=f.lower();v=v.casefold()
        if f in ("mv","cmc","pow","power","tou","toughness","loyalty","eur"):
            n=float(v);k={"mv":"cmc","cmc":"cmc","pow":"power","power":"power","tou":"toughness","toughness":"toughness","loyalty":"loyalty","eur":"price_eur"}[f]
            def numeric(c):
                try:
                    value=c.get(k)
                    if value is None and k in ("power","toughness"):value=(c.get("pt") or "/").split("/")[k=="toughness"]
                    return OPS[op](float(value),n)
                except (TypeError,ValueError,IndexError):return False
            return numeric
        if f in ("c","color","id","ci","identity"):
            aliases={"white":"w","blue":"u","black":"b","red":"r","green":"g","colorless":"c"}
            v=aliases.get(v,v).upper()
            if any(x not in "WUBRGC" for x in v) or ("C" in v and len(v)>1):raise ValueError("Colore non valido.")
            wanted=set(v)-{"C"}
            def colors(c):
                actual=set(card_color(c) if f in ("c","color") else c.get("colors",""))
                if op==":":return (not actual if not wanted else wanted<=actual) if f in ("c","color") else actual<=wanted
                return OPS[op](actual,wanted)
            return colors
        if f in ("tag","label","etichetta"):
            from core.card_tags import effective
            if op not in (":","=","!="):raise ValueError("Operatore etichetta non valido.")
            return lambda c:(any(v==t.casefold() for t in effective(c))) != (op=="!=")
        fields={"t":"type","type":"type","o":"oracle","oracle":"oracle","name":"name","n":"name","r":"rarity","rarity":"rarity","s":"set","set":"set","k":"keywords","keyword":"keywords","m":"mana","mana":"mana","produces":"produced_mana"}
        if allow_commander and f=="is" and v=="commander" and op in (":","="):
            return lambda c:(("Legendary" in c.get("type","") and ("Creature" in c.get("type","") or "Background" in c.get("type",""))) or "can be your commander" in c.get("oracle","").casefold())
        if f in ("f","format","legal"):return lambda c:c.get("legalities",{}).get(v) in ("legal","restricted")
        if f not in fields:raise ValueError("Operatore locale non supportato: "+f)
        if op not in (":","=","!="):raise ValueError("Operatore non valido per "+f)
        def match(c):
            value=str(c.get(fields[f],"")).casefold()
            return (value==v if f in ("s","set") else v in value) if op==":" else OPS[op](value,v)
        return match
    def factor():
        nonlocal i
        if i>=len(tokens):raise ValueError("Filtro incompleto.")
        t=tokens[i];i+=1
        neg=t.startswith("-")
        if neg:t=t[1:]
        if t=="" and neg:
            pred=factor()
        elif t=="(":
            pred=expr()
            if i>=len(tokens) or tokens[i]!=")":raise ValueError("Parentesi non chiusa.")
            i+=1
        elif t==")" or t.upper() in ("AND","OR"):raise ValueError("Filtro non valido.")
        else:pred=term(t)
        return (lambda c:not pred(c)) if neg else pred
    def conjunction():
        nonlocal i
        ps=[factor()]
        while i<len(tokens) and tokens[i]!=")" and tokens[i].upper()!="OR":
            if tokens[i].upper()=="AND":i+=1
            ps.append(factor())
        return lambda c:all(p(c) for p in ps)
    def expr():
        nonlocal i
        ps=[conjunction()]
        while i<len(tokens) and tokens[i].upper()=="OR":
            i+=1;ps.append(conjunction())
        return lambda c:any(p(c) for p in ps)
    if not tokens:return lambda c:True
    result=expr()
    if i!=len(tokens):raise ValueError("Filtro non valido.")
    return result
