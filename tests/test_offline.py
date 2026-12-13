"""ElMouse stays offline: MediaPipe's built-in usage upload (play.googleapis.com/log) never sends anything."""
import ctypes
import sys
import unittest


@unittest.skipUnless(sys.platform == "win32" and ctypes.sizeof(ctypes.c_void_p) == 8, "64-bit Windows")
class MediaPipeOfflineTests(unittest.TestCase):
    def test_the_stub_only_returns_zero(self):
        from offline import return_zero_function

        stub = return_zero_function()
        self.assertEqual(stub, return_zero_function())  # made once
        call = ctypes.CFUNCTYPE(ctypes.c_size_t, ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint32)(stub)
        self.assertEqual(call(None, b"anything", 7), 0)

    def test_mediapipe_cannot_send_but_can_still_open_its_session(self):
        from mediapipe.tasks.python.core import mediapipe_c_bindings

        from offline import BLOCKED, imports, keep_mediapipe_offline, return_zero_function

        blocked = keep_mediapipe_offline()
        self.assertIn("HttpSendRequestA", blocked)  # the call that would upload
        self.assertEqual(keep_mediapipe_offline(), blocked)  # twice is harmless
        stub = return_zero_function()
        base = mediapipe_c_bindings.load_raw_library()._handle
        slots = {(library, name): ctypes.c_uint64.from_address(slot).value for library, name, slot in imports(base)}
        for (library, name), target in slots.items():
            if name in BLOCKED.get(library, ()):
                self.assertEqual(target, stub, name)
        # MediaPipe stops itself when it cannot open a WinINet session, so that stays real.
        self.assertNotEqual(slots[(b"wininet.dll", b"InternetOpenA")], stub)

    def test_mediapipe_reaches_the_network_only_through_wininet(self):
        """If a new MediaPipe adds another way out (sockets, WinHTTP, URL monikers), this fails."""
        from mediapipe.tasks.python.core import mediapipe_c_bindings

        from offline import imports

        base = mediapipe_c_bindings.load_raw_library()._handle
        libraries = {library for library, _, _ in imports(base)}
        self.assertIn(b"wininet.dll", libraries)
        for other in (b"ws2_32.dll", b"winhttp.dll", b"urlmon.dll", b"wsock32.dll", b"webio.dll"):
            self.assertNotIn(other, libraries)
        names = {name for library, name, _ in imports(base) if library == b"wininet.dll"}
        senders = {name for name in names if b"Send" in name or b"OpenUrl" in name or b"Ftp" in name}
        self.assertEqual(senders - {b"HttpSendRequestA", b"HttpSendRequestW", b"HttpSendRequestExA",
                                    b"HttpSendRequestExW", b"InternetOpenUrlA", b"InternetOpenUrlW"}, set())

    def test_the_hand_tracker_still_works(self):
        from pathlib import Path

        import numpy as np

        from vision import detect, landmarker

        model = Path(__file__).resolve().parents[1] / "assets" / "hand_landmarker.task"
        with landmarker(model) as tracker:
            for stamp in range(1, 6):
                self.assertIsNone(detect(tracker, np.zeros((360, 640, 3), np.uint8), stamp * 33))

    def test_reading_the_import_table_of_another_module(self):
        from offline import imports

        kernel = ctypes.WinDLL("kernel32")
        kernel.GetModuleHandleW.restype = ctypes.c_void_p
        kernel.GetModuleHandleW.argtypes = [ctypes.c_wchar_p]
        base = kernel.GetModuleHandleW("python3%d.dll" % sys.version_info.minor) or kernel.GetModuleHandleW(None)
        self.assertTrue(any(library == b"kernel32.dll" for library, _, _ in imports(base)))


if __name__ == "__main__":
    unittest.main()
