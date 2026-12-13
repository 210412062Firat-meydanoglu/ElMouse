"""Turkish and English texts of the window.

The gesture engine, the camera and the model keep writing their Turkish
messages; tests and the click logic depend on those exact strings. They are
translated only when they are drawn: `Texts.say` looks a message up here and
returns it unchanged if no translation is known.
"""
import ctypes
import re

LANGUAGES = ("tr", "en")


def default_language():
    """Turkish on a Turkish Windows, English everywhere else."""
    try:
        language = ctypes.windll.kernel32.GetUserDefaultUILanguage()
    except (AttributeError, OSError):
        return "en"
    return "tr" if language & 0x3FF == 0x1F else "en"


# Texts of the window itself: key -> (Turkish, English).
UI = {
    "subtitle": ("Kamera ile fare kontrolü", "Mouse control with your camera"),
    "start": ("Başlat", "Start"),
    "pause": ("Duraklat", "Pause"),
    "active": ("Etkin", "Active"),
    "paused": ("Duraklatıldı", "Paused"),
    "calibrating": ("Tık ayarı", "Click calibration"),
    "problem": ("Sorun", "Problem"),
    "settings": ("Ayarlar", "Settings"),
    "done": ("Bitti", "Done"),
    "gestures": ("El hareketleri", "Hand gestures"),
    "g_pointer": ("İmleç", "Pointer"),
    "g_pointer_d": ("Avucun açıkken elini hareket ettir.", "Move your hand with the palm open."),
    "g_left": ("Sol tık · Çift tık", "Left click · Double click"),
    "g_left_d": ("Başparmağı işarete dokundur. İki kez: çift tık.", "Touch thumb to index. Twice: double click."),
    "g_right": ("Sağ tık", "Right click"),
    "g_right_d": ("Başparmağı orta parmağa dokundur.", "Touch thumb to middle finger."),
    "g_drag": ("Basılı tut · Sürükle", "Hold · Drag"),
    "g_drag_d": ("Sıkıştırıp tut, elini taşı: seç, taşı, büyüt.", "Pinch and hold, move: select, move, resize."),
    "g_move": ("Pencere taşı", "Move windows"),
    "g_move_d": ("Yalnızca başlık ve kaydırma çubuğu tutulur.", "Only title bars and scroll bars are held."),
    "g_scroll": ("Kaydır", "Scroll"),
    "g_scroll_d": ("İşaret parmağıyla kısa bir yay çiz.", "Draw a short arc with your index finger."),
    "g_copy": ("Kopyala · Yapıştır", "Copy · Paste"),
    "g_copy_d": ("Başparmak yüzükte: kopyala · serçede: yapıştır.", "Thumb on ring: copy · on little: paste."),
    "language": ("Dil", "Language"),
    "speed": ("İmleç hızı", "Pointer speed"),
    "slow": ("Hassas", "Precise"),
    "normal": ("Dengeli", "Balanced"),
    "fast": ("Hızlı", "Fast"),
    "free_drag": ("Serbest sürükleme", "Free drag"),
    "reverse": ("Ters kaydırma", "Reverse scrolling"),
    "shortcuts": ("Kopyala-yapıştır pozları", "Copy and paste poses"),
    "mini": ("Mini kamera penceresi", "Mini camera window"),
    "mini_off": ("Kapalı", "Off"),
    "mini_top-left": ("Sol üst", "Top left"),
    "mini_top-right": ("Sağ üst", "Top right"),
    "more_in_settings": ("Dil, hız ve diğer seçenekler: Ayarlar", "Language, speed and more: Settings"),
    "sound": ("Sesli uyarılar", "Sound alerts"),
    "calibration": ("Elinize göre tık ayarı", "Click calibration for your hand"),
    "calibrate": ("Tık ayarı", "Calibrate"),
    "cancel": ("Vazgeç", "Cancel"),
    "defaults": ("Varsayılan", "Default"),
    "intent": ("Niyet desteği (LFM3)", "Intent assist (LFM3)"),
    "analyze": ("Kareyi incele", "Inspect frame"),
    "analyzing": ("İnceleniyor…", "Inspecting…"),
    "files": ("Dosyalar", "Files"),
    "camera": ("Kamera", "Camera"),
    "camera_permissions": ("Kamera izinleri", "Camera permissions"),
    "retry": ("Yeniden dene", "Try again"),
    "switch_camera": ("Kamera değiştir", "Switch camera"),
    "hand_tracked": ("El algılandı", "Hand detected"),
    "hand_edge": ("El kenarda", "Hand at the edge"),
    "hand_lost": ("El görünmüyor", "No hand visible"),
    "hand_none": ("El bekleniyor", "Waiting for a hand"),
    "tip_paused": ("Başlatmak için F8'e basın veya Başlat'a tıklayın.", "Press F8 or click Start to begin."),
    "tip_edge": ("Eliniz kameranın kenarında. Biraz içeri alın.", "Your hand is at the edge of the picture. Move it inward."),
    "tip_lost": ("Eliniz görünmüyor. Kameranın önüne getirin.", "Your hand is not visible. Bring it in front of the camera."),
    "tip_pointer": ("Başparmak + işaret: sol tık  ·  Başparmak + orta: sağ tık",
                    "Thumb + index: left click  ·  Thumb + middle: right click"),
    "keys": ("F8  Başlat / Duraklat    F9  Duraklat    Esc  Kapat", "F8  Start / Pause    F9  Pause    Esc  Close"),
    "tracking_ms": ("El takibi {ms} ms", "Hand tracking {ms} ms"),
    "slow_cpu": ("İşlemci yetişmiyor · El takibi {ms} ms · Diğer programları kapatın",
                 "The processor cannot keep up · Hand tracking {ms} ms · Close other programs"),
    "slow_camera": ("Kamera yavaş · {fps} FPS · Ortamı aydınlatın", "Slow camera · {fps} FPS · Add more light"),
    "lfm_files": ("Yerel model dosyaları", "Local model files"),
    "lfm_size": ("{variant} + görüntü · {size} GB", "{variant} + image · {size} GB"),
    "lfm_api": ("Yerel API bağlantısı", "Local API connection"),
    "lfm_missing": ("LFM3 klasörü bulunamadı", "LFM3 folder not found"),
    "mini_paused": ("Duraklatıldı · F8 ile başlat", "Paused · F8 to start"),
    "mini_no_camera": ("Kamera görüntüsü yok", "No camera picture"),
    # Reading mode
    "reading": ("Okuma", "Reading"),
    "reading_mode": ("Okuma modu", "Reading mode"),
    "tip_reading": ("Okuma modu: tıklamalar kapalı. Kaydırmak için işaret parmağıyla yay çizin.",
                    "Reading mode: clicks are off. Draw an arc with your index finger to scroll."),
    "mini_reading": ("Okuma modu · çıkmak için burada sıkıştır", "Reading mode · pinch here to exit"),
    "off_in_reading": ("Okuma modunda kapalı.", "Off in reading mode."),
    # Settings pages and the program
    "tab_control": ("Kontrol", "Control"),
    "tab_app": ("Uygulama", "App"),
    "autostart": ("Windows ile başlat", "Start with Windows"),
    "about_line": ("Çevrimdışı · GPL-3.0", "Offline · GPL-3.0"),
    "project_page": ("Proje sayfası", "Project page"),
    # Notification area icon
    "tray_show": ("ElMouse'u göster", "Show ElMouse"),
    "tray_exit": ("Çık", "Exit"),
    "tray_tip": ("ElMouse · {state}", "ElMouse · {state}"),
}

