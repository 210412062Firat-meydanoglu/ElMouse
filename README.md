# ElMouse

**English** · [Türkçe](README.tr.md)

ElMouse lets you move the pointer, click, drag windows, scroll and copy/paste on Windows with one hand in front of your webcam. No internet connection is needed after setup, and ElMouse does not go online. Hand tracking runs on your computer, and the app never saves camera images. A **reading mode** lets you lean back and scroll through PDFs and articles without clicking anything by accident.

The window is in English and Turkish. It opens in Turkish on a Turkish Windows and in English everywhere else; switch it under **Settings → Language** (the gear button at the top right).

## Running on Windows

**Ready-made package:** Download the `ElMouse-Windows-x64` zip from the **Releases** section of this GitHub page, unpack it into a folder and run `ElMouse.exe`. Windows 10 or 11 (64-bit) and a webcam are enough; you do not need Python. Keep the `_internal` and `assets` folders next to `ElMouse.exe`. The optional local model LFM3 comes as two separate packages (see below). The package is not digitally signed, so Windows may show "Windows protected your PC" the first time. Click **More info**, then **Run anyway**. To check that a download is unchanged, compare the output of `Get-FileHash .\file.zip` in PowerShell with the value in `ElMouse-1.2.0-SHA256SUMS.txt` on the Releases page.

