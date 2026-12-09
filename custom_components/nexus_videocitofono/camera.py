"""Telecamera del videocitofono: ripubblica lo stream "intercom" dell'add-on.

Caricata SOLO quando use_addon e' ON. stream_source e' una sorgente go2rtc
`webrtc:ws://.../api/ws?src=intercom` (NON RTSP): dal 2024.11 il go2rtc integrato di HA
le fa da provider WebRTC, e il formato ws porta anche il MICROFONO del browser verso
l'add-on (traccia audio sendonly -> backchannel SIP -> targa), cosa che l'RTSP non puo'.
Il browser resta su HA (camera/webrtc/offer), quindi funziona anche da remoto; solo il
link go2rtc-HA -> go2rtc-add-on e' locale. Vedi const.py per il perche' ws e non WHEP.

Guardia sugli schemi di go2rtc (dalla 0.3.13). Sintomo visto con HA 2026.12.1 (go2rtc 1.10.0):
la camera resta solo HLS (niente WebRTC, niente microfono); una ricarica della voce go2rtc la
rimette a posto, una ricarica di questa integrazione no (provato l'08/12/2026). Dalla 2025.12 l'integrazione go2rtc di HA legge l'elenco degli schemi supportati
(GET /api/schemes) UNA volta, quando la sua voce si avvia, appena il server go2rtc scrive
"[api] listen"; ma il server mette in ascolto l'API per prima e registra gli schemi dopo, un
modulo alla volta (http/tcp, rtsp, poi webrtc, poi onvif, rtmp, exec, ffmpeg...). Una lettura
troppo presto da' un elenco con `rtsp` e senza `webrtc`: e' home-assistant/core#196147 (li'
misurato per `ffmpeg`). Se la camera non ha provider WebRTC, la guardia fa rileggere l'elenco
al provider go2rtc e rinfresca la camera; nel log scrive gli schemi aggiunti, che sono anche la
misura della causa: con la corsa mancano webrtc E i moduli avviati dopo di lui (onvif, rtmp,
exec, ffmpeg...); se manca solo webrtc la causa e' un'altra.
"""
from __future__ import annotations

import asyncio
import logging

from homeassistant.components.camera import Camera, CameraEntityFeature

try:  # CameraEntityCapabilities esiste solo da HA 2026.11 (import protetto)
    from homeassistant.components.camera import CameraEntityCapabilities
except ImportError:  # core piu' vecchi: resta None -> nessun pulsante "parla" nativo
    CameraEntityCapabilities = None

try:  # chiave interna di HA: l'elenco dei provider WebRTC registrati
    from homeassistant.components.camera.webrtc import DATA_WEBRTC_PROVIDERS
except ImportError:  # spostata o rinominata: si prova col suo valore (HassKey e' una str)
    DATA_WEBRTC_PROVIDERS = "camera_webrtc_providers"

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.start import async_at_started

from .const import CONF_ADDON_SRC, DEFAULT_ADDON_SRC, DOMAIN

_LOGGER = logging.getLogger(__name__)

GO2RTC_DOMAIN = "go2rtc"
# Controlli della guardia: dopo l'aggiunta della camera (secondi, in sequenza), poi uno ogni
# GUARD_INTERVAL; in piu' uno a fine avvio di HA. Ogni controllo non fa niente (e non interroga
# go2rtc) se la camera ha gia' il suo provider WebRTC.
GUARD_DELAYS = (2, 10, 30, 60)
GUARD_INTERVAL = 300


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Ci si arriva SOLO se use_addon e' ON (forward condizionato in __init__)."""
    async_add_entities([VideocitofonoCamera(entry)])


def _schemes_of(provider) -> set[str] | None:
    """Elenco degli schemi che il provider go2rtc ha letto (None = non leggibile)."""
    schemes = getattr(provider, "_supported_schemes", None)
    if isinstance(schemes, (set, frozenset, list, tuple)):
        return {str(s) for s in schemes}
    return None


