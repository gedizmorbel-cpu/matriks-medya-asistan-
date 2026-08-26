import os
import time
import threading
import subprocess
from datetime import datetime
import requests
import re
import customtkinter as ctk
from faster_whisper import WhisperModel

# --- YENİ EKLENEN OTOMASYON KÜTÜPHANELERİ ---
import asyncio
import nest_asyncio
from playwright.async_api import async_playwright

nest_asyncio.apply() # Asenkron döngü çakışmalarını önler

# --- DİNAMİK AYARLAR VE YOLLAR ---
HOME_DIR = os.path.expanduser("~")

KAYITLAR_DIR = os.path.join(HOME_DIR, "Desktop", "kayıtlar")
KLIPLER_DIR = os.path.join(HOME_DIR, "Desktop", "klipler")
LINKLER_DOSYASI = os.path.join(HOME_DIR, "Desktop", "linkler.txt")

# Mac için standart FFmpeg yolu
FFMPEG_PATH = '/opt/homebrew/bin/ffmpeg'

# --- HİBRİT LİNK AVCISI SİSTEMİ ---
OTOMATIK_KANALLAR = {
    "Habertürk TV": "https://www.haberturk.com/canliyayin",
    "TRT Haber": "https://www.trthaber.com/canli-yayin-izle.html"
}

STATIK_KANALLAR = {
    "CNBC-e": "https://hnpsechtsc.turknet.ercdn.net/xpnvudnlsv/cnbc-e/cnbc-e.m3u8",
    "NTV": "https://dogus.daioncdn.net/ntv/ntv.m3u8?app=ntv_web",
    "Ekotürk TV": "https://cdn.ekoturk.net/hls/master.m3u8",
    "TGRT Haber": "https://canli.tgrthaber.com/tgrt.m3u8"
}

async def zorlu_kanallari_avla():
    """CNN Türk ve A Para'nın şifreli JavaScript duvarlarını Playwright ile kırar."""
    sonuclar = {}
    print("\n🕵️ Zırhlı Kanallar (CNN & A Para) için Ninja Tarayıcı başlatılıyor...")
    
    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=True, 
            args=['--autoplay-policy=no-user-gesture-required', '--mute-audio']
        )
        
        # Gerçek bir Windows bilgisayar kimliğine bürünüyoruz
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            viewport={'width': 1280, 'height': 800}
        )
        
        # --- 1. CNN TÜRK OPERASYONU ---
        page_cnn = await context.new_page()
        yakalanan_cnn = None
        
        async def cnn_yakala(req):
            nonlocal yakalanan_cnn
            if yakalanan_cnn: return
            if ".m3u8" in req.url and "duhnet" in req.url:
                yakalanan_cnn = req.url
                
        page_cnn.on("request", cnn_yakala)
        try:
            print("🌐 CNN Türk adresine giriliyor...")
            await page_cnn.goto("https://www.cnnturk.com/canli-yayin", wait_until="domcontentloaded")
            for _ in range(8):
                await page_cnn.wait_for_timeout(1000)
                if yakalanan_cnn:
                    sonuclar["CNN Türk"] = yakalanan_cnn
                    print("✅ CNN Türk şifresi havada kapıldı!")
                    break
        except Exception as e:
            print(f"❌ CNN Türk Hatası: {e}")
        finally:
            await page_cnn.close()

        # --- 2. A PARA OPERASYONU ---
        page_apara = await context.new_page()
        yakalanan_apara = None
        
        async def apara_istek_yakala(req):
            nonlocal yakalanan_apara
            if yakalanan_apara: return
            url = req.url.lower()
            
            # KİLİT NOKTA: "secure" veya "token" geçen API linklerini KESİNLİKLE yoksay!
            if ".m3u8" in url and "ad" not in url and "secure" not in url and "token" not in url:
                if "ercdn" in url or "trkvz" in url:
                    yakalanan_apara = req.url

        async def apara_cevap_yakala(res):
            nonlocal yakalanan_apara
            if yakalanan_apara: return
            try:
                if "secure" in res.url.lower() or "token" in res.url.lower():
                    text = await res.text()
                    if ".m3u8" in text:
                        eslesmeler = re.findall(r'(https?://[^\s"\'<>]+?\.m3u8[^\s"\'<>]*)', text)
                        for link in eslesmeler:
                            if "ad" not in link.lower() and ("ercdn" in link or "trkvz" in link):
                                yakalanan_apara = link.replace('\\/', '/')
                                break
            except: pass

        page_apara.on("request", apara_istek_yakala)
        page_apara.on("response", apara_cevap_yakala)
        
        try:
            print("🌐 A Para adresine giriliyor...")
            await page_apara.goto("https://www.apara.com.tr/canli-yayin", wait_until="domcontentloaded", timeout=20000)
            await page_apara.wait_for_timeout(3000)
            
            print("📜 A Para: Sayfa kaydırılıp player uyanmaya zorlanıyor...")
            await page_apara.evaluate("window.scrollTo(0, document.body.scrollHeight/2);")
            await page_apara.wait_for_timeout(1000)
            
            print("🖱️ A Para: Tüm başlatıcı butonlar tetikleniyor...")
            await page_apara.evaluate('''
                document.querySelectorAll('button, .vjs-big-play-button, [class*="play"]').forEach(b => { try { b.click(); } catch(e) {} });
                document.querySelectorAll('video').forEach(v => { try { v.play(); } catch(e) {} });
            ''')
            
            for _ in range(12):
                await page_apara.wait_for_timeout(1000)
                if yakalanan_apara:
                    # HATA BURADAYDI! replace("480p", "720p") satırı silindi. Orijinal token'lı link kullanılıyor.
                    sonuclar["A Para"] = yakalanan_apara
                    print("✅ A Para şifresi güvenli dosyadan söküldü!")
                    break
        except Exception as e:
            print(f"❌ A Para Hatası: {e}")
        finally:
            await page_apara.close()

        # --- 3. BLOOMBERG HT OPERASYONU ---
        page_bht = await context.new_page()
        yakalanan_bht = None
        
        async def bht_yakala(req):
            nonlocal yakalanan_bht
            if yakalanan_bht: return
            url = req.url.lower()
            if ".m3u8" in url and "ad" not in url:
                yakalanan_bht = req.url
                
        page_bht.on("request", bht_yakala)
        try:
            print("🌐 Bloomberg HT adresine giriliyor...")
            await page_bht.goto("https://www.bloomberght.com/tv", wait_until="domcontentloaded")
            for _ in range(8):
                await page_bht.wait_for_timeout(1000)
                if yakalanan_bht:
                    sonuclar["Bloomberg HT"] = yakalanan_bht
                    print("✅ Bloomberg HT şifresi havada kapıldı!")
                    break
        except Exception as e:
            print(f"❌ Bloomberg HT Hatası: {e}")
        finally:
            await page_bht.close()

        await browser.close()
    return sonuclar

