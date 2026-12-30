# Kick Bot

Kick canlı yayın sohbeti için genel amaçlı bottur. Kişiye özel komut veya nick ayrıcalığı yoktur.

## Kullanıcıların yapması gerekenler

Bot çalışmadan önce **kendi Kick bilgilerinizi** girmeniz gerekir.

1. Python 3.10 veya üstünü kurun.
2. Bu klasörde `kurulum.bat` dosyasını çalıştırın  
   veya şu komutu kullanın:
   ```bash
   pip install -r requirements.txt
   ```
3. `.env.example` dosyasını kopyalayıp adını `.env` yapın.
4. `.env` içindeki boş alanları doldurun:

| Alan | Zorunlu mu? | Ne yazılacak? |
| --- | --- | --- |
| `KICK_CHANNEL` | Evet | Kick kanal adınız. `kick.com/kanaladi` ise `kanaladi` yazın. |
| `KICK_BEARER_TOKEN` | Evet | Botun chat'e yazacağı Kick hesabının token'ı. |
| `KICK_CHATROOM_ID` | Hayır | Boş bırakılabilir. Bot kanal adından kendisi bulur. |
| `BOT_USERNAME` | Hayır | Bot hesabının kullanıcı adı. Doldurulursa bot kendi mesajına cevap vermez. |
| `GROQ_API_KEY` | Hayır | `!ai` için. Boşsa OpenAI denenir. |
| `OPENAI_API_KEY` | Hayır | `!ai` için yedek. İkisi de boşsa `!ai` kapalıdır. |

5. `botu_baslat.bat` dosyasına çift tıklayın  
   veya:
   ```bash
   python bot.py
   ```

`.env` dosyasını GitHub'a yüklemeyin. Token kişisel bilgidir.

## Kick token nasıl alınır?

1. Bot olarak kullanacağınız Kick hesabıyla [kick.com](https://kick.com) adresine giriş yapın.
2. Tarayıcıda `F12` ile geliştirici araçlarını açın.
3. **Application / Uygulama** sekmesine gelin.
4. **Cookies** altında `https://kick.com` seçin.
5. `session_token` değerini kopyalayın.
6. Bu değeri `.env` içindeki `KICK_BEARER_TOKEN=` satırının sağına yapıştırın.

`KICK_CHANNEL` için botun yazacağı kanalın adını kullanın.

## Komutlar

- `!slash` — rastgele skor
- `!şeref` — şeref yüzdesi
- `!rkomutlar` — komut listesi
- `!zorba` — zorba yüzdesi
- `!ai <soru>` — yapay zekâya soru
- `!rslots` veya `!rslots 20` — slot
- `!vs <kişi1> <kişi2>` — kapışma
- `!iltifat` veya `!iltifat <isim>` — iltifat
- `!bahane` — rastgele bahane
- `!arccustom` — Arc Raiders önerisi
- `!arccustom silah` — sadece silah
- `!arccustom map` — sadece map
- `sa` / `selam` — karşılama

Aynı kullanıcı aynı komutu 30 saniyede bir kullanabilir.

## Sık çıkan hatalar

- **Eksik Kick bilgisi:** `.env` içinde `KICK_CHANNEL` veya `KICK_BEARER_TOKEN` boştur.
- **Kanal bulunamadı:** `KICK_CHANNEL` yanlış yazılmıştır.
- **Mesaj gönderilemedi:** token geçersiz veya süresi dolmuştur. Yeni token alın.
- **Python bulunamadı:** Python kurulu değildir veya PATH'e eklenmemiştir.
