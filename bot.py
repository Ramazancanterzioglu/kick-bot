"""
Kick.com Canlı Yayın Chatbot
-----------------------------
Mesaj okuma  → Kick'in Centrifugo tabanlı WebSocket'i
Mesaj yazma  → Kick REST API (Bearer token ile)

Kurulumdan önce .env dosyasını doldurun.
KICK_CHANNEL ve KICK_BEARER_TOKEN zorunludur.
"""

import asyncio
import json
import random
import time
import logging
import os
import uuid
from collections import defaultdict
from dotenv import load_dotenv

try:
    import websockets
    import aiohttp
except ImportError:
    raise SystemExit("Lütfen önce 'pip install -r requirements.txt' komutunu çalıştırın.")

# OpenAI opsiyonel
try:
    from openai import AsyncOpenAI
    OPENAI_AVAILABLE = True
except ImportError:
    OPENAI_AVAILABLE = False


# ──────────────────────────────────────────────
# Yapılandırma (.env dosyasından okunur)
# ──────────────────────────────────────────────
load_dotenv()

KICK_CHANNEL      = os.getenv("KICK_CHANNEL", "").strip()
KICK_BEARER_TOKEN = os.getenv("KICK_BEARER_TOKEN", "").strip()
KICK_CHATROOM_ID  = os.getenv("KICK_CHATROOM_ID", "").strip()
OPENAI_API_KEY    = os.getenv("OPENAI_API_KEY", "").strip()
GROQ_API_KEY      = os.getenv("GROQ_API_KEY", "").strip()
BOT_USERNAME      = os.getenv("BOT_USERNAME", "").strip().lower()

# Kick sohbeti Centrifugo üzerinden gelir
KICK_REALTIME_ORIGIN = "https://kick.com"

KICK_API_BASE   = "https://kick.com/api/v2"
COOLDOWN_SANIYE = 30
DELAY_MIN       = 1.0
DELAY_MAX       = 3.0

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)

cooldown_tablosu: dict[str, dict[str, float]] = defaultdict(dict)
VARSAYILAN_BET = 50


def cooldown_aktif_mi(kullanici: str, komut: str) -> bool:
    son_zaman = cooldown_tablosu[kullanici].get(komut, 0.0)
    return (time.monotonic() - son_zaman) < COOLDOWN_SANIYE


def cooldown_baslat(kullanici: str, komut: str) -> None:
    cooldown_tablosu[kullanici][komut] = time.monotonic()


def turkce_kucult(metin: str) -> str:
    """Türkçe I/İ kurallarına göre metni küçük harfe çevirir."""
    return metin.replace("İ", "i").replace("I", "ı").lower()


def _ortak_basliklar() -> dict:
    return {
        "Accept": "application/json",
        "Content-Type": "application/json",
        "Authorization": f"Bearer {KICK_BEARER_TOKEN}",
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/124.0.0.0 Safari/537.36"
        ),
    }


async def kanal_bilgisi_al(session: aiohttp.ClientSession) -> dict:
    url = f"{KICK_API_BASE}/channels/{KICK_CHANNEL}"
    async with session.get(url, headers=_ortak_basliklar()) as yanit:
        if yanit.status != 200:
            raise RuntimeError(
                f"Kanal bulunamadı ({yanit.status}). "
                f"KICK_CHANNEL değerini kontrol edin: '{KICK_CHANNEL}'"
            )
        veri = await yanit.json()
        chatroom_id = veri["chatroom"]["id"]
        logger.info(f"Kanal bulundu → {veri['user']['username']} | chatroom_id: {chatroom_id}")
        return {"chatroom_id": chatroom_id, "kanal_adi": veri["user"]["username"]}


async def mesaj_gonder(session: aiohttp.ClientSession, chatroom_id: int, metin: str) -> None:
    url = f"{KICK_API_BASE}/messages/send/{chatroom_id}"
    metin = turkce_kucult(metin)
    govde = {"content": metin, "type": "message"}

    await asyncio.sleep(random.uniform(DELAY_MIN, DELAY_MAX))
    async with session.post(url, headers=_ortak_basliklar(), json=govde) as yanit:
        if yanit.status in (200, 201):
            logger.info(f"[GÖNDERİLDİ] {metin}")
        else:
            hata_metni = await yanit.text()
            logger.error(f"Mesaj gönderilemedi ({yanit.status}): {hata_metni}")


