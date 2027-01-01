"""One bounded, debounced background worker per process; no request context or DB writes."""
import threading,time
from collections import OrderedDict
from services.deck_power import deck_payload

class AutoBracket:
    def __init__(self,spellbook,enabled=True,delay=2.5,retry=300,limit=128):
        self.spellbook=spellbook;self.enabled=enabled;self.delay=delay;self.retry=retry;self.limit=limit
        self.cv=threading.Condition();self.pending=OrderedDict();self.failures=OrderedDict()
        self.active=None;self.thread=None;self.closed=False
    def status(self,did,entries):
        key=self.spellbook.key(entries)
        if not self.enabled or self.closed:return {"state":"disabled"}
        p=deck_payload(entries)
        if not p["commanders"] or not p["main"]:return {"state":"incomplete"}
        if self.spellbook.cached(entries):return {"state":"ready"}
        with self.cv:
            if self.active==(did,key) or (did in self.pending and self.pending[did][0]==key):return {"state":"pending"}
            failure=self.failures.get(key)
            if failure and failure[0]>time.monotonic():return {"state":"failed","error":failure[1]}
        return {"state":"idle"}
    def request(self,did,entries):
        if not self.enabled or self.closed:return {"state":"disabled"}
        key=self.spellbook.key(entries)
        p=deck_payload(entries)
        with self.cv:
            old=self.pending.get(did)
            if old and old[0]!=key:self.pending.pop(did,None)
            if not p["commanders"] or not p["main"]:return {"state":"incomplete"}
            if self.spellbook.cached(entries):return {"state":"ready"}
            if self.active==(did,key) or (old and old[0]==key):return {"state":"pending"}
            failure=self.failures.get(key)
            if failure and failure[0]>time.monotonic():return {"state":"failed","error":failure[1]}
            if len(self.pending)>=self.limit:return {"state":"failed","error":"Coda analisi occupata: riapri il mazzo più tardi."}
            self.pending[did]=(key,entries,time.monotonic()+self.delay)
            if self.thread is None:
                self.thread=threading.Thread(target=self._work,daemon=True,name="mtg-bracket");self.thread.start()
            self.cv.notify_all()
        return {"state":"pending"}
    def activity(self):
        """Snapshot only identifiers and scheduling state; caller enforces visibility."""
        with self.cv:
            jobs=[(did,"queued") for did in self.pending]
            if self.active:jobs.insert(0,(self.active[0],"running"))
            return jobs
    def cancel(self,did):
        with self.cv:self.pending.pop(did,None);self.cv.notify_all()
    def shutdown(self):
        with self.cv:self.closed=True;self.pending.clear();self.cv.notify_all()
    def _work(self):
        while True:
            with self.cv:
                while not self.closed and not self.pending:self.cv.wait()
                if self.closed:return
                did,(key,entries,due)=min(self.pending.items(),key=lambda x:x[1][2])
                wait=due-time.monotonic()
                if wait>0:self.cv.wait(wait);continue
                del self.pending[did];self.active=(did,key)
            try:
                result=self.spellbook.analyze(entries)
                if result.get("status")!="ok" or not self.spellbook.cached(entries):
                    raise RuntimeError(result.get("error") or "Analisi non salvata nella cache.")
            except Exception:
                with self.cv:
                    self.failures[key]=(time.monotonic()+self.retry,"Commander Spellbook non disponibile. Verrà ritentato alla prossima apertura o modifica, dopo una breve attesa.")
                    self.failures.move_to_end(key)
                    while len(self.failures)>self.limit:self.failures.popitem(last=False)
            finally:
                with self.cv:self.active=None;self.cv.notify_all()
