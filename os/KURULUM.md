# NextTime OS — Kurulum ve Kullanım (Türkçe)

Ders sayfasındaki geri sayım `00:00` olunca, birkaç saniye rastgele bekleyip **İleri**
butonuna basan program. Buton sayfanın altındaysa önce oraya kaydırır.

Chrome eklentisinden farkı: tıklama tarayıcının kendi giriş sisteminden geçer, site onu
gerçek bir fare tıklaması olarak görür. Gerçek fareniz ve klavyeniz hiç kullanılmaz —
program çalışırken bilgisayarın geri kalanında rahatça çalışabilirsiniz.

## Hangi paket?

| Paket | Ne zaman |
| --- | --- |
| `NextTimeWin32-WithPython` | **Windows — önerilen.** Python içinde gelir, hiçbir şey kurmanız gerekmez |
| `NextTimeOsx-WithPython` | **Mac — önerilen.** Python içinde gelir; hem M serisi hem Intel Mac'te çalışır |
| `NextTimeWin32` / `NextTimeOsx` | Bilgisayarda Python 3 zaten kuruluysa; dosya çok daha küçüktür |

Gereken tek şey **Google Chrome**.

## Kurulum

### Windows

1. Zip'i bir klasöre çıkarın (masaüstü olabilir — sonra silmeyin).
2. Klasördeki **`NextTime.bat`** dosyasına çift tıklayın.
   (Klasörde yeşil ikonlu **NextTime** kısayolu varsa onu da kullanabilirsiniz.)
3. Windows "bilinmeyen yayıncı" uyarısı verirse **Ek bilgi → Yine de çalıştır** deyin.

### Mac

1. Zip'e çift tıklayıp açın, klasörü istediğiniz yere taşıyın.
2. **İlk seferde** `NextTime.command` dosyasına **sağ tıklayıp → Aç** deyin ve gelen
   uyarıda tekrar **Aç**'a basın. (macOS internetten gelen dosyalara bunu bir kez sorar.)
3. Sonraki seferlerde normal çift tıklamak yeterli.

## İlk kullanım

1. Program açılınca **ayrı bir Chrome penceresi** açılır. Bu, normal Chrome'unuzdan
   bağımsız, NextTime'a özel bir profildir.
2. Kurs sitesine **bu pencerede bir kez giriş yapın.** Giriş hatırlanır, sonraki
   seferlerde tekrar gerekmez.
3. Dersi açın ve pencereyi ekranın bir köşesine bırakın. Program sayaç olan sekmeyi
   kendisi bulur.
4. Bu yeni Chrome profiline NextTime **eklentisini kurmayın** — iki taraf birden tıklar.

## Panel

Program açıkken siyah pencerede eklentinin penceresine benzeyen bir panel görünür:

```
 NextTime OS                                             ● running
──────────────────────────────────────────────────────────────────
 Tab     Ders sekmesinin adı
 Status  Counting: 00:14
 Next    ready
 Clicks  7
 Delay   3–6 s · lesson dwell 8–20 s · breaks 15%
```

| Satır | Anlamı |
| --- | --- |
| Tab | Programın takip ettiği sekme |
| Status | Ne yaptığı: sayaç sayıyor, birazdan tıklayacak, mola veriyor… |
| Next | İleri butonu: `ready` hazır · `disabled` pasif · `not found` bulunamadı · `finish button ready` dersin son sayfası, **Dersi Tamamla**'ya basacak |
| Clicks | Bu oturumdaki tıklama sayısı |

| Tuş | Ne yapar |
| --- | --- |
| **Boşluk** | Duraklat / devam ettir |
| **T** | İleri'ye şimdi bir test tıklaması yap |
| **Esc** | Durdur ve kapat (Chrome penceresi açık kalır) |

## Ne kadar hızlı tıklar?

İnsan gibi davranması için bilerek yavaş ve düzensiz:

- Sayaç `00:00` olduktan sonra **3–6 sn** bekler.
- Her derste en az **8–20 sn** kalır — açılışta sayacı zaten `00:00` olan (daha önce
  bitirilmiş) derslerde bile.
- Tıklamaların yaklaşık **%15'inde** araya **10–30 sn** mola girer.
- Sayfa arka arkaya 3 tıklamada hiç değişmezse kendini durdurur; sayaç yeniden saymaya
  başlayınca kendiliğinden devam eder.

Süreleri değiştirmek isterseniz `NextTime.bat` / `NextTime.command`'ı komut satırından
seçeneklerle başlatabilirsiniz, örneğin:

```
NextTime.bat --min-delay 5 --max-delay 10 --break-chance 0.3
```

| Seçenek | Varsayılan | Anlamı |
| --- | --- | --- |
| `--min-delay` / `--max-delay` | 3 / 6 | `00:00` sonrası bekleme (sn) |
| `--dwell-min` / `--dwell-max` | 8 / 20 | Her derste en az kalma süresi (sn) |
| `--break-chance` | 0.15 | Mola ihtimali (0–1 arası; 0.15 = %15) |
| `--break-min` / `--break-max` | 10 / 30 | Mola uzunluğu (sn) |
| `--require-countdown` | kapalı | Sayfa gerçekten `00:00`'da duruyorsa: sadece sayacın saydığını gördükten sonra tıklar |
| `--dry-run` | kapalı | Her şeyi yapar ama tıklamaz — gerçek sitede ilk deneme için |

## Sorun giderme

**"Open the course in the NextTime Chrome window..." yazıp bekliyor** → Ders, NextTime'ın
açtığı Chrome penceresinde değil. Dersi o pencerede açın.

**"Waiting for timer..."** → Sekme bulundu ama sayaç görünmüyor. Ders sayfasında
olduğunuzdan emin olun; sayfayı yenileyin.

**"No countdown, nothing to click"** → Süre sayacı yok ve basılacak buton da yok. Ya quiz
penceresi açıldı (quizi siz çözün, program sonra kendisi devam eder) ya da son ders bitti.

**"Next button not found"** → İleri butonu bulunamadı. Sayfanın yapısı farklı olabilir;
bana haber verin.

**Tıklamadan önce hep duruyor** → Panelde **paused** yazıyorsa Boşluk'a basın.

**Mac'te "açılamıyor, geliştirici doğrulanamadı"** → Çift tıklamak yerine sağ tık → Aç.

**Mac'te Esc'ten sonra pencere açık kalıyor, "Saving session… completed" yazıyor** →
Bu macOS Terminal'in kendi mesajı, zararsız. Pencerenin kendiliğinden kapanması için:
Terminal → Ayarlar → Profiller → Kabuk → "Kabuk çıktığında: **Temiz çıktıysa kapat**".

## Gizlilik ve güvenlik

- Program hiçbir yere veri göndermez; her şey bu bilgisayarda çalışır.
- Kullandığı Chrome profili ayrıdır; normal Chrome'unuzdaki şifrelere ve hesaplara
  erişmez.
- Çalışırken Chrome'da yalnızca bu bilgisayardan erişilebilen bir hata ayıklama kapısı
  açıktır. Bu yüzden profilde kurs girişinden başka bir şey tutmayın ve işiniz bitince
  NextTime Chrome penceresini kapatın.

Not: Sayaçlı bir kursu otomatik ilerletmek, sağlayıcının bilerek koyduğu süre şartını
atlamak demektir; bu genelde kullanım şartları meselesidir. Risk hukuki değil, hesap
düzeyindedir.