async def ai_yanit_al(soru: str) -> str | None:
    if not OPENAI_AVAILABLE or not OPENAI_API_KEY:
        return None
    try:
        client = AsyncOpenAI(api_key=OPENAI_API_KEY)
        yanit = await client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Sen bir Kick.com yayın botusun. "
                        "Türkçe, kısa ve samimi cevaplar ver. "
                        "Maksimum 2 cümle kullan. "
                        "Cevaplarını tamamen küçük harfle yaz."
                    ),
                },
                {"role": "user", "content": soru},
            ],
            max_tokens=120,
        )
        return yanit.choices[0].message.content.strip()
    except Exception as hata:
        logger.error(f"OpenAI hatası: {hata}")
        return None


async def groq_yanit_al(soru: str) -> str | None:
    if not GROQ_API_KEY:
        return None
    url = "https://api.groq.com/openai/v1/chat/completions"
    basliklar = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json",
    }
    govde = {
        "model": "llama-3.3-70b-versatile",
        "messages": [
            {
                "role": "system",
                "content": (
                    "Sen bir Kick.com yayın botusun. "
                    "Türkçe, kısa ve samimi cevaplar ver. "
                    "Maksimum 2 cümle kullan. "
                    "Cevaplarını tamamen küçük harfle yaz."
                ),
            },
            {"role": "user", "content": soru},
        ],
        "max_tokens": 120,
    }
    try:
        async with aiohttp.ClientSession() as s:
            async with s.post(url, headers=basliklar, json=govde) as yanit:
                if yanit.status != 200:
                    hata = await yanit.text()
                    logger.error(f"Groq hatası ({yanit.status}): {hata}")
                    return None
                veri = await yanit.json()
                return veri["choices"][0]["message"]["content"].strip()
    except Exception as hata:
        logger.error(f"Groq hatası: {hata}")
        return None


