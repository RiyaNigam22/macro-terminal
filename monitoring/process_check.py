"""Conservative lock inspection. Never deletes locks or assumes missing PID is safe."""
import os
import re
import sys
from pathlib import Path


def pid_alive(pid):
    if pid <= 0:
        return None
    if sys.platform == 'win32':
        try:
            import ctypes
            from ctypes import wintypes
            kernel = ctypes.WinDLL('kernel32', use_last_error=True)
            kernel.OpenProcess.argtypes = [wintypes.DWORD,wintypes.BOOL,wintypes.DWORD]
            kernel.OpenProcess.restype = wintypes.HANDLE
            kernel.CloseHandle.argtypes = [wintypes.HANDLE]
            handle = kernel.OpenProcess(0x1000,False,pid)
            if handle:
                kernel.CloseHandle(handle)
                return True
            err=ctypes.get_last_error()
            return False if err == 87 else None  # 87 = invalid PID
        except Exception:
            return None
    try:
        os.kill(pid,0)
        return True
    except ProcessLookupError:
        return False
    except (PermissionError,OSError):
        return None


def check_lock(path:Path,run):
    if not path.exists():
        if run and run.get('status')=='RUNNING':
            return 'CRITICAL','pipeline marked RUNNING without an execution lock',{}
        return 'HEALTHY','no execution lock',{}
    try:
        content=path.read_text(encoding='utf-8')
    except OSError:
        return 'UNKNOWN','execution lock unreadable',{}
    match=re.search(r'^pid=(\d+)\s*$',content,re.MULTILINE)
    if not match:
        return 'WARNING','lock has no readable PID; manual verification required',{}
    pid=int(match.group(1))
    alive=pid_alive(pid)
    if alive is False:
        return 'CRITICAL','execution lock belongs to a non-running PID; investigate before cleanup',{'pid':pid}
    if alive is None:
        return 'WARNING','cannot verify lock owner process',{'pid':pid}
    if not run or run.get('status')!='RUNNING':
        return 'WARNING','lock owner exists but pipeline status is not RUNNING',{'pid':pid}
    if f"run_id={run.get('run_id')}" not in content:
        return 'WARNING','lock run ID differs from pipeline status',{'pid':pid}
    return 'HEALTHY','active pipeline lock owned by a running process',{'pid':pid}
