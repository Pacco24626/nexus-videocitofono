"""Costanti dell'integrazione Nexus Videocitofono.

Integrazione BRAND-AGNOSTICA: lavora su entita' HA standard (un binary_sensor di
chiamata, pulsanti, uno stream video). I default puntano alle entita' del bridge
Vimar By-me (add-on vimar_vdc_intercom) solo per comodita': sono tutti
riconfigurabili dal pannello Opzioni.
"""

DOMAIN = "nexus_videocitofono"
VERSION = "0.3.16"

# --- chiavi di configurazione (opzioni) ---
CONF_BRAND = "brand"  # marca scelta: guida i default del pannello Configura
CONF_ENABLE_NOTIFY = "enable_notify"
CONF_NOTIFY_TARGETS = "notify_targets"
# Servizi notify.mobile_app_* dei kiosk (tablet/iPad a muro in modalita' kiosk della Companion)
# da svegliare dallo screensaver all'inizio della suonata. INDIPENDENTE da enable_notify e dai
# notify_targets: un tablet a muro di solito non riceve la notifica ma deve mostrare la plancia.
CONF_KIOSK_TARGETS = "kiosk_targets"
CONF_CALL_SENSOR = "call_sensor"
CONF_ANSWER_BUTTON = "answer_button"
CONF_DOOR_BUTTON = "door_button"
CONF_HANGUP_BUTTON = "hangup_button"
CONF_CAMERA = "camera"
CONF_DASHBOARD_PATH = "dashboard_path"
CONF_TITLE = "title"
CONF_MESSAGE = "message"
# Per quanti secondi tenere aperta la plancia automatica dopo che il sensore di
# chiamata si e' acceso. Serve ai sensori "a impulso" (molti citofoni, es. Dahua,
# tengono il sensore ON solo pochi secondi per suonata): senza questo la plancia
# si richiuderebbe da sola subito. 0 = chiudi appena il sensore torna OFF.
CONF_RING_HOLD_SEC = "ring_hold_sec"
# Durata massima di una conversazione (secondi). 0 = nessun limite. Viene scritta nelle
# opzioni dell'add-on (chiave talk_timeout_s) via Supervisor: e' l'add-on a riagganciare da
# solo alla scadenza. La plancia mostra un conto alla rovescia da questo valore, da "in
# conversazione". Rilevante solo con l'add-on (use_addon ON); altrimenti ignorata.
CONF_TALK_TIMEOUT = "talk_timeout_s"

# --- default (Vimar By-me, ma riconfigurabili) ---
DEFAULT_CALL_SENSOR = "binary_sensor.vimar_videocitofonia_chiamata_in_arrivo"
DEFAULT_ANSWER_BUTTON = "button.vimar_videocitofonia_rispondi"
DEFAULT_DOOR_BUTTON = "button.vimar_videocitofonia_apriporta"
DEFAULT_HANGUP_BUTTON = "button.vimar_videocitofonia_riaggancia"
DEFAULT_DASHBOARD = "/videocitofono-vimar/citofono"
DEFAULT_TITLE = "\U0001F514 Videocitofono"
DEFAULT_MESSAGE = "Qualcuno sta suonando al videocitofono."
DEFAULT_RING_HOLD_SEC = 60
DEFAULT_TALK_TIMEOUT = 120  # pari al default dell'add-on: nessuna scrittura se non si cambia

# --- marche supportate (guidano SOLO i default del pannello Configura; l'integrazione
# resta brand-agnostica e lavora su entita' HA standard qualunque sia la marca) ---
BRAND_VIMAR = "vimar"
BRAND_DAHUA = "dahua"
BRAND_GENERIC = "generic"
DEFAULT_BRAND = BRAND_GENERIC
# Default per marca. Vimar: il bridge crea entita' a nome fisso -> si predefiniscono.
# Dahua: i nomi dipendono dall'impianto (device "giardino"/"ingresso"...) -> l'utente
# sceglie, si predefinisce solo il percorso plancia. Generic: niente.
BRAND_DEFAULTS = {
    BRAND_VIMAR: {
        CONF_CALL_SENSOR: DEFAULT_CALL_SENSOR,
        CONF_ANSWER_BUTTON: DEFAULT_ANSWER_BUTTON,
        CONF_DOOR_BUTTON: DEFAULT_DOOR_BUTTON,
        CONF_HANGUP_BUTTON: DEFAULT_HANGUP_BUTTON,
        CONF_DASHBOARD_PATH: DEFAULT_DASHBOARD,
    },
    BRAND_DAHUA: {
        CONF_DASHBOARD_PATH: "/videocitofono-dahua/citofono",
    },
    BRAND_GENERIC: {},
}

