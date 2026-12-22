---
type: research
status: confirmed-with-open-tests
date: 2026-12-22
tags: [kde, plasma, kwin, dock, screencast, window-management]
evidence: [confirmed, tested, reported, unknown]
---
# KDE Plasma panelini dock olarak kullanmanın sınırları

Bu not, kuest için ayrı bir dock uygulaması yazmadan KDE Plasma panelini doğrudan streamleme yaklaşımını değerlendirir. Kaynak, mevcut KWin kod incelemesi, çalışan capture deneyi, `/tmp/dock.png`, mevcut host ve Quest kodu ile [KDE docklu pencere akışı](t3-thread://v2/4a37444a-6ac3-418a-84fd-ee5e26c44acf/f51a68ed-dc94-42c4-bd9b-655b8d9f56c1) thread'ıdır.

## Sonuç

- **CONFIRMED:** KDE paneli ayrı `plasmashell` process'inde çalışsa da KWin tarafından `Dock` tipinde bir pencere olarak görülebilir. Process'in ayrı olması `stream_window` için engel değildir.
- **TESTED:** Panel UUID'si ile `zkde_screencast_unstable_v1.stream_window` çağrısı başarılı olmuş ve panel görüntüsü decode edilmiştir. Capture çıktısı `/tmp/dock.png` dosyasında tutulmuştur.
- **TESTED:** `/tmp/dock.png` görüntüsü panel içeriğini taşısa da en-boy oranı bozulmuştur. Mevcut host hattındaki sabit `videoscale` ve `1280x800` caps, kısa ve geniş dock görüntüsünü Quest uygulamasının sabit yüzeyine gererek resize problemine katkıda bulunur.
- **CONFIRMED:** KDE panelini streamlemek, task manager, uygulama menüsü ve launcher'ı yeniden yazma ihtiyacını ortadan kaldırır. Panelin minimize/geri getirme davranışı KDE task manager üzerinden kalabilir.
- **CONFIRMED:** Panel UUID'si Plasma yeniden başladığında değişebilir. UUID kalıcı kimlik olarak saklanmamalı, canlı KWin pencere listesinden yeniden keşfedilmelidir.
- **UNKNOWN:** Paneli KWin virtual output'una taşımanın, panelin shell-layer/output atamasıyla birlikte tüm Plasma sürümlerinde güvenilir çalıştığı henüz canlı olarak doğrulanmadı.

## Capture ve panel yaşam döngüsü

- **CONFIRMED:** KWin'in `stream_window` yolu UUID'yi `Workspace::findWindow(QUuid(winid))` ile çözümler ve `WindowScreenCastSource` oluşturur. Bu yol normal pencerelerle `plasmashell` paneli arasında process temelli bir ayrım yapmaz. Kaynak [KWin `ScreencastManager::streamWindow`](https://github.com/KDE/kwin/blob/v6.8.2/src/plugins/screencast/screencastmanager.cpp) ve mevcut deneydeki `kwin-screencastmanager.cpp` kopyasıdır.
- **CONFIRMED:** KWin screencast stream'i kapanan bir kaynak için `closed` olayı üretir. Panel kaybolduğunda host bunu stream'in bittiği şeklinde görüp yeni paneli aramalıdır.
- **REPORTED:** Önceki capture testinde panel ayrı process olmasına rağmen KWin paneli `Dock` olarak listelemiş ve UUID ile yakalanmıştır. Bu bulgu [KDE docklu pencere akışı](t3-thread://v2/4a37444a-6ac3-418a-84fd-ee5e26c44acf/f51a68ed-dc94-42c4-bd9b-655b8d9f56c1) thread'ında raporlanmıştır.
- **UNKNOWN:** Plasma restart sırasında eski stream'in `closed` olayının, yeni panel penceresi görünmeden önce veya sonra gelmesi sürüme ve kapanış sırasına bağlı olabilir. Supervisor hem stream kapanışını hem de KWin pencere listesi değişikliklerini izlemelidir.

## Dinamik dock keşfi

- **CONFIRMED:** Dock keşfi UUID yerine en az `resourceClass == "plasmashell"` ve KWin window type `Dock` koşullarını kullanmalıdır. Başlık veya process ID tek başına yeterli değildir.
- **CONFIRMED:** `plasmashell` yeniden başlatılırsa process ID ve pencere UUID'si değişebilir. Supervisor aynı dock kaydını korumak yerine yeni pencereyi yeni capture kaynağı olarak bağlamalıdır.
- **UNKNOWN:** Birden fazla panel, floating panel veya farklı ekranlara atanmış birden fazla `Dock` penceresi için hangi panelin kuest dock'u olacağı henüz kararlaştırılmadı. Mevcut hedef tek sabit panel olduğundan bu durum açık tasarım kararı gerektirir.

## Virtual output ile etkileşim

- **CONFIRMED:** KWin'de virtual output oluşturma ve stream bitince kaldırma, `stream_virtual_output` protokol yolunun parçasıdır. Virtual output ekleme/kaldırma tüm workspace layout'unu yeniden kurar ve Plasma her adlandırılmış output için desktop view oluşturur. Bkz. [KWin virtual outputs code review](2026-11-13-kwin-virtual-outputs-code-review.md).
- **CONFIRMED:** Panel pencereleri normal uygulama pencereleri gibi yerleştirilmeyebilir. KWin kaynak kodunda `isDock()` pencereleri özel pencere olarak ele alınır ve workspace konum kontrolünde erken dönüş yolları vardır. Bu nedenle dock'u uygulama penceresiyle aynı `sendClientToScreen` akışıyla taşımak varsayılmamalıdır.
- **TESTED:** PlasmaShell.evaluateScript ile panelin screen özelliği Virtual-kuest-0 connector'ına taşındı. KWin UUID değiştiğinde host yeni Dock penceresini dinamik olarak buldu ve aynı slotta capture'ı yeniden başlattı.
- **UNKNOWN:** Dock output'u kaldırılırken panelin fiziksel monitöre geri dönmesi, panel konfigürasyonunu kalıcı olarak değiştirmeden gerçekleşiyor mu bilinmiyor. Kapalı moda geçişte bu doğrulanmalıdır.

## Quest pencere yaşam döngüsü ve sınırları

- **CONFIRMED:** Mevcut host [host/kuest-host.py](../../host/kuest-host.py) tek `--window` UUID'si, tek KWin capture process'i ve tek GStreamer encoder hattı açar. Çoklu dock + uygulama akışı henüz uygulanmamıştır.
- **CONFIRMED:** Mevcut Quest tarafı [MainActivity.java](../../app/app/src/main/java/dev/kuest/MainActivity.java) tek Android Activity ve tek Surface üzerinde tek TCP akışı decode eder. Bu model Quest'in dock dahil 12 ayrı pencere hedefini karşılamaz.
- **CONFIRMED:** Mevcut TCP protokolünde pencere kimliği, panel kapatma, yeniden etkinleştirme, minimize ve stream yeniden bağlama olayları yoktur. Quest native X ile pencereyi kapatırsa host yalnızca socket kapanmasını görebilir.
- **UNKNOWN:** Quest uygulamasının native X olayını uygulama içinden ayırt edip host'a güvenilir bir “minimize slot” mesajı gönderebilmesi, çoklu Activity/panel mimarisi ile birlikte gerçek Quest'te doğrulanmalıdır.
- **CONFIRMED:** KWin'in uygulama penceresini minimize etmesi PC'deki uygulamayı kapatmaz. Bu, task manager'ın mevcut minimize/restore davranışını kullanma hedefiyle uyumludur. Native Quest X'in bu KWin eylemine bağlanması için kuest kontrol katmanı gerekir.

## Uygulama sonucu

KDE paneli teknik olarak yeterli bir **capture kaynağı**dır ve öncelikli yaklaşım olarak korunmalıdır. Ayrı dock yazmayı gerektiren bir capture yetersizliği bulunmadı. Bununla birlikte aşağıdaki parçalar bağımsız olarak tasarlanıp test edilmeden hedef tamamlanmış sayılmamalıdır.

1. KWin pencere listesinden `plasmashell` + `Dock` keşfi.
2. Panel UUID değişiminde stream'i kapatıp yeni UUID'ye bağlayan supervisor.
3. Panelin kendi virtual output'una atanmasını doğrulayan canlı KWin/Plasma testi.
4. Dock dahil 12 Quest penceresini yöneten çoklu Android pencere/stream modeli.
5. Native Quest X'i uygulama kapatmadan minimize olayına dönüştüren kontrol mesajı.
6. En eski aktif uygulamayı seçen ve task manager durumunu koruyan LRU slot yöneticisi.

Bu maddeler yeni tasarım kararı gerektirebilir. Özellikle çoklu Quest Activity modeli ve dock panelinin output atama yöntemi canlı test sonucuna göre kesinleştirilmelidir.