# Messages written by the engine, the camera and the model, in Turkish.
MESSAGES = {
    "El bekleniyor": "Waiting for a hand",
    "Avuçla yönlendir": "Pointer follows your palm",
    "Elini aç": "Open your hand",
    "Sol tık hazır": "Left click ready",
    "Sağ tık hazır": "Right click ready",
    "Sol tık adayı": "Possible left click",
    "Sağ tık adayı": "Possible right click",
    "Sol tık": "Left click",
    "Sağ tık": "Right click",
    "Çift tık": "Double click",
    "Çift tık hazır": "Double click ready",
    "Sol tuş basılı": "Left button down",
    "Sürükle": "Dragging",
    "Sürükleme bitti": "Drag finished",
    "Sürükle · El bekleniyor": "Dragging · waiting for the hand",
    "Taşımak için pencere başlığını tut": "Hold a window title to move it",
    "Seçmek için elini taşı": "Move your hand to select",
    "Seçiliyor · Bırakınca biter": "Selecting · release to finish",
    "Kaydırma hazır · Yay çiz": "Scroll ready · draw an arc",
    "Avucunu aç · İmleç": "Open your palm · pointer",
    "Yayla kaydır · Avucunu açarak çık": "Scroll with an arc · open your palm to stop",
    "Kaydırma · Avucunu açarak çık": "Scrolling · open your palm to stop",
    "Sayfa aşağı": "Page down",
    "Sayfa yukarı": "Page up",
    "Kopyala…": "Copy…",
    "Kopyalandı": "Copied",
    "Yapıştır…": "Paste…",
    "Yapıştırıldı": "Pasted",
    "Duraklatıldı": "Paused",
    # Click calibration
    "Avucunu rahatça aç": "Open your palm loosely",
    "Başparmakla işareti hafifçe sıkıştır ve tut": "Pinch thumb and index lightly and hold",
    "Parmakları ayır ve avucunu aç": "Separate your fingers and open your palm",
    "Başparmakla orta parmağı hafifçe sıkıştır ve tut": "Pinch thumb and middle finger lightly and hold",
    "Bitirmek için avucunu aç": "Open your palm to finish",
    "Varsayılan tık ayarı · F8 ile başlat": "Default click calibration · press F8 to start",
    "Kayıtlı ayar silinemedi": "The saved calibration could not be deleted",
    "Tık ayarı iptal edildi": "Click calibration cancelled",
    "Örnek alınamadı · Tık ayarını yeniden aç": "No sample taken · open the click calibration again",
    "Tık ayarı kaydedildi · F8 ile başlat": "Click calibration saved · press F8 to start",
    "Tık ayarı kaydedilemedi": "The click calibration could not be saved",
    # Camera
    "Kamera görüntüsü bekleniyor…": "Waiting for the camera picture…",
    "Kamera görüntüsü kesildi.": "The camera picture stopped.",
    "Ayarlar → Gizlilik ve güvenlik → Kamera bölümünü açın.": "Open Settings → Privacy & security → Camera.",
    # Windows input
    "Windows imleç konumunu ayarlayamadı.": "Windows could not set the pointer position.",
    "Windows imleç konumunu okuyamadı.": "Windows could not read the pointer position.",
    "Windows kısayolu gönderemedi.": "Windows could not send the shortcut.",
    "Windows tıklamayı uygulayamadı.": "Windows could not perform the click.",
    "Windows sol tuşa basamadı.": "Windows could not press the left button.",
    "Windows pencereyi taşıyamadı.": "Windows could not move the window.",
    "Windows sol tuşu bırakamadı.": "Windows could not release the left button.",
    "Windows kaydırmayı uygulayamadı.": "Windows could not scroll.",
    # Local model
    "Yerel model arka planda yüklenir.": "The local model loads in the background.",
    "LFM3 sıkıştırma pozunu doğruladı.": "LFM3 confirmed the pinch.",
    "LFM3: Kameradaki nesne el değil, imleci oynatmıyor.": "LFM3: the object in the picture is not a hand; it does not move the pointer.",
    "LFM3 el hareketini değerlendiriyor…": "LFM3 is checking the gesture…",
    "Model klasörü Dosya Gezgini’nde açılamadı.": "The model folder could not be opened in File Explorer.",
    "LFM3 sunucusu henüz hazır değil. Biraz sonra yeniden deneyin.": "The LFM3 server is not ready yet. Try again shortly.",
    "Yerel LFM3 sunucusu geçerli JSON döndürmedi.": "The local LFM3 server did not return valid JSON.",
    "Yerel LFM3 sunucusu beklenmeyen bir yanıt döndürdü.": "The local LFM3 server returned an unexpected answer.",
    "Yerel LFM3 sunucusu yanıt vermedi.": "The local LFM3 server did not answer.",
    "Yerel LFM3 sunucusu model listesini döndürmedi.": "The local LFM3 server did not return its model list.",
    "Yerel sunucuda LFM3-VL-2B bulunamadı.": "LFM3-VL-2B was not found on the local server.",
    "Yerel LFM3 sunucusu sınıflandırma yanıtı döndürmedi.": "The local LFM3 server returned no classification.",
    "Yerel LFM3 yanıtı metin içermiyor.": "The local LFM3 answer contains no text.",
    "Yerel model kapatıldı.": "The local model was closed.",
    "Yerel LFM3 modeli başlatılamadı.": "The local LFM3 model could not be started.",
    "Karede geçerli bir el alanı yok.": "The frame has no valid hand area.",
    "Kare JPEG olarak hazırlanamadı.": "The frame could not be prepared as JPEG.",
    "LFM3 başlangıç görüntüsü hazırlanamadı.": "The LFM3 warm-up picture could not be prepared.",
    "Görüntü dosyası okunamadı.": "The image file could not be read.",
    "LFM3 adresi yerel bir HTTP /v1 adresi olmalı.": "The LFM3 address must be a local HTTP /v1 address.",
    "İşaret etme": "Pointing",
    "Başparmak + işaret": "Thumb + index",
    "Başparmak + orta": "Thumb + middle",
    "İki parmak açık": "Two fingers open",
    "Diğer veya belirsiz": "Other or unclear",
}