# --- ponte add-on (Fase 2): opzioni raccolte dall'integrazione e passate all'add-on.
# I nomi combaciano con le options del config.yaml dell'add-on (profilo dahua). ---
CONF_USE_ADDON = "use_addon"  # Dahua: add-on facoltativo (risposta SIP / audio immediato)
CONF_VTO_IP = "vto_ip"
CONF_ADMIN_USER = "admin_user"
CONF_ADMIN_PASSWORD = "admin_password"
CONF_EXTENSION = "extension"
# Sorgente go2rtc dello stream "intercom" dell'ADD-ON, passata al go2rtc INTERNO di HA
# (che fa da provider WebRTC alla camera). DEVE essere il formato go2rtc su WebSocket
# (webrtc:ws://.../api/ws?src=...), NON la forma WHEP (webrtc:http://.../api/webrtc?...):
# solo il formato ws, nell'offerta del client go2rtc, aggiunge una traccia audio SENDONLY
# verso l'add-on, cioe' il canale che porta il MICROFONO del browser al backchannel
# dell'add-on (-> relay SIP -> targa). Con l'RTSP (vecchio default rtsp://...:8554/intercom)
# il server RTSP del go2rtc add-on NON offre backchannel -> audio a due vie impossibile.
# HA passa questa stringa a go2rtc com'e', filtrata su GET /api/schemes: 'webrtc' deve
# essere tra gli schemi del go2rtc di HA (da validare al deploy). Su HAOS il Core gira con
# la rete dell'host, quindi 127.0.0.1:1984 raggiunge l'API del go2rtc dell'add-on
# (host_network). Override possibile via opzione addon_src (non esposta nel config flow).
CONF_ADDON_SRC = "addon_src"
DEFAULT_ADDON_SRC = "webrtc:ws://127.0.0.1:1984/api/ws?src=intercom"

# Entita' del device MQTT dell'add-on, per UNIQUE_ID stabile (gli entity_id NON sono
# deducibili: vanno risolti dal registro, platform "mqtt"). Vedi
# [[reference_ha_embed_camera_stream]] e la lezione del 22/11 sugli entity_id.
ADDON_UNIQUE_IDS = {
    "call_sensor": ("binary_sensor", "vimar_vdc_call"),
    "answer": ("button", "vimar_vdc_answer"),
    "door": ("button", "vimar_vdc_door"),
    "hangup": ("button", "vimar_vdc_hangup"),
    "status_sensor": ("sensor", "vimar_vdc_status"),  # stato conversazione (guardiano)
    "reg_sensor": ("sensor", "vimar_vdc_reg"),  # registrazione SIP (chip di stato della card)
    "autostart": ("button", "vimar_vdc_monitor"),  # Autoaccensione (chiama la targa senza suonata); solo marche che la supportano
    "floor_ring": ("event", "vimar_vdc_floor_ring"),  # EVENT "Fuoriporta" (campanello alla porta di casa, Vimar): momentaneo, niente video/audio/apriporta
}

