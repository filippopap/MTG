"""One sequential, account-scoped bulk analysis worker; no Flask request context."""
from collections import OrderedDict,deque
from copy import deepcopy
import threading
import time
from core.deck_legality import validate_deck
from services.deck_power import power_is_provisional

class BatchSpellbook:
    def __init__(self,db,spellbook,delay=.5,limit=32):
        self.db=db;self.spellbook=spellbook;self.delay=delay;self.limit=limit
        self.cv=threading.Condition();self.jobs=OrderedDict();self.queue=deque()
        self.thread=None;self.closing=threading.Event()
    def status(self,scope):
        with self.cv:return deepcopy(self.jobs.get(scope,{"state":"idle","total":0,"processed":0,"success":0,"failed":0,"skipped":0,"errors":[],"current":None}))
    def start(self,scope):
        with self.cv:
            existing=self.jobs.get(scope)
            if existing and existing["state"] in ("queued","preparing","running"):return deepcopy(existing)
            if self.closing.is_set() or len(self.queue)>=self.limit:raise RuntimeError("Coda analisi occupata. Riprova più tardi.")
            job={"state":"queued","total":0,"processed":0,"success":0,"failed":0,"skipped":0,"errors":[],"current":None,"started_at":int(time.time()),"finished_at":None}
            self.jobs[scope]=job;self.jobs.move_to_end(scope);self.queue.append(scope)
            for k in list(self.jobs):
                if len(self.jobs)<=128:break
                if self.jobs[k]["state"]=="done":del self.jobs[k]
            if not self.thread or not self.thread.is_alive():
                self.thread=threading.Thread(target=self._work,daemon=True,name="mtg-spellbook-batch");self.thread.start()
            self.cv.notify_all()
            return deepcopy(job)
    def shutdown(self):
        self.closing.set()
        with self.cv:self.cv.notify_all()
    def _set(self,scope,**values):
        with self.cv:self.jobs[scope].update(values)
    def _record(self,scope,result,name,reason=None):
        with self.cv:
            j=self.jobs[scope];j[result]+=1;j["processed"]+=1
            if reason and len(j["errors"])<30:j["errors"].append({"deck":name,"reason":reason})
    def _mine(self,scope,did=None):
        return self.db.rows("""SELECT d.id,d.name FROM decks d LEFT JOIN web_deck_owner w ON w.deck_id=d.id
            WHERE COALESCE(w.scope,'owner')=? AND d.format='Commander' """+("AND d.id=?" if did is not None else "ORDER BY d.name COLLATE NOCASE"),(scope,did) if did is not None else (scope,))
    def _run(self,scope):
        self._set(scope,state="preparing");targets=[]
        for d in self._mine(scope):
            if self.closing.is_set():return
            entries=self.db.deck_entries(d["id"])
            if validate_deck(entries,"Commander")["status"]=="legal" and power_is_provisional(self.spellbook.cached(entries,allow_stale=True)):
                targets.append((d["id"],d["name"],self.spellbook.key(entries)))
        self._set(scope,state="running",total=len(targets))
        for did,name,key in targets:
            if self.closing.is_set():return
            self._set(scope,current=name)
            try:
                if not self._mine(scope,did):
                    self._record(scope,"skipped",name,"Mazzo non più disponibile.");continue
                entries=self.db.deck_entries(did)
                if self.spellbook.key(entries)!=key or validate_deck(entries,"Commander")["status"]!="legal":
                    self._record(scope,"skipped",name,"Lista modificata: ripeti l'aggiornamento.");continue
                if not power_is_provisional(self.spellbook.cached(entries,allow_stale=True)):
                    self._record(scope,"success",name);continue
                result=self.spellbook.analyze(entries)
                if power_is_provisional(result) or not self.spellbook.cached(entries):
                    self._record(scope,"failed",name,"Analisi Spellbook non disponibile o cache non salvata.")
                elif not self._mine(scope,did) or self.spellbook.key(self.db.deck_entries(did))!=key:
                    self._record(scope,"skipped",name,"Lista modificata durante l'analisi: ripeti l'aggiornamento.")
                else:self._record(scope,"success",name)
            except Exception:
                self._record(scope,"failed",name,"Impossibile completare l'analisi.")
            finally:self.closing.wait(min(self.delay,.05) if self.spellbook.bulk.snapshot() else self.delay)
    def _work(self):
        while not self.closing.is_set():
            with self.cv:
                while not self.queue and not self.closing.is_set():self.cv.wait()
                if self.closing.is_set():return
                scope=self.queue.popleft()
            try:self._run(scope)
            except Exception:
                with self.cv:self.jobs[scope]["errors"].append({"deck":"—","reason":"Errore di preparazione della coda."})
            finally:self._set(scope,state="done",current=None,finished_at=int(time.time()))
