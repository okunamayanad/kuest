<img src="assets/icon.svg" width="64" height="64" alt="">

# kuest

KDE Plasma pencerelerini Meta Quest 3'te ayrı Horizon pencereleri olarak kullan.
KDE paneli bir pencere kaplar. En fazla 11 uygulama penceresi daha açılabilir.

![Quest 3 üzerinde gerçek Plasma paneli](docs/quest/dock.png)

## Kurulum

PC'de KDE Plasma 6.8+ Wayland, KWin, PipeWire, kscreen-doctor, Python 3.11+,
dbus-python, PyGObject, GStreamer, C derleyicisi, pkg-config ve Wayland geliştirme
dosyaları gerekir. GStreamer için pipewiresrc, capssetter, h264parse, x264enc ve
GPU kodlama için OpenGL ile nvh264enc gerekir.

Quest'te geliştirici modunu ve USB hata ayıklamayı aç. Android SDK 35,
ADB ve JDK 17 ile depo kökünden çalıştır.

```sh
host/build.sh
(cd app && ./gradlew :app:assembleDebug)
adb devices -l
adb -d install -r app/app/build/outputs/apk/debug/app-debug.apk
```

## Kullanım

```sh
./kuest on
```

Bu komut ön planda çalışır. Kapatmak için Ctrl+C veya ayrı bir terminalden
`./kuest off` kullan. Birden fazla başlık bağlıysa `ANDROID_SERIAL` ile seç.

- Açılışta mevcut ve yeni uygulamalar ile diyaloglar ayrı sanal ekranlara taşınır.
  Fiziksel ekranlar bağlı kalır. Küçültülmüş pencereler açılmaz.
- KDE paneli şeffaf dock penceresinin altına yerleşir. Menü, önizleme ve
  araç ipuçları aynı pencerenin içinde açılır. Bu özellik için hem host
  hem de Quest APK’sı güncel olmalıdır.
- Görev yöneticisi ve uygulama menüsü KDE'ye aittir. Görev yöneticisinde yalnızca
  geçerli ekranı gösteren filtre kapalı olmalı. Gruplama ve tıklama davranışı KDE ayarlarını izler.
- Horizon uygulama görevini kaldırdığında Linux penceresi küçültülür.
  Akış içindeki kapatma düğmesi uygulamaya gider. Dock'u kapatmak oturumu bitirir.
- Son slot doluysa en uzun süredir kullanılmamış uygulama küçültülür.
  Diğer Horizon uygulamaları da 12 pencere sınırına dahildir.
- Kapanışta özgün ekran ve pencere konumları geri yüklenir. Oturuma ait
  sanal ekranlar ve ADB yönlendirmesi kaldırılır.

## Ses (USB / Wi-Fi)

Kuest bağlandığında PipeWire/PulseAudio'da **Kuest Headset** çıkışı görünür.
Quest'in mikrofon izni verildiğinde ayrıca **Kuest Microphone** girişi oluşur.
İstediğin aygıtı KDE/uygulama ses ayarlarından seç; Kuest varsayılan aygıtları
değiştirmez. Mantıksal oturum sona erince iki aygıt da kaldırılır. Mikrofon izni
vermezsen PC sesini dinlemeye devam edebilirsin. `pactl` ve PipeWire'ın
PulseAudio uyumluluk servisi gerekir. USB ile eşleşmiş Wi-Fi oturumunda ses ayrı, sertifika sabitlemeli TLS kanalından taşınır.
USB ve Wi-Fi arasında geçişte ses aygıtları aynı oturum boyunca korunur.

Kullanıcı yokken headset testi için `KUEST_SKIP_MIC_PERMISSION=1 ./kuest on`
mikrofon izni istemez ve önceden izin verilse dahi mikrofonu açmaz.
Normal kullanımda bu değişkeni kullanma.

## Kontrol

```sh
python3 -m unittest discover -s host/tests -v
kwin/test/run.sh
```

`./kuest on --pid 1234 --pid 5678` yalnızca belirtilen süreçlerin
pencerelerini ve gerçek paneli taşır. `--limit 2` ile kapasite davranışı
iki uygulama üzerinde denenebilir.

[Quest 3 testi](docs/quest/README.md) · [Protokol](docs/protocol.md) · [KWin](kwin/README.md)
