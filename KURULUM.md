# NextTime — Kurulum (Türkçe)

Sayfadaki geri sayım `00:00` olduğunda, 2–3 saniye rastgele bekleyip **İleri** butonuna
basan Chrome eklentisi. Buton sayfanın altındaysa önce oraya kaydırır.

## Kurulum (Windows / Mac — aynı adımlar)

1. `NextTime` klasörünü bilgisayara kopyalayın (masaüstü olabilir, silmeyin).
2. Chrome'da adres çubuğuna `chrome://extensions` yazıp girin.
3. Sağ üstteki **Geliştirici modu / Developer mode** anahtarını açın.
4. Sol üstteki **Paketlenmemiş öğe yükle / Load unpacked** düğmesine basın.
5. Az önce kopyaladığınız `NextTime` klasörünü seçin.
6. Ders sayfası zaten açıksa **sayfayı bir kez yenileyin** (F5 / Cmd+R).

Araç çubuğunda yeşil `›` simgesi görünür. Görünmüyorsa puzzle (🧩) simgesine tıklayıp
NextTime'ı sabitleyin.

## Kullanım

Simgeye tıklayın, açılan pencereden:

- Sağ üstten dili **TR** yapın.
- **Otomatik tıklama açık** kutusunu işaretleyin.

Hepsi bu. Ders sayfasında sayaç sıfırlanınca İleri'ye kendisi basar. Süre dolunca
**Dersi tamamla** butonu çıkan sitelerde ona, ardından açılan **Sonraki ders** bağlantısına
da kendisi basar. Dersin sonunda quiz açılırsa bekler; quizi sizin çözmeniz gerekir.

Penceredeki durum satırı `Sayaç: 00:14 · İleri butonu: pasif` gibi anlık bilgi verir —
sayaç bulunamıyorsa orada yazar.

## Ayarlar

| Ayar | Ne işe yarar |
| --- | --- |
| En az / En çok (sn) | `00:00` sonrası bekleme aralığı. Varsayılan 2–3 sn. |
| Önce butona kadar kaydır | Buton alttaysa oraya kaydırır. Açık kalsın. |
| Sayfada durum rozeti göster | Sadece test için. Normalde **kapalı** bırakın. |
| Sadece gerçek geri sayım görülünce çalış | Sayfa gerçekten `00:00`'da duruyorsa açın. |
| Şimdi test tıkla | Butonun doğru bulunduğunu tek tıkla sınar. |

## Sorun giderme

**"Bu sayfada sayaç bulunamadı"** → Sayfayı yenileyin. Hâlâ olmuyorsa sayacın HTML
yapısı farklı demektir; **Seçiciler (gelişmiş)** bölümündeki *Sayaç elementi* alanını
güncellemek gerekir.

**Tıklamıyor** → *Şimdi test tıkla* deneyin. O da çalışmıyorsa *İleri butonu* seçicisi
tutmuyordur.

**Üst üste basıp duruyor** → Basmaz. Arka arkaya 3 tıklamada sayfa hiç değişmezse
kendini durdurur; sayaç yeniden işlemeye başlayınca kendiliğinden devam eder.

## Gizlilik

Hiçbir yere veri gönderilmez, internet bağlantısı kullanılmaz, her şey tarayıcının
içinde çalışır. Rozet kapalıyken sayfada hiçbir değişiklik yapmaz.

Tek istisna: tıklama tarayıcı tarafından "yapay" olarak işaretlenir (`isTrusted: false`).
Site click handler'ında bunu özellikle kontrol ediyorsa tıklamanın elle yapılmadığını
anlayabilir. Tarayıcı eklentisi içinden bunun etrafından dolaşmanın bir yolu yok.

Sitenin bu kontrolü yapıp yapmadığını pencerenin durum satırının altındaki satır gösterir:

| Satır | Anlamı |
| --- | --- |
| `isTrusted kontrolü: bilinmiyor` | Bu sitede henüz tıklama olmadı. Sayaç `00:00` iken *Şimdi test tıkla* deneyin. |
| `isTrusted kontrolü: yok` | Yapay tıklama dersi ilerletti, site bunu reddetmiyor. |
| `isTrusted kontrolü: muhtemelen var` | Aktif İleri butonuna basıldı ama ders ilerlemedi. |

"Yok" sitenin tıklamayı *reddetmediği* anlamına gelir. Sitenin bunu sessizce kaydedip
kaydetmediği dışarıdan görülemez.