def _fmt(schemes) -> str:
    return ", ".join(sorted(schemes)) if schemes else "nessuno"


class VideocitofonoCamera(Camera):
    """Camera che ripubblica lo stream "intercom" (go2rtc webrtc:ws) dell'add-on.

    Dichiara la capability two_way_audio (HA >= 2026.11): con la feature Labs
    "two_way_audio" accesa dall'utente, HA mostra il pulsante "Inizia a parlare" NATIVO
    nel more-info (usa il backchannel della sorgente webrtc:ws). Oggi il nativo usa
    getUserMedia -> solo https, come la plancia; il vantaggio vero sara' il microfono
    nativo dell'app su http (epic home-assistant/epics#102, in sviluppo).
    """

    _attr_has_entity_name = True
    _attr_name = "Videocitofono"
    _attr_supported_features = CameraEntityFeature.STREAM

    def __init__(self, entry: ConfigEntry) -> None:
        super().__init__()
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_camera"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, entry.entry_id)})
        self._refresh_lock = asyncio.Lock()  # un rinfresco dei provider alla volta
        self._guard_lock = asyncio.Lock()  # un controllo della guardia alla volta
        self._guard_warned: set[str] = set()  # avvisi "non riparato" gia' scritti
        self._removed = False  # camera tolta: la guardia non tocca piu' niente
        # Capability two_way_audio (HA >= 2026.11): fa comparire il pulsante "parla"
        # nativo nel more-info (richiede la feature Labs accesa dall'utente + WEB_RTC, che
        # il provider go2rtc da'). L'integrazione dichiara SOLO la capability: la
        # negoziazione del mic la fa go2rtc sul backchannel della sorgente webrtc:ws.
        if CameraEntityCapabilities is not None:
            self._attr_camera_entity_capabilities = CameraEntityCapabilities(
                two_way_audio=True
            )

    def _src(self) -> str:
        return self._entry.options.get(CONF_ADDON_SRC) or DEFAULT_ADDON_SRC

    async def stream_source(self) -> str | None:
        """Sorgente passata al provider go2rtc di HA (che fa il WebRTC).

        E' una sorgente go2rtc `webrtc:ws://...` (due vie), non un RTSP: vedi const.py.
        ATTENZIONE: il metodo si chiama `stream_source` (coroutine SENZA il prefisso
        `async_`): con `async_stream_source` HA usa quello della base -> None -> la
        camera risulta "HLS only / does not support streaming".
        Serve SOLO al provider go2rtc (WebRTC): per l'HLS vedi async_create_stream.
        """
        return self._src()

    async def async_create_stream(self):
        """Niente flusso HLS: ffmpeg non apre `webrtc:`, quindi l'HLS qui non puo' funzionare.

        Col provider go2rtc HA annuncia sempre anche l'HLS, e il lettore standard di HA (finestra
        della camera, scheda immagine) apre INSIEME un lettore HLS e uno WebRTC finche' il
        WebRTC non ha video (frontend 2026.12, selectCameraStreams). Fino alla 0.3.12 la
        richiesta HLS creava un flusso di HA con questa sorgente: ffmpeg fallisce ("Protocol not
        found"), il timer di inattivita' dell'uscita HLS parte solo al primo segmento (che non
        arriva mai), quindi il flusso ritentava PER SEMPRE (10 s in piu' a ogni giro) e dopo ogni
        tentativo fallito HA metteva la camera "non disponibile", fino al riavvio. Visto su un
        impianto reale l'08/12/2026: 124 tentativi in 21 h, camera "unavailable".
        Con None la richiesta HLS fallisce subito ("does not support streaming", una riga nel
        log per apertura), il lettore passa al WebRTC e la camera resta disponibile. Il provider
        go2rtc usa stream_source, non questo: il WebRTC non cambia.
        """
        return None

    async def async_camera_image(
        self, width: int | None = None, height: int | None = None
    ) -> bytes | None:
        # Niente still dedicato: lo stream basta per card, guardiano e WebRTC.
        return None

    # ---------------------- guardia sugli schemi di go2rtc ----------------------

    async def async_refresh_providers(self, *args, **kwargs) -> None:
        """Quello di HA, ma un giro alla volta per questa camera.

        HA lo chiama all'aggiunta della camera e a ogni registrazione o rimozione di un
        provider; la guardia lo chiama quando ripara. Il metodo di HA non ha lock e si
        sospende dentro async_register_camera (il provider go2rtc della 2026.12 fa una
        richiesta HTTP): due giri sovrapposti vedrebbero entrambi "nessun provider" e
        registrerebbero la camera due volte, o un giro lento rimetterebbe un provider appena
        tolto. In fila, ognuno parte dallo stato lasciato dal precedente.
        Un giro rimasto in fila mentre la camera veniva tolta non fa piu' niente: la
        registrerebbe presso go2rtc dopo la rimozione, e nessuno la de-registrerebbe (col
        "Precarica flusso" acceso il preload resterebbe attivo fino al riavvio).
        """
        async with self._refresh_lock:
            if self._removed:
                return
            await super().async_refresh_providers(*args, **kwargs)

    def _current_provider(self):
        # La proprieta' pubblica `webrtc_provider` c'e' solo dalla 2026.8; l'attributo
        # `_webrtc_provider` che la regge c'e' dalla 2024.11 (quando arrivano i provider).
        return getattr(self, "_webrtc_provider", None)

    def _registered_providers(self) -> list:
        return list(self.hass.data.get(DATA_WEBRTC_PROVIDERS) or ())

    def _has_live_provider(self) -> bool:
        current = self._current_provider()
        return current is not None and current in self._registered_providers()

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()

        @callback
        def _mark_removed() -> None:
            self._removed = True

        self.async_on_remove(_mark_removed)
        loop_task = self.hass.async_create_background_task(
            self._async_guard_loop(), f"{DOMAIN}: guardia WebRTC della camera"
        )
        self.async_on_remove(loop_task.cancel)
        # Un controllo anche a fine avvio: go2rtc puo' registrarsi tardi, e a fine avvio il
        # frontend rilegge le capacita' delle camere (una pagina gia' aperta non le rilegge
        # piu' da sola fino a quando non la si riapre). async_at_started segna solo l'evento;
        # il controllo gira in un compito di sfondo legato alla camera, cosi' si cancella
        # con lei (anche quando HA e' gia' avviato e async_at_started esegue subito).
        started = asyncio.Event()

        @callback
        def _at_started(_hass: HomeAssistant) -> None:
            started.set()

        self.async_on_remove(async_at_started(self.hass, _at_started))
        start_task = self.hass.async_create_background_task(
            self._async_guard_at_started(started), f"{DOMAIN}: guardia WebRTC a fine avvio"
        )
        self.async_on_remove(start_task.cancel)

    async def _async_guard_at_started(self, started: asyncio.Event) -> None:
        await started.wait()
        await self.async_guard_webrtc()

    async def _async_guard_loop(self) -> None:
        for delay in GUARD_DELAYS:
            await asyncio.sleep(delay)
            await self.async_guard_webrtc()
        while True:
            await asyncio.sleep(GUARD_INTERVAL)
            await self.async_guard_webrtc()

    def _go2rtc_provider(self, providers: list):
        for provider in providers:
            try:
                if provider.domain == GO2RTC_DOMAIN:
                    return provider
            except Exception:  # noqa: BLE001 - provider di terzi: non deve rompere niente
                continue
        return None

    def _warn_once(self, key: str, msg: str, *args) -> None:
        if key not in self._guard_warned:
            self._guard_warned.add(key)
            _LOGGER.warning(msg, *args)

    async def _async_settle(self) -> None:
        """Lascia finire un giro di HA in corso o appena messo in coda.

        Il giro di HA dopo la registrazione di un provider passa da un gather: puo' essere in
        coda e non ancora partito. Un passaggio al loop lo fa partire (e prendere il lock);
        poi si aspetta che finisca.
        """
        await asyncio.sleep(0)
        async with self._refresh_lock:
            pass

    async def async_guard_webrtc(self) -> bool:
        """Restituisce alla camera il WebRTC se il provider go2rtc l'ha perso o non l'ha mai dato.

        Torna True se alla fine la camera ha un provider WebRTC registrato. Non fa niente (e
        non interroga go2rtc) quando ce l'ha gia'. Un controllo alla volta: uno che arriva
        mentre un altro sta rileggendo aspetta e poi trova la camera gia' a posto. Un errore qui
        non deve mai rompere la camera: tutto e' protetto e finisce al piu' nel log.
        """
        try:
            async with self._guard_lock:
                return await self._async_guard_once()
        except asyncio.CancelledError:
            raise
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Guardia WebRTC del videocitofono: %s", err, exc_info=True)
            return False

    async def _async_guard_once(self) -> bool:
        if self._removed:
            return False
        await self._async_settle()
        if self._removed:
            return False
        if self._has_live_provider():
            return True
        if self._current_provider() is not None:
            # Assegnato ma non piu' registrato: HA lo toglie al suo prossimo giro, qui si rifa'
            # subito il giro (il lock lo mette in fila dietro a quello di HA).
            await self.async_refresh_providers()
            if self._has_live_provider():
                return True
        provider = self._go2rtc_provider(self._registered_providers())
        if provider is None:
            return False  # go2rtc non caricato (o non ancora): ci riprova il giro dopo
        src = self._src()
        scheme = src.partition(":")[0]
        if provider.async_is_supported(src):
            # go2rtc conosce lo schema ma la camera e' senza provider. Prima di dirlo si lascia
            # finire il giro di HA che la registrazione di go2rtc puo' aver messo in coda proprio
            # adesso (HA lo crea subito, i compiti per camera partono al passaggio successivo):
            # se dopo la camera ce l'ha, non era un rinfresco perso e non si scrive niente.
            await self._async_settle()
            if self._removed:
                return False
            if self._has_live_provider():
                return True
            # Un rinfresco perso, NON la corsa sugli schemi: si rinfresca e lo si scrive.
            await self.async_refresh_providers()
            ok = self._has_live_provider()
            if ok:
                self._guard_warned.clear()
                _LOGGER.warning(
                    "La camera del videocitofono era senza WebRTC anche se il go2rtc di "
                    "Home Assistant conosce lo schema '%s': rinfrescata, WebRTC ripristinato",
                    scheme,
                )
            else:
                self._warn_once(
                    "refresh",
                    "La camera del videocitofono resta senza WebRTC anche se il go2rtc di "
                    "Home Assistant conosce lo schema '%s'",
                    scheme,
                )
            return ok
        init = getattr(provider, "initialize", None)
        if init is None:
            return False
        before = _schemes_of(provider)
        await init()  # rilegge GET /api/schemes dal go2rtc gia' avviato
        after = _schemes_of(provider)
        if self._removed:
            return False
        if not provider.async_is_supported(src):
            self._warn_once(
                "schema",
                "Il go2rtc di Home Assistant non elenca lo schema '%s' neanche dopo averlo "
                "riletto (schemi: %s): la camera del videocitofono resta senza WebRTC",
                scheme,
                _fmt(after) if after is not None else "non leggibili",
            )
            return False
        await self.async_refresh_providers()
        ok = self._has_live_provider()
        if before is not None and after is not None:
            added, removed = _fmt(after - before), _fmt(before - after)
        else:
            added = removed = "non leggibili"
        _LOGGER.warning(
            "Il go2rtc di Home Assistant non elencava lo schema '%s' della camera del "
            "videocitofono: elenco riletto (aggiunti: %s; tolti: %s; ora %s schemi), %s",
            scheme,
            added,
            removed,
            len(after) if after is not None else "?",
            "WebRTC ripristinato" if ok else "ma la camera e' ancora senza WebRTC",
        )
        if ok:
            self._guard_warned.clear()
        return ok