async def mesaji_isle(
    session: aiohttp.ClientSession,
    chatroom_id: int,
    kullanici: str,
    metin: str,
) -> None:
    """Gelen mesaja göre uygun yanıtı gönderir."""
    kucuk = metin.lower().strip()

    if kucuk == "!slash":
        if cooldown_aktif_mi(kullanici, "!slash"):
            return
        cooldown_baslat(kullanici, "!slash")

        kategoriler = [
            ("cringe",      "😬"),
            ("eğlenceli",   "😂"),
            ("zeki",        "🧠"),
            ("hype",        "🔥"),
            ("sakin",       "😌"),
            ("karizmatik",  "😎"),
            ("garip",       "👀"),
            ("pro",         "🏆"),
            ("noob",        "💀"),
            ("komik",       "🤣"),
            ("ciddi",       "😐"),
            ("enerjik",     "⚡"),
            ("uyuşuk",      "😴"),
            ("dominant",    "👑"),
            ("yaratıcı",    "🎨"),
            ("sıradan",     "🙄"),
            ("toxic",       "☠️"),
            ("masum",       "😇"),
            ("legend",      "🌟"),
            ("ortalama",    "📊"),
            ("hacker",      "💻"),
            ("şanslı",      "🍀"),
            ("sinirli",     "😤"),
            ("tatlı",       "🍬"),
        ]
        kategori, emote = random.choice(kategoriler)
        yuzde = random.randint(1, 100)
        await mesaj_gonder(
            session, chatroom_id,
            f"@{kullanici} %{yuzde} {kategori}sin {emote}"
        )

    elif kucuk == "!şeref":
        if cooldown_aktif_mi(kullanici, "!şeref"):
            return
        cooldown_baslat(kullanici, "!şeref")

        yuzde = random.randint(1, 100)
        if yuzde >= 90:
            yorum = "gerçek bir şeref abidesisin! seni örnek alıyorum 🏅"
        elif yuzde >= 75:
            yorum = "oldukça şerefli birisin, aferin! 👑"
        elif yuzde >= 60:
            yorum = "şerefin fena değil, idare eder 😌"
        elif yuzde >= 45:
            yorum = "eh, ortalama şeref seviyesi... ne iyi ne kötü 😐"
        elif yuzde >= 30:
            yorum = "şerefin biraz düşük, kendini topla! 😬"
        elif yuzde >= 15:
            yorum = "şeref? pek öyle görünmüyor... 💀"
        else:
            yorum = "şerefsiz mod açık! tövbe tövbe 😤"

        await mesaj_gonder(
            session, chatroom_id,
            f"@{kullanici} şeref sayacı → %{yuzde} | {yorum}"
        )

    elif kucuk == "!rkomutlar":
        if cooldown_aktif_mi(kullanici, "!rkomutlar"):
            return
        cooldown_baslat(kullanici, "!rkomutlar")
        await mesaj_gonder(
            session, chatroom_id,
            f"@{kullanici} komutlar: !slash | !şeref | !rkomutlar | !zorba | !ai <soru> | !rslots [bahis] | !vs <kişi1> <kişi2> | !iltifat [isim] | !bahane | !arccustom | !arccustom silah | !arccustom map"
        )

    elif kucuk == "!zorba":
        if cooldown_aktif_mi(kullanici, "!zorba"):
            return
        cooldown_baslat(kullanici, "!zorba")
        zorba_yuzde = random.randint(1, 100)
        await mesaj_gonder(
            session, chatroom_id,
            f"@{kullanici} zorba sayacı → %{zorba_yuzde} zorbasın 😈"
        )

    elif kucuk.startswith("!ai "):
        ai_aktif = GROQ_API_KEY or (OPENAI_AVAILABLE and OPENAI_API_KEY)
        if not ai_aktif:
            await mesaj_gonder(session, chatroom_id, f"@{kullanici} ai özelliği şu an kapalı.")
            return
        if cooldown_aktif_mi(kullanici, "!ai"):
            return
        cooldown_baslat(kullanici, "!ai")
        soru = metin[4:].strip()
        yanit = await groq_yanit_al(soru) or await ai_yanit_al(soru)
        if yanit:
            await mesaj_gonder(session, chatroom_id, f"@{kullanici} {yanit}")

    elif kucuk == "!rslots" or kucuk.startswith("!rslots "):
        if cooldown_aktif_mi(kullanici, "!rslots"):
            return
        cooldown_baslat(kullanici, "!rslots")

        parcalar = kucuk.split()
        if len(parcalar) >= 2:
            try:
                bahis = int(parcalar[1])
                if bahis <= 0:
                    await mesaj_gonder(session, chatroom_id,
                        f"@{kullanici} bahis 0'dan büyük olmalı!")
                    return
            except ValueError:
                await mesaj_gonder(session, chatroom_id,
                    f"@{kullanici} geçersiz bahis! örnek: !rslots 20")
                return
        else:
            bahis = VARSAYILAN_BET

        semboller  = ["🍒", "🍋", "🍉", "⭐", "💎", "🔔", "🍀", "7️⃣"]
        agirliklar = [20,   20,   15,   15,   5,    15,   8,    2  ]
        makaralar  = random.choices(semboller, weights=agirliklar, k=3)
        sonuc      = " | ".join(makaralar)

        if makaralar[0] == makaralar[1] == makaralar[2]:
            sembol = makaralar[0]
            if sembol == "7️⃣":
                carpan, etiket = 10, "jackpot! 🎉🎊 büyük ikramiye!"
            elif sembol == "💎":
                carpan, etiket = 5, "süper kazanç! 💎"
            else:
                carpan, etiket = 3, "kazandın! 🎊 üçlü kombinasyon!"
            kazanc = bahis * carpan
            mesaj = f"@{kullanici} 🎰 [ {sonuc} ] {etiket} +{kazanc} 🪙"
        elif makaralar[0] == makaralar[1] or makaralar[1] == makaralar[2] or makaralar[0] == makaralar[2]:
            mesaj = f"@{kullanici} 🎰 [ {sonuc} ] yaklaştın! ikili eşleşme, bahsin iade! 😅"
        else:
            mesaj = f"@{kullanici} 🎰 [ {sonuc} ] kaybettin! 💸 -{bahis} 🪙"

        await mesaj_gonder(session, chatroom_id, mesaj)

    elif kucuk.startswith("!vs "):
        if cooldown_aktif_mi(kullanici, "!vs"):
            return
        cooldown_baslat(kullanici, "!vs")

        parcalar = metin.strip().split()
        if len(parcalar) < 3:
            await mesaj_gonder(session, chatroom_id,
                f"@{kullanici} kullanım: !vs <kişi1> <kişi2>")
            return

        kisi1 = parcalar[1].lstrip("@")
        kisi2 = parcalar[2].lstrip("@")

        if kisi1.lower() == kisi2.lower():
            await mesaj_gonder(session, chatroom_id,
                f"@{kullanici} aynı kişiyi iki kez yazdın, bu kapışma olmaz 😅")
            return

        etiketler = [
            "skill 💀", "güç ⚡", "zeka 🧠", "karizm 😎",
            "luck 🍀", "hype 🔥", "cringe 😬", "vibe ✨",
        ]
        etiket = random.choice(etiketler)

        skill1 = random.randint(1, 99)
        skill2 = random.randint(1, 99)
        while skill1 == skill2:
            skill2 = random.randint(1, 99)
        if skill1 > skill2:
            kazanan, kazanan_puan = kisi1, skill1
            kaybeden, kaybeden_puan = kisi2, skill2
        else:
            kazanan, kazanan_puan = kisi2, skill2
            kaybeden, kaybeden_puan = kisi1, skill1

        await mesaj_gonder(session, chatroom_id,
            f"⚔️ {kisi1} vs {kisi2} → kazanan: {kazanan} (%{kazanan_puan} {etiket})")

    elif kucuk == "!iltifat" or kucuk.startswith("!iltifat "):
        if cooldown_aktif_mi(kullanici, "!iltifat"):
            return
        cooldown_baslat(kullanici, "!iltifat")

        parcalar = metin.strip().split()
        hedef = parcalar[1].lstrip("@") if len(parcalar) >= 2 else kullanici

        iltifatlar = [
            "gülüşün odayı aydınlatıyor, bugün de harikasın! ✨",
            "seninle aynı chatte olmak büyük ayrıcalık! 👑",
            "zekân ve espri anlayışın kombinasyonu efsane! 🧠🔥",
            "sen olmasan bu yayın yarı yarıya sıkıcı olurdu! 🎉",
            "enerjin ekrana bile yansıyor, süpersin! ⚡",
            "seni tanıyan insanlar ne kadar şanslı! 🍀",
            "kişiliğin kadar güzel bir insan nadiren görülür! 💎",
            "bu chat'in en değerli üyesisin, şüphe yok! 🏆",
            "sadece var olmanla burayı daha iyi bir yer yapıyorsun! 🌟",
            "zevkin ve tarzın gerçekten çok farklı, takdir ediyorum! 😎",
            "güldüğünde herkesin yüzü gülüyor, biliyor musun? 😄",
            "sen bir chat efsanesisin, tarih yazıyorsun! 📜",
            "her yazdığın mesaj bu yayını daha anlamlı yapıyor! 💬",
            "seni burada görmek her zaman keyif veriyor! 🎊",
            "düşünce şeklin ve bakış açın çok etkileyici! 🎯",
            "sen konuşunca herkes susuyor, çünkü değer taşıyor! 🎤",
            "bir odaya girdiğinde enerji değişiyor, farkında mısın? ☀️",
            "neşen bulaşıcı, chatte herkese geçiyor! 😁",
            "sen gelince chatin seviyesi direkt +10 artıyor! 🎮",
            "karizman mesajlardan bile anlaşılıyor! 🕶️",
            "ortamın mvp'si sensin, tartışmaya kapalı! 🏅",
            "senin enerjin herkesi yukarı çekiyor! 📈",
            "seninle sohbet etmek bağımlılık yapar! 🔥",
            "sen chatin gizli kahramanı değil, direkt kahramanısın! 🦸",
            "senin yazdıkların hep nokta atışı! 🎯",
            "chat sen yazınca spoiler yemiş dizi gibi merak uyandırıyor! 🍿",
            "senin mesajın düşünce moderatörler bile gülümsüyor! 🛡️😄",
            "bu yayının gizli boss'u sensin, kimse fark etmeden taşıyorsun! 🕹️",
            "sen gelince chat fps drop yemiyor, tam tersine akıyor! 🖥️",
            "senin vibe'ın premium, reklam arası bile sıkıcı gelmiyor! 📺",
            "bir cümlen var ya, editörler kesemez o kadar net! ✂️🔥",
            "sen yazınca chat 'bunu kaydedin' diyor resmen! 💾",
            "enerjin 4k, geri kalan her şey 144p kalıyor! 📸",
            "senin esprin gecikmeli gelmiyor, direkt headshot! 🎯",
            "chat seni görünce otomatik hype train başlıyor! 🚂",
            "sen bu ortamın easter egg'isin, bulan kazanıyor! 🥚✨",
            "senin yorumun olmasa klip bile eksik kalırdı! 🎬",
            "sen konuşunca chat spoiler gibi değil, final sahnesi gibi! 🎞️",
            "senin tarzın patch notu gibi: herkes okuyor, herkes konuşuyor! 📝",
            "sen gelince yayın 'az sonra' değil, 'şimdi' oluyor! ⏱️",
            "senin enerjin şarj aleti gibi, herkesi dolduruyor! 🔌⚡",
            "chat seninle ranked atıyor, sensiz unranked kalıyor! 🏅",
            "senin mesajların bildirim değil, etkinlik gibi düşüyor! 🔔",
            "sen bu chatin plot twist'isin, herkes seni bekliyor! 😮",
            "sen yazınca ortam loot gibi parlıyor! 💠",
            "senin vibe'ın ban yemez, çünkü fazla iyi! 😇",
            "sen gelince bot bile 'bugün formdasın' diyor! 🤖",
            "senin kahkahan chat'e altyazı gibi yayılıyor! 😂",
            "sen bu yayının soundtrack'isin, sen yokken sessiz kalıyor! 🎧",
            "senin yorumun kısa ama etkisi boss fight gibi! 🐉",
            "sen chat'e girince herkes 'işte bu' diyor! 🙌",
            "senin enerjin lag bilmiyor, hep akıcı! 📶",
            "sen bu ortamın kritik vuruşusun! 💥",
            "sen yazınca yayıncının bile morali +50 oluyor! 📈",
            "senin gibi biri chat'e düşünce algoritma bile şaşırıyor! 🤯",
        ]
        iltifat = random.choice(iltifatlar)
        await mesaj_gonder(session, chatroom_id, f"{hedef}, {iltifat}")

    elif kucuk == "!bahane":
        if cooldown_aktif_mi(kullanici, "!bahane"):
            return
        cooldown_baslat(kullanici, "!bahane")

        bahaneler = [
            "netim koptu.",
            "klavye takıldı.",
            "mouse bozuldu.",
            "güncelleme girdi.",
            "sistem dondu.",
            "elektrik gitti.",
            "mikrofon çalışmadı.",
            "bildirim gelmedi.",
            "oyun çöktü.",
            "fps düştü.",
        ]
        bahane = random.choice(bahaneler)
        await mesaj_gonder(session, chatroom_id, f"@{kullanici} bahane: {bahane}")

    elif (
        kucuk == "!arccustom"
        or kucuk.startswith("!arccustom ")
        or kucuk.startswith("!arccsutom ")
    ):
        if cooldown_aktif_mi(kullanici, "!arccustom"):
            return
        cooldown_baslat(kullanici, "!arccustom")

        arc_silahlar = ["canto", "vaşak", "bora", "avcı", "bettina"]
        arc_mapler = ["gömülü şehir", "baraj", "uzaylimanı", "mavi kapı", "riven tides"]

        parcalar = kucuk.split()
        alt_komut = parcalar[1] if len(parcalar) > 1 else ""

        if alt_komut == "silah":
            silah = random.choice(arc_silahlar)
            await mesaj_gonder(
                session, chatroom_id,
                f"@{kullanici} arc raiders silah öneri -> {silah}"
            )
        elif alt_komut == "map":
            map_adi = random.choice(arc_mapler)
            await mesaj_gonder(
                session, chatroom_id,
                f"@{kullanici} arc raiders map öneri -> {map_adi}"
            )
        elif alt_komut == "":
            silah = random.choice(arc_silahlar)
            map_adi = random.choice(arc_mapler)
            await mesaj_gonder(
                session, chatroom_id,
                f"@{kullanici} arc raiders öneri -> silah: {silah} | map: {map_adi}"
            )
        else:
            await mesaj_gonder(
                session, chatroom_id,
                f"@{kullanici} kullanım: !arccustom | !arccustom silah | !arccustom map"
            )

    elif kucuk == "sa" or kucuk.startswith("selam"):
        anahtar = "sa" if kucuk == "sa" else "selam"
        if cooldown_aktif_mi(kullanici, anahtar):
            return
        cooldown_baslat(kullanici, anahtar)
        await mesaj_gonder(session, chatroom_id, f"aleykümselam, hoş geldin @{kullanici}! 👋")