# Messages with a changing part. Each pattern gives the English form; the
# groups are translated as well where they are messages themselves.
PATTERNS = (
    (re.compile(r"(\d)/5 {3}(.+)"), lambda m, say: f"{m[1]}/5   {say(m[2])}"),
    (re.compile(r"Kamera açılıyor · (.+)"), lambda m, say: f"Opening the camera · {m[1]}"),
    (re.compile(r"Kamera (.+) ile yeniden açılıyor…"), lambda m, say: f"Reopening the camera with {m[1]}…"),
    (re.compile(r"Kamera (\d+) açılamadı\. .*", re.S),
     lambda m, say: f"Camera {m[1]} could not be opened. Check that desktop apps may use the camera and "
                    f"that no other app is using it."),
    (re.compile(r"Kamera (\d+)(.*)"), lambda m, say: f"Camera {m[1]}{m[2]}"),
    (re.compile(r"Hareket işlenemedi: (.*)", re.S), lambda m, say: f"The gesture could not be processed: {say(m[1])}"),
    (re.compile(r"LFM3 sunucusu HTTP (\d+) döndürdü\..*", re.S),
     lambda m, say: f"The LFM3 server returned HTTP {m[1]}. Check the model and its image support."),
    (re.compile(r"LFM3 beklenen etiketi döndürmedi \((\d+) ms\)\."),
     lambda m, say: f"LFM3 did not return an expected label ({m[1]} ms)."),
    (re.compile(r"Yerel LFM3 çalıştırılamadı: (.*)", re.S), lambda m, say: f"The local LFM3 could not be run: {m[1]}"),
    (re.compile(r"LFM3 (\S+) dosyaları bulunamadı\."), lambda m, say: f"LFM3 {m[1]} files not found."),
    (re.compile(r"(.+)  ·  (\d+) ms"), lambda m, say: f"{say(m[1])}  ·  {m[2]} ms"),
)


class Texts:
    """The texts of one language: `texts("start")` for window texts, `texts.say(message)` for messages."""

    def __init__(self, language="tr"):
        self.language = language if language in LANGUAGES else "tr"
        self.index = LANGUAGES.index(self.language)

    def __call__(self, key, **values):
        text = UI[key][self.index]
        return text.format(**values) if values else text

    def say(self, message):
        if not message or self.language == "tr":
            return message or ""
        if message in MESSAGES:
            return MESSAGES[message]
        for pattern, english in PATTERNS:
            match = pattern.fullmatch(message)
            if match:
                return english(match, self.say)
        return message
