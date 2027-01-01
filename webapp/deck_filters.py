"""Account-scoped deck browser preferences and advanced filters."""
from typing import Literal
from pydantic import BaseModel, Field
from core.catalog import FORMATS
from core.collection_data import norm

class DeckAdvancedFilter(BaseModel):
    name: str = Field("",max_length=150)
    commander: str = Field("",max_length=150)
    partner: str = Field("",max_length=150)
    theme: str = Field("",max_length=150)
    card: str = Field("",max_length=150)
    zone: str = Field("Mazzo",max_length=80)
    companion: str = Field("",max_length=150)
    bracket: int | None = Field(None,ge=1,le=5)
    bracketType: Literal["estimated","suggested","declared"] = "estimated"
    bracketOp: Literal["eq","ge","le"] = "eq"

class MyDeckPreferences(BaseModel):
    q: str = Field("",max_length=300)
    format: str = Field("",max_length=40)
    sortBy: Literal["name","updated_at","format","commanders","cards","price","bracket_estimated","bracket_suggested","bracket_declared","power","synergy","saltness"] = "name"
    direction: Literal["asc","desc"] = "asc"
    statsFormat: str = Field("",max_length=40)
    statsFolder: str = Field("all",max_length=20)
    excluded: list[int] = Field(default_factory=list,max_length=1000)
    advanced: DeckAdvancedFilter = Field(default_factory=DeckAdvancedFilter)

    def validated(self):
        if any(f and f not in FORMATS for f in (self.format,self.statsFormat)):
            raise ValueError("Formato non valido.")
        if self.statsFolder not in ("all","none") and not self.statsFolder.isdigit():
            raise ValueError("Cartella non valida.")
        if any(i<=0 for i in self.excluded):raise ValueError("ID mazzo non valido.")
        return self.model_dump()

def contains(value, query):
    return not query.strip() or norm(query) in norm(value or "")

def match_deck(data, entries, criteria, themes=lambda:[], brackets=lambda:{}):
    if not contains(data["name"],criteria.name):return False
    commanders=[c["name"] for c,z,q in entries if z=="Comandante" and q>0]
    if criteria.commander.strip() and not any(contains(c,criteria.commander) for c in commanders):return False
    if criteria.partner.strip() and not any(i!=j and contains(c,criteria.commander) and contains(p,criteria.partner)
        for i,c in enumerate(commanders) for j,p in enumerate(commanders)):return False
    if criteria.card.strip() and not any((criteria.zone=="all" or z==criteria.zone) and q>0 and contains(c["name"],criteria.card) for c,z,q in entries):return False
    if criteria.companion.strip() and not any(z=="Companion" and q>0 and contains(c["name"],criteria.companion) for c,z,q in entries):return False
    if criteria.theme.strip() and not any(contains(t.get("name",""),criteria.theme) for t in themes()):return False
    if criteria.bracket is not None:
        value=(brackets() or {}).get(criteria.bracketType)
        if value is None:return False
        return {"eq":value==criteria.bracket,"ge":value>=criteria.bracket,"le":value<=criteria.bracket}[criteria.bracketOp]
    return True