# --- notifiche azionabili (app Companion) ---
EVENT_ACTION = "mobile_app_notification_action"
ACTION_ANSWER = "VIMAR_VDC_ANSWER"
ACTION_DOOR = "VIMAR_VDC_DOOR"
ACTION_HANGUP = "VIMAR_VDC_HANGUP"
NOTIFY_TAG = "vimar_vdc_call"
# Ogni suonata da' a ogni telefono un codice suo, scritto nel nome dei pulsanti della notifica
# ("VIMAR_VDC_DOOR:<codice>"): torna indietro nell'evento sia da iOS sia da Android (iOS non
# manda nessun identificativo del telefono, e il relay di Android non inoltra action_data).
# Il codice dice quale telefono ha premuto e scade: una notifica rimasta nell'elenco non apre
# piu' dopo ACTION_CODE_TTL_SEC dalla suonata.
ACTION_CODE_SEP = ":"
ACTION_CODE_TTL_SEC = 300
# Rispondi dalla notifica: apre la plancia con questo parametro nell'indirizzo (piu' l'ora
# della suonata in millisecondi, orologio di HA). Il guardiano lo legge, lo toglie e apre la
# plancia della chiamata; la risposta parte dal tocco su Rispondi (l'audio non parte senza un
# tocco nella pagina, su iOS come su Android).
ANSWER_PARAM = "nexus_vdc"
ANSWER_PARAM_VALUE = "rispondi"
ANSWER_PARAM_TS = "nexus_vdc_t"
# Anteprima su Android: il telefono scarica l'immagine PRIMA di mostrare la notifica (una
# telecamera lenta ritarderebbe la suonata fino a ~30 s). Quindi HA chiede prima lui
# l'istantanea: se arriva entro questi secondi la notifica Android la porta, altrimenti parte
# senza. Le notifiche iOS partono subito (l'anteprima la carica l'app solo all'apertura).
PREVIEW_CHECK_SEC = 2.0
# Qualcuno risponde (pulsante di risposta premuto da notifica, plancia o card) entro questo tempo
# dalla suonata: la notifica di chiamata si toglie da tutti i telefoni.
ANSWER_CLEAR_SEC = 600
# Dispositivi kiosk che ricevono anche la notifica: con l'app aperta in primo piano niente
# banner sopra la plancia (suono e Centro Notifiche restano); ad app chiusa la notifica e'
# normale. Chiave letta solo dall'app iOS (willPresent); Android la ignora.
KIOSK_PRESENTATION = ["sound", "list"]
# Fuoriporta (campanello alla porta di casa, solo col plugin Vimar): notifica DISTINTA dalla
# targa (tag diverso, NESSUNA azione: non ha video/audio/apriporta propri), evento momentaneo.
# Il core NON fa debounce (un FP = un evento) -> il debounce lo facciamo qui nella notifica.
FLOOR_NOTIFY_TAG = "vimar_vdc_floor"
DEFAULT_FLOOR_TITLE = "\U0001F6AA Fuoriporta"
DEFAULT_FLOOR_MESSAGE = "Qualcuno sta suonando alla porta di casa."
FLOOR_DEBOUNCE_SEC = 12

# Riquadro del fuoriporta (guardiano): alla suonata del fuoriporta, sui dispositivi abilitati,
# compare il video di una telecamera scelta dal cliente (come la plancia della targa, ma senza
# Rispondi ne' Autoaccensione). Vuota = sui dispositivi abilitati il riquadro mostra la scritta
# "Qualcuno sta suonando alla porta" al posto del video (dalla 0.3.16); sugli altri resta la sola
# notifica. Ha senso solo dove c'e' l'EVENT "Fuoriporta" (ponte/add-on con il plugin Vimar).
CONF_FLOOR_CAMERA = "floor_camera"
# Apriporta mostrato nel riquadro del fuoriporta (porta di casa: serratura, rele', script...).
# Vuoto = nessun tasto. Si "preme" col servizio giusto per il dominio, come gli altri.
CONF_FLOOR_DOOR = "floor_door"
# Dopo quanti secondi il riquadro del fuoriporta si chiude da solo (una nuova suonata fa
# ripartire il conto).
CONF_FLOOR_TIMEOUT = "floor_timeout_s"
DEFAULT_FLOOR_TIMEOUT = 60

