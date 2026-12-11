"""
What the computer says about itself, for the speed log (speedlog.py):
how many cores and how much memory it has, how busy all of it is, and
how much memory this program has taken. Read from the system, a
different way on each (ctypes: nothing is installed for it). Anything
that cannot be read is None, never an error: a speed log with a gap is
still a speed log.

HOW BUSY is given as two counts since the computer started,
(busy, total), in the system's own ticks. One reading says nothing;
the share of busy time between two readings is `busy_share`. It is the
whole computer's, every program's together, which is the point: beside
this program's own share it shows whether something else has the
processor.
"""

import ctypes
import os
import platform
import sys


def cores() -> int:
    return os.cpu_count() or 1


def describe() -> str:
    """The computer in a line: system, processor, cores, memory. Nothing
    that names its owner."""
    memory = total_memory()
    return "; ".join([
        platform.platform(), platform.machine() or "unknown processor",
        f"{cores()} cores",
        "memory unknown" if memory is None else f"{memory / 1e9:.1f} GB"])


# --- memory -----------------------------------------------------------------
class _MemoryStatus(ctypes.Structure):            # Windows MEMORYSTATUSEX
    _fields_ = [("length", ctypes.c_uint32), ("load", ctypes.c_uint32),
                ("total", ctypes.c_uint64), ("free", ctypes.c_uint64),
                ("rest", ctypes.c_uint64 * 5)]


class _ProcessMemory(ctypes.Structure):   # Windows PROCESS_MEMORY_COUNTERS
    _fields_ = [("size", ctypes.c_uint32), ("faults", ctypes.c_uint32),
                ("peak", ctypes.c_size_t), ("now", ctypes.c_size_t),
                ("rest", ctypes.c_size_t * 6)]


def total_memory():
    """The computer's memory in bytes, or None."""
    try:
        if sys.platform == "win32":
            status = _MemoryStatus()
            status.length = ctypes.sizeof(status)
            if not ctypes.windll.kernel32.GlobalMemoryStatusEx(
                    ctypes.byref(status)):
                return None
            return int(status.total)
        return int(os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE"))
    except (OSError, AttributeError, ValueError):
        return None


def most_memory():
    """The most memory this program has held at one time so far, in
    bytes, or None."""
    try:
        if sys.platform == "win32":
            from ctypes import wintypes
            kernel, psapi = ctypes.windll.kernel32, ctypes.windll.psapi
            kernel.GetCurrentProcess.restype = wintypes.HANDLE
            psapi.GetProcessMemoryInfo.argtypes = [
                wintypes.HANDLE, ctypes.POINTER(_ProcessMemory),
                wintypes.DWORD]
            counters = _ProcessMemory()
            counters.size = ctypes.sizeof(counters)
            if not psapi.GetProcessMemoryInfo(
                    kernel.GetCurrentProcess(), ctypes.byref(counters),
                    counters.size):
                return None
            return int(counters.peak)
        import resource
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        # macOS counts in bytes, Linux in kilobytes.
        return int(peak if sys.platform == "darwin" else peak * 1024)
    except (OSError, AttributeError, ValueError, ImportError):
        return None


# --- how busy the whole computer is ------------------------------------------
def _mac_ticks():
    lib = ctypes.CDLL(None)
    lib.mach_host_self.restype = ctypes.c_uint
    lib.host_statistics.argtypes = [
        ctypes.c_uint, ctypes.c_int, ctypes.POINTER(ctypes.c_uint * 4),
        ctypes.POINTER(ctypes.c_uint)]
    lib.host_statistics.restype = ctypes.c_int
    ticks, count = (ctypes.c_uint * 4)(), ctypes.c_uint(4)
    # 3: HOST_CPU_LOAD_INFO. The four are user, system, idle, nice.
    if lib.host_statistics(lib.mach_host_self(), 3, ctypes.byref(ticks),
                           ctypes.byref(count)) != 0:
        return None
    user, system, idle, nice = (int(t) for t in ticks)
    return user + system + nice, user + system + nice + idle


def _windows_ticks():
    idle, kernel, user = (ctypes.c_uint64() for _ in range(3))
    if not ctypes.windll.kernel32.GetSystemTimes(
            ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)):
        return None
    # The kernel's time includes the idle time.
    total = kernel.value + user.value
    return total - idle.value, total


def _linux_ticks():
    with open("/proc/stat", encoding="ascii") as f:
        counts = [int(c) for c in f.readline().split()[1:]]
    idle = counts[3] + (counts[4] if len(counts) > 4 else 0)
    return sum(counts) - idle, sum(counts)


def busy_ticks():
    """(busy, total) since the computer started, all cores and all
    programs together, or None."""
    try:
        if sys.platform == "darwin":
            return _mac_ticks()
        if sys.platform == "win32":
            return _windows_ticks()
        return _linux_ticks()
    except (OSError, AttributeError, ValueError, IndexError):
        return None


def busy_share(before, after):
    """The share (0 to 1) of the whole computer that was busy between
    two `busy_ticks`, or None if either is missing or no time passed.
    The counts wrap round on a computer left on for a long time
    (macOS's are 32-bit); a reading across a wrap is None."""
    if before is None or after is None:
        return None
    busy, total = after[0] - before[0], after[1] - before[1]
    if total <= 0 or busy < 0:
        return None
    return min(1.0, busy / total)