def baslangic_linklerini_hazirla():
    """Program açılışında otomatik çekilebilen linkleri avlar, statiklerle birleştirir."""
    print("🚀 Matriks Media Assistant başlatılıyor... Canlı linkler avlanıyor, lütfen bekleyin...")
    harita = {}
    headers = {
        'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
    }
    
    # 1. Standart Otomatik Kanalları Çek (Habertürk vb.)
    for kanal, sayfa_url in OTOMATIK_KANALLAR.items():
        try:
            response = requests.get(sayfa_url, headers=headers, timeout=8)
            bulunanlar = re.findall(r'(https?://[^\s"\'<>]+?\.m3u8[^\s"\'<>]*)', response.text)
            if bulunanlar:
                harita[kanal] = list(set(bulunanlar))[0]
                print(f"✅ {kanal} güncel linki çekildi.")
            else:
                print(f"⚠️ {kanal} linki bulunamadı.")
        except Exception as e:
            print(f"❌ {kanal} avlama hatası: {e}")

    # 2. Zırhlı Kanalları Playwright ile Otomatik Avla
    try:
        zorlu_kanallar = asyncio.run(zorlu_kanallari_avla())
        harita.update(zorlu_kanallar)
    except Exception as e:
        print(f"⚠️ Zırhlı kanal avında hata: {e}")

    # 3. Statik Kanalları Ekle
    for kanal, url in STATIK_KANALLAR.items():
        harita[kanal] = url
        
    print("🎯 Tüm linkler hazır! Arayüz yükleniyor...\n")
    return harita

# GÜNCEL KANAL LİSTESİ (Dinamik olarak doldurulur)
KANAL_ISIM_URL_HARITASI = baslangic_linklerini_hazirla()

klip_kilit = threading.Lock()

# --- ARAYÜZ TEMASI ---
ctk.set_appearance_mode("Light")
ctk.set_default_color_theme("blue")

