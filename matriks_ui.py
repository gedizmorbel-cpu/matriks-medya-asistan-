import os
import time
import threading
import subprocess
from datetime import datetime
import customtkinter as ctk
import yt_dlp
from faster_whisper import WhisperModel
from selenium import webdriver
from selenium.webdriver.chrome.options import Options


# --- AYARLAR VE YOLLAR ---
KAYITLAR_DIR = "/Users/gedizmorbel/Desktop/kayıtlar"
KLIPLER_DIR = "/Users/gedizmorbel/Desktop/klipler"
LINKLER_DOSYASI = "/Users/gedizmorbel/Desktop/linkler.txt"
OZEL_ISIMLER_DOSYASI = "/Users/gedizmorbel/Desktop/ozel_isimler.json"
FFMPEG_PATH = '/opt/homebrew/bin/ffmpeg'

# Kanal isimlerinden gerçek kaynak URL'lerine dönüşüm haritası
KANAL_ISIM_URL_HARITASI = {
    "Bloomberg HT": "https://ciner.daioncdn.net/bloomberght/bloomberght_720p.m3u8?ex=1649424566&st=4Y790MeXScF5LDOhVNykUQ&tv=1&sid=8nr77z3ae0ki&app=201b9556-b11c-4d92-b264-f21fd24e9aaf&ce=3",
    "NTV": "https://www.ntv.com.tr/canli-yayin/ntv",
    "Ekotürk TV": "https://www.youtube.com/watch?v=Xf2YDDCX2rY",
    "Habertürk TV": "https://ciner.daioncdn.net/haberturktv/haberturktv_1080p.m3u8?sid=8npk885m2vfj&app=c98ab0b0-50cc-495b-bb37-778e91f5ff5b&ce=3",
    "CNN Türk": "https://live.duhnet.tv//S2/HLS_LIVE/cnnturknp/playlist.m3u8?&live=true&app=com.cnnturk&st=uzQ2_9qZNecrCoxPZmG1Ag&e=1786494405",
    "TGRT Haber": "https://www.youtube.com/watch?v=WX29nlgdqho",
    "TRT Haber": "https://tv-trthaber.medya.trt.com.tr/master_1440.m3u8",
    "Ulusal Kanal": "https://www.youtube.com/watch?v=Gcxkjxhbhk8",
    "CNBC-e": "https://cnbc-e.daioncdn.net/cnbc-e/cnbc-e_1080p.m3u8?e=1786568909&st=2UCKo6-SLSgHqxgHRbUOgQ&sid=8nrp1ybsi0wo&app=3a3f6622-1025-4b00-af19-6df611ff07d3&ce=2",
    "A Para": "https://trkvz-live.ercdn.net/aparahd/aparahd_720p.m3u8?st=1Gjfe7SqCQvT37Ftjkmrww&e=1786578197"
}

klip_kilit = threading.Lock()
selenium_kilidi = threading.Lock()

# --- QODI / SAAS GRADE LIGHT THEME ---
ctk.set_appearance_mode("Light")
ctk.set_default_color_theme("blue")

