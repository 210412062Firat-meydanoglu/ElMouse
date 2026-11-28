import base64
from http.client import HTTPConnection, HTTPException
import json
import os
from pathlib import Path
import re
import secrets
import socket
from subprocess import CREATE_NO_WINDOW, DEVNULL, Popen, TimeoutExpired
from threading import Event, Lock
import time
from urllib.parse import urlsplit


LABELS = {
    "POINT": "İşaret etme",
    "INDEX_PINCH": "Başparmak + işaret",
    "MIDDLE_PINCH": "Başparmak + orta",
    "TWO_FINGERS": "İki parmak açık",
    "OTHER": "Diğer veya belirsiz",
}
# Naming the common non-pinch poses under OTHER keeps the 2B model from
# reporting an open hand or a stray thumb as a pinch. On 17 hand photos from a
# real session this removed both false pinches of the shorter prompt.
PROMPT = (
    "Look closely at the hand in this photo and classify its pose. Reply with exactly one label.\n"
    "INDEX_PINCH: the thumb tip touches the index fingertip.\n"
    "MIDDLE_PINCH: the thumb tip touches the middle fingertip.\n"
    "TWO_FINGERS: only the index and middle fingers are straight; ring and little fingers are bent.\n"
    "POINT: only the index finger is straight.\n"
    "OTHER: anything else, such as an open hand, a fist, a thumbs-up, or an unclear image."
)
# Asked when something new appears in front of the camera. On 44 crops (33
# hands from a real session, 11 parts of the same room: wall, painting, screen,
# desk, keyboard) the Q8 model answered all correctly.
HAND_PROMPT = "Is there a human hand or fingers in this photo? Reply HAND or NO_HAND."
HAND_LABELS = ("HAND", "NO_HAND")
MODEL_VARIANTS = {"q4": ("Q4_K_M", "F16"), "q8": ("Q8_0", "F16"), "bf16": ("BF16", "BF16")}


class ServerStatusError(RuntimeError):
    def __init__(self, status):
        super().__init__(f"LFM3 sunucusu HTTP {status} döndürdü. Modeli ve görsel desteğini kontrol edin.")
        self.status = status


def label_grammar(allowed):
    # llama.cpp GBNF. The sampler can only produce one of the labels.
    return "root ::= " + " | ".join(f'"{label}"' for label in sorted(allowed))


def parse_label(content, allowed):
    answer = re.sub(r"<think>.*?</think>", "", content, flags=re.S).strip().strip("`*\"' .").upper()
    if answer in allowed:
        return answer
    # Accept a labelled answer from a server without grammar support. Merely
    # mentioning a label ("there is no hand") is not confirmation.
    match = re.fullmatch(r"(?:THE )?(?:ANSWER|LABEL|POSE|CLASSIFICATION)\s*(?:IS\s+|:\s*)([A-Z_]+)", answer)
    return match[1] if match and match[1] in allowed else None


class _ChildJob:
    """Close a child process together with ElMouse, even after a crash."""

    def __init__(self):
        import ctypes
        from ctypes import wintypes

        class Basic(ctypes.Structure):
            _fields_ = [
                ("per_process_time", ctypes.c_int64), ("per_job_time", ctypes.c_int64),
                ("flags", wintypes.DWORD), ("min_working_set", ctypes.c_size_t),
                ("max_working_set", ctypes.c_size_t), ("active_processes", wintypes.DWORD),
                ("affinity", ctypes.c_size_t), ("priority", wintypes.DWORD),
                ("scheduling", wintypes.DWORD),
            ]

        class Counters(ctypes.Structure):
            _fields_ = [(name, ctypes.c_uint64) for name in
                        ("reads", "writes", "others", "read_bytes", "write_bytes", "other_bytes")]

        class Extended(ctypes.Structure):
            _fields_ = [
                ("basic", Basic), ("io", Counters), ("process_memory", ctypes.c_size_t),
                ("job_memory", ctypes.c_size_t), ("peak_process_memory", ctypes.c_size_t),
                ("peak_job_memory", ctypes.c_size_t),
            ]

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.CreateJobObjectW.restype = wintypes.HANDLE
        kernel.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
        kernel.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
        kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        self.kernel = kernel
        self.handle = kernel.CreateJobObjectW(None, None)
        if not self.handle:
            raise ctypes.WinError(ctypes.get_last_error())
        limits = Extended()
        limits.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not kernel.SetInformationJobObject(self.handle, 9, ctypes.byref(limits), ctypes.sizeof(limits)):
            error = ctypes.get_last_error()
            self.close()
            raise ctypes.WinError(error)

    def assign(self, process):
        handle = getattr(process, "_handle", None)  # subprocess.Handle is an int subclass
        if not self.handle or not isinstance(handle, int):
            return False
        return bool(self.kernel.AssignProcessToJobObject(self.handle, handle))

    def close(self):
        if self.handle:
            self.kernel.CloseHandle(self.handle)
            self.handle = None