**From source:** You need Windows x64, a webcam and 64-bit Python 3.12. Open PowerShell in the project folder and run:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r .\Kaynak\requirements.txt
.\.venv\Scripts\python.exe .\Kaynak\elmouse.py
```

The app starts paused. **F8** or the **Start** button starts or pauses control. **F9** always pauses. If your pinches are sometimes missed, use **Calibrate** under **Settings** to show the app your own left and right pinch.

| What you want to do | Hand gesture |
| --- | --- |
| Move the pointer | Keep your palm open and move your hand. |
| Left or right click | Bring your thumb to your index finger (left click) or middle finger (right click), then open again. |
| Double click | After a left click, click again within 1.2 seconds of opening your fingers. Meanwhile the pointer waits on the first click. |
| Press, hold and drag | Hold the left pinch, move your hand and open your fingers at the target: select text, move a window by its title bar, resize it from an edge, drag files. |
| Scroll | Draw a short arc with your index finger over the content of the active window. Clockwise scrolls down, counter-clockwise up. Open your palm to stop. |
| Copy (Ctrl+C) | Bend your ring finger toward your palm and briefly touch its tip with your thumb tip; keep the index, middle and little fingers open. |
| Paste (Ctrl+V) | Do the same with your little finger; keep the index, middle and ring fingers open. |

Copy and paste send the keyboard shortcut to the window that currently has the keyboard focus. A short touch, like a click, is enough; you do not need to fold the finger completely. While the touch lasts, the pointer stays still and the shortcut is sent once. To repeat it, move your thumb clearly away from the finger and touch again. Turn these poses off with **Copy and paste poses** in Settings, or start the app with `--no-shortcuts`.

Holding the left pinch is the same as holding the left mouse button down (**Free drag** in Settings, on by default). The pointer only starts moving once your hand has moved about a third of a palm size, so the small slips of a click never drag anything. Opening your hand fully releases what you hold. Double clicks do not need Windows' click speed: after the first click the pointer waits on that point, a slight drift of your hand does not move it, and the second click is sent to the same point when you open your fingers. If you clearly move your hand away, the pointer is free again and the next click is a separate click. If you press and hold right after a click and move your hand, you get a normal drag. Press **F9** at any time to stop tracking or to release a held item.

If you turn **Free drag** off in Settings, the left pinch only grabs window title bars and scroll bars. To select text in that mode, hold the left pinch still over the text cursor until the window shows **Move your hand to select**, then move your hand. Start the app with `--no-free-drag` to use this mode.

Making a fist (for example before scrolling) does not click: for a click, the fingers that do not touch the thumb must stay open or relaxed. You can also click with your hand turned sideways to the camera. Bring your thumb to your index or middle finger and open again. The camera must be able to tell for a few frames which of the two finger pairs closed; if the fingers hide each other completely, turn your wrist slightly. Start the app with `--no-side-pinch` if you prefer the earlier click behavior.

Camera selection, pointer speed and the hold setting are explained in the user guide. [User guide (English)](GUIDE.txt) · [Kullanım kılavuzu (Türkçe)](KILAVUZ.txt) · [Release notes](CHANGELOG.md)

## Reading mode

ElMouse started as a way to scroll through PDFs and papers without reaching for the mouse. In **reading mode** the pointer and scrolling work as usual, but no pinch clicks, drags or copies anything, so a relaxed hand never clicks by accident. Turn it on with the **Reading** button at the top of the window, in **Settings → Control**, or from the ElMouse icon next to the clock. The click gestures in the list turn grey while it is on.

Pinches still work on ElMouse's own window, so you can always switch it off by hand. While another program is in front, the mini camera window says **Reading mode · pinch here to exit**: pinch on it to leave reading mode.

## The window

The camera picture fills the left side, with your hand joints drawn on it. A label in its top left corner shows whether ElMouse sees your hand. The card below it names what your hand is doing right now (for example **Pointer follows your palm** or **Left click**) and gives a short tip. The right side lists the hand gestures. **Reading**, **Start / Pause** (F8) and the gear button for **Settings** are at the top right.

**When your hand leaves the picture.** The label turns yellow (**Hand at the edge**) and a yellow bar marks the side your hand is crossing. It turns red (**No hand visible**) when the hand is gone. While control is on, a soft tick sounds when the hand reaches the edge and two falling notes when it is lost. Each sound plays once per event and at most every two seconds. Turn them off with **Sound alerts** in Settings.

**Mini camera window.** While the ElMouse window is not the active window (for example when it is minimized and you work in another program), a small camera picture stays on top in the top right corner of the screen, like the picture of a video call. It shows your hand, the same edge bar and what the hand is doing, so you can see your hand without switching windows. It never takes the keyboard focus, and clicks pass through it to the window below. When the pointer comes near it, it turns see-through, so the buttons under it stay visible. Choose **Top left**, **Top right** or **Off** in Settings.

**Settings** has two pages. **Control:** Pointer speed (Precise / Balanced / Fast), Reading mode, Free drag, Reverse scrolling, Copy and paste poses and click calibration (**Calibrate** / **Default**). **App:** Language (Türkçe / English), Mini camera window, Sound alerts, Start with Windows, Intent assist (LFM3) with **Inspect frame** and **Files** when the optional model is present, and the version with a link to this project page. Every choice is kept for the next start. Start the app with `--language en` or `--language tr` to choose the language from the command line.

**Next to the clock.** While ElMouse runs, its icon sits in the notification area (on Windows 11 it may first be under the **^** arrow; drag it next to the clock to keep it in view). Click it to bring the window to the front. Right-click it for **Show ElMouse**, **Start / Pause**, **Reading mode** and **Exit**.

**Start with Windows** (packaged ElMouse.exe only) adds one entry for this ElMouse.exe to your user's startup programs; Windows then starts it minimized and paused when you sign in, so the camera is open from then on; if the camera is not ready yet, F8 or Start tries it again. Turning the switch off removes the entry. An entry switched off in Task Manager or Settings → Apps → Startup shows as off in ElMouse too, and turning it on in ElMouse turns it on in Windows again. If you move the ElMouse folder, turn it on again.

## Camera

ElMouse opens the camera with Windows Media Foundation first and falls back to DirectShow. Some webcams lengthen the exposure under DirectShow and deliver 7–17 frames per second instead of 30, which delays the pointer and makes short pinches slip through. With Media Foundation the first picture can take a few seconds. If no picture arrives within about ten seconds, the app switches to DirectShow.

The status line under the camera picture shows the frame rate (FPS) and the camera backend in use. If the FPS stays below 25, test your camera with the command below. It prints the backend, the resolution and the frame rate.

```powershell
.\.venv\Scripts\python.exe .\Kaynak\elmouse.py --test-camera
```

If your camera works better with the other backend, pass `--camera-backend dshow` or `--camera-backend msmf`.

Right after unpacking, some security programs (Kaspersky, for example) check a new ElMouse.exe for up to ten minutes. Meanwhile no camera picture may arrive, and a closed ElMouse may stay in Task Manager for a while. Wait a few minutes and start it again; if the problem persists, allow ElMouse.exe to use the camera in the security program.

If the computer has more than one camera (such as a laptop's built-in camera and a USB camera), the bottom right of the camera picture shows the camera's name. Click it to switch to the next camera. The selected camera and the choices in Settings are kept for the next start, in `%LOCALAPPDATA%\ElMouse\settings-v1.json` in your user profile.

If the camera stays below 20 FPS, or hand tracking takes more than 30 ms per frame, a yellow warning appears in the status line under the picture. When the processor cannot keep up, ElMouse skips stale frames and always processes the newest one, so pointer lag does not build up. The window is sized for Windows' display scale (for example 150%) and drawn sharply.

## Optional local model (LFM3)

The MediaPipe hand tracking model in the package is enough for the pointer, clicks, dragging, scrolling and copy/paste. Liquid AI's LFM3-VL-2B model adds an extra check: it looks whether something new in front of the camera really is a hand, and it confirms pinches that stay weak. The model also runs on your computer and needs no internet. It runs on a graphics card with Vulkan support; without one it runs on the processor, more slowly.

**With the ready-made package:** Download the two extra files from Releases: `ElMouse-LFM3-1.2.0-1-sunucu.zip` (llama.cpp and the image component, about 330 MB) and `ElMouse-LFM3-1.2.0-2-model.zip` (the language model, about 1.8 GB). A single file on GitHub may be at most 2 GiB, so the model is split into two packages. Unpack both **into** the folder that contains `ElMouse.exe`: the `LFM3` folder they contain must end up next to `ElMouse.exe`. ElMouse finds the model by itself at the next start.

**From source:** Put the two files below and a current llama.cpp build for Windows x64 with image input support into an `LFM3` folder in the project root. Keep the DLLs that come with `llama-server.exe` in the same folder.

- `LFM3-VL-2B-Q8_0.gguf`
- `mmproj-LFM3-VL-2B-F16.gguf`

ElMouse looks for the `LFM3` folder in its own folder and in the folder above it. If the files are elsewhere, pass `--lfm-dir "D:\Models\LFM3"`. [Liquid AI model files](https://huggingface.co/LiquidAI/LFM3-VL-2B-GGUF/tree/main) · [llama.cpp releases](https://github.com/ggml-org/llama.cpp/releases)

With intent assist on, the model does two jobs:

- **It checks a newly appearing hand.** On the first frame of a new hand, the model looks at a close-up crop. The 0.2-second entry wait of the pointer does not depend on the model's answer. An early "no" can stop an object mistaken for a hand. A late answer never interrupts a drag that has already started.
- **It confirms a weak pinch.** When the thumb clearly approaches a finger but the pinch stays weak, the model looks at a close-up of the hand. The hand joints always decide which button is clicked; the model only confirms whether it sees a pinch.

The answers are limited to fixed labels with a llama.cpp grammar, so the model cannot produce an invalid answer. The model process that ElMouse starts is ended by Windows even if ElMouse closes unexpectedly.

## Privacy and security

- No internet access: the only network connection is to the local model server at 127.0.0.1 (the computer itself). The server is started offline, listens only on that address, and uses a port and an access key that change at every start, so other computers and web pages cannot reach it.
- MediaPipe, the hand tracking library, contains a usage logger that uploads to Google (`play.googleapis.com/log`), with no setting to turn it off. Since 1.2.0, ElMouse cuts it off inside its own process before the hand tracker starts: the library's calls that would send a request return "failed", so nothing is sent (`Kaynak/offline.py`, checked by `tests/test_offline.py`). Nothing else on the computer changes. **Versions 1.0.0 to 1.1.1 did not do this**: while they ran, MediaPipe could contact Google with its usage statistics. ElMouse itself never passed camera pictures or anything else to that logger.
- Camera images are processed in memory only. They are never saved and never sent anywhere. The mini camera window only shows the picture on your own screen.
- ElMouse only writes its own settings files in `%LOCALAPPDATA%\ElMouse` and checks them when reading.
- ElMouse sends mouse and keyboard input, which is its job. Windows does not let it control programs running as administrator.

## Tests

```powershell
$env:PYTHONPATH = (Resolve-Path .\Kaynak).Path
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