def _kick_realtime_basliklar() -> dict:
    return {
        "Accept": "application/json",
        "Content-Type": "application/json",
        "Origin": KICK_REALTIME_ORIGIN,
        "Referer": "https://kick.com/",
        "User-Agent": "Mozilla/5.0",
    }


async def _centrifugo_token_al(session: aiohttp.ClientSession, client_id: str) -> str:
    async with session.post(
        "https://web.kick.com/api/v1/realtime/auth/connection",
        json={"client_id": client_id},
        headers=_kick_realtime_basliklar(),
    ) as yanit:
        if yanit.status != 200:
            raise RuntimeError(f"Kick realtime token alınamadı ({yanit.status})")
        veri = await yanit.json()
    token = (veri.get("data") or {}).get("token")
    if not token:
        raise RuntimeError("Kick realtime token boş geldi")
    return token


async def _centrifugo_baglanti_bilgisi(session: aiohttp.ClientSession) -> tuple[str, str, str]:
    client_id = str(uuid.uuid4())
    govde = {
        "client": {"id": client_id, "type": "web"},
        "capabilities": {
            "accepted_providers": [{"provider": "pusher"}, {"provider": "centrifugo"}]
        },
    }
    async with session.post(
        "https://web.kick.com/api/v1/realtime/connection",
        json=govde,
        headers=_kick_realtime_basliklar(),
    ) as yanit:
        if yanit.status != 200:
            raise RuntimeError(f"Kick realtime bağlantı bilgisi alınamadı ({yanit.status})")
        veri = await yanit.json()

    url = None
    for baglanti in (veri.get("data") or {}).get("connections") or []:
        if baglanti.get("provider") == "centrifugo":
            url = (baglanti.get("credentials") or {}).get("url")
            break
    if not url:
        raise RuntimeError("Kick Centrifugo adresi dönmedi")

    token = await _centrifugo_token_al(session, client_id)
    return url, token, client_id