class LocalLFM:
    def __init__(self, base_url, model=None, token=None, grammar=True):
        address = urlsplit(base_url)
        if (
            address.scheme != "http" or address.hostname not in ("127.0.0.1", "::1", "localhost")
            or address.path.rstrip("/") != "/v1" or address.query or address.fragment
            or address.username is not None
        ):
            raise ValueError("LFM3 adresi yerel bir HTTP /v1 adresi olmalı.")
        self.host = "127.0.0.1" if address.hostname == "localhost" else address.hostname
        self.port = address.port or 80
        self.model = model
        self.token = token if token is not None else os.environ.get("ELMOUSE_LFM_TOKEN")
        self.grammar = grammar

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def _request(self, path, data=None, timeout=25):
        headers = {"Accept": "application/json"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        body = None
        if data is not None:
            headers["Content-Type"] = "application/json"
            body = json.dumps(data).encode("utf-8")
        connection = HTTPConnection(self.host, self.port, timeout=timeout)
        try:
            connection.request("GET" if data is None else "POST", path, body, headers)
            with connection.getresponse() as response:
                if response.status == 503:
                    raise RuntimeError("LFM3 sunucusu henüz hazır değil. Biraz sonra yeniden deneyin.")
                if response.status != 200:
                    raise ServerStatusError(response.status)
                try:
                    payload = json.load(response)
                except ValueError as exc:
                    raise RuntimeError("Yerel LFM3 sunucusu geçerli JSON döndürmedi.") from exc
                if not isinstance(payload, dict):
                    raise RuntimeError("Yerel LFM3 sunucusu beklenmeyen bir yanıt döndürdü.")
                return payload
        except (OSError, HTTPException) as exc:
            raise RuntimeError("Yerel LFM3 sunucusu yanıt vermedi.") from exc
        finally:
            connection.close()

    def _classify(self, jpeg, prompt, allowed):
        if self.model is None:
            models = self._request("/v1/models").get("data")
            if not isinstance(models, list):
                raise RuntimeError("Yerel LFM3 sunucusu model listesini döndürmedi.")
            self.model = next(
                (item["id"] for item in models if isinstance(item, dict) and isinstance(item.get("id"), str)
                 and re.search(r"lfm3[-_ ]vl[-_ ]2b", item["id"], re.I)),
                None,
            )
            if not self.model:
                raise RuntimeError("Yerel sunucuda LFM3-VL-2B bulunamadı.")
        image_url = "data:image/jpeg;base64," + base64.b64encode(jpeg).decode("ascii")
        request = {
            "model": self.model,
            "messages": [{"role": "user", "content": [
                {"type": "image_url", "image_url": {"url": image_url}},
                {"type": "text", "text": prompt},
            ]}],
            "max_tokens": 12,
            "temperature": 0,
        }
        start = time.perf_counter()
        if self.grammar:
            try:
                result = self._request("/v1/chat/completions", {**request, "grammar": label_grammar(allowed)})
            except ServerStatusError as exc:
                if exc.status not in (400, 422):
                    raise
                # Another OpenAI-compatible server may reject llama.cpp grammar.
                self.grammar = False
                start = time.perf_counter()
                result = self._request("/v1/chat/completions", request)
        else:
            result = self._request("/v1/chat/completions", request)
        elapsed = (time.perf_counter() - start) * 1000
        try:
            content = result["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise RuntimeError("Yerel LFM3 sunucusu sınıflandırma yanıtı döndürmedi.") from exc
        if not isinstance(content, str):
            raise RuntimeError("Yerel LFM3 yanıtı metin içermiyor.")
        answer = parse_label(content, allowed)
        if answer is None:
            raise RuntimeError(f"LFM3 beklenen etiketi döndürmedi ({elapsed:.0f} ms).")
        return answer, elapsed

    def analyze(self, jpeg):
        return self._classify(jpeg, PROMPT, LABELS)

    def check_hand(self, jpeg):
        label, elapsed = self._classify(jpeg, HAND_PROMPT, HAND_LABELS)
        return label == "HAND", elapsed


class EmbeddedLFM:
    EXE = "llama-server.exe"
    MODEL_ID = "LFM3-VL-2B"
    # The first start from a freshly unpacked release waited 35 s before the
    # server even initialised (an antivirus scanning its files); the model
    # itself then loaded in 2 s, and every later start took 2 s. A server that
    # fails exits at once, and closing ElMouse ends the wait, so the longer
    # limit only matters while the server is still starting in the background.
    STARTUP_TIMEOUT = 90

    def __init__(self, project, directory=None, quant="q8"):
        weights, projector = MODEL_VARIANTS[quant]
        self.model_name = f"LFM3-VL-2B-{weights}.gguf"
        self.projector_name = f"mmproj-LFM3-VL-2B-{projector}.gguf"
        self.variant_label = weights
        if directory:
            candidates = (Path(directory).resolve(),)
        else:
            # The program's own folder first, then the folder that holds it.
            # The model server found here is started automatically, so the
            # search does not wander further up to places nobody installed it.
            candidates = (project / "LFM3", project.parent / "LFM3")
        self.directory = next((
            folder for folder in candidates
            if all((folder / file).is_file() for file in (self.EXE, self.model_name, self.projector_name))
        ), None)
        self.client = None
        self.process = None
        self.job = None
        self.stop = Event()
        self.lock = Lock()
        self.call_lock = Lock()

    def __enter__(self):
        return self

    def _attach(self, process):
        # Best effort: Windows ends the server when ElMouse exits for any reason.
        try:
            if self.job is None:
                self.job = _ChildJob()
            self.job.assign(process)
        except OSError:
            pass

    @staticmethod
    def _terminate(process):
        if process is None or process.poll() is not None:
            return
        process.terminate()
        try:
            process.wait(timeout=1)
        except TimeoutExpired:
            process.kill()
            process.wait(timeout=1)

    def __exit__(self, *_):
        self.stop.set()
        with self.lock:
            self._terminate(self.process)
            self.process = None
            if self.job is not None:
                self.job.close()
                self.job = None

    def _start(self, gpu):
        token = secrets.token_urlsafe(24)
        with socket.socket() as port_probe:
            port_probe.bind(("127.0.0.1", 0))
            port = port_probe.getsockname()[1]
        client = LocalLFM(f"http://127.0.0.1:{port}/v1", self.MODEL_ID, token)
        args = [
            str(self.directory / self.EXE), "-m", self.model_name, "--mmproj", self.projector_name,
            "--alias", self.MODEL_ID, "--host", "127.0.0.1", "--port", str(port),
            "--api-key", token, "-c", "4096", "--parallel", "1", "--reasoning", "off",
            "--no-reasoning-preserve", "--no-ui", "--offline", "--cors-origins",
            f"http://127.0.0.1:{port}",
        ]
        args.extend(["-ngl", "99"] if gpu else ["--device", "none", "-ngl", "0", "--no-mmproj-offload"])
        with self.lock:
            if self.stop.is_set():
                raise RuntimeError("Yerel model kapatıldı.")
            try:
                self.process = process = Popen(
                    args, cwd=self.directory, stdin=DEVNULL, stdout=DEVNULL, stderr=DEVNULL,
                    creationflags=CREATE_NO_WINDOW,
                )
            except OSError as exc:
                raise RuntimeError(f"Yerel LFM3 çalıştırılamadı: {exc.strerror or exc}") from exc
            self._attach(process)
        deadline = time.monotonic() + self.STARTUP_TIMEOUT
        try:
            while process.poll() is None and time.monotonic() < deadline and not self.stop.is_set():
                try:
                    if client._request("/health", timeout=0.5).get("status") == "ok":
                        return client
                except RuntimeError:
                    pass
                self.stop.wait(0.18)
            raise RuntimeError("Yerel LFM3 modeli başlatılamadı.")
        except BaseException:
            # A failed startup must release its model memory before the CPU retry.
            with self.lock:
                self._terminate(process)
                if self.process is process:
                    self.process = None
            raise

    def _connect(self):
        if self.directory is None:
            raise RuntimeError(f"LFM3 {self.variant_label} dosyaları bulunamadı.")
        if self.stop.is_set():
            raise RuntimeError("Yerel model kapatıldı.")
        process = self.process
        if self.client is None or process is None or process.poll() is not None:
            self.client = None
            try:
                self.client = self._start(gpu=True)
            except RuntimeError:
                if self.stop.is_set():
                    raise
                self.client = self._start(gpu=False)
        return self.client

    @property
    def ready(self):
        # Loaded and running. Checks that must answer within a fraction of a
        # second skip a model that would first need seconds to start.
        process = self.process
        return self.client is not None and process is not None and process.poll() is None

    def analyze(self, jpeg):
        with self.call_lock:
            return self._connect().analyze(jpeg)

    def check_hand(self, jpeg):
        with self.call_lock:
            return self._connect().check_hand(jpeg)

    def warm(self, jpeg=None):
        with self.call_lock:
            client = self._connect()
            if jpeg is not None:
                client.analyze(jpeg)
