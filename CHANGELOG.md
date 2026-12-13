# Release notes · Sürüm notları

## 1.2.0 · 2026-12-13 · Reading mode, really offline (English)

- **Privacy fix:** MediaPipe, the hand tracking library, contains Google's "Clearcut" usage logger, which uploads statistics to `play.googleapis.com/log`, and MediaPipe has no setting to turn it off. Versions 1.0.0 to 1.1.1 let it run: while they ran, MediaPipe could contact Google, contrary to what the READMEs said. ElMouse now cuts it off inside its own process before the hand tracker starts: the library's calls that would send a request are redirected to a tiny function that only reports failure (`Kaynak/offline.py`). Measured over 45 seconds of hand tracking, before: a connection to a Google server every time; now: no connection to any other computer, with MediaPipe 1.2.3 and 1.4.0 alike. Nothing outside ElMouse's process changes. ElMouse never handed camera pictures or anything else to that logger.
- **Reading mode:** the pointer and scrolling work, but no pinch clicks, drags, copies or pastes, so a relaxed hand never clicks by accident while reading. The **Reading** button at the top of the window, **Settings → Control** and the icon next to the clock turn it on and off. Pinches still work on ElMouse's own window, and the mini camera window takes a pinch to leave reading mode.
- **Settings in two pages:** **Control** (pointer speed, reading mode, free drag, reverse scrolling, copy and paste poses, click calibration) and **App** (language, mini camera window, sound alerts, start with Windows, LFM3, version).
- **Start with Windows** (packaged ElMouse.exe): one entry in the user's startup programs; ElMouse then starts minimized and paused (`--minimized`). A second start with Windows never pops up a window that is already open. If the camera is not ready at that moment, F8 or Start tries it again. An entry switched off in Task Manager shows as off in ElMouse, and turning it on in ElMouse turns it on in Windows again.
- **Icon next to the clock:** a click shows the window; the right-click menu has Show ElMouse, Start/Pause, Reading mode and Exit.
- **Version** under Settings → App with a link to the project page, and in the exe's file properties.
- **Small fixes:** starting ElMouse again restores its window only when it was minimized (a maximized window stays maximized); `--test-camera` while ElMouse runs ends with exit code 1; switching cameras during control cannot play a stray "hand lost" sound.
- **Libraries:** MediaPipe 1.2.3 → 1.4.0 (same hand model file; on the same live camera frames both versions found the hand in the same frames with the same joint positions, and hand tracking took 8.5 ms instead of 9.0 ms), Pillow 12.2.0 → 13.0.0 (the window is drawn the same; at most 28 edge pixels differ by up to 9 grey levels). OpenCV 5.1.0.95, NumPy 2.5.5, PyInstaller 6.22.3, the hand model and the LFM3 model files were already the newest. The LFM3 server moves from llama.cpp build 12651 to build 13171: it accepts every option ElMouse passes and gave the same answers to the same test pictures at about the same speed (about 0.1 s each). Only its very first start was slow (19 s, once); later starts took about 2 s, the old server 3 s at the same moment. The LFM3 package now carries llama.cpp's own license file for `libomp.dll` (`LICENSE-LLVM-OpenMP`).
- 304 tests (26 new: reading mode, start with Windows, the tray icon, the mini window's pinch, staying offline and the small fixes).

## 2026-12-13 · Sürüm 1.2.0 (okuma modu, gerçekten çevrimdışı)

- **Gizlilik düzeltmesi:** El takibi kitaplığı MediaPipe, Google'ın "Clearcut" kullanım günlükleyicisini içerir; bu günlükleyici istatistikleri `play.googleapis.com/log` adresine gönderir ve MediaPipe'ın onu kapatan bir ayarı yoktur. 1.0.0–1.1.1 sürümleri buna engel olmuyordu: bu sürümler çalışırken MediaPipe, README'lerde yazanın aksine Google'a bağlanabiliyordu. ElMouse artık el takibi başlamadan önce bunu kendi sürecinin içinde kesiyor: kitaplığın istek gönderecek çağrıları yalnızca "başarısız" diyen küçük bir işleve yönlendiriliyor (`Kaynak/offline.py`). 45 saniyelik el takibinde ölçüldü. Önce her seferinde bir Google sunucusuna bağlantı vardı; şimdi MediaPipe 1.2.3'te de 1.4.0'da da başka hiçbir bilgisayara bağlantı yok. ElMouse'un süreci dışında hiçbir şey değişmiyor. ElMouse bu günlükleyiciye hiçbir zaman kamera görüntüsü ya da başka bir şey vermedi.
- **Okuma modu:** İmleç ve kaydırma çalışır, ama hiçbir sıkıştırma tıklamaz, sürüklemez, kopyalamaz ya da yapıştırmaz; okurken gevşek duran el yanlışlıkla bir yere tıklamaz. Pencerenin üstündeki **Okuma** düğmesi, **Ayarlar → Kontrol** ve saatin yanındaki simge açıp kapatır. Sıkıştırmalar ElMouse'un kendi penceresinde çalışmaya devam eder; mini kamera penceresinde sıkıştırınca okuma modu kapanır.
- **İki sayfalı Ayarlar:** **Kontrol** (imleç hızı, okuma modu, serbest sürükleme, ters kaydırma, kopyala-yapıştır pozları, tık ayarı) ve **Uygulama** (dil, mini kamera penceresi, sesli uyarılar, Windows ile başlat, LFM3, sürüm).
- **Windows ile başlat** (hazır paketteki ElMouse.exe): Kullanıcının başlangıç programlarına tek bir kayıt; ElMouse o zaman küçültülmüş ve duraklatılmış açılır (`--minimized`). Windows ile ikinci bir başlatma, zaten açık olan pencereyi öne fırlatmaz. Kamera o an hazır değilse F8 veya Başlat onu yeniden dener. Görev Yöneticisi'nden kapatılan kayıt ElMouse'ta da kapalı görünür; ElMouse'ta yeniden açmak onu Windows'ta da açar.
- **Saatin yanında simge:** Tıklayınca pencere öne gelir; sağ tık menüsünde ElMouse'u göster, Başlat/Duraklat, Okuma modu ve Çık var.
- **Sürüm** Ayarlar → Uygulama'da proje sayfası bağlantısıyla birlikte ve exe'nin dosya özelliklerinde görünüyor.
- **Küçük düzeltmeler:** ElMouse yeniden başlatılınca penceresi yalnızca küçültülmüşse eski boyutuna döner (ekranı kaplayan pencere öyle kalır); ElMouse açıkken `--test-camera` 1 çıkış koduyla biter; denetim açıkken kamera değiştirmek yersiz bir "el kayboldu" sesi çalamaz.
- **Kitaplıklar:** MediaPipe 1.2.3 → 1.4.0 (aynı el modeli dosyası; aynı canlı kamera karelerinde iki sürüm de eli aynı karelerde ve eklemleri aynı yerlerde buldu, el takibi 9,0 ms yerine 8,5 ms sürdü), Pillow 12.2.0 → 13.0.0 (pencere aynı çiziliyor; en fazla 28 kenar pikseli en fazla 9 gri ton farklı). OpenCV 5.1.0.95, NumPy 2.5.5, PyInstaller 6.22.3, el modeli ve LFM3 model dosyaları zaten en yeni sürümdeydi. LFM3 sunucusu llama.cpp build 12651'den build 13171'e geçti: ElMouse'un verdiği tüm seçenekleri tanıyor, aynı deneme görüntülerine aynı cevapları aşağı yukarı aynı hızda verdi (her biri yaklaşık 0,1 s). Yalnızca en ilk açılışı yavaştı (bir kereye mahsus 19 s); sonraki açılışlar yaklaşık 2 s sürdü, eski sunucu aynı anda 3 s. LFM3 paketinde artık `libomp.dll` için llama.cpp'nin kendi lisans dosyası (`LICENSE-LLVM-OpenMP`) var.
- 304 test (26 yeni: okuma modu, Windows ile başlatma, bildirim alanı simgesi, mini pencerede sıkıştırma, çevrimdışı kalma ve küçük düzeltmeler).

## 1.1.1 · 2026-11-28 · Small fixes (English)

Fixes found in an external code review. Nothing changes in normal use; the gesture engine is unchanged.

- **License file:** the LFM3 server package shipped MediaPipe's license text under the name `libomp-Apache-2.0-LICENSE.txt`. It now holds the real LLVM license (Apache 2.0 with LLVM Exceptions) that covers `libomp.dll`. The READMEs name this license too.
- **Frame rate:** two camera frames with the same time stamp could divide by zero and close the app; the frame rate is now 0 for such a moment.
- **Starting control:** pressing F8 right after lowering the hand no longer plays the "hand lost" sound.
- **Window moving without free drag:** if Windows refused the last move of a held window, the window stayed attached to the pointer; it is now let go.
- **Local model:** after the model server had crashed, it counted as ready again before the new server answered.
- **Camera names:** a camera without a name was called "Kamera 0" next to "(1/2)"; it is now "Kamera 1".
- **Without icon fonts** (Windows editions without Segoe icons) controls no longer leave a gap; the window releases its brush and icons when it closes.
- Docs: the copy and paste gesture is named in the Turkish README's first sentence, and the guides quote the LFM3 message exactly. 278 tests (7 new, one per fix).

## 2026-11-28 · Sürüm 1.1.1 (küçük düzeltmeler)

Harici bir kod incelemesinde bulunan düzeltmeler. Normal kullanımda hiçbir şey değişmiyor; hareket motoru aynı.

- **Lisans dosyası:** LFM3 sunucu paketinde `libomp-Apache-2.0-LICENSE.txt` adıyla MediaPipe'ın lisans metni duruyordu. Artık `libomp.dll`'yi kapsayan gerçek LLVM lisansı (LLVM istisnalarıyla Apache 2.0) var; README'ler de bu lisansı anıyor.
- **Kare hızı:** Aynı zaman damgalı iki kamera karesi sıfıra bölmeye yol açıp uygulamayı kapatabiliyordu; böyle bir anda kare hızı artık 0 sayılıyor.
- **Denetimi başlatma:** Eli indirdikten hemen sonra F8'e basınca "el kayboldu" sesi artık çalmıyor.
- **Serbest sürükleme kapalıyken pencere taşıma:** Windows tutulan pencerenin son taşımasını reddederse pencere imlece bağlı kalıyordu; artık bırakılıyor.
- **Yerel model:** Model sunucusu çöktükten sonra, yeni sunucu yanıt vermeden yeniden hazır sayılıyordu.
- **Kamera adları:** Adı olmayan bir kamera "(1/2)" yanında "Kamera 0" diye görünüyordu; artık "Kamera 1".
- **Simge yazı tipi olmayan Windows'ta** denetimlerde boşluk kalmıyor; pencere kapanırken fırçasını ve simgelerini bırakıyor.
- Belgeler: Türkçe README'nin ilk cümlesinde kopyala-yapıştır da anılıyor, kılavuzlar LFM3 mesajını birebir aktarıyor. 278 test (7 yeni, her düzeltme için bir tane).

## 1.1.0 · 2026-11-27 · New window (English)

- **New window:** a calm dark design with cards, sharp text at every display scale and a new app icon. The camera picture, what your hand is doing and the gesture list stay in view; the other options moved to a **Settings** panel behind the gear button.
- **English and Turkish:** every text in the window, including the messages of the gesture engine, the camera and the local model, exists in both languages. The window opens in Turkish on a Turkish Windows and in English elsewhere. Switch it in Settings or with `--language en|tr`.
- **Hand at the edge or lost:** the hand label and a bar on that side of the picture turn yellow when the hand reaches the edge of the camera picture, red when it is lost. While control is on, a soft sound says the same, once per event and at most every two seconds (Settings → Sound alerts).
- **Mini camera window:** while the ElMouse window is not in front, a small always-on-top camera picture in the top right (or left) corner shows your hand, like the picture of a video call. It takes the shape of your camera's picture, never takes the focus, lets clicks through to the window below and turns see-through when the pointer comes near. Settings → Mini camera window: top left, top right or off.
- **Settings kept:** language, mini window corner, sound alerts and the new switch for the copy and paste poses are saved with the other choices. Settings files written by 1.0.0 load unchanged.
- **Drawing cost:** text is drawn only when it changes, and the camera frame is shrunk in two cheap steps, so a 1080p frame takes about 1 ms to draw instead of 7 ms. Paused with the window in front, the packaged app used 38% of one core against 42% for 1.0.0; minimized with the mini window about 24% (1.0.0 without a mini window: 21%). Averages of three runs each on the development PC.
- The gesture engine is unchanged. 271 tests; the new ones check that every on-screen message has an English form, that no label is cut in either language (also with the Windows 10 fonts), the timing of the edge and lost alerts, the mini window's placement, shape and click-through, and that drawing never changes the camera frame.

## 2026-11-27 · Sürüm 1.1.0 (yeni pencere)

- **Yeni pencere:** Kartlardan oluşan, sakin, koyu bir tasarım; her ekran ölçeğinde keskin yazılar ve yeni bir uygulama simgesi. Kamera görüntüsü, elin o an ne yaptığı ve el hareketlerinin listesi hep görünür; diğer seçenekler dişli düğmesinin açtığı **Ayarlar** paneline taşındı.
- **Türkçe ve İngilizce:** Penceredeki her yazı, hareket motorunun, kameranın ve yerel modelin mesajları da dahil, iki dilde var. Pencere Türkçe Windows'ta Türkçe, diğerlerinde İngilizce açılır; Ayarlar'dan veya `--language tr|en` ile değiştirilir.
- **El kenarda veya kayboldu:** El kamera görüntüsünün kenarına gelince el etiketi ve görüntünün o kenarındaki çizgi sarıya, el kaybolunca etiket kırmızıya döner. Denetim açıkken aynı şeyi yumuşak bir ses de söyler; olay başına bir kez ve en fazla iki saniyede bir (Ayarlar → Sesli uyarılar).
- **Mini kamera penceresi:** ElMouse penceresi önde değilken sağ (veya sol) üst köşede hep üstte duran küçük bir kamera görüntüsü, görüntülü görüşmelerdeki gibi elinizi gösterir. Kameranızın görüntü oranını alır, odağı hiç almaz, tıklamaları alttaki pencereye geçirir ve imleç yaklaşınca saydamlaşır. Ayarlar → Mini kamera penceresi: sol üst, sağ üst veya kapalı.
- **Ayarlar saklanır:** Dil, mini pencerenin köşesi, sesli uyarılar ve kopyala-yapıştır pozlarının yeni anahtarı diğer seçimlerle birlikte kaydedilir. 1.0.0'ın yazdığı ayar dosyaları olduğu gibi okunur.
- **Çizim yükü:** Yazılar yalnızca değiştiğinde çiziliyor, kamera karesi iki ucuz adımda küçültülüyor; 1080p bir karenin çizimi 7 ms yerine yaklaşık 1 ms sürüyor. Pencere öndeyken ve denetim duraklatılmışken paketlenmiş uygulama tek çekirdeğin %38'ini kullandı (1.0.0: %42); küçültülmüşken mini pencereyle yaklaşık %24 (1.0.0, mini pencere olmadan: %21). Geliştirme bilgisayarında üçer ölçümün ortalaması.
- Hareket motoru değişmedi. 271 test; yeniler, ekrandaki her mesajın İngilizcesi olduğunu, iki dilde de hiçbir yazının kesilmediğini (Windows 10 yazı tipleriyle de), kenar ve kayıp uyarılarının zamanlamasını, mini pencerenin yerini, oranını ve tıklamaları geçirdiğini ve çizimin kamera karesini hiç değiştirmediğini denetliyor.

## 1.0.0 · 2026-11-27 · First public release (English)

ElMouse controls the Windows pointer with one hand in front of a webcam, fully offline.

- **Gestures:** move the pointer with the open palm; left click (thumb + index), right click (thumb + middle), double click, press-hold-drag (select text, move and resize windows, drag files), scrolling with a short index-finger arc, copy (thumb on the ring fingertip) and paste (thumb on the little fingertip). Clicks also work with the hand turned sideways; making a fist never clicks.
- **Double click:** after a left click the pointer waits on that point for 1.2 seconds, so the second pinch lands on the same spot and Windows receives a real double click. A click followed by press-and-move becomes a normal drag.
- **Tuned on recorded use:** the 15 adjustable thresholds of the gesture engine were checked on eight recorded test sessions (about 34,700 frames) with leave-one-session-out validation; one side-click threshold changed. No neural network was trained: ElMouse never records camera images, and a model trained on one person's hand could work worse for others. "Tık ayarı" (click calibration) adapts the clicks to each user.
- **Optional local model:** Liquid AI's LFM3-VL-2B checks newly appearing hands and confirms weak pinches. It ships as two extra release packages (a GitHub release file may be at most 2 GiB) with its license; the model files are identical to Liquid AI's published files (SHA-256).
- **Security:** the only network connection goes to the local model server on 127.0.0.1, which runs offline with a port and access key that change at every start. ElMouse looks for the model server only in its own folder and the folder above it. SHA-256 checksums of all packages are in `ElMouse-1.0.0-SHA256SUMS.txt`.
- **Compatibility:** Windows 10 and 11 (64-bit). Media Foundation with DirectShow fallback, camera switching, saved settings, display-scale aware window, frame skipping on slow processors. Tested on one Windows 11 PC (RTX 4060, Logitech Brio 100).
- Documentation in English (README.md, GUIDE.txt) and Turkish (README.tr.md, KILAVUZ.txt). The app's on-screen texts are in Turkish. The development history below is in Turkish.
- 232 tests.

## 2026-11-27 · Sürüm 1.0.0 (ilk yayın)

- **İki dilli belgeler:** README İngilizce (`README.md`) ve Türkçe (`README.tr.md`); kullanım kılavuzu İngilizce (`GUIDE.txt`) ve Türkçe (`KILAVUZ.txt`). İngilizce README, ekrandaki Türkçe terimlerin anlamlarını bir tabloda veriyor.

- **Kayıtlarla ayar:** Hareket motorunun ayarlanabilir 15 eşiği, sekiz kayıtlı denemenin tamamı (yaklaşık 34.700 kare) yeniden oynatılarak tarandı. Her eşikte kayıtlardan biri dışarıda bırakıldı; değer kalan yedi kayıtla seçilip dışarıdaki kayıtta sınandı. 14 eşik zaten en iyi değerindeydi ve geniş bir aralıkta sonuç değişmiyordu. Yalnızca yan tıkta tek parmak çiftinin kapandığına karar veren eşik (`COVERED_SELECTIVITY`) 0,25'ten 0,22'ye indi. Böylece kaçan bir yan sağ tık ve hızlı bir sıkıştırma daha yakalanıyor; sekiz kaydın başka hiçbir yerinde tık değişmedi.
- **Neden bir sinir ağı eğitilmedi:** ElMouse kamera görüntüsü kaydetmez. El modelini (MediaPipe) veya LFM3'ü yeniden eğitmek, çok sayıda kişiden etiketli görüntü gerektirir. Tek kişinin verisiyle eğitilen bir model başka ellerde daha kötü çalışabilir. Kişiye göre ayar için uygulamadaki **Tık ayarı** kullanılır.
- **Yayın hazırlığı:** README'ye hazır paketin indirilip çalıştırılması eklendi. Belgelerdeki tek bir bilgisayara özgü ifadeler genelleştirildi.
- **LFM3 hazır paketle:** Yerel model Releases'ta iki ek paket olarak dağıtılıyor: sunucu ve görüntü bileşeni ile dil modeli. GitHub'da bir dosya en fazla 2 GiB olabildiği için iki pakete bölündü. Dosyalar Liquid AI'ın ve llama.cpp'nin yayımladığı haliyle, lisans metinleriyle birlikte duruyor (LFM Open License yeniden dağıtıma izin veriyor).
- **İlk açılış:** Yeni açılmış bir paketten model sunucusunun ilk başlatılışı, bir antivirüs dosyaları tararken 35 saniye bekledi; model yüklemesinin kendisi 2 saniye sürdü. ElMouse bu yüzden sunucuya 25 yerine 90 saniye tanıyor. Bekleme arka planda geçer; imleç ve tıklar etkilenmez.
- **Güvenlik:** ElMouse, kendiliğinden başlattığı model sunucusunu artık yalnızca kendi klasöründe ve bir üst klasörde arıyor; önceden üç üst klasöre kadar çıkıyordu. Model sunucusu zaten yalnızca bilgisayarın kendi adresinden (127.0.0.1), her açılışta değişen bir port ve anahtarla erişilebilir.
- Paketlerin SHA-256 özetleri Releases'taki `ElMouse-1.0.0-SHA256SUMS.txt` dosyasında; indirilen dosyanın değişmediği bununla denetlenebilir. Pakete giren iki LFM3 model dosyasının özetleri, Liquid AI'ın Hugging Face'te yayımladığı özetlerle aynı.
- 232 test.

## 2026-11-26 · Çift tık ve kopyala-yapıştır (üçüncü canlı denemeden sonra)

Üçüncü kayıtlı denemede pencere başlığında ve kelimelerde çift tık, pencere taşıma ve büyütme, kopyala-yapıştır ve yan tıklar denendi. Taşıma, büyütme ve yan tıklar sorunsuzdu. Bu sürüm çift tık ve kopyala-yapıştırdaki sorunları gideriyor.

### Çift tık

- **Sorun:** Çift tık denemelerinden yalnızca ikisini Windows çift tık olarak aldı. İki sıkıştırma arasında avuç 0,04–0,10 avuç boyu kaydı ve imleç 20–38 px oynadı. Windows ise ikinci tıkın 4 px içinde olmasını istiyor. Bir deneme de basıştan basışa 1,57 sn sürdü (birinci tıkın bırakılmasından 1,18 sn).
- **İmleç bekliyor:** Sol tıktan sonra imleç, el tıkın açıldığı yerden 0,2 avuç boyu içinde kaldıkça çift tık süresi boyunca o noktada duruyor. Kayıtlarda çift tık denemeleri arasında avuç en çok 0,15, başka bir hedefe giderken 0,25–1,3 avuç boyu kaydı. Elinizi belirgin biçimde kaydırırsanız imleç serbest kalıyor ve sonraki tık ayrı bir tık oluyor.
- **Süre bırakıştan:** 1,2 saniye artık birinci tıkın bırakıldığı andan sayılıyor. 0,8 saniyeden uzun basılı tutulan ilk basış, çift tıkın yarısı sayılmıyor.
- **Tıktan sonra sürükleme:** Serbest sürüklemede çift tıkın ikinci basışı, parmaklar açılana kadar bekletiliyor. Parmaklar çabuk açılırsa çift tık gidiyor. El kayar veya basış 0,8 saniyeden uzun sürerse normal bir basış ve sürükleme başlıyor. Önceden bir tıktan hemen sonra başlayan seçim veya dosya sürükleme çift tıkla başlıyordu.
- Kayıt yeni kodla oynatıldığında beş çift tık oluşuyor (önceden Windows'a çift tık olarak ulaşan ikiydi). Hepsi, imleç kıpırdamadan ilk tıkın noktasına gönderiliyor. İkinci kayıttaki başlık denemelerinde (395–418 sn) beş çift tık oluşuyor; önceden dörttü.
- Yedi kaydın tamamında tıklar, sağ tıklar, sürüklemeler ve kaydırmalar olay olay aynı kaldı.

### Kopyala ve yapıştır

- **Sorun:** Kullanıcı başparmağını parmak ucuna tık yapar gibi kısaca dokundurdu (0,13–0,33 sn). Parmağı da çoğu zaman yalnızca boğumundan eğdi. Önceki kural parmağın tamamen bükülmesini, derinlikte 0,40 avuç boyu yakınlık ve 0,4 saniye tutmayı istiyordu. Bu kuralla yedi kısayol gitti; ikisi 3–4 saniyelik denemeden sonra geldi, başka bir yapıştırmanın altı dokunuşundan hiçbiri sonuç vermedi.
- **Şimdi:** 0,12 saniyelik bir dokunuş yetiyor. Parmağın avuca doğru eğilmesi yeterli, tamamen bükülmesi gerekmiyor. Derinlik sınırı 0,65 avuç boyu. Başparmak işaret ve orta parmak uçlarından uzak, dokunduğu uca komşu uçtan daha yakın olmalı. Aynı kısayolu tekrarlamak için başparmak uçtan belirgin biçimde (0,6 avuç boyu) ayrılmalı ve poz 0,25 saniye bırakılmalı. Uçta gezinen başparmak kısayolu ikinci kez göndermiyor.
- Diğer altı kaydın 25.700 karesinde yeni bir kısayol tetiklenmedi. İkinci kayıttaki iki bilinçli poz 0,3 saniye erken algılandı. Üçüncü kayıtta kopyala-yapıştır bölümündeki her dokunuş kısayolunu gönderiyor. Çift tıklarda, sürüklemelerde ve yan tıklarda hiç tetiklenmedi.

### Dördüncü canlı deneme (bu sürümle)

- İki başlık çift tıkı (büyütme ve geri alma) ve üç kelime çift tıkı gitti. Geri alma çifti basıştan basışa 1,4 saniye sürdü; önceki kural bunu iki ayrı tık sayardı.
- İki kopyala-yapıştır döngüsünün dört dokunuşu da (0,20–0,27 sn) ilk denemede kısayolunu gönderdi. Not Defteri'ndeki son metinde iki yapıştırma doğru yerde duruyor ve başka hiçbir yer değişmemiş. Aynı el hareketleri önceki kuralla oynatıldığında bu dokunuşların hiçbiri kısayol göndermiyor.
- Bir tıktan 0,8 saniye sonra aynı yerde başlayan sürükleme, çift tık değil normal seçim oldu. Dokuz sağ tık, sürüklemeler ve kaydırma da çalıştı. Kaydırırken yüzük parmağının yakınından geçen başparmak kısayol göndermedi.
- Takip saniyede 30 karede kaldı, el takibi kare başına 7,7 ms sürdü. Kaydın yeniden oynatılması, canlı oturumdaki olayların hepsini aynı zamanlarla verdi.

### Testler

- Çift tık (bırakıştan sayılan süre, uzun ilk basış, bekleyen imleç, tıktan sonra sürükleme ve basılı tutma) ve kısa dokunuşla kopyala-yapıştır (geçerken değme, boğumundan eğilmiş parmak, gezinen başparmak) için testler eklendi. Toplam 231 test.

## 2026-11-26 · Kopyala-yapıştır ve farklı bilgisayarlar

### Kopyala ve yapıştır

- Yeni iki poz eklendi:
  - **Kopyala (Ctrl+C):** Başparmak bükük yüzük parmağının ucunda, işaret, orta ve serçe parmak açık.
  - **Yapıştır (Ctrl+V):** Başparmak bükük serçe parmağının ucunda, işaret, orta ve yüzük parmak açık.
- Pozlar kullanıcının fotoğraflarından ölçüldü. Başparmak ucu bükük parmağın ucuna görüntüde 0,06–0,12, derinlikte 0,09–0,21 avuç boyu uzaklıktaydı; diğer üç parmağın düzlüğü 0,95–1,00'dı.
- Yapıştırma, klavyenin yazdığı pencereye gider. Bu yüzden kural bilerek sıkı tutuldu:
  - Başparmak bükük parmağın ucuna hem görüntüde hem derinlikte değmeli.
  - Diğer üç parmak açık ve düz olmalı.
  - El yaklaşık yarım saniye (0,4 sn) kıpırdamadan tutulmalı.
  - Kısayol bir kez gönderilir; tekrarı için pozdan çıkmak gerekir.
- Poz tutulurken imleç durur ve tık başlayamaz. Alt çubukta "Kopyalandı" veya "Yapıştırıldı" yazar.
- Altı kaydın yaklaşık 25 dakikasında (25.700 kare) pozlar yalnızca kullanıcının bilerek yaptığı iki yerde tetiklendi. Tıklarda, kaydırmalarda, yumruklarda ve sürüklemelerde hiç tetiklenmedi; tık ve sürükleme sonuçları değişmedi.
- `--no-shortcuts` ile kapatılabilir.

### Farklı bilgisayarlar

- **Ekran ölçeği:** Pencere Windows'un ekran ölçeğine göre boyutlanıyor ve o ölçekte keskin çiziliyor. Önceden %125–200 ölçekli dizüstülerde küçük kalıyor, yazılar okunmuyordu. Farklı ölçekli bir monitöre taşınınca pencere yeniden ölçekleniyor. Panel %150'de 5,6 ms'de çiziliyor.
- **Birden fazla kamera:** Kameraların adları Windows'tan okunuyor (Media Foundation sırası, `--camera` numaralarıyla aynı). Birden fazla kamera varsa önizlemede kameranın adı ve **Kamera değiştir** düğmesi görünüyor. Kamera açılamazsa da bu düğme çıkıyor.
- **Ayarlar hatırlanıyor:** Seçilen kamera, Serbest sürükleme, hız ve kaydırma yönü bir sonraki açılışta da kullanılıyor (`%LOCALAPPDATA%\ElMouse\settings-v1.json`). Komut satırı seçenekleri önceliklidir.
- **Yavaş işlemci:** Media Foundation, el takibi yetişemezken kareleri sırada bekletiyor. Kare başına 70 ms süren bir denemede kareler en yeniden 0–130 ms geriden okundu. Artık takip yavaşken (kare başına 25 ms üstü) iki kare geride kalan kare atlanıyor ve her zaman en yeni kare işleniyor. Geliştirme bilgisayarında (8–14 ms) hiçbir kare atlanmıyor.
- **Uyarılar:** Kamera 20 FPS'in altında kalırsa veya el takibi 30 ms'yi aşarsa alt çubukta sarı bir uyarı çıkıyor (ör. "Kamera yavaş · 14 FPS · Ortamı aydınlatın").
- **Eski Windows 10 sürümleri:** Ekran ölçeği desteğinin olmadığı sürümlerde (1703 öncesi) uygulama başlarken çökmüyor.
- Önizlemede yüzük ve serçe parmak uçları da büyük gösteriliyor.

### Testler

- Kopyala ve yapıştır pozları (`tests/test_shortcuts.py`) ile ekran ölçeği, ayarlar, yavaş takip ve kamera listesi (`tests/test_compatibility.py`) için testler eklendi. Toplam 221 test.

## 2026-11-26 · Fare gibi kullanım (ikinci canlı denemeden sonra)

İkinci kayıtlı denemede yan tıklar, metin seçme, pencere taşıma, köşeden büyütme ve çift tık denendi. Bu sürüm o kaydın bulgularını gideriyor.

### Basılı tutma varsayılan

- Sol sıkıştırmayı tutmak artık her yerde farenin sol tuşunu basılı tutmak demek (Serbest sürükleme varsayılan olarak açık). Metin seçme, pencereyi başlığından taşıma, kenarından ya da köşesinden büyütme, dosya sürükleme ve Windows'un pencereyi ekran kenarına yerleştirmesi fareyle olduğu gibi çalışıyor. Önceden iki ayrı sürükleme yöntemi vardı ve hangisinin ne zaman geçerli olduğu kafa karıştırıyordu. Eski kısıtlı mod paneldeki düğmeyle ya da `--no-free-drag` ile seçilebiliyor.
- Panel sadeleşti. Üst çubuktaki "Başlıktan tutup taşı" yazısı kalktı. El hareketleri listesinde çift tık var; dördüncü satır seçili moda göre basılı tutmanın ne yaptığını söylüyor.
- Pencere basılı tutularak taşınırken (Windows'un kendi taşıması) imleç de pencere sürüklemesindeki gibi akıcı yolu izliyor. Böylece pencere takılmadan ilerliyor.

### Çift tık

- Aynı yere 1,2 saniye içinde yapılan iki sol tık artık çift tık. Windows ikinci tıkı 0,5 saniye içinde ve 2 piksel yakınlıkta bekliyor. Kayıtta bir pencereyi büyütmek için yapılan 12 denemede iki sıkıştırma arası 0,73–1,26 saniyeydi, hiçbiri çift tık sayılmadı. İkinci tık artık birincinin noktasına (16 piksele kadar uzaktan) konuyor ve Windows'a birinciden hemen sonra yapılmış gibi tarihlenerek gönderiliyor. Gerçek bir pencerede sınandı: 0,9 saniye arayla iki tık ve 0,7 saniye basılı tutulan bir tıkın ardından gelen tık, Windows'ta çift tık olarak alındı.

### Bırakma

- Bir şey sürüklenirken eli tamamen açmak onu hemen bırakıyor. Önceden bırakmak için elin üç kare açık görünmesi gerekiyordu. Kayıtta iki kare (67 ms) süren hızlı bir açılış tuşu bırakmadı ve pencere 14 saniye daha tutuldu. Taşırken parmakların biraz gevşemesi yine bırakmıyor.

### Yan tıklar

- Yandan sağ tık yaparken başparmak görüntüde işaret parmağını örttüğünde bir kez sol tık oluşmuştu. Görüntüdeki örtüşmeyle verilen kararda 3B tahmini o çifti öteki çiftten yakın gösterse de temas mesafesinden uzak (1,02) tutuyordu. Artık bu durumda tık yok. Önceki kayıtlardaki gerçek yan tıklarda bu değer 0,88'i geçmemişti.
- Art arda hızlı yan tıklarda parmaklar yalnızca 0,40–0,49'a kadar açıldığında sonraki tık da algılanıyor. Uygulama bu açılmayı zaten bırakma sayıyordu, ama yeni tık daha büyük bir kapanma bekliyordu.
- Altı kaydın tık aşamalarında doğru tuşla algılanan tık sayısı Serbest sürümde 188, Güncel sürümde 191, bu sürümde 206. Hiçbir sürümde yanlış tuş yok. Tık olmaması gereken aşamalarda yeni tık oluşmadı.

### Testler

- Çift tık, tarihlenmiş tık zamanları, hızlı bırakma ve basılı tutarken metin seçimi için testler eklendi (`tests/test_double_click.py`). Toplam 202 test.

## 2026-11-26 · Kararlı sürüm

Önceki sürümlerde bir hareket iyileşirken başka bir hareket bozuluyordu. Bu sürümde her değişiklik ölçülerek yapıldı: dört gerçek kullanım kaydı her sürümle yeniden oynatıldı ve sonuçlar karşılaştırıldı. Ardından bu sürümle yeni bir canlı kayıt yapıldı.

### Tıklar

- Serbest sürükleme sürümüne eklenen iki kural gerçek tıkları kaybettiriyordu. Kayıtlarda yan açıdan yapılan 4 sağ tık ve 1 sol tık bu yüzden algılanmıyordu.
  - Sıkıştırma başladıktan sonraki ilk karede temas görülmezse sıkıştırma hemen bırakılıyordu. Yan açıda 3B tahmini tek bir kare için temas eşiğinin üstüne çıktığında gerçek tık kayboluyordu. Artık temasın görülmesi için 0,2 saniye süre var. Temasa hiç varmayan yarım bir sıkıştırma yine bırakılıyor, imleç donmuyor.
  - Yan açıdan yapılan bir basışta öteki parmak çiftinin görüntüdeki aralığı 0,70 avuç boyunun altına inince basış belirsiz sayılıyordu. Yandan bakıldığında işaret parmağı orta parmağın hemen yanında durur; gerçek sağ tıklarda bu aralık 0,38–0,67'ye iniyordu. Artık basış yalnızca öteki çift de neredeyse kapanırsa belirsiz sayılıyor. Bu kapanma, elin yumruk olmaya başladığını gösterir.
- Yan açıdan sol tık daha güvenilir algılanıyor. Bir kayıtta bilerek yapılan 27 yan sol tıktan yalnızca 13'ü algılanıyordu. Bu tıklarda parmak uçları görüntüde tamamen örtüşüyordu. 3B tahmini bu çifti öteki çiftten belirgin biçimde yakın gösteriyordu (0,82'ye karşı 1,22), ama temas eşiğinin (0,72) üstünde kalıyordu. Yan açı kurallarının ikisi de bu durumu kapsamıyordu. Artık 3B tahmini öteki çifti öne çıkarmadığı sürece görüntü karar veriyor. Art arda hızlı yan tıklarda parmaklar yalnızca yarıya kadar açılsa da tık sayılıyor. Bunun için 3B tahmininin bu çifti açıkça öne çıkarması ve öteki çiftin görüntüde açık kalması gerekiyor. Aynı kayıtta 27 tıkın 24'ü algılandı.
  - Dört kayıttaki tüm tık denemelerinde yakalama oranı %89,6'dan %96,9'a çıktı.
  - Yumruk, kaydırma, el açıp kapama, imleç gezdirme ve sürükleme aşamalarında yeni tık oluşmadı. Yanlış tuşa tık da olmadı.

### Serbest sürükleme

- Serbest sürükleme açıkken sol tıkların çoğu küçük bir sürüklemeye dönüşüyordu. Tuş basılıyken imlecin hareket etmesi için avucun, boyunun %2,8'i kadar kayması yetiyordu. Kayıtlarda ise tık sırasında avuç ortanca %4 kayıyordu; tıkların %95'inde ilk 0,35 saniyedeki kayma %21'i geçmedi.
  - Öndeki 18 sol tıkın 10'u imleci tuş basılıyken 4–29 piksel taşıyordu. Bu kadar hareket, Windows'un dosya sürüklemeye veya metin seçmeye başlaması için yeterli.
  - Bazı yan tıklar tek bir uzun sürüklemede birleşiyordu.
- Artık imleç, avuç boyunun %30'u kadar kaydıktan sonra hareket ediyor. Sürükleme tuşa basılan noktadan başlıyor, imleç sıçramıyor. Kayıtlardaki 105 sol tıkın hiçbiri sürüklemeye dönüşmüyor, gerçek sürüklemelerin hepsi korunuyor.

### Performans

- Kamerada el yokken el modeli her karede avuç arıyordu; bu, kare başına 10–14 ms tutuyordu. Artık iki durumda model iki karede bir çalışıyor: el bir saniyedir görünmüyorsa ve denetim duraklatılmışken. Yeni bir el en fazla bir kare (33 ms) geç bulunuyor; zaten 0,2 saniye bekletiliyor. Duraklatılmış ve pencere açıkken paket bir çekirdeğin %56–61'i yerine %41–43'ünü kullanıyor (aynı kamera, art arda ölçüm). Simge durumundaki kullanım değişmedi (%19).
- İmleç döngüsünün düzenliliği de ölçüldü. El modeli ve panel çizimi çalışırken döngü aralığı yüzde 99 oranında 8,8 ms'nin altında kaldı, yani takılma iş parçacıklarından gelmiyor.
- Görüntü çözünürlüğünü düşürmek el takibini hızlandırmadı (1080p'de 14,4 ms, 720p'de 13,8 ms). Bu yüzden 1080p korundu.

### Kararlılık

- ElMouse ikinci kez açılırsa yeni kopya hemen kapanıyor ve açık olan pencere öne geliyor. Önceden iki kopya aynı anda kamerayı ve imleci kullanmaya çalışıyordu. `--test-camera` ElMouse açıkken bunu bildiriyor.

### Canlı deneme

- Bu sürümle yapılan kayıtlı denemenin ölçümleri:
  - Kamera kesintisiz 30 FPS verdi, el takibi 7,6 ms sürdü.
  - Kare alımından el kararına kadar geçen süre ortanca 40 ms oldu. İmleç saniyede 118 kez güncellendi.
- Hareketlerin sonuçları:
  - Önden 12 sol tık denemesinin 11'i, 15 sağ tık denemesinin 14'ü algılandı. Kalan ikisi parmakların yalnızca yarıya kadar açıldığı belirsiz anlardı.
  - Yumruk yapıp açarken ve kaydırmaya hazırlanırken hiç yanlış tık olmadı.
  - Üç pencere sürüklemesi kesintisiz sürdü.
  - LFM3 yeni beliren eli 6 kez doğruladı. 6 yanıtın hepsi doğruydu (0,23–0,35 saniye).

### Testler

- Kayıtlardaki değerlerle yeni testler eklendi: yan açı tıkları, belirsiz basışlar, serbest sürüklemenin ölü bölgesi, seyrek el araması ve tek kopya (`tests/test_side_recall.py`, `tests/test_pipeline.py`, `tests/test_runtime_boundaries.py`). Toplam 190 test var.

## 2026-11-26 · Serbest sürükleme

- Üst çubuktaki **Serbest sürükleme** düğmesi dosya taşıma ve metin seçme modunu uygulama açıkken değiştirir. Bu modda sol sıkıştırma doğrulanınca Windows sol tuşu basılır. Hareket eşiği küçük seçimleri destekler ve parmaklar ayrılmaya başladığında son görünen imleç konumu korunur.
- Kısa takip kaybından dönen aynı el, tutuş süresi dolmadan sürüklemeyi sürdürebilir. F9 denetimi duraklatır ve basılı tuşu bırakır. Windows bir tuş bırakmayı reddederse uygulama duraklatılmış halde bırakmayı yeniden dener.
- Standart Windows kaydırma çubukları ve tanınan tarayıcı/PDF yüzeylerinin özel çubukları sürüklenebilir. Sıradan pencere içeriğinin sağ kenarı için çubuk tahmini kaldırıldı.
- Kamera zaman damgaları ve yeni elin yerel modelle doğrulanması, kopuk veya gecikmiş ölçümlerde eski sonucu yanlış kareye uygulamayacak şekilde güncellendi.

## 2026-11-25 · Akıcı sürükleme ve metin seçme

### Sürükleme

- Pencere, kaydırma çubuğu ve metin sürüklenirken imleç artık el yolunu sabit hızla izliyor. Kamera kareleri eşit aralıkla değil kümeler halinde geliyor (çekimden sonra ortanca 47 ms, yüzde 95'lik dilimde 85 ms). İmleç her yeni karede hızla atılıp bir sonrakine kadar neredeyse duruyordu; hız saniyede 30 kez dalgalandığı için sürüklenen pencere takılır gibi görünüyordu. Sürüklerken imleç artık karelerin çekim zamanlarına göre ara değerlenmiş yolu 95 ms geriden izliyor. Kayıttaki iki uzun sürüklemede sarsıntı 0,49'dan 0,33'e indi, imlecin el yolundan sapması 27 pikselden 6 piksele düştü; gecikme 95 ms'den 100 ms'ye çıktı. Normal imleç hareketi değişmedi.
- Taşınan pencereye artık yalnızca en güncel konum gönderiliyor. Pencere konumları programın mesaj kuyruğunda sırayla işleniyor. Her konum isteğini 15 ms'de işleyen bir test penceresi, saniyede 118 istek gönderildiğinde 450 ms'ye kadar geride kaldı ve el durduktan yarım saniye sonra bile yerine varmamıştı. ElMouse artık pencere bir önceki konumu uygulayana kadar yenisini göndermiyor ve imleç durunca son konumu mutlaka teslim ediyor. Aynı testte gecikme en fazla 43 ms oldu. Konumu uygulamayan programlara 50 ms sonra yine de yeni konum gönderiliyor.

### Metin seçme

- Sayfa içeriğinde sol tıktan sonra parmakları kapalı tutup yarım saniye kıpırdatmadan beklemek ve sonra eli taşımak, tıklanan noktadan seçim yapıyor; parmaklar açılınca seçim bitiyor. Önceden sıkıştırma sayfada yalnızca tık yapabiliyordu.
- Tık davranışı değişmedi: tık yine parmaklar birleştiği anda olur. Hızlı bir tık, beklerken elin kayması veya sağ sıkıştırma seçim başlatmaz. Seçim için tuşa basma, Windows'un çift tık süresinden sonra yapılır; böylece tıkla birlikte çift tık sayılmaz.
- Seçim yalnızca program yazı imlecini (I) gösterdiğinde başlar. Böylece parmaklarını kapalı tutup elini taşıyan biri dosyaları, simgeleri veya başka öğeleri yanlışlıkla sürükleyip bırakamaz.
- Dört kullanım kaydı yeniden oynatıldığında, seçim isteyen bir hareket olmadığı halde yalnızca bir yerde seçim başlardı: parmaklar kapalıyken elin 2,4 avuç boyu taşındığı bir an. Normal farede de bu hareket seçim yapar. Yavaşça kayan bir el (0,33 avuç boyu) seçim başlatmaz. Tık ve kaydırma sonuçları önceki sürümle birebir aynı kaldı.

### Testler

- Sabit hızlı sürükleme, el durunca hedefe varma, metin seçimi (hızlı tık, beklerken kayma, sağ sıkıştırma, reddedilen basma, çift tık süresi), yalnızca yazı imlecinde basma ve pencere konumlarının birikmemesi için testler eklendi (`tests/test_drag_smooth.py`). Toplam 164 test.

## 2026-11-25 · Optimizasyon

Bu tur, sorunsuz çalışan sürümü ölçerek hafifletmek ve yerel modele güvenilir bir görev vermek için yapıldı. Hareket algılama (tık, sürükleme, kaydırma) değişmedi; üç gerçek kullanım kaydının yeniden oynatılması önceki sürümle birebir aynı sonucu verdi.

### Performans

- ElMouse artık işlemciyi yaklaşık üç kat daha az kullanıyor. Önceki sürüm duraklatılmış ve pencere açıkken bir çekirdeğin %221'ini harcıyordu, yeni sürüm aynı koşulda %72'sini harcıyor (aynı kamera ve oda, art arda ölçüm). Yükün büyük kısmı, OpenCV'nin Windows paketindeki iş parçacığı havuzundan geliyordu: her mantıksal işlemci için bir iş parçacığı açılıyor (i5-14600KF'de 20) ve iş bitince boşta dönüyordu. Saniyede 30 karede yalnızca bu havuz bir çekirdeğin tamamını harcıyordu. Havuz artık 2 iş parçacığıyla çalışıyor; görüntü işlemleri yavaşlamadı. Oyun veya video gibi ağır programlarla birlikte çalışırken ve az çekirdekli dizüstü bilgisayarlarda fark daha belirgindir.
- Denetim duraklatılmış ve pencere simge durumundayken el modeli çalışmıyor. Kamera açık kalıyor; F8'e basınca takip hemen sürüyor. Bu durumda işlemci kullanımı %72'den %38'e iniyor; kalan kısım çoğunlukla kameranın kendi 1080p görüntü akışı.
- Kamera görüntüsünü el takibinden önce 720p'ye küçültmek de ölçüldü. El takibinin süresi çözünürlükle değişmedi ve küçültmenin kendisi ek maliyet getirdi. Bu yüzden takip 1080p'de kaldı.

### Yerel model (LFM3-VL-2B)

- Yeni beliren eli doğrulama: Niyet desteği açıkken ve model yüklüyken, kamerada yeni bir el belirdiğinde LFM3 ilk karede o bölgenin yakın görüntüsüne bakar ve “el mi?” sorusunu yanıtlar. Model eli hiçbir zaman bekletmez: gerçek el, önceki sürümdeki gibi 0,2 saniye sonra imleci sürmeye başlar. “El değil” yanıtı bu bekleme bitmeden gelirse nesne hiç kabul edilmez, ilk 0,8 saniye içinde gelirse hemen devreden çıkarılır. Her iki durumda da panelde bu yazar. Reddedilen nesne görüntüde kaldıkça saniyede bir yeniden sorulur ve ancak “el” yanıtı alırsa kabul edilir. Böylece model gerçek bir eli yanlışlıkla reddederse el en geç yaklaşık bir saniye sonra kabul edilir; yastık gibi duran bir nesne ise her yeniden soruşta içeri sızamaz. Daha geç gelen yanıtlar yok sayılır, yani kullanılmakta olan el hiçbir zaman elinizden alınmaz. Model kapalıysa, yüklenmemişse veya hata verirse karar önceki gibi el eklemlerine kalır.
  - Doğruluk: Gerçek oturumdan 33 el ve aynı odadan 11 el olmayan görüntüde (duvar, tablo, ekran, masa, klavye) model 44 yanıtın 44'ünü doğru verdi. Kayıtlı canlı denemede 11 soru soruldu ve hepsine doğru olarak “el” dendi. Cisimler (yastık, bardak, telefon, kumaş) gösterildiğinde el modeli yalnızca bir kez, iki karelik küçük bir şekil gördü; boyut denetimi onu modele gerek kalmadan eledi. İmleç elin dışında hiç oynamadı.
  - Hız: Yanıt süresi RTX 4060'ta art arda sorularda ortanca 104 ms oldu. Canlı kullanımda ise sorular arasında saniyeler geçtiği için ekran kartı güç tasarrufundan uyanırken 0,21–0,35 saniyeye çıktı. Daha küçük görüntü bunu değiştirmedi. Yanıtı beklemek her yeni eli ortalama 0,1 saniye geciktirdiği için model bekletmeyen tasarıma geçildi. Kayıttaki yanıt süreleriyle yapılan yeniden oynatmada gerçek elin bekleme süresi modelsiz sürümle aynı kaldı. Her yanıt “el değil” olsaydı bir nesne en fazla 0,10 saniye (yanıt 0,45 saniye sürse 0,27 saniye) kabul edilmiş olacaktı.
  - Yanıt yalnızca iki etiketle sınırlıdır (llama.cpp dilbilgisi). Dört kullanım kaydı yeni doğrulamayla yeniden oynatıldığında hiçbir tık, kaydırma veya sürükleme etkilenmedi.
- Takip iki kare arasında başka bir nesneye atlarsa (avucun bir anda 1,5 avuç boyundan fazla yer değiştirmesi) o nesne yeni el sayılıp yeniden bekletilir ve doğrulanır. Kayıtlarda gerçek elin en hızlı hareketi kare başına 0,57 avuç boyuydu.

### GitHub

- Her gönderimde ve çekme isteğinde testleri Windows'ta Python 3.12 ile çalıştıran GitHub Actions iş akışı eklendi (`.github/workflows/tests.yml`). Kamera, fare ve model sahte nesnelerle değiştirildiği için kamera ya da model dosyası gerekmez.

### Testler

- OpenCV havuzu ve boştaki kamera (`tests/test_pipeline.py`), modelin yeni eli doğrulaması ve takip sıçraması (`tests/test_hand_gate.py`), soru-yanıt akışı (`tests/test_reading_intent.py`) ve iki etiketli el sorusu için testler eklendi. Geç gelen “el değil” yanıtı, başarısız soru ve duran bir nesnenin yeniden soruşlarda içeri sızmaması da sınanıyor. Toplam 150 test.

## 2026-11-25

Bu sürüm, gerçek kullanım videosunda görülen düşük kare hızını gidermek, yerel modelin yanlış onaylarını azaltmak ve ayrı yayımlanan yan açı derlemesini ana sürümle birleştirmek için hazırlandı.

### Kamera

- Kamera artık önce Windows Media Foundation ile açılıyor, DirectShow yedek olarak kalıyor. Logitech Brio 100 ile aynı odada DirectShow 1–17 FPS, Media Foundation sabit 30 FPS verdi. Önceki sürümde alt çubukta görülen 17 FPS bu yüzdendi.
- Media Foundation ilk görüntüyü yaklaşık on saniyede vermezse uygulama kendiliğinden DirectShow'a geçiyor. Beklerken panelde hangi arka ucun denendiği yazıyor.
- Yeni `--camera-backend auto|msmf|dshow` seçeneği eklendi.
- `--test-camera` artık arka ucu, çözünürlüğü, FPS'yi ve el takibi süresini yazıyor. Paketlenmiş `ElMouse.exe`'de sonuç bir pencerede gösteriliyor.
- Alt çubuk kullanılan kamera arka ucunu da gösteriyor (ör. “30 FPS · Media Foundation · El takibi 9 ms”).

### Akıcılık

- Kare zamanları artık Windows'un 15,6 ms adımlı saati (`time.monotonic`) yerine yüksek çözünürlüklü saatle (`time.perf_counter`) ölçülüyor. Media Foundation kareleri 17–64 ms arayla kümeler halinde teslim ediyor; ElMouse artık kameranın kendi, tam 33,3 ms aralıklı zaman damgalarını bu saate hizalıyor. Önceden imleç filtresi teslimdeki düzensizliği el hızı sanıyordu. Ölçümde kare aralıkları 15/31/47/62 ms merdiveninden sabit 33,4 ms'ye indi.
- Takip döngüsü `Event.wait(0.009)` yerine `time.sleep` kullanıyor. Windows'ta `Event.wait` 15,7 ms'ye yuvarlandığı için imleç saniyede 64 kez güncelleniyordu; artık 118 kez (her 8,5 ms) güncelleniyor, pencere sürüklerken de aynı.
- ElMouse penceresi sürüklenirken pencere konumu daha sık güncelleniyor.
- ElMouse penceresi simge durumundayken veya tam ekran bir program (oyun, video, F11 ile tarayıcı) onu tamamen örttüğünde Windows 11 süreci yavaşlatıyordu: el takibi 16 ms yerine 35 ms sürüyor, kamera döngüsü 30'dan 13 FPS'ye düşüyor ve imleç ağırlaşıyordu. ElMouse artık Windows'tan güç kısıtlamasının (verimlilik modu ve zamanlayıcı kısıtlaması) uygulanmamasını istiyor. Aynı testte görünmez pencereyle 26–27 FPS ölçüldü.
- Kamera önizlemesindeki pırpır giderildi. Her karede önce tüm pencere zemin rengine boyanıp sonra görüntü basılıyordu; artık yalnızca görüntünün çevresindeki boşluklar boyanıyor. Büyütülmüş pencerede yumuşak ölçekleme her kare 16–64 ms sürüyordu; büyütürken hızlı ölçekleme kullanılıyor ve çizim 1 ms'ye indi. Küçültürken yazıların okunması için yumuşak ölçekleme sürüyor.
- Pencere sürüklerken sıkıştırma gevşeyince (görüntüde aralık ~0,45'e kadar) veya 3B tahmini sıçrayınca sürükleme artık bırakılmıyor. Kayıtta 9 sürüklemenin 6'sı istemeden bırakılıp 0,24–0,37 sn sonra yeniden tutuluyordu, pencere bu yüzden takılıyordu. Artık sürüklemeyi yalnızca görüntüde açıkça açılan bir sıkıştırma (≥ 0,50) bitiriyor. Aynı kayıtta kesik kesik 14 sürükleme, bilinçli bırakmalarla birebir örtüşen 3 kesintisiz sürüklemeye dönüştü.

### Hareketler

- Kaydırma çubuğu sol sıkıştırmayla tutulup sürüklenebiliyor. Önceden sürükleme yalnızca pencere başlıklarında çalışıyordu (sayfada yanlışlıkla metin seçilmesin diye). Windows'un kendi kaydırma çubukları Windows'un bildirdiği alanla, tarayıcı ve PDF gibi kendi çubuğunu çizen programlar pencere içeriğinin sağ kenarındaki ~24 piksellik şeritle tanınıyor. Masaüstü, görev çubuğu ve ElMouse'un kendi penceresi hariç. Sayfanın geri kalanında davranış değişmedi.
- Arka plandaki bir nesnenin (kullanıcının odasındaki yastık) zaman zaman el sanılıp imleci kendiliğinden oynatmasına karşı: el bir süre görünmedikten sonra yeniden belirdiğinde, imleci sürmeden önce 0,2 sn boyunca her karede görünmesi gerekiyor. Son iki dakikada kullanılan elin boyutunun yarısından küçük "yeni" eller kabul edilmiyor (yastık algılaması gerçek elin yaklaşık yarısı büyüklüğündeydi). Kullanılmakta olan el bu denetime takılmadan yaklaşıp uzaklaşabiliyor. Üç kayıtta gerçek elin yalnızca belirdiği ilk ~0,18 saniyesi bekletildi ve hiçbir tık, kaydırma ya da sürükleme etkilenmedi.
- İşaret parmağını yumruktan açmak artık kendi başına sayfayı kaydırmıyor. Parmak açılırken ucu eklemin etrafında bir yay çiziyor ve bu yay, poz görünür görünmez (0,08 sn içinde) bir kaydırma adımı üretiyordu. İşaret parmağı son 0,3 sn içinde kıvrıksa uç hareketi yay sayılmıyor; kaydırma sürerken parmağın kısa kıvrılmaları ise etkilenmiyor.
- Bazı açılarda 3B tahmini başparmağı iki parmaktan da eşit uzaklıkta (~1,0) gösterirken görüntüde bir çift tamamen örtüşüyor. Bu durumda karar görüntüye bırakılıyor; ancak yaklaşma hızlı ve seçici olmalı ve avuç görüntüde aynı boyutta kalmalı. Böylece eli yana döndürmek tık sayılmıyor. Üç kayıtta kaçan yan sağ tıkların hepsi (5/5, 2/2) ve öndeki 3 sağ tık yakalandı; imleç gezdirme, sürükleme, kaydırma, yumruk ve açıp kapatma aşamalarında yeni tık oluşmadı.
- Eli yumruk yapmak (örneğin kaydırmak için işaret parmağını uzatmadan önce) artık sol tık üretmiyor. Yumrukta başparmak bükülü işaret parmağının üstüne geliyor ve bu bir sıkıştırma gibi görünüyordu; ardından uygulama saniyelerce “Sol tık” durumunda kalıp kaydırmayı engelleyebiliyordu. Gerçek sıkıştırmalarda diğer parmaklar açık kalırken yumrukta onlar da kıvrılıyor. ElMouse artık bu farka bakıyor. Gerçek kullanım kaydında eski kod iki oturumda 11 ve 15 yanlış tık üretiyordu, yeni kod hiç üretmedi. Bilerek yapılan tıkların hiçbiri kaybolmadı.
- Yan açıdan yapılan sıkıştırmalar daha güvenilir algılanıyor. Elin yan durduğu açılarda parmak uçları görüntüde tamamen örtüşse bile tahmini 3B mesafe 0,55–0,71 kalıyordu ve kayıttaki 17 sağ tıkın 7'si kaçıyordu. Uçlar görüntüde örtüşüyor, yaklaşma hızlı ve diğer parmak çifti belirgin şekilde uzaksa artık tık kabul ediliyor. Aynı kayıtta kaçan tıkların hepsi algılandı, başka yerde yeni tık oluşmadı.
- Yan açıdan sıkıştırma desteği (önceden ayrı `ElMouse-YanAci.exe`) ana uygulamaya alındı. Varsayılan olarak açık. `--no-side-pinch` ile kapatılabilir.
- Sekme başlığını kaydırırken değiştiren sayfalarda yay ile kaydırma ve sıkıştırma hazırlığı artık sıfırlanmıyor. Hareket durumu yalnızca başka bir pencereye geçildiğinde sıfırlanıyor.
- Hareket işlenirken beklenmeyen bir hata olursa takip iş parçacığı artık sessizce durmuyor. Denetim duraklatılıyor, basılı fare tuşu bırakılıyor ve hata alt çubukta gösteriliyor.

### Yerel model (LFM3-VL-2B)

- İstem metni açık el, yumruk ve başparmak yukarı gibi pozları açıkça “OTHER” olarak tarif ediyor. Gerçek bir oturumdan alınan 17 el görüntüsünde önceki istem iki sıkıştırma olmayan pozu sıkıştırma saymıştı, yeni istem hiçbirini saymadı.
- llama.cpp dilbilgisi (grammar) ile model yalnızca beş etiketten birini üretebiliyor. Dilbilgisini kabul etmeyen başka bir sunucuda istek otomatik olarak dilbilgisi olmadan yineleniyor ve etiket kısa bir cümlenin içinden de okunabiliyor.
- ElMouse beklenmedik biçimde kapansa bile başlattığı `llama-server` süreci Windows iş nesnesiyle (Job Object) sonlandırılıyor. Önceki sürümde zorla kapatılan ElMouse arkasında yaklaşık 2 GB bellek tutan bir model süreci bırakıyordu.
- Model ön yüklemesi başarısız olursa bir sonraki F8 başlatmasında yeniden deneniyor.

### Arayüz

- Uzun hata mesajları paneli taşırmıyor. Gerekirse kelime bölünüyor ve son satır “…” ile bitiyor.
- “Tık ayarı” ve “Varsayılan” düğmeleri LFM bölümünün ayırıcı çizgisine yapışık görünmüyor.
- Pencere yeniden boyutlandırıldığında görüntü yumuşak (HALFTONE) ölçekleniyor ve yazılar okunur kalıyor.

### Testler

- Kamera arka ucu sırası ve DirectShow'a geçiş, model yanıtının ayrıştırılması, dilbilgisi geri dönüşü, iş nesnesinin süreci gerçekten kapatması, sekme başlığı değişimi, hata dayanıklılığı, ön yüklemenin yeniden denenmesi ve uzun mesajların sarılması için yeni testler eklendi (`tests/test_robustness.py`).
- Yumruk koruması (`tests/test_fist_guard.py`) ve yan açı örtüşmesi (`tests/test_side_overlap.py`) için testler eklendi. Değerler gerçek kayıttaki eklem mesafelerini izler ama kişisel kayıt depoya konmadı. Bu testler eski kodda başarısız olur.
- Kare zamanlaması (`FrameClock`), yüksek çözünürlüklü döngü, yumruktan açılan parmak (`tests/test_scroll_entry.py`), görüntüye dayalı yan sıkıştırma ve sürüklemenin korunması (`tests/test_drag_hold.py`) için testler eklendi. Güç kısıtlamasından çıkma ve kenar boyama için de test var.
- Kaydırma çubuğu sürükleme (gerçek Win32 pencereleriyle) ve yeni beliren el denetimi (`tests/test_hand_gate.py`) için testler eklendi. Toplam 127 test.
