# ElMouse

**Türkçe** · [English](README.md)

ElMouse, Windows'ta kameraya gösterdiğiniz tek elle imleci hareket ettirmenizi, tıklamanızı, pencere taşımanızı, sayfayı kaydırmanızı ve kopyala-yapıştır yapmanızı sağlar. Kurulumdan sonra internet bağlantısı gerekmez, ElMouse internete bağlanmaz. El takibi bilgisayarda çalışır. Uygulama kamera görüntülerini kaydetmez. **Okuma modu** sayesinde arkanıza yaslanıp PDF'leri ve makaleleri yanlışlıkla bir yere tıklamadan kaydırabilirsiniz.

Pencere Türkçe ve İngilizce kullanılabilir. Türkçe Windows'ta Türkçe, diğerlerinde İngilizce açılır; dili sağ üstteki dişli düğmesinden **Ayarlar → Dil** ile değiştirebilirsiniz.

## Windows'ta çalıştırma

**Hazır paket:** GitHub sayfasındaki **Releases** bölümünden `ElMouse-Windows-x64` zip dosyasını indirin, bir klasöre çıkarın ve `ElMouse.exe`'yi çalıştırın. Windows 10 veya 11 (64 bit) ve bir web kamerası yeterlidir; Python kurmanız gerekmez. `_internal` ve `assets` klasörleri `ElMouse.exe`'nin yanında kalmalıdır. İsteğe bağlı yerel model LFM3 ayrı iki paket olarak gelir (aşağıya bakın). Paket dijital olarak imzalı olmadığı için Windows ilk açılışta "Windows bilgisayarınızı korudu" uyarısı gösterebilir. Bu durumda **Ek bilgi**'ye, ardından **Yine de çalıştır**'a basın. İndirdiğiniz dosyanın değişmediğini, Releases'taki `ElMouse-1.2.0-SHA256SUMS.txt` dosyasındaki özetle PowerShell'de `Get-FileHash .\dosya.zip` çıktısını karşılaştırarak denetleyebilirsiniz.