class MatriksUygulamasi(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("Matriks Medya Takip Asistanı | NotebookLM Style")
        self.geometry("1250x830")
        self.minsize(1100, 750)
        self.configure(fg_color="#f8fafc")
        self.update_idletasks()
        
        self.calisiyor_mu = False
        self.model = None
        self.baslangic_zamani = None
        self.aktif_oturumlar = {}
        self.hedef_kelimeler = [] # Dinamik kelimeler için liste
        self.klip_suresi_var = ctk.StringVar(value="30 Saniye")

        # --- ÜST İSTATİSTİK BANNER (METRICS) ---
        self.stats_frame = ctk.CTkFrame(self, fg_color="#ffffff", corner_radius=14, border_width=1, border_color="#e2e8f0", height=65)
        self.stats_frame.pack(fill="x", padx=24, pady=(20, 0))
        self.stats_frame.pack_propagate(False)

        self.lbl_stat_kanal = ctk.CTkLabel(self.stats_frame, text="Aktif Kanal: 0", font=("Inter", 13, "bold"), text_color="#475569")
        self.lbl_stat_kanal.pack(side="left", padx=30)

        self.lbl_stat_klip = ctk.CTkLabel(self.stats_frame, text="Toplam Klip: 0", font=("Inter", 13, "bold"), text_color="#10b981")
        self.lbl_stat_klip.pack(side="left", padx=30)

        self.lbl_stat_sure = ctk.CTkLabel(self.stats_frame, text="Sistem Uptime: 00:00:00", font=("Inter", 13, "bold"), text_color="#3b82f6")
        self.lbl_stat_sure.pack(side="left", padx=30)

        # --- ANA SEKMELER (TAB VIEW) ---
        self.tabview = ctk.CTkTabview(self, width=1200, height=700, corner_radius=12, fg_color="#ffffff", border_width=1, border_color="#e2e8f0")
        self.tabview.pack(fill="both", expand=True, padx=24, pady=16)

        self.tab_takip = self.tabview.add("   Canlı Takip & İstihbarat   ")
        self.tab_arsiv = self.tabview.add("   Klip Arşivi & Oynatıcı   ")

        self.sekme_takip_kur()
        self.sekme_arsiv_kur()

        self.klasorleri_hazirla()
        self.istatistikleri_guncelle()

    def sekme_takip_kur(self):
        self.tab_takip.grid_columnconfigure(1, weight=1)
        self.tab_takip.grid_rowconfigure(0, weight=1)

        # --- SOL PANEL ANA FRAME ---
        self.sol_frame = ctk.CTkFrame(self.tab_takip, corner_radius=12, fg_color="#f8fafc", border_width=1, border_color="#e2e8f0")
        self.sol_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 12), pady=0)

        self.lbl_baslik = ctk.CTkLabel(self.sol_frame, text="Kaynak Yönetimi", font=("Inter", 17, "bold"), text_color="#0f172a")
        self.lbl_baslik.pack(pady=(24, 4))

        self.lbl_alt_baslik = ctk.CTkLabel(self.sol_frame, text="Dinlenecek kanalları işaretleyin", font=("Inter", 12), text_color="#64748b")
        self.lbl_alt_baslik.pack(pady=(0, 12))

        # --- ALT KONTROL PANELİ (En alta sabitlenir, ezilmez) ---
        self.alt_kontrol_frame = ctk.CTkFrame(self.sol_frame, fg_color="transparent")
        self.alt_kontrol_frame.pack(side="bottom", fill="x", pady=(0, 10))

        self.yeni_url_frame = ctk.CTkFrame(self.alt_kontrol_frame, fg_color="transparent")
        self.yeni_url_frame.pack(padx=20, pady=(5, 10), fill="x")
        
        self.entry_yeni_url = ctk.CTkEntry(self.yeni_url_frame, placeholder_text="Özel yayın linki ekle...", font=("Inter", 12), height=35, corner_radius=8, border_color="#cbd5e1")
        self.entry_yeni_url.pack(side="left", fill="x", expand=True, padx=(0, 10))
        
        self.btn_url_ekle = ctk.CTkButton(self.yeni_url_frame, text="+", font=("Inter", 18, "bold"), width=35, height=35, corner_radius=8, fg_color="#64748b", hover_color="#475569", command=self.yeni_url_ekle)
        self.btn_url_ekle.pack(side="right")

        self.lbl_kelimeler = ctk.CTkLabel(self.alt_kontrol_frame, text="Hedef Anahtar Kelimeler (Virgülle ayırın)", font=("Inter", 13, "bold"), text_color="#0f172a")
        self.lbl_kelimeler.pack(padx=20, pady=(5, 0), anchor="w")

        self.entry_kelimeler = ctk.CTkEntry(self.alt_kontrol_frame, placeholder_text="Örn: matriks, borsa, dolar", font=("Inter", 12), height=35, corner_radius=8, border_color="#cbd5e1")
        self.entry_kelimeler.pack(padx=20, pady=(5, 10), fill="x")
        self.entry_kelimeler.insert(0, "matriks, matrix, matrıks")

        # YENİ: Custom Klip Süresi Kutusu
        self.lbl_sure = ctk.CTkLabel(self.alt_kontrol_frame, text="Klip Süresi (Saniye)", font=("Inter", 13, "bold"), text_color="#0f172a")
        self.lbl_sure.pack(padx=20, pady=(5, 0), anchor="w")

        self.entry_sure = ctk.CTkEntry(self.alt_kontrol_frame, placeholder_text="Örn: 45", font=("Inter", 12), height=35, corner_radius=8, border_color="#cbd5e1")
        self.entry_sure.pack(padx=20, pady=(5, 15), fill="x")
        self.entry_sure.insert(0, "30") # Varsayılan olarak 30 saniye yazar

        self.btn_baslat = ctk.CTkButton(self.alt_kontrol_frame, text="Sistemi Başlat", font=("Inter", 13, "bold"), fg_color="#3b82f6", hover_color="#2563eb", text_color="#ffffff", height=46, corner_radius=12, command=self.sistemi_baslat)
        self.btn_baslat.pack(padx=20, pady=(0, 10), fill="x")

        self.btn_durdur = ctk.CTkButton(self.alt_kontrol_frame, text="Sistemi Durdur", font=("Inter", 13, "bold"), fg_color="#ef4444", hover_color="#dc2626", text_color="#ffffff", height=46, corner_radius=12, state="disabled", command=self.sistemi_durdur)
        self.btn_durdur.pack(padx=20, pady=(0, 10), fill="x")

        # --- KANALLAR LİSTESİ (En son eklenir ki aradaki boşluğu kaplasın) ---
        self.kanallar_frame = ctk.CTkScrollableFrame(self.sol_frame, corner_radius=12, fg_color="#ffffff", border_width=1, border_color="#cbd5e1")
        self.kanallar_frame.pack(padx=20, pady=5, fill="both", expand=True)

        self.linkleri_arayuze_yukle()

        # --- SAĞ PANEL (Log Ekranı vs - Değişmedi) ---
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
            dosya_yolu = f"/Users/gedizmorbel/Desktop/matriks_rapor_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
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
        kayitli_linkler = self.linkleri_oku()

        for isim, url in KANAL_ISIM_URL_HARITASI.items():
            is_active = (url in kayitli_linkler)
            self.checkbox_ekle(isim, is_active)
            
        for url in kayitli_linkler:
            if url not in KANAL_ISIM_URL_HARITASI.values():
                self.checkbox_ekle(url, True)

   

    def yeni_url_ekle(self):
        yeni_url = self.entry_yeni_url.get().strip()
        if not yeni_url:
            return
            
        self.entry_yeni_url.delete(0, "end")
        self.entry_yeni_url.configure(placeholder_text="Başlık çekiliyor, bekleyin...")
        self.update_idletasks()

        def baslik_getir():
            isim = yeni_url
            try:
                # YouTube veya VOD linkiyse başlığı çek
                if "youtube.com" in yeni_url or "youtu.be" in yeni_url:
                    ydl_opts = {'quiet': True, 'no_warnings': True}
                    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                        info = ydl.extract_info(yeni_url, download=False)
                        isim = info.get('title', 'Özel VOD Video')
            except Exception:
                pass
            
            # Başlık alındıktan sonra arayüzü güncellemek için ana thread'e dön
            self.after(0, lambda: self.arayuze_url_basligi_ekle(isim, yeni_url))

        # Arayüzün donmaması için işlemi arka planda başlat
        threading.Thread(target=baslik_getir, daemon=True).start()

    def arayuze_url_basligi_ekle(self, isim, url):
        self.entry_yeni_url.configure(placeholder_text="Özel yayın linki ekle...")
        
        # Eğer video başlığı çok uzunsa, arayüzü bozmaması için estetik olarak kırp
        if len(isim) > 55:
            isim = isim[:52] + "..."
            
        # Sadece çalışma zamanında (RAM'de) hafızaya al, dosyaya yazma
        KANAL_ISIM_URL_HARITASI[isim] = url
        
        if isim not in self.checkbox_vars:
            self.checkbox_ekle(isim, True)

    def linkleri_dosyaya_kaydet(self):
        # Sadece bu kalıcı kanalların tik durumunu hatırla
        varsayilanlar = ["Bloomberg HT", "NTV", "Ekotürk TV", "Habertürk TV", "CNN Türk", "TGRT Haber", "TRT Haber", "Ulusal Kanal", "CNBC-e", "A Para"]
        secili_linkler = []
        
        for metin, var in getattr(self, 'checkbox_vars', {}).items():
            # Eğer kutu işaretliyse VE kanal varsayılan listesindeyse kaydet
            if var.get() and metin in varsayilanlar:
                url = KANAL_ISIM_URL_HARITASI.get(metin, metin)
                secili_linkler.append(url)
                
        with open(LINKLER_DOSYASI, 'w', encoding='utf-8') as f:
            f.write("# Takip edilecek kanallar\n" + "\n".join(secili_linkler))

    def linkleri_oku(self):
        if not os.path.exists(LINKLER_DOSYASI):
            return []
        with open(LINKLER_DOSYASI, 'r', encoding='utf-8') as f:
            satirlar = f.readlines()
        gercek_linkler = []
        for satir in satirlar:
            satir = satir.strip()
            if satir and not satir.startswith('#'):
                url = KANAL_ISIM_URL_HARITASI.get(satir, satir)
                gercek_linkler.append(url)
        return gercek_linkler

    def log_yaz(self, mesaj):
        gizlenecekler = ["Kayıt akışı işleniyor", "Akış tazeleniyor", "Kaynak taranıyor", "oturum başarıyla tamamlandı"]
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

    def m3u8_linkini_bul(self, yayin_sayfasi_url):
        if "youtube.com" in yayin_sayfasi_url or "youtu.be" in yayin_sayfasi_url:
            try:
                # İşte eklemeyi unuttuğumuz o sihirli satır
                ydl_opts = {
                    'quiet': True, 
                    'no_warnings': True, 
                    'noprogress': True, 
                    'logger': None,
                    'format': 'bestaudio/best'
                }
                with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                    info = ydl.extract_info(yayin_sayfasi_url, download=False)
                    return info.get('url', yayin_sayfasi_url)
            except Exception:
                return yayin_sayfasi_url

        if ".m3u8" in yayin_sayfasi_url:
            return yayin_sayfasi_url
            
        # ... (fonksiyonun Selenium kısmı aynı kalıyor)

        if ".m3u8" in yayin_sayfasi_url:
            return yayin_sayfasi_url
            
        with selenium_kilidi:
            chrome_options = Options()
            chrome_options.add_argument("--headless=new")
            chrome_options.add_argument("--mute-audio")
            chrome_options.add_argument("--disable-gpu")
            chrome_options.add_argument("--no-sandbox")
            
            driver = webdriver.Chrome(options=chrome_options)
            try:
                driver.get(yayin_sayfasi_url)
                m3u8_url = None
                baslangic_zamani = time.time()
                while time.time() - baslangic_zamani < 20:
                    if not self.calisiyor_mu: break
                    performance_logs = driver.execute_script("return window.performance.getEntries();")
                    for entry in performance_logs:
                        url = entry.get('name', '')
                        if '.m3u8' in url:
                            m3u8_url = url
                            break
                    if m3u8_url:
                        break
                    time.sleep(2)
                driver.quit()
                if m3u8_url:
                    return m3u8_url
                else:
                    return yayin_sayfasi_url
            except Exception:
                driver.quit()
                return yayin_sayfasi_url

    def url_den_kanal_ismine(self, url):
        url_temiz = url.strip()
        
        for isim, kaynak_url in KANAL_ISIM_URL_HARITASI.items():
            if kaynak_url in url_temiz or url_temiz in kaynak_url:
                return isim
                
        url_kucuk = url_temiz.lower()
        if "bloomberg" in url_kucuk: return "Bloomberg HT"
        if "ntv" in url_kucuk: return "NTV"
        if "ekoturk" in url_kucuk: return "Ekotürk TV"
        if "haberturk" in url_kucuk or "daioncdn" in url_kucuk: return "Habertürk TV"
        if "cnnturk" in url_kucuk or "duhnet" in url_kucuk: return "CNN Türk"
        if "tgrt" in url_kucuk or "wx29nlgdqho" in url_kucuk: return "TGRT Haber"
        if "tv100" in url_kucuk or "4wsvlrk83-c" in url_kucuk: return "TV100"
        if "trthaber" in url_kucuk or "medya.trt" in url_kucuk: return "TRT Haber"
        if "ulusal" in url_kucuk or "gcxkjxhbhk8" in url_kucuk: return "Ulusal Kanal"
        if "ahaber" in url_kucuk: return "A Haber"
        
        return "Özel Kanal"

    def indirici_ve_takip_yoneticisi(self, orijinal_url):
        if not self.calisiyor_mu: return 

        kanal_ismi = self.url_den_kanal_ismine(orijinal_url)
        self.log_yaz(f"🔍 {kanal_ismi} için akış aranıyor...")
        
        stream_url = self.m3u8_linkini_bul(orijinal_url)

        if stream_url == orijinal_url and "youtube" not in orijinal_url.lower() and ".m3u8" not in orijinal_url.lower():
            self.log_yaz(f"⚠️ {kanal_ismi} akışı gizlenmiş, indirme başlatılamadı.")
            return

        self.log_yaz(f"✅ {kanal_ismi} yayınına başarıyla kilitlenildi. Kayıt başlıyor...")

        while self.calisiyor_mu:
            try:
                temiz_url = stream_url.split('?')[0]
                oturum_id = f"oturum_{datetime.now().strftime('%H%M%S')}_{str(hash(orijinal_url))[-4:]}"
                self.aktif_oturumlar[oturum_id] = {"isim": kanal_ismi, "url": orijinal_url}

                # -user_agent ekleyerek FFmpeg'i normal bir tarayıcı gibi gösteriyoruz
                ffmpeg_cmd = [
                    FFMPEG_PATH, 
                    '-user_agent', 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                    '-i', stream_url, 
                    '-vn', '-c:a', 'libmp3lame', '-b:a', '64k',
                    '-f', 'segment', '-segment_time', '300', '-reset_timestamps', '1',
                    f'{KAYITLAR_DIR}/{oturum_id}_parca_%03d.mp3'
                ]
                
                process = subprocess.Popen(ffmpeg_cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                
                while process.poll() is None:
                    if not self.calisiyor_mu: 
                        process.terminate()   
                        break
                    time.sleep(1)

                # --- VOD (GEÇMİŞ VİDEO) BİTİŞ KONTROLÜ ---
                # Eğer FFmpeg işlemi başarıyla (hata kodu 0 ile) tamamlanmışsa, 
                # bu sonsuz bir canlı yayın değil, standart bir videodur. 
                # Sürekli baştan indirmemek için döngüyü kırıyoruz.
                # --- HATA VE BİTİŞ KONTROLÜ ---
                if process.returncode == 0:
                    self.log_yaz(f"✅ {kanal_ismi} (Geçmiş Video/VOD) tamamen işlendi.")
                    break
                elif process.returncode != 0 and process.returncode is not None:
                    # Eğer FFmpeg anında çökerse (Örn: YouTube engeli), sistemi sonsuz döngüden kurtar
                    self.log_yaz(f"❌ {kanal_ismi} kaydı başarısız oldu (Hata Kodu: {process.returncode}). Bağlantı reddedildi.")
                    break

                if not temiz_url.lower().endswith('.m3u8') and "youtube" not in orijinal_url.lower():
                    break
            except Exception as e:
                self.log_yaz(f"❌ Beklenmeyen Hata: {e}")
                time.sleep(5)

    def klip_al(self, video_url, mutlak_baslangic_sn, kanal_ismi):
        with klip_kilit:
            # Kutudan kullanıcının girdiği süreyi al
            try:
                secilen_sure = int(self.entry_sure.get().strip())
            except ValueError:
                secilen_sure = 30 # Yanlışlıkla harf girilirse varsayılan 30 sn kullan
                self.log_yaz("⚠️ Geçersiz süre girildi, güvenlik için 30 saniye kullanılıyor.")
                
            yari_sure = secilen_sure // 2
            
            baslangic_sn = max(0, int(mutlak_baslangic_sn) - yari_sure)
            bitis_sn = int(mutlak_baslangic_sn) + yari_sure
            
            # ... (fonksiyonun geri kalanı aynı)
            
            guvenli_kanal = kanal_ismi.replace(" ", "_")
            for c in ["/", "\\", ":", "*", "?", '"', "<", ">", "|"]:
                guvenli_kanal = guvenli_kanal.replace(c, "")
                
            zaman_etiketi = datetime.now().strftime("%d-%m-%Y_%H-%M-%S")
            dosya_adi = f"{guvenli_kanal}_{zaman_etiketi}.mp4"
            cikti_yolu = os.path.join(KLIPLER_DIR, dosya_adi)
            temiz_url = video_url.split('&')[0]
            
            self.log_yaz("—" * 30)
            self.log_yaz(f"🎬 Hedef klip kesiliyor ({baslangic_sn}. - {bitis_sn}. sn)...")
            
            yt_dlp_cmd = [
                'yt-dlp', '--quiet', '--no-warnings', '--ffmpeg-location', FFMPEG_PATH, 
                '--download-sections', f'*{baslangic_sn}-{bitis_sn}',
                '-f', 'bestvideo[ext=mp4]+bestaudio[ext=m4a]/mp4',
                '--force-keyframes-at-cuts', '-o', cikti_yolu, temiz_url
            ]
            try:
                sonuc = subprocess.run(yt_dlp_cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                if sonuc.returncode == 0:
                    self.log_yaz(f"⭐ Klip Arşive Eklendi: {dosya_adi}")
                    self.after(0, self.klipleri_listele)
            except Exception as e:
                self.log_yaz(f"❌ Klip Hatası: {e}")
            self.log_yaz("—" * 30)

    def gozlemci_motor(self):
        islenen_dosyalar = set()
        self.log_yaz("👀 Gözlemci Zeka Motoru devrede. Parçalar taranıyor...")
        
        while self.calisiyor_mu:
            mevcut_dosyalar = [f for f in os.listdir(KAYITLAR_DIR) if f.endswith('.mp3')]
            mevcut_dosyalar.sort()
            su_an = time.time()
            
            for dosya_adi in mevcut_dosyalar:
                if not self.calisiyor_mu: break 
                tam_yol = os.path.join(KAYITLAR_DIR, dosya_adi)
                
                if tam_yol not in islenen_dosyalar:
                    # Dosya 1KB'dan büyükse VE son 5 saniyedir içine yeni veri yazılmamışsa (FFmpeg bitirmişse)
                    if os.path.getsize(tam_yol) > 1000 and (su_an - os.path.getmtime(tam_yol) > 5):
                        islenen_dosyalar.add(tam_yol) 
                        self.log_yaz(f"🧠 Analiz ediliyor -> {dosya_adi}")
                        
                        try:
                            oturum_id = dosya_adi.split('_parca_')[0]
                            oturum_bilgisi = self.aktif_oturumlar.get(oturum_id)
                            
                            if oturum_bilgisi:
                                kanal_ismi = oturum_bilgisi["isim"]
                                orijinal_url = oturum_bilgisi["url"]
                            else:
                                kanal_ismi = "Bilinmeyen"
                                hedef_linkler = self.linkleri_oku()
                                orijinal_url = hedef_linkler[0] if hedef_linkler else ""

                            segments, info = self.model.transcribe(tam_yol, beam_size=5, language="tr")
                            bulundu_mu = False
                            
                            for segment in segments:
                                if not self.calisiyor_mu: break
                                metin = segment.text.lower()
                                
                                for kelime in self.hedef_kelimeler:
                                    if kelime in metin:
                                        bulundu_mu = True
                                        parca_indeksi = int(dosya_adi.split('_')[-1].split('.')[0])
                                        orijinal_videodaki_saniye = (parca_indeksi * 300) + segment.start
                                        self.log_yaz(f"🚨 HEDEF {kanal_ismi.upper()} KANALINDA YAKALANDI: '{kelime.upper()}'")
                                        self.log_yaz(f"📝 İçerik: {segment.text.strip()}")
                                        
                                        if orijinal_url:
                                            self.klip_al(orijinal_url, orijinal_videodaki_saniye, kanal_ismi)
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
        # Arayüzden girilen hedef kelimeleri al ve temizle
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

        for f in os.listdir(KAYITLAR_DIR):
            if f.endswith('.mp3'): 
                try: os.remove(os.path.join(KAYITLAR_DIR, f))
                except: pass

        threading.Thread(target=self.arkaplanda_baslat_core, daemon=True).start()

    def arkaplanda_baslat_core(self):
        self.log_yaz("🤖 Yapay zeka modeli (Faster-Whisper) yükleniyor...")
        self.model = WhisperModel("small", device="cpu", compute_type="int8")
        self.log_yaz("✨ Yapay zeka motoru kullanıma hazır!")

        # Dosyadan okumak yerine, o an arayüzde işaretli olan tüm kanalları (özel + varsayılan) al
        hedef_linkler = []
        for metin, var in getattr(self, 'checkbox_vars', {}).items():
            if var.get():
                hedef_linkler.append(KANAL_ISIM_URL_HARITASI.get(metin, metin))

        if not hedef_linkler:
            self.log_yaz("❌ Seçili kaynak bulunamadı. Lütfen listeden kanal işaretleyin!")
            self.sistemi_durdur()
            return

        self.log_yaz(f"📂 Toplam {len(hedef_linkler)} kanal takibe alınıyor.")
        
        # ... (Fonksiyonun geri kalan kısmı aynı kalacak) ...
        for ham_link in hedef_linkler:
            ham_link = ham_link.strip()
            if not self.calisiyor_mu: break
            t_indirici = threading.Thread(target=self.indirici_ve_takip_yoneticisi, args=(ham_link,), daemon=True)
            t_indirici.start()

        if self.calisiyor_mu:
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

if __name__ == "__main__":
    app = MatriksUygulamasi()
    app.mainloop()