# --- sveglia kiosk (tablet/iPad a muro) dallo screensaver all'inizio della suonata ---
# All'inizio della suonata alla TARGA (e del fuoriporta) si manda ai dispositivi kiosk il solo
# message "kiosk_hide_screensaver" (nessun title/data): la Companion iOS in modalita' kiosk
# nasconde lo screensaver e mostra la plancia. Niente "show" a fine chiamata (lo screensaver
# torna col timer del kiosk) e niente comando sull'autoaccensione (origin monitor: non suona,
# quindi non passa dal sensore di chiamata). Consegna locale solo col Local Push della Companion
# (indirizzo interno e rete Wi-Fi impostati nell'app del tablet), altrimenti dal servizio push
# (internet).
KIOSK_HIDE_MESSAGE = "kiosk_hide_screensaver"
KIOSK_DEBOUNCE_SEC = 12  # anti-raffica: una sola sveglia per suonata (come il fuoriporta)
# Notifica di risveglio agli stessi kiosk (dalla 0.3.16), insieme al comando: il comando da solo
# non accende lo schermo di un iPad in standby, una notifica si'. Va ai kiosk che non ricevono
# gia' la notifica della suonata (quella li accende gia'). Con l'app in primo piano niente banner;
# il suono iOS resta, ma in Accesso Guidato iOS non lo fa sentire (suona la pagina). Si cancella
# (a chi l'ha ricevuta) con la risposta o un pulsante della notifica, a una ricarica
# dell'integrazione, a fine chiamata (ma non prima di KIOSK_WAKE_MIN_SEC: un sensore a impulso
# torna OFF subito, e la
# cancellazione non deve arrivare prima della notifica) e, per il fuoriporta, dopo
# KIOSK_WAKE_MIN_SEC (non ha una fine).
KIOSK_WAKE_TAG = "vimar_vdc_wake"
KIOSK_WAKE_FLOOR_TAG = "vimar_vdc_floor_wake"
KIOSK_WAKE_CHANNEL = "Risveglio tablet"
KIOSK_WAKE_PRESENTATION = ["list"]
KIOSK_WAKE_MIN_SEC = 30

# --- suonerie iOS (notifica critica) ---
# Android: basta il suono per CANALE di notifica (Videocitofono/Fuoriporta), nessun codice.
# iOS: `data.push.sound` = stringa (suono scelto) oppure {name, critical, volume} per la
# notifica CRITICA (suona anche in silenzioso/Non disturbare; richiede il permesso "Avvisi
# critici" per l'app HA su iOS). I file .wav vanno importati nella Companion iOS
# (Impostazioni -> Notifiche -> Suoni). Vuoto = suono standard di sistema.
CONF_IOS_SOUND_CALL = "ios_sound_call"
CONF_IOS_SOUND_FLOOR = "ios_sound_floor"
CONF_IOS_CRITICAL = "ios_critical"
CONF_IOS_VOLUME = "ios_volume"
DEFAULT_IOS_SOUND_CALL = "nexus_campanello.wav"
DEFAULT_IOS_SOUND_FLOOR = "nexus_fuoriporta.wav"
DEFAULT_IOS_CRITICAL = True
DEFAULT_IOS_VOLUME = 1.0

# --- guardiano (plancia automatica sui dispositivi scelti) ---
GUARDIAN_URL = "/nexus_videocitofono/guardian.js"
WS_CONFIG = "nexus_videocitofono/config"
# Suoni inclusi nell'integrazione (cartella suoni/), serviti per la suoneria della pagina e
# scaricabili per importarli nella app Companion come suoni delle notifiche iOS.
SOUNDS_DIR = "suoni"
SOUNDS_URL = "/nexus_videocitofono/suoni"
BUNDLED_SOUNDS = frozenset({DEFAULT_IOS_SOUND_CALL, DEFAULT_IOS_SOUND_FLOOR})


def notify_dashboard(options) -> str | None:
    """Plancia che apre la notifica (tocco e Rispondi), sempre con la barra iniziale come la
    legge dashboard.percorso(). Senza marca salvata (pannello mai salvato, oppure opzioni di prima
    della 0.2.3) vale il percorso scritto o quello di fabbrica; con la marca un campo lasciato
    vuoto (chiave assente) vuol dire nessuna plancia: Rispondi risponde direttamente."""
    if CONF_BRAND not in options:
        raw = options.get(CONF_DASHBOARD_PATH, DEFAULT_DASHBOARD)
    else:
        raw = options.get(CONF_DASHBOARD_PATH)
    testo = str(raw or "").strip().strip("/")
    return f"/{testo}" if testo else None


def uses_addon(options) -> bool:
    """use_addon EFFETTIVO. Su VIMAR l'add-on e' OBBLIGATORIO (media e controllo passano
    tutti da li') -> implicito True; su Dahua/Altri vale il flag `use_addon` del config
    flow. Il config flow chiede use_addon SOLO nel ramo Dahua, quindi senza questo helper
    la camera (e il ponte) non partirebbero su Vimar.
    """
    return bool(options.get(CONF_USE_ADDON)) or options.get(CONF_BRAND) == BRAND_VIMAR
