# Quest 3 doğrulaması

22 Aralık 2026 tarihinde USB ile bağlı gerçek Meta Quest 3 üzerinde test edildi.
ADB ekran görüntüleri tüm headset görünümünü içerir. Aşağıdaki kırpılmış görseller
aynı kayıtların okunabilir önizlemeleridir.

- [Dock ve KDE paneli](dock.png) KDE'nin gerçek paneli, görev yöneticisi ve sistem tepsisi
- [KDE launcher](launcher.png) Panelden açılan gerçek Plasma menüsü
- [11 uygulama penceresi](windows.png) Dock dahil 12 Horizon penceresi ve altta terminal
- [Resize sonrası gerçek görünüm](/tmp/kuest-live-439650/resized8-eye.png)
- [Kapalı mod sonrası fiziksel ekran](/tmp/kuest-live-439650/toggle.txt)

Canlı kayıtlar `/tmp/kuest-live-439650/live-final2.log` ve
`/tmp/kuest-live-439650/quest-final2.log` dosyalarındadır.

Doğrulanan akışlar

- Panel, uygulama menüsü ve task manager KDE Plasma'dan geldi.
- Uygulama yeniden boyutlandırması 1250x740, 1332x882, 1520x950 ve 1600x1000
  ölçülerinde yeni karelerle çözüldü.
- Dock dahil 12 pencere açıldı. Yeni slot gerektiğinde LRU uygulama küçültüldü.
- Görev kaldırılınca uygulama PC'de açık ve task manager'da pasif kaldı.
  Task manager tıklaması Quest penceresini yeniden oluşturdu.
- Panel UUID'si değiştiğinde host yeni UUID'yi bulup stream'i yeniden bağladı.
- `./kuest off` sonrası tek fiziksel DP-1 output kaldı, uygulama ve panel özgün
  fiziksel konumlarına döndü, adb reverse kaldırıldı.
