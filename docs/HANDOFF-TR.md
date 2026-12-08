# Windows aktarım rehberi (v0.6.1)

- Orijinal v0.5 çalışma klasörünü ve yerel `.env`, `.venv`, `work`, veritabanı ve Gemini bütçe kayıtlarını koruyun. Bu arşiv yalnızca taşınabilir kaynak ve seçilmiş test kanıtlarını içerir.
- Güncel ZIP'i ayrı bir klasöre ayıklayın. Önce `TEST_LOCAL.cmd`, sonra `START_FAST.cmd` çalıştırın. Sadece tek sunucu için `START_LIGHT.cmd` kullanın. İlk kurulum internet ve Python 3.12 gerektirebilir.
- Gemini için önceki 10 denemelik izin tamamen kullanılmıştır. Bu aktarım yeni bir çağrı bütçesi değildir. `agentforge/gemini_budget_checkpoint.json` bu bilgiyi taşır. Yeni çağrı yapılmamıştır.
- `-EnableLLM` kullanmak için yerel model sunucusu veya uygun şekilde yetkilendirilmiş sağlayıcı gerekir. İndirilen GGUF dosyaları ve model sunucusu ZIP'te yoktur. Normal FAST/LIGHT kullanımında gerekli değildir.
- API anahtarları, ham hata günlükleri, sanal ortamlar ve model dosyaları GitHub'a eklenmemelidir. Önceki paylaşılmış API anahtarını Google AI Studio'dan iptal edip yenilemek önerilir.
- Docker, Kubernetes ve RabbitMQ canlı dağıtımı henüz doğrulanmamıştır. 8 GB RAM üzerinde tüm servisleri aynı anda açmayın. GitHub CI üzerinde ayrı işler kullanın.
