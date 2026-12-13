# BLaCKSNaKe CloudStream

Türkçe öncelikli kişisel CloudStream eklenti kataloğu. Mevcut açık eklenti depolarını takip eder; her internet sitesi için yeni eklenti yazmaz. Eklenti kodları ve paketleri özgün geliştiricilerinin adreslerinden indirilir.

## CloudStream'e ekle

CloudStream → Ayarlar → Eklentiler → Depo ekle → Depo URL'si:

**Türkçe — önerilen:**
```
https://raw.githubusercontent.com/BLaCKSNaKe-ops/blacksnake-cloudstream/main/repo.json
```

**Global — diğer diller dahil:**
```
https://raw.githubusercontent.com/BLaCKSNaKe-ops/blacksnake-cloudstream/main/repo-global.json
```

Depoyu ekledikten sonra istediğin eklentileri uygulamada yükle. Türkçe ve Global katalogları büyük ölçüde örtüşür; birini seçmen yeterli. Kısa kod kaydı yapılmamıştır; tam URL kullanılır.

## Güncelleme ve denetim

- GitHub Actions yaklaşık altı saatte bir kaynak dizinini, depo manifestlerini ve eklenti listelerini yeniden okur. GitHub zamanlanmış işleri geciktirebilir; uzun süre etkinlik olmayan herkese açık depolarda zamanlamayı durdurabilir.
- Yeni dizin kayıtları keşfedilir. Eğitim, oyun ve uyumluluk köprüleri başlangıçta kapsam dışında bırakılmıştır.
- Eklenti dosyaları indirilir; ZIP bütünlüğü, manifest ve varsa SHA-256 denetlenir. Paket kodu çalıştırılmaz. Başarısız paketler sonraki yayımlanan katalogdan çıkarılır.
- Aynı `internalName` için `sources.json` önceliği geçerlidir; farklı geliştiricilerin sürüm numaraları karşılaştırılmaz. Farklı adlarla yayımlanan aynı siteler ayrıca bulunabilir.
- Kaynak geçici olarak erişilemezse son başarılı metaveri en fazla yedi gün saklanır; eski paket de tekrar dosya denetiminden geçmelidir. Tüm Türkçe veya Global sonuç boşsa önceki katalog korunur ve iş hata verir.
- `status.json` son denetimi ve hataları, `provenance.json` her kaydın kaynağını gösterir. `metadata_ok` yalnızca JSON'un okunabildiği anlamına gelir. `package_ok` indirilebilen ve biçim denetiminden geçen pakettir; zararlı yazılım taraması veya oynatma başarısı anlamına gelmez.
- `repo-live.json` doğrudan kaynak listelerine bağlanan alternatif manifesttir. Kendi katalog filtremizi ve paket denetimini atlar; tekrar eden eklentiler içerebilir.

## Gerçek sınırlar

Android / Android TV üzerinde video oynatma testi yapılmamıştır. Bir sitenin veya dosyanın açılması, tüm içeriklerin oynadığı anlamına gelmez. Alan adı, site yapısı, sunucu, bölge ve hesap koşulları değişebilir. Bozuk sağlayıcı kodunu düzeltmek ilgili eklentinin geliştirilmesini gerektirir; JSON güncellemesi bunu tek başına yapamaz. Abonelik, DRM veya erişim kısıtlamaları kaldırılmaz.

## Geliştirme

Python 3.12+, ek bağımlılık yok:
```
python update.py --verify-packages
python -m unittest discover -s tests -v
```

Actions → Update CloudStream catalogs → Run workflow ile elle de çalıştırılabilir. Depo `main` dalında tutulmalıdır. Kod farklı bir GitHub deposuna taşınırsa Actions yeni `GITHUB_REPOSITORY` adresini otomatik kullanır.

İlk araştırma 13 Aralık 2026 tarihinde GitHub üzerinden alınan 47 depo adresiyle yapılmıştır. İlk katalog sayıları metaveri anlık görüntüsüdür; canlı paket denetiminden sonra değişebilir. Arşivlenmiş `cs-kraptor` ve erişilemeyen `sarapcanagii/Pitipitii` çalışan kaynak olarak işaretlenmez. MRC, Ripplay, Kekik, Nikyokki ve diğer erişilebilen kataloglar incelenmiştir.

## Kaynaklar

- https://recloudstream.github.io/csdocs/devs/create-your-own-json-repository/
- https://github.com/recloudstream/cs-repos/blob/master/repos-db.json
- https://github.com/lepotane/MRC-builds
- https://github.com/Ripplay/cloudstream-repo

Upstream eklentilerin yazar, lisans ve kaynak bilgileri korunur. Bu depo video dosyaları veya yeniden paketlenmiş `.cs3` dosyaları barındırmaz.
