"""Keep MediaPipe offline.

MediaPipe's native library (libmediapipe.dll, the 1.x wheels) contains Google's
"Clearcut" usage logger, which uploads to https://play.googleapis.com/log
through WinINet, and MediaPipe has no setting to turn it off. ElMouse promises
not to use the internet, so before the hand tracker starts, the library's own
import table is pointed away from the functions that actually send something
over the network, at a tiny native function that only returns 0 (FALSE, or no
handle for a URL). Hand tracking never uses these functions, and nothing
outside ElMouse's process changes: no system setting, no other program, not
even other libraries in the same process.

Only the sending is cut, not the setup: MediaPipe stops itself on purpose
(CHECK "Couldn't open a WININET session") when it cannot open a WinINet
session. Opening a session, a connection handle or a request handle sends
nothing; WinINet and WinHTTP only resolve the name and connect when a request
is sent, so a send that fails means no packet ever leaves the computer.

The stub is machine code, not a Python callback, so a late upload attempt
while Python shuts down still just fails instead of calling into Python.
"""
import ctypes
from ctypes import wintypes
import sys

# The functions that put a request on the network. Returning 0 means FALSE for
# a send and no handle for a URL opened in one step.
BLOCKED = {
    b"wininet.dll": {b"HttpSendRequestA", b"HttpSendRequestW", b"HttpSendRequestExA", b"HttpSendRequestExW",
                     b"InternetOpenUrlA", b"InternetOpenUrlW"},
    b"winhttp.dll": {b"WinHttpSendRequest"},
}
RETURN_ZERO = b"\x31\xc0\xc3"  # x64: xor eax, eax ; ret
_stub = None
_patched = {}  # module base -> names redirected there


def _kernel():
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.VirtualAlloc.restype = ctypes.c_void_p
    kernel.VirtualAlloc.argtypes = [ctypes.c_void_p, ctypes.c_size_t, wintypes.DWORD, wintypes.DWORD]
    kernel.VirtualProtect.restype = wintypes.BOOL
    kernel.VirtualProtect.argtypes = [ctypes.c_void_p, ctypes.c_size_t, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    kernel.FlushInstructionCache.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_size_t]
    return kernel


def return_zero_function():
    """The address of a native function that returns 0 and does nothing else."""
    global _stub
    if _stub is None:
        kernel = _kernel()
        memory = kernel.VirtualAlloc(None, 4096, 0x3000, 0x04)  # MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE
        if not memory:
            raise ctypes.WinError(ctypes.get_last_error())
        ctypes.memmove(memory, RETURN_ZERO, len(RETURN_ZERO))
        old = wintypes.DWORD()
        if not kernel.VirtualProtect(memory, 4096, 0x20, ctypes.byref(old)):  # PAGE_EXECUTE_READ: never writable again
            raise ctypes.WinError(ctypes.get_last_error())
        kernel.FlushInstructionCache(kernel.GetCurrentProcess(), memory, len(RETURN_ZERO))
        _stub = memory
    return _stub


def imports(base):
    """The imports of a loaded 64-bit module: (library, function name, address of its slot in the import table)."""
    u16 = lambda address: ctypes.c_uint16.from_address(address).value  # noqa: E731
    u32 = lambda address: ctypes.c_uint32.from_address(address).value  # noqa: E731
    u64 = lambda address: ctypes.c_uint64.from_address(address).value  # noqa: E731
    nt = base + u32(base + 0x3C)
    if ctypes.string_at(nt, 4) != b"PE\0\0" or u16(nt + 24) != 0x20B:  # a PE32+ (64-bit) image
        return []
    table = u32(nt + 24 + 112 + 8)  # data directory 1: imports
    found = []
    descriptor = base + table
    while table and u32(descriptor + 12):  # Name
        library = ctypes.string_at(base + u32(descriptor + 12)).lower()
        names, slots = u32(descriptor), u32(descriptor + 16)  # OriginalFirstThunk, FirstThunk
        index = 0
        while names:
            entry = u64(base + names + 8 * index)
            if not entry:
                break
            if not entry >> 63:  # imported by name, not by number
                found.append((library, ctypes.string_at(base + (entry & 0x7FFFFFFF) + 2), base + slots + 8 * index))
            index += 1
        descriptor += 20
    return found


def block_network_imports(base, blocked=None):
    """Point a module's network imports at the return-zero stub; returns the names redirected."""
    blocked = BLOCKED if blocked is None else blocked
    kernel = _kernel()
    stub = return_zero_function()
    redirected = []
    for library, name, slot in imports(base):
        if name not in blocked.get(library, ()):
            continue
        cell = ctypes.c_uint64.from_address(slot)
        if cell.value != stub:
            old = wintypes.DWORD()
            if not kernel.VirtualProtect(slot, 8, 0x04, ctypes.byref(old)):  # PAGE_READWRITE for one slot
                raise ctypes.WinError(ctypes.get_last_error())
            cell.value = stub
            kernel.VirtualProtect(slot, 8, old.value, ctypes.byref(old))
        redirected.append(name.decode())
    _patched[base] = sorted(set(_patched.get(base, [])) | set(redirected))
    return sorted(redirected)


def keep_mediapipe_offline():
    """Redirect MediaPipe's network calls before any hand tracker exists; returns the functions redirected.

    Safe to call more than once. On other systems, or with a MediaPipe build
    without the native library, there is nothing to do.
    """
    if sys.platform != "win32" or ctypes.sizeof(ctypes.c_void_p) != 8:
        return []
    try:
        from mediapipe.tasks.python.core import mediapipe_c_bindings
    except ImportError:
        return []
    library = mediapipe_c_bindings.load_raw_library()
    return block_network_imports(library._handle)