The tests need no camera, model files or network. On GitHub they run automatically on Windows for every push (`.github/workflows/tests.yml`).

## Licenses

ElMouse's own source code, tests and documentation are licensed under the GNU General Public License version 3 (`GPL-3.0-only`). You may use, modify and distribute the app. When you distribute a GPL-covered derivative, state your changes, keep the license notices and give recipients access to the corresponding source code under the same license. [ElMouse license](LICENSE)

`assets/hand_landmarker.task` in this repository is Google's MediaPipe Hand Landmarker (Full) model. The file has the same SHA-256 value as the version its maker published and is distributed under the Apache License 2.0. [Model source and SHA-256](https://huggingface.co/litert-community/MediaPipe-HandLandmarker-Full/blob/main/hand_landmarker.task) · [License text shipped with it](assets/MediaPipe-LICENSE.txt)

The LFM3 packages on the Releases page contain the files published by Liquid AI and llama.cpp, unchanged and together with their license texts. The LFM3 weights are distributed under the LFM Open License v1.0 (`LFM3\LFM3-LICENSE.txt`): they may be used, copied and distributed free of charge, and the license text must be passed on with them. Commercial use by organizations with annual revenue of 10 million US dollars or more is not covered by this license. llama.cpp is distributed under the MIT license (`LFM3\llama.cpp-LICENSE.txt`), and `libomp.dll` under the Apache License 2.0 with LLVM exceptions (`LFM3\LICENSE-LLVM-OpenMP`, shipped by llama.cpp). [Liquid AI license](https://huggingface.co/LiquidAI/LFM3-VL-2B-GGUF/blob/main/LICENSE) · [llama.cpp license](https://github.com/ggml-org/llama.cpp/blob/master/LICENSE) · [LLVM license](https://llvm.org/LICENSE.txt)

## Building the Windows package

After the setup above, run this in the project root. The output is in `dist\ElMouse`.

```powershell
.\.venv\Scripts\python.exe -m pip install PyInstaller==6.22.3
.\.venv\Scripts\python.exe -m PyInstaller .\ElMouse.spec
```