def _cerezleri_ayikla(ham) -> list:
    if isinstance(ham, bytes):
        ham = ham.decode("utf-8", errors="replace")
    parcalar = []
    for satir in str(ham).splitlines():
        satir = satir.strip()
        if satir:
            parcalar.append(json.loads(satir))
    return parcalar


async def _token_yenile(
    session: aiohttp.ClientSession,
    ws,
    client_id: str,
) -> None:
    komut_id = 1000
    while True:
        await asyncio.sleep(40 * 60)
        token = await _centrifugo_token_al(session, client_id)
        komut_id += 1
        await ws.send(json.dumps({"id": komut_id, "refresh": {"token": token}}))
        logger.debug("Kick realtime token yenilendi")


async def sohbet_dinle(session: aiohttp.ClientSession, chatroom_id: int) -> None:
    kanal_adi = f"chatrooms.{chatroom_id}.v2"
    url, token, client_id = await _centrifugo_baglanti_bilgisi(session)
    logger.info(f"Kick sohbet bağlantısı kuruluyor... (kanal: {kanal_adi})")

    async with websockets.connect(
        url,
        additional_headers={
            "Origin": KICK_REALTIME_ORIGIN,
            "User-Agent": "Mozilla/5.0",
        },
        ping_interval=None,
    ) as ws:
        await ws.send(json.dumps({"id": 1, "connect": {"token": token, "name": "js"}}))
        yenileme = asyncio.create_task(_token_yenile(session, ws, client_id))
        try:
            async for ham in ws:
                if ham in ("{}", b"{}"):
                    await ws.send("{}")
                    continue

                for olay in _cerezleri_ayikla(ham):
                    if olay == {}:
                        await ws.send("{}")
                        continue

                    if olay.get("id") == 1 and "connect" in olay:
                        await ws.send(json.dumps({
                            "id": 2,
                            "subscribe": {"channel": kanal_adi},
                        }))
                        logger.info("Sohbete abone olunuyor...")
                        continue

                    if olay.get("id") == 2 and "subscribe" in olay:
                        logger.info("Abonelik onaylandı ✓ Mesajlar bekleniyor...\n")
                        continue

                    if "error" in olay:
                        raise RuntimeError(f"Kick sohbet hatası: {olay['error']}")

                    push = olay.get("push") or {}
                    pub = push.get("pub") or {}
                    veri = pub.get("data")
                    if isinstance(veri, str):
                        try:
                            veri = json.loads(veri)
                        except json.JSONDecodeError:
                            continue
                    if not isinstance(veri, dict):
                        continue

                    event_adi = veri.get("event", "")
                    if event_adi != "App\\Events\\ChatMessageEvent":
                        continue

                    try:
                        icerik = veri.get("data")
                        if isinstance(icerik, str):
                            icerik = json.loads(icerik)
                        kullanici = icerik["sender"]["username"]
                        metin = icerik["content"]

                        logger.info(f"[{kullanici}]: {metin}")

                        if BOT_USERNAME and kullanici.lower() == BOT_USERNAME:
                            continue

                        asyncio.create_task(
                            mesaji_isle(session, chatroom_id, kullanici, metin)
                        )
                    except (KeyError, json.JSONDecodeError, TypeError) as hata:
                        logger.warning(f"Mesaj ayrıştırma hatası: {hata} | Ham: {ham}")
        finally:
            yenileme.cancel()


