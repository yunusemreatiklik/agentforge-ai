# AgentForge AI — 8 GB RAM için Windows başlangıç rehberi

Hedef cihaz: Intel Core i7-9750H, 8 GB RAM, GTX 1650 4 GB ve SSD. Bu cihazda bizzat ölçüm yapılmadı; yerel hızlı mod düşük kaynak kullanımı için tasarlandı.

1. ZIP dosyasını SSD üzerindeki bir klasöre tamamen çıkar. OneDrive gibi senkronize bir klasör yerine normal bir yerel klasör önerilir. Önceki sürümdeki veritabanını otomatik olarak üzerine yazmaz; eski verileri taşımadan önce tüm süreçleri durdur ve yedekle.
2. 64 bit Python 3.12 kurulu değilse [python.org](https://www.python.org/downloads/windows/) üzerinden kur. Başlatıcı 3.11 ve 3.13'ü de kabul eder. İlk çalıştırmada internet ve paket kurulumu gerekir.
3. `START_FAST.cmd` dosyasına çift tıkla. API ve worker hazır olunca tarayıcı açılır. Kapanırsa terminaldeki hata mesajını oku. Başarılı açılıştan sonra `http://127.0.0.1:8000` kullanılabilir.
4. Daha az RAM kullanımı istersen `START_LIGHT.cmd` ile başlat. Bu modda eşzamanlı kalıcı worker kapalıdır; doğrudan ajan iş akışı, kaynak arama, kalite kontrolleri ve onay kayıtları korunur.
5. Bitirirken terminalde Ctrl+C yap. Aynı anda iki yerel profil başlatma. 8000/8001 portları doluysa eski uygulamayı kapat veya PowerShell betiğinde `-Port 8010 -WorkerMetricsPort 8011` kullan.

## Demo

- SleepMatch retail: bütçe 800, yan uyku, sıcaklık seçeneği ile ürün sıralaması al. Ürünler sentetik katalogdan gelir.
- Engineering operations: Queue backlog seç, teşhis ve insan onay kaydını incele. Gerçek altyapıda değişiklik yapılmaz.
- Execution: Queued seçerek kalıcı görev ve worker akışını göster (yalnızca hızlı profil).
- API docs ve Metrics bağlantılarıyla API sözleşmelerini ve Prometheus formatındaki metrikleri göster.

## Model bağlantısı (isteğe bağlı)

Varsayılan mod çevrimdışıdır. GPU kullanmaz ve gerçek LLM çağrısı yapmaz. Gerçek model özeti için kendi Gemini API anahtarını yalnızca mevcut PowerShell oturumunda tanımla, ardından `powershell -NoProfile -File .\scripts\start-local.ps1 -EnableLLM` çalıştır. Betik çalıştırma politikası engellerse START_FAST.cmd çağrısına `-EnableLLM` ekle. Anahtarı GitHub'a, README'ye veya ekran görüntüsüne koyma. Ağ gecikmesi, kota ve ücretler sağlayıcıya bağlıdır. Çoklu LLM tavsiyesi ve tool-calling ayrı ayarlardır; varsayılan olarak kapalıdır.

## Kaliteyi kontrol et

`TEST_LOCAL.cmd` dosyasına çift tıkla. Bu, test bağımlılıklarını kurar ve testleri çalıştırır; sunucuyu başlatmaz. Sonuçları görmek için gerekirse terminal üzerinden çalıştır. Tam Docker/Kubernetes altyapısı kaynak kodunda korunur fakat 8 GB RAM ile her gün kullanmak için önerilmez. Canlı altyapı doğrulaması ayrı bir makine/CI üzerinde yapılmalıdır. 

## v0.5 ek güvenlik ve stres testi

Yerel başlatıcı, beklenmeyen Host ve farklı origin'den gelen değiştirme isteklerini engeller. Bozuk JSON kontrollü olarak reddedilir. Ağ bağımlılığı arızalarında API 503 dönebilir; asenkron görevler sınırlı yeniden deneme uygular.

Gerçek yerel stres testi (test veritabanı oluşturur, geçici süreçler açar ve sonunda temizler):

```powershell
.\.venv\Scripts\python.exe scripts/stress_v05.py
```

Sonuçlar `evidence/VALIDATION-v05.md` dosyasındadır. Python başlatıcısı Linux test ortamında doğrulanmıştır; PowerShell kurulumu, fiziksel Windows bilgisayarı ve tam Docker/Kubernetes kurulumu burada doğrulanmamıştır.