**Kaynaktan:** Windows x64, kamera ve 64 bit Python 3.12 gerekir. Proje klasöründe PowerShell'i açıp şu komutları çalıştırın.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r .\Kaynak\requirements.txt
.\.venv\Scripts\python.exe .\Kaynak\elmouse.py
```

Uygulama duraklatılmış açılır. **F8** veya **Başlat** düğmesi denetimi başlatır ya da duraklatır. **F9** her zaman duraklatır. Sıkıştırmanız ara sıra kaçıyorsa **Ayarlar**'daki **Tık ayarı** ile sol ve sağ tık için kendi örneğinizi gösterebilirsiniz.

| Yapmak istediğiniz | El hareketi |
| --- | --- |
| İmleci hareket ettirmek | Avucunuzu açıp elinizi hareket ettirin. |
| Sol veya sağ tıklamak | Başparmağınızı sol tık için işaret parmağınıza, sağ tık için orta parmağınıza yaklaştırıp ayırın. |
| Çift tıklamak | Sol tıktan sonra parmaklarınızı açtığınız andan itibaren 1,2 saniye içinde yeniden sol tık yapın. Bu arada imleç ilk tıkın üzerinde bekler. |
| Basılı tutup sürüklemek | Sol sıkıştırmayı tutun, elinizi taşıyın, hedefte parmaklarınızı ayırın: metin seçme, pencereyi başlığından taşıma, kenarından büyütme, dosya sürükleme. |
| Sayfayı kaydırmak | Etkin pencerenin içeriği üzerinde işaret parmağınızla kısa bir yay çizin. Saat yönü aşağı, tersi yukarı kaydırır. Avucunuzu açarak çıkın. |
| Kopyalamak (Ctrl+C) | Yüzük parmağınızı avucunuza doğru eğin ve başparmağınızın ucunu onun ucuna kısaca dokundurun; işaret, orta ve serçe parmak açık kalsın. |
| Yapıştırmak (Ctrl+V) | Aynısını serçe parmağınızla yapın; işaret, orta ve yüzük parmak açık kalsın. |

Kopyala ve yapıştır, klavye kısayolunu klavyenin o an yazdığı pencereye gönderir. Tık yapar gibi kısa bir dokunuş yeter; parmağı tamamen bükmeniz gerekmez. Dokunuş sürerken imleç durur ve kısayol bir kez gönderilir. Aynısını tekrarlamak için başparmağınızı parmaktan belirgin biçimde uzaklaştırıp yeniden dokundurun. Bu pozları Ayarlar'daki **Kopyala-yapıştır pozları** anahtarıyla kapatabilir veya uygulamayı `--no-shortcuts` ile başlatabilirsiniz.

Sol sıkıştırmayı tutmak, farenin sol tuşunu basılı tutmakla aynıdır (Ayarlar'da **Serbest sürükleme** açık, varsayılan). İmleç, eliniz avuç boyunun yaklaşık üçte biri kadar kaydığında harekete geçer. Böylece tık sırasındaki küçük kaymalar bir şeyi sürüklemez. Elinizi tamamen açtığınız anda tutulan öğe bırakılır. Çift tıkta Windows'un beklediği hız gerekmez. İlk tıktan sonra imleç o noktada bekler, elin hafif kayması onu oynatmaz ve ikinci tık parmaklarınızı açtığınızda aynı noktaya gönderilir. Elinizi belirgin biçimde kaydırırsanız imleç serbest kalır ve sonraki tık ayrı bir tık olur. Bir tıktan hemen sonra aynı yerde basılı tutup elinizi taşırsanız normal sürükleme olur. Takibi durdurmak veya tutulmuş bir öğeyi bırakmak için **F9**'a basabilirsiniz.

Ayarlar'daki **Serbest sürükleme** anahtarını kapatırsanız sol sıkıştırma yalnızca pencere başlığını ve kaydırma çubuğunu tutar. Bu modda metin seçmek için yazı imleci üzerinde sol sıkıştırmayı pencerede **Seçmek için elini taşı** görünene kadar sabit tutun, ardından elinizi taşıyın. Uygulamayı bu modda başlatmak için `--no-free-drag` verin.

Elinizi yumruk yapmak (örneğin kaydırmadan önce) tık sayılmaz; tık için başparmakla birleşmeyen parmaklar açık ya da rahat kalmalıdır. Elinizi kameraya yan tutarak da tıklayabilirsiniz. Başparmağınızı işaret veya orta parmağınıza yaklaştırıp ayırın. Kamera, iki parmak çiftinden hangisinin kapandığını birkaç kare boyunca ayırt edebilmelidir. Parmaklar birbirini bütünüyle örtüyorsa bileğinizi hafifçe çevirin. Önceki tık davranışını tercih ederseniz uygulamayı `--no-side-pinch` ile başlatabilirsiniz.

Kamera seçimi, hareket hassasiyeti ve basılı tutma ayarı kullanım kılavuzunda açıklanır. [Kullanım kılavuzu](KILAVUZ.txt) · [Sürüm notları](CHANGELOG.md) · [English user guide](GUIDE.txt)

## Okuma modu

ElMouse, PDF'leri ve makaleleri fareye uzanmadan kaydırma isteğiyle başladı. **Okuma modunda** imleç ve kaydırma her zamanki gibi çalışır, ama hiçbir sıkıştırma tıklamaz, sürüklemez ya da kopyalamaz; böylece gevşek duran el yanlışlıkla bir yere tıklamaz. Pencerenin üstündeki **Okuma** düğmesiyle, **Ayarlar → Kontrol** sayfasından ya da saatin yanındaki ElMouse simgesinden açın. Açıkken listedeki tık hareketleri griye döner.

Sıkıştırmalar ElMouse'un kendi penceresinde çalışmaya devam eder, yani modu her zaman elle kapatabilirsiniz. Başka bir program öndeyken mini kamera penceresinde **Okuma modu · çıkmak için burada sıkıştır** yazar: okuma modundan çıkmak için onun üzerinde sıkıştırın.

## Pencere

Kamera görüntüsü sol tarafı kaplar; el eklemleriniz üzerine çizilir. Görüntünün sol üstündeki etiket ElMouse'un elinizi görüp görmediğini gösterir. Altındaki kart, elinizin o an ne yaptığını (ör. **Avuçla yönlendir** veya **Sol tık**) kısa bir ipucuyla yazar. Sağ tarafta el hareketlerinin listesi durur. **Okuma**, **Başlat / Duraklat** (F8) ve **Ayarlar** için dişli düğmesi sağ üsttedir.

**Eliniz görüntüden çıkarken.** Etiket sarıya döner (**El kenarda**) ve elinizin çıktığı kenarı sarı bir çizgi gösterir. El kaybolunca etiket kırmızı olur (**El görünmüyor**). Denetim açıkken el kenara gelince yumuşak bir tık sesi, el kaybolunca iki alçalan nota çalar. Her ses olay başına bir kez ve en fazla iki saniyede bir çalar. Sesleri Ayarlar'daki **Sesli uyarılar** ile kapatabilirsiniz.

**Mini kamera penceresi.** ElMouse penceresi etkin pencere değilken (ör. küçültüp başka bir programda çalışırken) ekranın sağ üst köşesinde, görüntülü görüşmelerdeki gibi küçük bir kamera görüntüsü hep üstte durur. Elinizi, aynı kenar çizgisini ve elin ne yaptığını gösterir; böylece pencere değiştirmeden elinizi görebilirsiniz. Klavye odağını hiç almaz, tıklamalar içinden geçip alttaki pencereye ulaşır. İmleç yaklaşınca saydamlaşır, altındaki düğmeler görünür kalır. Ayarlar'dan **Sol üst**, **Sağ üst** veya **Kapalı** seçebilirsiniz.

**Ayarlar** iki sayfadır. **Kontrol:** İmleç hızı (Hassas / Dengeli / Hızlı), Okuma modu, Serbest sürükleme, Ters kaydırma, Kopyala-yapıştır pozları ve elinize göre tık ayarı (**Tık ayarı** / **Varsayılan**). **Uygulama:** Dil (Türkçe / English), Mini kamera penceresi, Sesli uyarılar, Windows ile başlat, isteğe bağlı model varsa Niyet desteği (LFM3) ile **Kareyi incele** ve **Dosyalar**, ayrıca sürüm numarası ve bu proje sayfasının bağlantısı. Her seçim bir sonraki açılışta da kullanılır. Dili komut satırından seçmek için uygulamayı `--language tr` veya `--language en` ile başlatın.

**Saatin yanında.** ElMouse açıkken simgesi bildirim alanında durur (Windows 11'de önce **^** okunun altında olabilir; sürekli görünsün diye saatin yanına sürükleyin). Tıklayınca pencere öne gelir. Sağ tıklayınca **ElMouse'u göster**, **Başlat / Duraklat**, **Okuma modu** ve **Çık** seçenekleri çıkar.

**Windows ile başlat** (yalnızca hazır paketteki ElMouse.exe) kullanıcınızın başlangıç programlarına bu ElMouse.exe için tek bir kayıt ekler; Windows oturum açtığınızda programı küçültülmüş ve duraklatılmış başlatır, kamera da o andan itibaren açık olur; kamera o an hazır değilse F8 veya Başlat onu yeniden dener. Anahtarı kapatınca kayıt silinir. Görev Yöneticisi'nden ya da Ayarlar → Uygulamalar → Başlangıç'tan kapatılan kayıt ElMouse'ta da kapalı görünür; ElMouse'ta yeniden açmak onu Windows'ta da açar. ElMouse klasörünü taşırsanız anahtarı yeniden açın.

## Kamera

ElMouse kamerayı önce Windows Media Foundation ile, olmazsa DirectShow ile açar. Bazı web kameraları DirectShow'da pozlamayı uzatıp saniyede 30 kare yerine 7–17 kare verir. Bu, imlecin gecikmesine ve kısa sıkıştırmaların kaçmasına yol açar. Media Foundation'da ilk görüntü birkaç saniye sürebilir. Görüntü yaklaşık on saniye içinde gelmezse uygulama DirectShow'a geçer.

Görüntünün altındaki durum satırı FPS değerini ve kullanılan arka ucu gösterir. FPS 25'in altındaysa kameranızı şu komutla sınayabilirsiniz. Komut kullanılan arka ucu, çözünürlüğü ve kare hızını yazar.

```powershell
.\.venv\Scripts\python.exe .\Kaynak\elmouse.py --test-camera
```

Kameranız diğer arka uçla daha iyi çalışıyorsa `--camera-backend dshow` veya `--camera-backend msmf` verin.

Paketi açtıktan hemen sonra bazı güvenlik programları (ör. Kaspersky) yeni ElMouse.exe'yi on dakikaya kadar denetler. Bu sırada kamera görüntüsü gelmeyebilir, kapattığınız ElMouse da bir süre Görev Yöneticisi'nde kalabilir. Birkaç dakika bekleyip yeniden açın; sorun sürerse güvenlik programında ElMouse.exe'nin kamerayı kullanmasına izin verin.

Bilgisayarda birden fazla kamera varsa (dizüstünün kendi kamerası ve bir USB kamera gibi) kamera görüntüsünün sağ altında kameranın adı görünür; üzerine tıklayınca sıradaki kameraya geçilir. Seçilen kamera ve Ayarlar'daki seçimler bir sonraki açılışta da kullanılır. Bunlar kullanıcı profilindeki `%LOCALAPPDATA%\ElMouse\settings-v1.json` dosyasında saklanır.

Kamera 20 FPS'in altında kalırsa veya el takibi kare başına 30 ms'yi aşarsa görüntünün altındaki durum satırında sarı bir uyarı çıkar. İşlemci yetişemediğinde ElMouse eski kareleri atlayıp her zaman en yeni kareyi işler; böylece imleç gecikmesi birikmez. Pencere, Windows'un ekran ölçeğine (ör. %150) göre boyutlanır ve keskin çizilir.

## İsteğe bağlı yerel model (LFM3)

İmleç, tık, pencere taşıma, kaydırma ve kopyala-yapıştır için pakete dahil MediaPipe el takip modeli yeterlidir. Liquid AI'ın LFM3-VL-2B modeli ek bir denetim katar: kamerada beliren yeni bir şeyin gerçekten el olup olmadığına bakar ve zayıf kalan sıkıştırmaları onaylar. Model de bilgisayarda çalışır, internet gerekmez. Vulkan destekli bir ekran kartında çalışır; uygun kart yoksa işlemcide, daha yavaş çalışır.

**Hazır paketle:** Releases bölümünden iki ek dosyayı indirin: `ElMouse-LFM3-1.2.0-1-sunucu.zip` (llama.cpp ve görüntü bileşeni, yaklaşık 330 MB) ve `ElMouse-LFM3-1.2.0-2-model.zip` (dil modeli, yaklaşık 1,8 GB). GitHub'da tek bir dosya en fazla 2 GiB olabildiği için model iki pakete bölündü. İkisini de `ElMouse.exe`'nin bulunduğu klasörün **içine** çıkarın: içlerinden çıkan `LFM3` klasörü `ElMouse.exe`'nin yanında durmalı. ElMouse modeli bir sonraki açılışta kendiliğinden bulur.

**Kaynaktan:** Aşağıdaki iki dosyayı ve Windows x64 için görsel girişi destekleyen güncel bir llama.cpp dağıtımını proje kökündeki `LFM3` klasörüne yerleştirin. `llama-server.exe` ile birlikte dağıtılan DLL'leri aynı klasörde tutun.

- `LFM3-VL-2B-Q8_0.gguf`
- `mmproj-LFM3-VL-2B-F16.gguf`

ElMouse `LFM3` klasörünü kendi klasöründe ve bir üst klasörde arar. Dosyalar başka bir konumdaysa uygulamaya `--lfm-dir "D:\Modeller\LFM3"` verin. [Liquid AI model dosyaları](https://huggingface.co/LiquidAI/LFM3-VL-2B-GGUF/tree/main) · [llama.cpp sürümleri](https://github.com/ggml-org/llama.cpp/releases)

Niyet desteği açıkken model iki iş yapar:

- **Yeni beliren eli doğrular.** Elin ilk göründüğü karede model yakın görüntüyü değerlendirir. İmleç için 0,2 saniyelik giriş beklemesi model yanıtından bağımsızdır. Erken gelen olumsuz yanıt el sanılan nesneyi durdurabilir. Başlamış bir sürükleme sırasında modelin gecikmiş yanıtı tutuşu kesmez.
- **Zayıf kalan sıkıştırmayı onaylar.** Başparmak bir parmağa belirgin biçimde yaklaşıp sıkıştırma zayıf kaldığında model elin yakın görüntüsüne bakar. Tıklanacak tuşu her zaman el eklemleri belirler; model yalnızca bir sıkıştırma görüp görmediğini onaylar.

Yanıtlar llama.cpp dilbilgisiyle (grammar) sabit etiketlerle sınırlanır, bu yüzden model geçersiz bir yanıt üretemez. ElMouse'un başlattığı model süreci, ElMouse beklenmedik biçimde kapansa bile Windows tarafından sonlandırılır.

## Gizlilik ve güvenlik

- İnternet erişimi yok: Tek ağ bağlantısı, bilgisayarın kendi içindeki yerel model sunucusuna (127.0.0.1) gider. Sunucu çevrimdışı kipte başlatılır, yalnızca bu adresi dinler ve her açılışta değişen bir port ve erişim anahtarı kullanır; başka bilgisayarlar ve web sayfaları ona ulaşamaz.
- El takibi kitaplığı MediaPipe, Google'a (`play.googleapis.com/log`) kullanım istatistiği gönderen bir günlükleyici içerir ve bunu kapatan bir ayarı yoktur. ElMouse 1.2.0'dan beri bunu el takibi başlamadan önce kendi sürecinin içinde keser: kitaplığın istek gönderecek çağrıları "başarısız" döner, böylece hiçbir şey gönderilmez (`Kaynak/offline.py`; `tests/test_offline.py` denetler). Bilgisayardaki başka hiçbir şey değişmez. **1.0.0–1.1.1 sürümleri bunu yapmıyordu**: bu sürümler çalışırken MediaPipe kullanım istatistiklerini Google'a gönderebiliyordu. ElMouse'un kendisi bu günlükleyiciye kamera görüntüsü ya da başka bir şey vermedi.
- Kamera görüntüleri yalnızca bellekte işlenir. Hiçbir zaman kaydedilmez, hiçbir yere gönderilmez. Mini kamera penceresi görüntüyü yalnızca sizin ekranınızda gösterir.
- ElMouse yalnızca `%LOCALAPPDATA%\ElMouse` içindeki kendi ayar dosyalarını yazar ve okurken denetler.
- ElMouse işi gereği fare ve klavye girdisi gönderir. Windows, yönetici olarak çalışan programları denetlemesine izin vermez.

## Testler

```powershell
$env:PYTHONPATH = (Resolve-Path .\Kaynak).Path
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

