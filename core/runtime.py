"""Cross-platform execution profiles; desktop uses the existing native UI."""
from dataclasses import dataclass
import os
from pathlib import Path

@dataclass(frozen=True)
class RuntimeProfile:
    name:str="standard"
    threads:int=8
    preview_workers:int=3
    sessions:int=256
    connections:int=100
    price_cache_limit:int=0
    bulk_batch:int=0
    request_interval:float=.12
    private:bool=False

STANDARD=RuntimeProfile()
SERVER_LITE=RuntimeProfile("server-lite",4,1,24,32,4096,250,.25,True)
SERVER_PERFORMANCE=RuntimeProfile("server-performance",12,4,256,128,16384,1000,.12,True)
RASPBERRY_PI=SERVER_LITE  # legacy CLI alias, same resource profile
WEB_PROFILES={"web-standard":STANDARD,"standard":STANDARD,"server-lite":SERVER_LITE,"server-performance":SERVER_PERFORMANCE,"raspberry-pi":SERVER_LITE}
PROFILE_CHOICES=("desktop","web-standard","server-lite","server-performance")

def data_dir():
    override=os.environ.get("MTG_DATA_DIR")
    return Path(override).expanduser() if override else Path(os.environ.get("LOCALAPPDATA",Path.home()/".local"/"share"))/"MTGDeckStudio"

def allowed_hosts(values,pi=False):
    hosts=[h.strip() for h in values if h.strip()]
    hosts.extend(h.strip() for h in os.environ.get("MTG_ALLOWED_HOSTS","").split(",") if h.strip())
    if pi:hosts.extend(("localhost","127.0.0.1"))
    return list(dict.fromkeys(hosts))

def process_memory_mb():
    """Current working set, not peak memory or system-wide usage."""
    if os.name=="nt":
        try:
            import ctypes
            from ctypes import wintypes
            class Counters(ctypes.Structure):
                _fields_=[("cb",wintypes.DWORD),("PageFaultCount",wintypes.DWORD)]+[(k,ctypes.c_size_t) for k in ("PeakWorkingSetSize","WorkingSetSize","QuotaPeakPagedPoolUsage","QuotaPagedPoolUsage","QuotaPeakNonPagedPoolUsage","QuotaNonPagedPoolUsage","PagefileUsage","PeakPagefileUsage")]
            kernel=ctypes.WinDLL("kernel32",use_last_error=True)
            kernel.GetCurrentProcess.restype=wintypes.HANDLE
            psapi=ctypes.WinDLL("psapi",use_last_error=True)
            psapi.GetProcessMemoryInfo.argtypes=[wintypes.HANDLE,ctypes.POINTER(Counters),wintypes.DWORD]
            psapi.GetProcessMemoryInfo.restype=wintypes.BOOL
            c=Counters();c.cb=ctypes.sizeof(c)
            if psapi.GetProcessMemoryInfo(kernel.GetCurrentProcess(),ctypes.byref(c),c.cb):return round(c.WorkingSetSize/1024**2,1)
        except (OSError,ValueError,AttributeError):pass
    else:
        try:
            line=next(l for l in Path("/proc/self/status").read_text().splitlines() if l.startswith("VmRSS:"))
            return round(int(line.split()[1])/1024,1)
        except (OSError,ValueError,StopIteration,IndexError):pass
    return None
