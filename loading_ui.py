"""Non-blocking loading indicators and independent concurrent job tracking."""
from tkinter import ttk

class JobTracker:
    def __init__(self):self.jobs={};self.serial=0
    def begin(self,text,scope=None):
        self.serial+=1;self.jobs[self.serial]=(text,scope);return self.serial
    def update(self,job,text):
        if job in self.jobs:self.jobs[job]=(text,self.jobs[job][1])
    def finish(self,job):return self.jobs.pop(job,(None,None))
    def active(self,scope=None):
        return [text for text,owner in self.jobs.values() if scope is None or owner is scope]
    def message(self,scope=None):
        items=self.active(scope)
        if not items:return ""
        return items[-1]+(f"  ·  +{len(items)-1} altre operazioni" if len(items)>1 else "")

class LoadingBanner(ttk.Frame):
    """Shows an explicit message and animation only while waiting."""
    def __init__(self,parent,idle="Pronto",compact=False):
        super().__init__(parent,padding=(4,2) if compact else (7,5))
        self.idle=idle;self.running=False
        self.label=ttk.Label(self,text=idle,style="LoadIdle.TLabel",wraplength=390 if compact else 1000)
        self.label.pack(side="left",fill="x",expand=True)
        self.bar=ttk.Progressbar(self,mode="indeterminate",length=68 if compact else 120,style="Loading.Horizontal.TProgressbar")
    def show(self,message):
        if not self.winfo_exists():return
        self.label.configure(text=message,style="LoadActive.TLabel")
        if not self.running:
            self.bar.pack(side="right",padx=(8,0));self.bar.start(14);self.running=True
    def finish(self,message=None,error=False):
        if not self.winfo_exists():return
        if self.running:self.bar.stop();self.bar.pack_forget();self.running=False
        self.label.configure(text=self.idle if message is None else message,style="LoadError.TLabel" if error else "LoadIdle.TLabel")