Testler kamera, model dosyası veya ağ gerektirmez. GitHub'da her gönderimde Windows üzerinde otomatik çalışırlar (`.github/workflows/tests.yml`).

## Lisanslar

ElMouse'un özgün kaynak kodu, testleri ve belgeleri GNU General Public License sürüm 3 (`GPL-3.0-only`) kapsamındadır. Uygulamayı kullanabilir, değiştirebilir ve dağıtabilirsiniz. GPL kapsamındaki bir türevi dağıtırken değişiklikleri belirtin, lisans bildirimlerini koruyun ve alıcılara aynı lisans altında karşılık gelen kaynak koduna erişim sağlayın. [ElMouse lisansı](LICENSE)

Depoda bulunan `assets/hand_landmarker.task`, Google'ın MediaPipe Hand Landmarker (Full) modelidir. Dosya, üreticinin yayımladığı sürümle aynı SHA-256 değerine sahiptir ve Apache License 2.0 ile dağıtılır. [Model kaynağı ve SHA-256](https://huggingface.co/litert-community/MediaPipe-HandLandmarker-Full/blob/main/hand_landmarker.task) · [Paketle verilen lisans metni](assets/MediaPipe-LICENSE.txt)

Releases'taki LFM3 paketleri, Liquid AI'ın ve llama.cpp'nin yayımladığı dosyaları değiştirilmeden ve lisans metinleriyle birlikte içerir. LFM3 ağırlıkları LFM Open License v1.0 ile dağıtılır (`LFM3\LFM3-LICENSE.txt`): ücretsiz kullanılabilir, kopyalanabilir ve dağıtılabilir; dağıtırken lisans metni de verilmelidir. Yıllık geliri 10 milyon ABD dolarını aşan kuruluşların ticari kullanımı bu lisansın kapsamında değildir. llama.cpp MIT lisansıyla (`LFM3\llama.cpp-LICENSE.txt`), `libomp.dll` ise LLVM istisnalarıyla Apache License 2.0 kapsamında (`LFM3\LICENSE-LLVM-OpenMP`, llama.cpp'nin kendi dosyası) dağıtılır. [Liquid AI lisansı](https://huggingface.co/LiquidAI/LFM3-VL-2B-GGUF/blob/main/LICENSE) · [llama.cpp lisansı](https://github.com/ggml-org/llama.cpp/blob/master/LICENSE) · [LLVM lisansı](https://llvm.org/LICENSE.txt)

## Yerel Windows paketini üretme

Kurulumu tamamladıktan sonra proje kökünde çalıştırın. Çıktı `dist\ElMouse` klasöründedir.

```powershell
.\.venv\Scripts\python.exe -m pip install PyInstaller==6.22.3
.\.venv\Scripts\python.exe -m PyInstaller .\ElMouse.spec
```