def _yapilandirma_kontrol() -> None:
    eksik = []
    if not KICK_CHANNEL:
        eksik.append("KICK_CHANNEL")
    if not KICK_BEARER_TOKEN:
        eksik.append("KICK_BEARER_TOKEN")

    if eksik:
        raise SystemExit(
            "Eksik Kick bilgisi: "
            + ", ".join(eksik)
            + "\n\n"
            "1) .env.example dosyasını kopyalayıp adını .env yapın\n"
            "2) KICK_CHANNEL alanına Kick kanal adınızı yazın  (örnek: kick.com/kanaladi → kanaladi)\n"
            "3) KICK_BEARER_TOKEN alanına Kick hesabınızın token'ını yazın\n"
            "4) İsterseniz BOT_USERNAME alanına bot hesabının kullanıcı adını yazın\n"
            "5) Botu tekrar çalıştırın"
        )


async def main() -> None:
    _yapilandirma_kontrol()

    bekleme = 5

    async with aiohttp.ClientSession() as session:
        if KICK_CHATROOM_ID:
            chatroom_id = int(KICK_CHATROOM_ID)
            logger.info(f"Chatroom ID .env'den alındı: {chatroom_id}")
        else:
            bilgi = await kanal_bilgisi_al(session)
            chatroom_id = bilgi["chatroom_id"]

        while True:
            try:
                await sohbet_dinle(session, chatroom_id)
            except websockets.exceptions.ConnectionClosed as hata:
                logger.warning(f"WebSocket bağlantısı kesildi ({hata}). {bekleme}s sonra tekrar...")
                await asyncio.sleep(bekleme)
                bekleme = min(bekleme * 2, 60)
            except Exception as hata:
                logger.error(f"Beklenmeyen hata: {hata}. {bekleme}s sonra tekrar...")
                await asyncio.sleep(bekleme)
                bekleme = min(bekleme * 2, 60)
            else:
                bekleme = 5


if __name__ == "__main__":
    asyncio.run(main())
