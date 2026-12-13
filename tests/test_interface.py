"""The window of version 1.1: languages, layout, hand alerts and the mini camera window."""
import ast
from io import BytesIO
from pathlib import Path
import string
import sys
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import wave

import numpy as np

from alerts import HandWatch, SoundPlayer, hand_edges, tone
from i18n import MESSAGES, UI, Texts
from ui import (CAMERA_CARD, HEIGHT, MINI_CORNERS, NOW_CARD, SETTINGS_TABS, SIDE_CARD, SIDE_LEFT, SIDE_RIGHT,
                SPEEDS, START, WIDTH, Dashboard, View, action_texts, render_mini)

SOURCE = Path(__file__).resolve().parents[1] / "Kaynak"
TURKISH = set("çğıöşüÇĞİÖŞÜ")


def hand_at(x, y, spread=0.06):
    """A flat 21-joint hand around (x, y) in picture coordinates."""
    points = [(x + spread * ((i % 5) - 2) / 2, y + spread * ((i // 5) - 2) / 2) for i in range(21)]
    return SimpleNamespace(points=points)


def snapshot(hand=None):
    image = np.full((360, 640, 3), 60, np.uint8)
    return SimpleNamespace(image=image, hand=hand, inference_ms=8.0)


def sample(node):
    """A string node as text; each changing part of an f-string becomes "7"."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(part.value if isinstance(part, ast.Constant) else "7" for part in node.values)
    return None


def strings_in(node):
    """The texts an expression can produce: constants, f-strings and both sides of `a if c else b`."""
    if isinstance(node, ast.IfExp):
        return strings_in(node.body) + strings_in(node.orelse)
    if isinstance(node, ast.BoolOp):
        return [text for value in node.values for text in strings_in(value)]
    text = sample(node)
    return [text] if text else []


def shown_messages():
    """Every message that the engine, the camera, the model and the window loop can put on screen."""
    found = {}
    shown_attributes = {"mode", "notice", "error", "status"}
    shown_names = {"model_message", "lfm_message", "settings_error"}
    for name in ("vision", "mouse_win", "lfm", "reading_intent", "tracking", "gestures", "calibration", "elmouse"):
        tree = ast.parse((SOURCE / f"{name}.py").read_text(encoding="utf-8"))
        if name == "elmouse":
            # Only the window loop; the command-line diagnostics answer in Turkish.
            tree = next(node for node in tree.body if getattr(node, "name", "") == "show_window")
        docstrings = {id(node.value) for node in ast.walk(tree) if isinstance(node, ast.Expr)}
        # The pieces of an f-string are checked as part of the whole f-string.
        pieces = {id(part) for node in ast.walk(tree) if isinstance(node, ast.JoinedStr)
                  for part in ast.walk(node) if part is not node}
        for node in ast.walk(tree):
            if id(node) in pieces:
                continue
            texts = []
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if ((isinstance(target, ast.Attribute) and target.attr in shown_attributes)
                            or (isinstance(target, ast.Name) and target.id in shown_names)):
                        texts += strings_in(node.value)
            elif isinstance(node, ast.Call):
                function = node.func
                called = function.id if isinstance(function, ast.Name) else getattr(function, "attr", "")
                if called in ("RuntimeError", "OSError", "ValueError", "__init__", "_halt") and node.args:
                    texts += strings_in(node.args[0])
            elif (name != "elmouse" and isinstance(node, (ast.Constant, ast.JoinedStr))
                    and id(node) not in docstrings):
                # Any other Turkish text in the engine modules (labels, prompts, flash names).
                text = sample(node)
                if text and TURKISH & set(text):
                    texts.append(text)
            for text in texts:
                if text.strip() and text != "7":
                    found.setdefault(text, name)
    return found


def mode_messages():
    """The gesture modes: the title of the action card while control runs."""
    tree = ast.parse((SOURCE / "gestures.py").read_text(encoding="utf-8"))
    modes = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            if any(isinstance(target, ast.Attribute) and target.attr == "mode" for target in node.targets):
                modes.update(strings_in(node.value))
            if any(isinstance(target, ast.Name) and target.id == "POSE_MODES" for target in node.targets):
                modes.update(element.value for value in node.value.values for element in value.elts)
        elif isinstance(node, ast.FunctionDef) and node.name == "label":
            for inner in ast.walk(node):
                if isinstance(inner, ast.Return):
                    modes.update(strings_in(inner.value))
    return modes


class TranslationTests(unittest.TestCase):
    def test_every_window_text_exists_in_both_languages_with_the_same_placeholders(self):
        formatter = string.Formatter()
        for key, values in UI.items():
            with self.subTest(key=key):
                self.assertEqual(len(values), 2)
                self.assertTrue(all(isinstance(value, str) and value.strip() for value in values))
                fields = [sorted(f for _, f, _, _ in formatter.parse(value) if f) for value in values]
                self.assertEqual(fields[0], fields[1])

    def test_every_text_key_used_by_the_window_exists(self):
        used = set()
        for name in ("ui", "elmouse"):
            tree = ast.parse((SOURCE / f"{name}.py").read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if not (isinstance(node, ast.Call) and node.args and isinstance(node.args[0], ast.Constant)):
                    continue
                function = node.func
                if ((isinstance(function, ast.Name) and function.id in ("t", "texts"))
                        or (isinstance(function, ast.Attribute) and function.attr == "texts")):
                    used.add(node.args[0].value)
        # Keys built at run time.
        used |= {"hand_" + state for state in ("tracked", "edge", "lost", "none")}
        used |= {"mini_" + corner for corner in MINI_CORNERS} | set(SPEEDS)
        used |= {"tab_" + name for name in SETTINGS_TABS}
        used |= {key + "_d" for key in ("g_pointer", "g_left", "g_right", "g_drag", "g_move", "g_scroll", "g_copy")}
        self.assertGreater(len(used), 40)
        self.assertEqual(sorted(used - set(UI)), [])

    def test_every_message_that_can_appear_on_screen_has_an_english_form(self):
        english = Texts("en")
        messages = shown_messages()
        self.assertGreater(len(messages), 70)
        for message, module in sorted(messages.items()):
            with self.subTest(module=module, message=message):
                translated = english.say(message)
                self.assertNotEqual(translated, message)
                self.assertFalse(TURKISH & set(translated), translated)

    def test_turkish_messages_stay_as_they_are(self):
        turkish = Texts("tr")
        for message in list(MESSAGES)[:10] + ["Kamera 2 ile yeniden açılıyor…", "", None]:
            self.assertEqual(turkish.say(message), message or "")

    def test_messages_with_changing_parts(self):
        english = Texts("en")
        self.assertEqual(english.say("2/5   Başparmakla işareti hafifçe sıkıştır ve tut"),
                         "2/5   Pinch thumb and index lightly and hold")
        self.assertEqual(english.say("Kamera açılıyor · Media Foundation"), "Opening the camera · Media Foundation")
        self.assertEqual(english.say("Kamera 3"), "Camera 3")
        self.assertEqual(english.say("Başparmak + işaret  ·  812 ms"), "Thumb + index  ·  812 ms")
        self.assertEqual(english.say("Hareket işlenemedi: Windows sol tuşa basamadı."),
                         "The gesture could not be processed: Windows could not press the left button.")
        # Something unknown, like a device name or an English system error, is shown as it is.
        self.assertEqual(english.say("Brio 100 (1/2)"), "Brio 100 (1/2)")
        self.assertEqual(english.say("[WinError 5] Access is denied"), "[WinError 5] Access is denied")

    def test_an_unknown_language_falls_back_to_turkish(self):
        self.assertEqual(Texts("de").language, "tr")
        self.assertEqual(Texts("en")("start"), "Start")
        self.assertEqual(Texts()("start"), "Başlat")


class HandEdgeTests(unittest.TestCase):
    def test_the_edges_a_hand_touches(self):
        self.assertEqual(hand_edges(hand_at(0.5, 0.5)), ())
        self.assertEqual(hand_edges(hand_at(0.05, 0.5)), ("left",))
        self.assertEqual(hand_edges(hand_at(0.95, 0.5)), ("right",))
        self.assertEqual(hand_edges(hand_at(0.5, 0.97)), ("bottom",))
        self.assertEqual(hand_edges(hand_at(0.03, 0.03)), ("left", "top"))


class HandWatchTests(unittest.TestCase):
    STEP = 1 / 30

    def run_frames(self, watch, plan, active=True, start=0.0):
        """Feed (seconds, hand) parts frame by frame; returns [(time, sound)] and the end time."""
        now, sounds = start, []
        for seconds, hand in plan:
            end = now + seconds
            while now < end - 1e-9:
                sound = watch.update(now, active, hand)
                if sound:
                    sounds.append((round(now, 3), sound))
                now += self.STEP
        return sounds, now

    def test_a_lost_hand_sounds_once(self):
        watch = HandWatch()
        sounds, _ = self.run_frames(watch, [(1.0, hand_at(0.5, 0.5)), (2.0, None)])
        self.assertEqual([name for _, name in sounds], ["lost"])
        self.assertGreaterEqual(sounds[0][0], 1.0 + HandWatch.LOST_AFTER - 2 * self.STEP)
        self.assertEqual(watch.state, "lost")

    def test_a_short_dropout_is_silent(self):
        watch = HandWatch()
        sounds, _ = self.run_frames(watch, [(1.0, hand_at(0.5, 0.5)), (0.3, None), (0.5, hand_at(0.5, 0.5))])
        self.assertEqual(sounds, [])
        self.assertEqual(watch.state, "tracked")

    def test_a_hand_seen_only_for_a_moment_is_not_announced(self):
        watch = HandWatch()
        sounds, _ = self.run_frames(watch, [(0.2, hand_at(0.5, 0.5)), (1.5, None)])
        self.assertEqual(sounds, [])
        self.assertEqual(watch.state, "none")

    def test_the_edge_sounds_after_a_moment_and_only_once(self):
        watch = HandWatch()
        sounds, _ = self.run_frames(watch, [(0.5, hand_at(0.5, 0.5)), (1.5, hand_at(0.97, 0.5))])
        self.assertEqual([name for _, name in sounds], ["edge"])
        self.assertGreaterEqual(sounds[0][0], 0.5 + HandWatch.EDGE_AFTER - self.STEP)
        self.assertEqual((watch.state, watch.edges), ("edge", ("right",)))

    def test_the_edge_sound_comes_back_only_after_the_hand_was_inside_again(self):
        watch = HandWatch()
        edge, inside = hand_at(0.03, 0.5), hand_at(0.5, 0.5)
        sounds, _ = self.run_frames(watch, [(0.6, edge), (0.3, inside), (0.6, edge), (2.5, inside), (0.6, edge)])
        # 0.3 s inside is too short to re-arm; 2.5 s inside re-arms and the sound gap has passed.
        self.assertEqual([name for _, name in sounds], ["edge", "edge"])
        self.assertGreater(sounds[1][0] - sounds[0][0], HandWatch.SOUND_GAP)

    def test_no_sounds_while_control_is_paused_but_the_state_is_shown(self):
        watch = HandWatch()
        sounds, _ = self.run_frames(watch, [(1.0, hand_at(0.97, 0.5)), (1.5, None)], active=False)
        self.assertEqual(sounds, [])
        self.assertEqual(watch.state, "lost")

    def test_resuming_with_the_hand_away_is_not_announced_again(self):
        watch = HandWatch()
        sounds, now = self.run_frames(watch, [(1.0, hand_at(0.5, 0.5)), (1.0, None)], active=False)
        later, _ = self.run_frames(watch, [(2.0, None)], active=True, start=now)
        self.assertEqual(sounds + later, [])

    def test_the_alert_sounds_are_short_valid_wave_files(self):
        for notes in (((659, 90), (440, 150)), ((880, 70),)):
            with wave.open(BytesIO(tone(notes))) as sound:
                self.assertEqual((sound.getnchannels(), sound.getsampwidth(), sound.getframerate()), (1, 2, 22050))
                expected = sum(int(22050 * ms / 1000) for _, ms in notes)
                self.assertEqual(sound.getnframes(), expected)
                samples = np.frombuffer(sound.readframes(expected), "<i2")
                self.assertLess(np.abs(samples).max(), 0.25 * 32767)  # soft, never clipping
                self.assertLess(abs(int(samples[0])), 200)  # faded in: no click

    @unittest.skipUnless(sys.platform == "win32", "winsound")
    def test_sounds_play_from_memory_on_a_background_thread(self):
        import winsound

        played = Event()
        calls = []

        def play(data, flags):
            calls.append((data[:4], flags))
            played.set()

        with patch.object(winsound, "PlaySound", side_effect=play):
            player = SoundPlayer()
            player.play("edge")
            self.assertTrue(played.wait(5))
        self.assertEqual(calls[0][0], b"RIFF")
        self.assertTrue(calls[0][1] & winsound.SND_MEMORY)


def views():
    """Window states that stress the layout: every toggle, both cards, long texts."""
    base = dict(snapshot=snapshot(hand_at(0.5, 0.5)), fps=30.0, backend="Media Foundation",
                camera_label="Integrated Webcam With A Long Name (2/2)", lfm_status="Q8_0 + görüntü · 2,22 GB",
                lfm_message="Yerel model arka planda yüklenir.", model_files=True, can_analyze=True)
    pages = ((False, "control"), (True, "control"), (True, "app"))
    for settings_open, settings_tab in pages:
        for free_drag, shortcuts, reading in ((True, True, False), (False, False, True)):
            for intent_available, calibrating, analyzing in ((True, False, False), (False, True, True)):
                yield View(settings_open=settings_open, settings_tab=settings_tab, free_drag=free_drag,
                           shortcuts=shortcuts, reading=reading, autostart=reading, autostart_available=not reading,
                           version="1.2.0", intent_available=intent_available, intent_enabled=intent_available,
                           calibrating=calibrating, analyzing=analyzing, active=not calibrating,
                           mode="Avuçla yönlendir", hand_state="tracked", **base)


def boards(texts, scale=1.0):
    """Dashboards with the Windows 11 variable font (where installed) and with the Windows 10 fonts."""
    board = Dashboard(scale, texts)
    yield board
    if board.variable:
        fallback = Dashboard(scale, texts)
        fallback.variable = False
        yield fallback


@unittest.skipUnless(sys.platform == "win32", "Segoe UI fonts")
class LayoutTests(unittest.TestCase):
    def test_no_label_is_cut_or_runs_out_of_its_control(self):
        for language in ("tr", "en"):
            for scale in (1.0, 1.5):
                for board in boards(Texts(language), scale):
                    for view in views():
                        with self.subTest(language=language, scale=scale, variable=board.variable,
                                          settings=view.settings_open):
                            board.base_key = None
                            board.render(view)
                            self.assertEqual(board.overflow, [])
                            if view.settings_open:
                                self.assertLessEqual(board.settings_bottom, SIDE_CARD[3] - 12)

    def test_gesture_rows_and_tips_fit_without_shortening(self):
        for language in ("tr", "en"):
            texts = Texts(language)
            for board in boards(texts):
                with self.subTest(language=language, variable=board.variable):
                    self.check_texts_fit(texts, board)

    def check_texts_fit(self, texts, board):
        left = SIDE_LEFT + 50
        for key in ("g_pointer", "g_left", "g_right", "g_drag", "g_move", "g_scroll", "g_copy"):
            self.assertLessEqual(board.measure(texts(key), 14, "semibold"), SIDE_RIGHT - left, key)
            self.assertLessEqual(len(board.wrap(texts(key + "_d"), SIDE_RIGHT - left, 12.5)), 2, key)
        self.assertLessEqual(board.measure(texts("more_in_settings"), 12), SIDE_RIGHT - SIDE_LEFT - 24)
        width = NOW_CARD[2] - NOW_CARD[0] - 60
        for key in ("tip_paused", "tip_edge", "tip_lost", "tip_pointer"):
            self.assertLessEqual(len(board.wrap(texts(key), width, 13.5)), 2, key)
        # Gesture modes are the big title of the action card: one line.
        for mode in mode_messages():
            self.assertLessEqual(board.measure(texts.say(mode), 22, "semibold"), width, mode)
        # Notices, errors and model messages: at most two lines under it, three in the camera card.
        for message in MESSAGES:
            self.assertLessEqual(len(board.wrap(texts.say(message), width, 13.5)), 2, message)
        opening = texts.say("Kamera 0 açılamadı. Masaüstü uygulamalarına kamera erişimini ve kameranın başka bir "
                            "uygulamada açık olup olmadığını kontrol edin.")
        self.assertLessEqual(len(board.wrap(opening, 560, 13.5)), 3)

    def test_the_header_never_runs_into_the_start_button(self):
        for language in ("tr", "en"):
            texts = Texts(language)
            for board in boards(texts):
                with self.subTest(language=language, variable=board.variable):
                    self.check_header(texts, board)

    def check_header(self, texts, board):
        from ui import READING

        first_button = min(START[0], READING[0])
        name = 78 + board.measure("ElMouse", 21, "semibold") + 12
        for state in ("active", "paused"):
            self.assertLess(name + board.measure(texts(state), 11.5, "semibold") + 28, first_button - 12)
        self.assertLess(79 + board.measure(texts("subtitle"), 12.5), first_button - 12)

    def test_controls_are_inside_the_window_never_overlap_and_answer_clicks(self):
        for language in ("tr", "en"):
            board = Dashboard(1.0, Texts(language))
            for view in views():
                with self.subTest(language=language, settings=view.settings_open):
                    board.base_key = None
                    board.render(view)
                    hits = board.camera_hits + board.base_hits
                    for name, (x1, y1, x2, y2) in hits:
                        self.assertTrue(0 <= x1 < x2 <= WIDTH and 0 <= y1 < y2 <= HEIGHT, name)
                    for index, (first, a) in enumerate(hits):
                        for second, b in hits[index + 1:]:
                            overlap = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
                            self.assertFalse(overlap[0] > 0 and overlap[1] > 0, (first, second))
                    for name, (x1, y1, x2, y2) in hits:
                        self.assertEqual(board.hit((x1 + x2) / 2, (y1 + y2) / 2), name)
                    names = {name for name, _ in hits}
                    self.assertTrue({"start", "settings", "camera_switch"} <= names)
                    if view.settings_open:
                        expected = {"tab:control", "tab:app", "settings", "toggle:reading", "start"}
                        if view.settings_tab == "control":
                            expected |= {"speed:slow", "speed:normal", "speed:fast", "toggle:free_drag",
                                         "toggle:reverse", "toggle:shortcuts", "calibrate", "defaults"}
                        else:
                            expected |= {"language:tr", "language:en", "mini:off", "mini:top-left",
                                         "mini:top-right", "toggle:sound", "files", "project"}
                            self.assertEqual("toggle:intent" in names, view.intent_available)
                            self.assertEqual("toggle:autostart" in names, view.autostart_available)
                        self.assertTrue(expected <= names, expected - names)
        self.assertIsNone(board.hit(5, 5))

    def test_camera_problem_buttons_are_clickable(self):
        board = Dashboard(1.0, Texts("en"))
        board.render(View(camera_error=True, camera_message="Kamera 0 açılamadı. Masaüstü uygulamalarına..."))
        names = [name for name, _ in board.camera_hits]
        self.assertEqual(names, ["camera_settings", "camera_retry"])
        self.assertEqual(board.overflow, [])

    def test_the_window_still_draws_without_an_icon_font(self):
        board = Dashboard(1.0, Texts("en"))
        board.has_icons = False
        for view in views():
            board.base_key = None
            self.assertEqual(board.render(view).shape, (HEIGHT, WIDTH, 3))

    def test_the_window_switches_language_at_once(self):
        view = View(settings_open=True)
        turkish, english = Dashboard(1.0, Texts("tr")).render(view), Dashboard(1.0, Texts("en")).render(view)
        self.assertEqual(turkish.shape, english.shape)
        self.assertGreater(np.abs(turkish.astype(int) - english.astype(int)).sum(), 0)

    def test_the_action_card_explains_the_hand_state_in_the_chosen_language(self):
        english = Texts("en")
        self.assertEqual(action_texts(View(active=True, mode="Sol tık", hand_state="edge"), english)[:2],
                         ("Left click", english("tip_edge")))
        self.assertEqual(action_texts(View(active=True, mode="El bekleniyor", hand_state="lost"), english)[1],
                         english("tip_lost"))
        self.assertEqual(action_texts(View(active=False), english)[:2], ("Paused", english("tip_paused")))
        self.assertEqual(action_texts(View(tracking_error="Windows sol tuşa basamadı."), english)[:2],
                         ("Problem", "Windows could not press the left button."))

    def test_the_cached_background_ignores_the_frame_rate(self):
        view = View(fps=30.0)
        self.assertEqual(view.base_key(), View(fps=12.0).base_key())
        self.assertNotEqual(view.key(), View(fps=12.0).key())
        self.assertNotEqual(view.base_key(), View(sound=False).base_key())


@unittest.skipUnless(sys.platform == "win32", "Segoe UI fonts")
class FrameDrawingTests(unittest.TestCase):
    def test_shrink_gives_a_new_picture_of_the_exact_size(self):
        from ui import shrink

        image = np.random.default_rng(2).integers(0, 255, (1080, 1920, 3), np.uint8)
        for size in ((718, 403), (320, 180), (1920, 1080), (2400, 1350)):
            with self.subTest(size=size):
                picture = shrink(image, *size)
                self.assertEqual(picture.shape, (size[1], size[0], 3))
                self.assertFalse(np.shares_memory(picture, image))

    def test_drawing_never_changes_the_camera_frame(self):
        frame = snapshot(hand_at(0.5, 0.5))
        frame.image = np.random.default_rng(4).integers(0, 255, (1080, 1920, 3), np.uint8)
        before = frame.image.copy()
        Dashboard(1.0, Texts("tr")).render(View(snapshot=frame, hand_state="tracked", edges=("left",)))
        render_mini(frame, (320, 180), 1.0, "edge", ("left",), True, "Sol tık")
        self.assertTrue(np.array_equal(frame.image, before))

    def test_a_four_by_three_camera_is_shown_whole_between_dark_bars(self):
        frame = SimpleNamespace(image=np.full((480, 640, 3), 200, np.uint8), hand=None, inference_ms=7.0)
        picture = Dashboard(1.0, Texts("en")).render(View(snapshot=frame, fps=30.0))
        middle = (CAMERA_CARD[1] + CAMERA_CARD[3]) // 2
        self.assertEqual(tuple(picture[middle, CAMERA_CARD[0] + 40]), (14, 11, 9))  # card colour, BGR
        self.assertEqual(tuple(picture[middle, (CAMERA_CARD[0] + CAMERA_CARD[2]) // 2]), (200, 200, 200))
        mini = render_mini(frame, (320, 240), 1.0, "tracked", (), True, "Left click")
        self.assertEqual(tuple(mini[120, 160]), (200, 200, 200))
        self.assertEqual(tuple(mini[0, 160]), (128, 222, 74))  # green frame: hand seen (BGR)

    def test_text_is_drawn_only_when_it_changes(self):
        board = Dashboard(1.0, Texts("tr"))
        frame = snapshot(hand_at(0.5, 0.5))
        view = View(snapshot=frame, active=True, mode="Avuçla yönlendir", hand_state="tracked", fps=30.0,
                    tracking_ms=9)
        first = board.render(view)
        cached = len(board.patches)
        with patch("ui.ImageDraw.ImageDraw.text") as text:
            again = board.render(View(**{**view.__dict__, "snapshot": snapshot(hand_at(0.5, 0.5))}))
        text.assert_not_called()
        self.assertTrue(np.array_equal(first, again))
        board.render(View(**{**view.__dict__, "mode": "Sol tık"}))
        self.assertEqual(len(board.patches), cached + 1)
        board.render(View(**{**view.__dict__, "settings_open": True}))  # a new background drops the cache
        self.assertEqual(len(board.patches), 2)

    def test_long_mini_labels_are_shortened(self):
        picture = render_mini(snapshot(), (320, 180), 1.0, "tracked", (), True, "Long label " * 12)
        self.assertEqual(picture.shape, (180, 320, 3))


class MiniPictureTests(unittest.TestCase):
    def test_the_mini_picture_has_exactly_the_window_size(self):
        for size, scale in (((320, 180), 1.0), ((400, 225), 1.25), ((640, 360), 2.0)):
            for frame in (snapshot(hand_at(0.5, 0.5)), snapshot(), None):
                with self.subTest(size=size, frame=frame is not None):
                    picture = render_mini(frame, size, scale, "edge", ("left",), True, "Sol tık")
                    self.assertEqual(picture.shape, (size[1], size[0], 3))
                    self.assertEqual(picture.dtype, np.uint8)
                    self.assertTrue(picture.flags["C_CONTIGUOUS"])


class ShortcutSwitchTests(unittest.TestCase):
    def make(self):
        from tracking import Tracking

        with patch("tracking.load_profile", return_value={}):
            return Tracking(SimpleNamespace(), SimpleNamespace(), "normal")

    def test_the_settings_switch_turns_the_copy_and_paste_poses_off_and_on(self):
        tracking = self.make()
        self.assertTrue(tracking.gestures.shortcuts)
        tracking.commands.put("toggle-shortcuts")
        tracking._commands()
        self.assertFalse(tracking.gestures.shortcuts)
        tracking.commands.put("toggle-shortcuts")
        tracking._commands()
        self.assertTrue(tracking.gestures.shortcuts)

    def test_unknown_commands_leave_the_speed_alone(self):
        tracking = self.make()
        for command in ("toggle-intent", "something-else"):
            tracking.commands.put(command)
        tracking._commands()
        self.assertEqual(tracking.sensitivity, "normal")
        tracking.commands.put("fast")
        tracking._commands()
        self.assertEqual(tracking.sensitivity, "fast")


class ModelStatusTests(unittest.TestCase):
    def test_model_status_in_both_languages(self):
        from elmouse import lfm_texts
        from lfm import LocalLFM

        class File:
            def __init__(self, size):
                self.size = size

            def stat(self):
                if self.size is None:
                    raise OSError("gone")
                return SimpleNamespace(st_size=self.size)

        class Folder:
            def __init__(self, sizes):
                self.sizes = sizes

            def __truediv__(self, name):
                return File(self.sizes[name])

        model = SimpleNamespace(directory=Folder({"m": 1_610_000_000, "p": 610_000_000}), model_name="m",
                                projector_name="p", variant_label="Q8_0")
        self.assertEqual(lfm_texts(model, Texts("tr")),
                         ("Q8_0 + görüntü · 2,22 GB", "Yerel model arka planda yüklenir."))
        self.assertEqual(lfm_texts(model, Texts("en"))[0], "Q8_0 + image · 2.22 GB")
        model.directory = Folder({"m": None, "p": 1})
        self.assertEqual(lfm_texts(model, Texts("en"))[0], "Local model files")
        self.assertEqual(lfm_texts(LocalLFM.__new__(LocalLFM), Texts("en")), ("Local API connection", ""))
        self.assertEqual(lfm_texts(SimpleNamespace(), Texts("tr")), ("LFM3 klasörü bulunamadı", ""))


@unittest.skipUnless(sys.platform == "win32", "Windows windows")
class MiniWindowTests(unittest.TestCase):
    def test_the_mini_window_sits_in_a_corner_of_the_work_area_and_lets_the_mouse_through(self):
        import ctypes
        from ctypes import wintypes
        from window_win import MiniWindow

        user = ctypes.WinDLL("user32")
        user.WindowFromPoint.restype = wintypes.HWND
        user.WindowFromPoint.argtypes = [wintypes.POINT]
        user.GetWindowLongW.restype = ctypes.c_long
        user.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
        work = wintypes.RECT()
        user.SystemParametersInfoW(0x0030, 0, ctypes.byref(work), 0)
        mini = MiniWindow()
        self.addCleanup(mini.close)
        for corner in ("top-left", "top-right"):
            with self.subTest(corner=corner):
                mini.place(corner)
                x1, y1, x2, y2 = mini.bounds
                margin = round(MiniWindow.MARGIN * mini.scale)
                self.assertEqual((x2 - x1, y2 - y1), mini.size)
                self.assertEqual(y1 - work.top, margin)
                self.assertEqual(x1 - work.left if corner == "top-left" else work.right - x2, margin)
        style = user.GetWindowLongW(mini.hwnd, -20) & 0xFFFFFFFF  # GWL_EXSTYLE
        for flag in (0x08, 0x20, 0x80, 0x80000, 0x08000000):  # topmost, transparent, tool, layered, no-activate
            self.assertTrue(style & flag, hex(flag))
        mini.show(True)
        center = wintypes.POINT((x1 + x2) // 2, (y1 + y2) // 2)
        self.assertNotEqual(user.WindowFromPoint(center), mini.hwnd)
        mini.show(False)

    def test_the_mini_window_fades_while_the_pointer_is_near(self):
        from window_win import MiniWindow

        mini = MiniWindow()
        self.addCleanup(mini.close)
        mini.place("top-right")
        x1, y1, x2, y2 = mini.bounds

        def pointer_at(x, y):
            def pointer(out):
                out._obj.x, out._obj.y = x, y
                return True
            return pointer

        for (x, y), alpha in ((((x1 + x2) // 2, (y1 + y2) // 2), MiniWindow.FADED_ALPHA),
                              ((x1 - 10, y2 + 10), MiniWindow.FADED_ALPHA),
                              ((x1 - 400, y2 + 400), MiniWindow.ALPHA)):
            mini.pointer = pointer_at(x, y)
            mini.fade()
            self.assertEqual(mini.alpha, alpha, (x, y))

    def test_the_mini_window_takes_the_shape_of_the_picture(self):
        from window_win import MiniWindow

        mini = MiniWindow()
        self.addCleanup(mini.close)
        for scale in (1.0, 1.33, 1.5):
            for aspect, height in ((16 / 9, 9 / 16), (4 / 3, 3 / 4), (1.0, 1 / 1.25)):
                with self.subTest(scale=scale, aspect=aspect):
                    mini._scale = lambda scale=scale: scale
                    mini.place("top-right", aspect)
                    width = mini.size[0]
                    self.assertEqual(width % 4, 0)  # bitmap rows of whole 32-bit words
                    self.assertAlmostEqual(width, MiniWindow.WIDTH * scale, delta=2)
                    self.assertAlmostEqual(mini.size[1], width * height, delta=1)

    def test_a_closed_mini_window_can_be_opened_again(self):
        from window_win import MiniWindow

        MiniWindow().close()
        again = MiniWindow()
        again.close()
        self.assertTrue(again.closed)


if __name__ == "__main__":
    unittest.main()