class MatriksUygulamasi(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("Matriks Medya Takip Asistanı | Direct Stream Edition")
        self.geometry("1250x830")
        self.minsize(1100, 750)
        self.configure(fg_color="#f8fafc")
        self.update_idletasks()
        
        self.calisiyor_mu = False
        self.model = None
        self.baslangic_zamani = None
        self.aktif_oturumlar = {}
        self.hedef_kelimeler = []
        
        self.stats_frame = ctk.CTkFrame(self, fg_color="#ffffff", corner_radius=14, border_width=1, border_color="#e2e8f0", height=65)
        self.stats_frame.pack(fill="x", padx=24, pady=(20, 0))
        self.stats_frame.pack_propagate(False)

        self.lbl_stat_kanal = ctk.CTkLabel(self.stats_frame, text="Aktif Kanal: 0", font=("Inter", 13, "bold"), text_color="#475569")
        self.lbl_stat_kanal.pack(side="left", padx=30)

        self.lbl_stat_klip = ctk.CTkLabel(self.stats_frame, text="Toplam Klip: 0", font=("Inter", 13, "bold"), text_color="#10b981")
        self.lbl_stat_klip.pack(side="left", padx=30)

        self.lbl_stat_sure = ctk.CTkLabel(self.stats_frame, text="Sistem Uptime: 00:00:00", font=("Inter", 13, "bold"), text_color="#3b82f6")
        self.lbl_stat_sure.pack(side="left", padx=30)

        self.tabview = ctk.CTkTabview(self, width=1200, height=700, corner_radius=12, fg_color="#ffffff", border_width=1, border_color="#e2e8f0")
        self.tabview.pack(fill="both", expand=True, padx=24, pady=16)

        self.tab_takip = self.tabview.add("   Canlı Takip & İstihbarat   ")
        self.tab_arsiv = self.tabview.add("   Klip Arşivi & Oynatıcı   ")

        self.sekme_takip_kur()
        self.sekme_arsiv_kur()

        self.klasorleri_hazirla()
        self.istatistikleri_guncelle()
        self.protocol("WM_DELETE_WINDOW", self.tamamen_kapat)

    def sekme_takip_kur(self):
        self.tab_takip.grid_columnconfigure(1, weight=1)
        self.tab_takip.grid_rowconfigure(0, weight=1)

        self.sol_frame = ctk.CTkFrame(self.tab_takip, corner_radius=12, fg_color="#f8fafc", border_width=1, border_color="#e2e8f0")
        self.sol_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 12), pady=0)

        self.lbl_baslik = ctk.CTkLabel(self.sol_frame, text="Kaynak Yönetimi", font=("Inter", 17, "bold"), text_color="#0f172a")
        self.lbl_baslik.pack(pady=(24, 4))

        self.lbl_alt_baslik = ctk.CTkLabel(self.sol_frame, text="Dinlenecek kanalları işaretleyin", font=("Inter", 12), text_color="#64748b")
        self.lbl_alt_baslik.pack(pady=(0, 12))

        self.alt_kontrol_frame = ctk.CTkFrame(self.sol_frame, fg_color="transparent")
        self.alt_kontrol_frame.pack(side="bottom", fill="x", pady=(0, 10))

        self.yeni_url_frame = ctk.CTkFrame(self.alt_kontrol_frame, fg_color="transparent")
        self.yeni_url_frame.pack(padx=20, pady=(5, 10), fill="x")
        
        self.entry_yeni_url = ctk.CTkEntry(self.yeni_url_frame, placeholder_text="M3U8 yayın linki ekle...", font=("Inter", 12), height=35, corner_radius=8, border_color="#cbd5e1")
        self.entry_yeni_url.pack(side="left", fill="x", expand=True, padx=(0, 10))
        
        self.btn_url_ekle = ctk.CTkButton(self.yeni_url_frame, text="+", font=("Inter", 18, "bold"), width=35, height=35, corner_radius=8, fg_color="#64748b", hover_color="#475569", command=self.yeni_url_ekle)
        self.btn_url_ekle.pack(side="right")

        self.lbl_kelimeler = ctk.CTkLabel(self.alt_kontrol_frame, text="Hedef Anahtar Kelimeler (Virgülle ayırın)", font=("Inter", 13, "bold"), text_color="#0f172a")
        self.lbl_kelimeler.pack(padx=20, pady=(5, 0), anchor="w")

        self.entry_kelimeler = ctk.CTkEntry(self.alt_kontrol_frame, placeholder_text="Örn: matriks, borsa, dolar", font=("Inter", 12), height=35, corner_radius=8, border_color="#cbd5e1")
        self.entry_kelimeler.pack(padx=20, pady=(5, 10), fill="x")
        self.entry_kelimeler.insert(0, "matriks, matrix, matrıks")

        self.lbl_sure = ctk.CTkLabel(self.alt_kontrol_frame, text="Klip Süresi (Saniye)", font=("Inter", 13, "bold"), text_color="#0f172a")
        self.lbl_sure.pack(padx=20, pady=(5, 0), anchor="w")

        self.entry_sure = ctk.CTkEntry(self.alt_kontrol_frame, placeholder_text="Örn: 45", font=("Inter", 12), height=35, corner_radius=8, border_color="#cbd5e1")
        self.entry_sure.pack(padx=20, pady=(5, 15), fill="x")
        self.entry_sure.insert(0, "30")

        self.btn_baslat = ctk.CTkButton(self.alt_kontrol_frame, text="Sistemi Başlat", font=("Inter", 13, "bold"), fg_color="#3b82f6", hover_color="#2563eb", text_color="#ffffff", height=46, corner_radius=12, command=self.sistemi_baslat)
        self.btn_baslat.pack(padx=20, pady=(0, 10), fill="x")

        self.btn_durdur = ctk.CTkButton(self.alt_kontrol_frame, text="Sistemi Durdur", font=("Inter", 13, "bold"), fg_color="#ef4444", hover_color="#dc2626", text_color="#ffffff", height=46, corner_radius=12, state="disabled", command=self.sistemi_durdur)
        self.btn_durdur.pack(padx=20, pady=(0, 10), fill="x")

        self.kanallar_frame = ctk.CTkScrollableFrame(self.sol_frame, corner_radius=12, fg_color="#ffffff", border_width=1, border_color="#cbd5e1")
        self.kanallar_frame.pack(padx=20, pady=5, fill="both", expand=True)

        self.linkleri_arayuze_yukle()

        self.sag_frame = ctk.CTkFrame(self.tab_takip, corner_radius=12, fg_color="#f8fafc", border_width=1, border_color="#e2e8f0")
        self.sag_frame.grid(row=0, column=1, sticky="nsew", padx=(12, 0), pady=0)

        self.header_frame = ctk.CTkFrame(self.sag_frame, fg_color="transparent")
        self.header_frame.pack(fill="x", padx=24, pady=(20, 10))

        self.lbl_log = ctk.CTkLabel(self.header_frame, text="Canlı Sistem Akışı", font=("Inter", 18, "bold"), text_color="#0f172a")
        self.lbl_log.pack(side="left")

        btn_export = ctk.CTkButton(self.header_frame, text="Raporu Kaydet", font=("Inter", 11, "bold"), fg_color="#64748b", hover_color="#475569", width=110, height=30, corner_radius=6, command=self.loglari_disa_aktar)
        btn_export.pack(side="right", padx=10)

        self.badge_status = ctk.CTkLabel(self.header_frame, text="● BEKLEMEDE", font=("Inter", 11, "bold"), text_color="#64748b", fg_color="#e2e8f0", corner_radius=8, width=130, height=28)
        self.badge_status.pack(side="right")

        self.konsol_ekrani = ctk.CTkTextbox(self.sag_frame, fg_color="#ffffff", text_color="#1e293b", border_width=1, border_color="#e2e8f0", font=("Inter", 13), corner_radius=12)
        self.konsol_ekrani.pack(fill="both", expand=True, padx=24, pady=(10, 24))

    def sekme_arsiv_kur(self):
        self.tab_arsiv.grid_columnconfigure(0, weight=1)
        self.tab_arsiv.grid_rowconfigure(1, weight=1)

        ust_bar = ctk.CTkFrame(self.tab_arsiv, fg_color="transparent")
        ust_bar.pack(fill="x", padx=20, pady=(20, 10))

        lbl_arsiv_baslik = ctk.CTkLabel(ust_bar, text="Yakalanan Hedef Klipler Arşivi", font=("Inter", 18, "bold"), text_color="#0f172a")
        lbl_arsiv_baslik.pack(side="left")

        btn_yenile = ctk.CTkButton(ust_bar, text="Listeyi Yenile", font=("Inter", 12, "bold"), fg_color="#64748b", hover_color="#475569", width=120, height=36, corner_radius=8, command=self.klipleri_listele)
        btn_yenile.pack(side="right")

        self.arsiv_scroll_frame = ctk.CTkScrollableFrame(self.tab_arsiv, fg_color="#f8fafc", corner_radius=12, border_width=1, border_color="#e2e8f0")
        self.arsiv_scroll_frame.pack(fill="both", expand=True, padx=20, pady=(0, 20))

        self.klipleri_listele()

    def klipleri_listele(self):
        for widget in self.arsiv_scroll_frame.winfo_children():
            widget.destroy()

        if not os.path.exists(KLIPLER_DIR):
            os.makedirs(KLIPLER_DIR)

        dosyalar = [f for f in os.listdir(KLIPLER_DIR) if f.endswith('.mp4')]
        dosyalar.sort(reverse=True)

        if not dosyalar:
            lbl_bos = ctk.CTkLabel(self.arsiv_scroll_frame, text="Henüz yakalanmış bir klip bulunmuyor.", font=("Inter", 13), text_color="#94a3b8")
            lbl_bos.pack(pady=40)
            return

        for dosya in dosyalar:
            tam_yol = os.path.join(KLIPLER_DIR, dosya)
            kart = ctk.CTkFrame(self.arsiv_scroll_frame, fg_color="#ffffff", corner_radius=10, border_width=1, border_color="#e2e8f0", height=60)
            kart.pack(fill="x", padx=10, pady=6)
            kart.pack_propagate(False)

            lbl_isim = ctk.CTkLabel(kart, text=dosya, font=("Inter", 13, "bold"), text_color="#1e293b")
            lbl_isim.pack(side="left", padx=20)

            btn_oynat = ctk.CTkButton(kart, text="Klibi Aç", font=("Inter", 12, "bold"), fg_color="#10b981", hover_color="#059669", width=100, height=32, corner_radius=6, command=lambda y=tam_yol: self.klip_ac(y))
            btn_oynat.pack(side="right", padx=20)

    def klip_ac(self, dosya_yolu):
        try:
            subprocess.run(['open', dosya_yolu])
            self.log_yaz(f"📂 Klip oynatıcıda açıldı: {os.path.basename(dosya_yolu)}")
        except Exception as e:
            self.log_yaz(f"❌ Klip açılamadı: {e}")

    def istatistikleri_guncelle(self):
        try:
            secili_sayisi = sum(1 for var in getattr(self, 'checkbox_vars', {}).values() if var.get())
            self.lbl_stat_kanal.configure(text=f"Aktif Kanal: {secili_sayisi}")

            if os.path.exists(KLIPLER_DIR):
                klipler = [f for f in os.listdir(KLIPLER_DIR) if f.endswith('.mp4')]
                self.lbl_stat_klip.configure(text=f"Toplam Klip: {len(klipler)}")

            if self.calisiyor_mu and self.baslangic_zamani:
                gecen_saniye = int(time.time() - self.baslangic_zamani)
                saat = gecen_saniye // 3600
                dakika = (gecen_saniye % 3600) // 60
                saniye = gecen_saniye % 60
                self.lbl_stat_sure.configure(text=f"Uptime: {saat:02d}:{dakika:02d}:{saniye:02d}")
            else:
                self.lbl_stat_sure.configure(text="Uptime: 00:00:00")
        except Exception:
            pass
        self.after(1000, self.istatistikleri_guncelle)

    def loglari_disa_aktar(self):
        try:
            log_metni = self.konsol_ekrani.get("1.0", "end")
            dosya_yolu = f"{HOME_DIR}/Desktop/matriks_rapor_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
            with open(dosya_yolu, 'w', encoding='utf-8') as f:
                f.write(log_metni)
            self.log_yaz(f"📄 Rapor masaüstüne kaydedildi.")
        except Exception as e:
            self.log_yaz(f"❌ Rapor kaydedilemedi: {e}")

    def checkbox_ekle(self, metin, is_active=False):
        var = ctk.BooleanVar(value=is_active)
        cb = ctk.CTkCheckBox(
            self.kanallar_frame, text=metin, variable=var, 
            font=("Inter", 13, "bold"), text_color="#334155", 
            fg_color="#3b82f6", hover_color="#2563eb",
            command=self.linkleri_dosyaya_kaydet
        )
        cb.pack(anchor="w", padx=10, pady=8)
        self.checkbox_vars[metin] = var

    def linkleri_arayuze_yukle(self):
        for widget in self.kanallar_frame.winfo_children():
            widget.destroy()
        
        self.checkbox_vars = {}
        kayitli_ogeler = self.linkleri_oku()

        for isim, url in KANAL_ISIM_URL_HARITASI.items():
            is_active = (isim in kayitli_ogeler)
            self.checkbox_ekle(isim, is_active)
            
        for oge in kayitli_ogeler:
            if oge.startswith("http") and oge not in KANAL_ISIM_URL_HARITASI.values():
                isim = f"Özel Kanal ({oge[-8:]})"
                KANAL_ISIM_URL_HARITASI[isim] = oge
                if isim not in self.checkbox_vars:
                    self.checkbox_ekle(isim, True)

    def yeni_url_ekle(self):
        yeni_url = self.entry_yeni_url.get().strip()
        if not yeni_url:
            return
            
        self.entry_yeni_url.delete(0, "end")
        isim = f"Özel Kanal ({yeni_url[-8:]})"
        KANAL_ISIM_URL_HARITASI[isim] = yeni_url
        if isim not in self.checkbox_vars:
            self.checkbox_ekle(isim, True)

    def linkleri_dosyaya_kaydet(self):
        secili_ogeler = []
        for metin, var in getattr(self, 'checkbox_vars', {}).items():
            if var.get():
                if "Özel Kanal" in metin:
                    secili_ogeler.append(KANAL_ISIM_URL_HARITASI.get(metin, metin))
                else:
                    secili_ogeler.append(metin)
                
        with open(LINKLER_DOSYASI, 'w', encoding='utf-8') as f:
            f.write("# Takip edilecek kanallar\n" + "\n".join(secili_ogeler))

    def linkleri_oku(self):
        if not os.path.exists(LINKLER_DOSYASI):
            return []
        with open(LINKLER_DOSYASI, 'r', encoding='utf-8') as f:
            satirlar = f.readlines()
        gercek_ogeler = []
        for satir in satirlar:
            satir = satir.strip()
            if satir and not satir.startswith('#'):
                gercek_ogeler.append(satir)
        return gercek_ogeler

    def log_yaz(self, mesaj):
        gizlenecekler = ["Kayıt akışı işleniyor", "Akış tazeleniyor"]
        if any(g in mesaj for g in gizlenecekler) or len(mesaj) > 150:
            return
        try:
            self.konsol_ekrani.insert("end", mesaj + "\n")
            self.konsol_ekrani.see("end")
        except Exception:
            pass

    def klasorleri_hazirla(self):
        for yol in [KAYITLAR_DIR, KLIPLER_DIR]:
            if not os.path.exists(yol):
                os.makedirs(yol)

    def url_den_kanal_ismine(self, url):
        url_temiz = url.strip()
        for isim, kaynak_url in KANAL_ISIM_URL_HARITASI.items():
            if kaynak_url in url_temiz or url_temiz in kaynak_url:
                return isim
        return "Canlı Kanal"

    def indirici_ve_takip_yoneticisi(self, stream_url):
        if not self.calisiyor_mu: return 

        kanal_ismi = self.url_den_kanal_ismine(stream_url)
        self.log_yaz(f"✅ {kanal_ismi} yayınına doğrudan kilitlenildi. Segmentasyon başlıyor...")

        while self.calisiyor_mu:
            try:
                # 1. ÇÖZÜM: Dosya çakışmasını önlemek için isme 'Kanal Adını' ekledik
                guvenli_isim = "".join([c if c.isalnum() else "_" for c in kanal_ismi])
                oturum_id = f"{guvenli_isim}_{datetime.now().strftime('%H%M%S')}"
                
                self.aktif_oturumlar[oturum_id] = {"isim": kanal_ismi, "url": stream_url}

                hedef_host = stream_url.split('/')[2] if '//' in stream_url else stream_url
                gercek_referer = f"https://{hedef_host}/"
                ekstra_basliklar = ""
                
                # Zırhlı Kanallar İçin Özel Kimlik Kanıtlama
                if kanal_ismi == "A Para":
                    gercek_referer = "https://www.apara.com.tr/canli-yayin"
                    ekstra_basliklar = "Origin: https://www.apara.com.tr\r\n"
                elif kanal_ismi == "CNN Türk":
                    gercek_referer = "https://www.cnnturk.com/"
                elif kanal_ismi == "TRT Haber":
                    gercek_referer = "https://www.trthaber.com/"

                # --- KÖKTEN ÇÖZÜM: MASTER PLAYLIST & DVR BYPASS ---
                guncel_stream_url = stream_url
                if kanal_ismi == "Bloomberg HT":
                    # 1. Kalkan: URL'nin sonundaki "Geçmişi Kaydet" (DVR) tuzağını kesip atıyoruz!
                    guncel_stream_url = re.sub(r'[\?\&]DVR(=[^&]*)?', '', stream_url, flags=re.IGNORECASE)
                    
                    # 2. Kalkan: Master Playlist (Menü) atlatma
                    try:
                        req_headers = {
                            'Referer': gercek_referer,
                            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
                        }
                        res = requests.get(guncel_stream_url, headers=req_headers, timeout=5)
                        if "#EXT-X-STREAM-INF" in res.text:
                            lines = res.text.splitlines()
                            for i, line in enumerate(lines):
                                if line.startswith("#EXT-X-STREAM-INF"):
                                    alt_link = lines[i+1].strip()
                                    if not alt_link.startswith("http"):
                                        base_url = guncel_stream_url.rsplit("/", 1)[0]
                                        guncel_stream_url = f"{base_url}/{alt_link}"
                                    else:
                                        guncel_stream_url = alt_link
                                    break
                    except Exception:
                        pass

                # 1. TEMEL KOMUTLAR 
                ffmpeg_cmd = [
                    FFMPEG_PATH, '-y',
                    '-rw_timeout', '15000000'
                ]
                
                # 3. KALKAN: BLOOMBERG HT İÇİN "NÜKLEER" KİLİT
                if kanal_ismi == "Bloomberg HT":
                    ffmpeg_cmd.extend([
                        '-f', 'hls',                 
                        '-live_start_index', '-3',   
                        '-seekable', '0'             
                    ])
                    
                # BAŞLIKLAR VE HEDEF DOSYA
                # Not: orginv3'te -segment_time 300 (5 dakika) kullanıyorduk, onu korudum.
                ffmpeg_cmd.extend([
                    '-headers', f'{ekstra_basliklar}Referer: {gercek_referer}\r\nUser-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36\r\n',
                    '-i', guncel_stream_url,
                    '-c', 'copy', 
                    '-f', 'segment', '-segment_time', '300', '-reset_timestamps', '1',
                    f'{KAYITLAR_DIR}/{oturum_id}_parca_%03d.ts'
                ])
                # Standart süreç devam ediyor...
                process = subprocess.Popen(ffmpeg_cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                
                while process.poll() is None:
                    if not self.calisiyor_mu: 
                        process.terminate()   
                        break
                    time.sleep(1)

                if process.returncode != 0 and process.returncode is not None:
                    self.log_yaz(f"🔄 {kanal_ismi} akışı koptu, yeniden bağlanılıyor...")
                    time.sleep(3)

            except Exception as e:
                self.log_yaz(f"❌ Beklenmeyen Hata: {e}")
                time.sleep(5)

    def klip_al(self, kaynak_dosya_yolu, yerel_baslangic_sn, kanal_ismi):
        with klip_kilit:
            try:
                secilen_sure = int(self.entry_sure.get().strip())
            except ValueError:
                secilen_sure = 30
                self.log_yaz("⚠️ Geçersiz süre girildi, güvenlik için 30 saniye kullanılıyor.")
                
            yari_sure = secilen_sure // 2
            baslangic_sn = max(0, int(yerel_baslangic_sn) - yari_sure)
            
            guvenli_kanal = kanal_ismi.replace(" ", "_")
            for c in ["/", "\\", ":", "*", "?", '"', "<", ">", "|"]:
                guvenli_kanal = guvenli_kanal.replace(c, "")
                
            zaman_etiketi = datetime.now().strftime("%d-%m-%Y_%H-%M-%S")
            dosya_adi = f"{guvenli_kanal}_{zaman_etiketi}.mp4"
            cikti_yolu = os.path.join(KLIPLER_DIR, dosya_adi)
            
            self.log_yaz("—" * 30)
            self.log_yaz(f"🎬 Hedef klip YEREL VİDEODAN kesiliyor (İnternet harcanmıyor)...")
            
            # YEREL DOSYADAN KLİP KESME
            ffmpeg_cmd = [
                FFMPEG_PATH, '-y',
                '-ss', str(baslangic_sn),
                '-i', kaynak_dosya_yolu,
                '-t', str(secilen_sure),
                '-c', 'copy',
                cikti_yolu
            ]
            
            try:
                sonuc = subprocess.run(ffmpeg_cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                if sonuc.returncode == 0:
                    self.log_yaz(f"⭐ Klip Anında Arşive Eklendi: {dosya_adi}")
                    self.after(0, self.klipleri_listele)
                else:
                    self.log_yaz("❌ Yerel klip kesme başarısız oldu.")
            except Exception as e:
                self.log_yaz(f"❌ Klip Hatası: {e}")
            self.log_yaz("—" * 30)

    def gozlemci_motor(self):
        islenen_dosyalar = set()
        self.log_yaz("👀 Gözlemci Zeka Motoru devrede. .ts (Video) parçaları taranıyor...")
        
        while self.calisiyor_mu:
            mevcut_dosyalar = [f for f in os.listdir(KAYITLAR_DIR) if f.endswith('.ts')]
            mevcut_dosyalar.sort()
            su_an = time.time()
            
            for dosya_adi in mevcut_dosyalar:
                if not self.calisiyor_mu: break 
                tam_yol = os.path.join(KAYITLAR_DIR, dosya_adi)
                
                if tam_yol not in islenen_dosyalar:
                    if os.path.getsize(tam_yol) > 1000 and (su_an - os.path.getmtime(tam_yol) > 5):
                        islenen_dosyalar.add(tam_yol) 
                        self.log_yaz(f"🧠 Analiz ediliyor -> {dosya_adi}")
                        
                        try:
                            oturum_id = dosya_adi.split('_parca_')[0]
                            oturum_bilgisi = self.aktif_oturumlar.get(oturum_id)
                            kanal_ismi = oturum_bilgisi["isim"] if oturum_bilgisi else "Bilinmeyen"

                            segments, info = self.model.transcribe(tam_yol, beam_size=5, language="tr")
                            bulundu_mu = False
                            
                            for segment in segments:
                                if not self.calisiyor_mu: break
                                metin = segment.text.lower()
                                
                                for kelime in self.hedef_kelimeler:
                                    if kelime in metin:
                                        bulundu_mu = True
                                        self.log_yaz(f"🚨 HEDEF {kanal_ismi.upper()} KANALINDA YAKALANDI: '{kelime.upper()}'")
                                        self.log_yaz(f"📝 İçerik: {segment.text.strip()}")
                                        
                                        yerel_saniye = segment.start
                                        self.klip_al(tam_yol, yerel_saniye, kanal_ismi)
                                        break 
                                        
                            if not bulundu_mu:
                                self.log_yaz(f"✅ {dosya_adi} temiz, silindi.")
                                try: os.remove(tam_yol)
                                except: pass
                            else:
                                self.log_yaz(f"💾 {dosya_adi} saklandı (Hedef barındırıyor).")
                        except Exception as e:
                            self.log_yaz(f"❌ Analiz Hatası ({dosya_adi}): {e}")
            
            time.sleep(2)

    def sistemi_baslat(self):
        ham_kelimeler = self.entry_kelimeler.get().split(",")
        self.hedef_kelimeler = [k.strip().lower() for k in ham_kelimeler if k.strip()]
        
        if not self.hedef_kelimeler:
            self.log_yaz("❌ Anahtar kelime girmediniz! Lütfen en az bir kelime yazın.")
            return

        self.linkleri_dosyaya_kaydet()
        self.calisiyor_mu = True
        self.baslangic_zamani = time.time()
        self.aktif_oturumlar = {}
        
        self.btn_baslat.configure(state="disabled")
        self.btn_durdur.configure(state="normal")
        for var in getattr(self, 'checkbox_vars', {}).values():
            var.trace_add = None 
            
        self.badge_status.configure(text="● CANLI AKTİF", text_color="#10b981", fg_color="#d1fae5")
        self.log_yaz("🚀 SİSTEM AKTİFLEŞTİRİLDİ")
        self.log_yaz(f"🎯 Hedef Kelimeler: {', '.join(self.hedef_kelimeler)}")
        self.log_yaz("—"*40)

        # YENİ EKLENEN KISIM: Eski zombi FFmpeg'leri temizle!
        try:
            os.system("pkill -9 -f ffmpeg")
            self.log_yaz("🧹 Arka plandaki eski zombi işlemler temizlendi.")
        except:
            pass

        for f in os.listdir(KAYITLAR_DIR):
            if f.endswith('.ts') or f.endswith('.mp3'): 
                try: os.remove(os.path.join(KAYITLAR_DIR, f))
                except: pass

        threading.Thread(target=self.arkaplanda_baslat_core, daemon=True).start()

    def arkaplanda_baslat_core(self):
        self.log_yaz("🤖 Yapay zeka modeli (Faster-Whisper) yükleniyor...")
        self.model = WhisperModel("small", device="cpu", compute_type="int8")
        self.log_yaz("✨ Yapay zeka motoru kullanıma hazır!")

        hedef_linkler = []
        for metin, var in getattr(self, 'checkbox_vars', {}).items():
            if var.get():
                hedef_linkler.append(KANAL_ISIM_URL_HARITASI.get(metin, metin))

        if not hedef_linkler:
            self.log_yaz("❌ Seçili kaynak bulunamadı. Lütfen listeden kanal işaretleyin!")
            self.sistemi_durdur()
            return

        self.log_yaz(f"📂 Toplam {len(hedef_linkler)} kanal takibe alınıyor.")
        
        for ham_link in hedef_linkler:
            ham_link = ham_link.strip()
            if not self.calisiyor_mu: break
            t_indirici = threading.Thread(target=self.indirici_ve_takip_yoneticisi, args=(ham_link,), daemon=True)
            t_indirici.start()

        if self.calisuri_mu if hasattr(self, 'calisuri_mu') else self.calisiyor_mu:
            self.log_yaz("✨ Tüm kanallar devrede! Canlı takip ve analiz başlatıldı.\n" + "—"*40)
            t_gozlemci = threading.Thread(target=self.gozlemci_motor, daemon=True)
            t_gozlemci.start()

    def sistemi_durdur(self, event=None):
        self.calisiyor_mu = False
        self.btn_baslat.configure(state="normal")
        self.btn_durdur.configure(state="disabled")
        self.badge_status.configure(text="● DURDURULDU", text_color="#ef4444", fg_color="#fee2e2")
        self.log_yaz("⏹️ Operasyon durduruluyor, tüm arka plan işlemleri zorla kapatılıyor...")
        
        try:
            os.system("pkill -9 -f ffmpeg")
        except:
            pass
            
        self.log_yaz("✅ Sistem tamamen ve güvenli bir şekilde durduruldu.")
    def tamamen_kapat(self):
        self.sistemi_durdur()
        self.destroy()
    
if __name__ == "__main__":
    app = MatriksUygulamasi()
    app.mainloop()