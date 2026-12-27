"""Gestore notifiche (funzione A).

Quando il sensore di chiamata va a ON manda una notifica azionabile ai telefoni
scelti; le azioni della notifica (Apriporta/Riaggancia) premono i pulsanti
corrispondenti, Rispondi apre la plancia. La notifica viene tolta quando si preme un
pulsante o quando qualcuno risponde. Niente e' Vimar: legge solo entita' HA standard,
tutte scelte dall'utente nelle opzioni.
"""
from __future__ import annotations

import asyncio
import logging
import secrets

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_call_later, async_track_state_change_event
from homeassistant.util import dt as dt_util, slugify

from .const import (
    ACTION_ANSWER,
    ACTION_CODE_SEP,
    ACTION_CODE_TTL_SEC,
    ACTION_DOOR,
    ACTION_HANGUP,
    ADDON_UNIQUE_IDS,
    ANSWER_CLEAR_SEC,
    ANSWER_PARAM,
    ANSWER_PARAM_TS,
    ANSWER_PARAM_VALUE,
    CONF_ANSWER_BUTTON,
    CONF_CALL_SENSOR,
    CONF_CAMERA,
    CONF_DOOR_BUTTON,
    CONF_ENABLE_NOTIFY,
    CONF_FLOOR_CAMERA,
    CONF_HANGUP_BUTTON,
    CONF_IOS_CRITICAL,
    CONF_IOS_SOUND_CALL,
    CONF_IOS_SOUND_FLOOR,
    CONF_IOS_VOLUME,
    CONF_KIOSK_TARGETS,
    CONF_MESSAGE,
    CONF_NOTIFY_TARGETS,
    CONF_TITLE,
    DEFAULT_CALL_SENSOR,
    DEFAULT_FLOOR_MESSAGE,
    DEFAULT_FLOOR_TITLE,
    DEFAULT_IOS_CRITICAL,
    DEFAULT_IOS_SOUND_CALL,
    DEFAULT_IOS_SOUND_FLOOR,
    DEFAULT_IOS_VOLUME,
    DEFAULT_MESSAGE,
    DEFAULT_TITLE,
    DOMAIN,
    EVENT_ACTION,
    FLOOR_DEBOUNCE_SEC,
    FLOOR_NOTIFY_TAG,
    KIOSK_DEBOUNCE_SEC,
    KIOSK_HIDE_MESSAGE,
    KIOSK_PRESENTATION,
    KIOSK_WAKE_CHANNEL,
    KIOSK_WAKE_FLOOR_TAG,
    KIOSK_WAKE_MIN_SEC,
    KIOSK_WAKE_PRESENTATION,
    KIOSK_WAKE_TAG,
    NOTIFY_TAG,
    PREVIEW_CHECK_SEC,
    notify_dashboard,
    uses_addon,
)

_LOGGER = logging.getLogger(__name__)

# Come "premere" un'azione, qualunque sia il tipo di entita' (brand-agnostico):
# su Vimar l'apriporta e' un button, su Dahua/altri puo' essere switch, lock, rele'
# o uno script. Per casi esotici basta puntare a uno script.* che fa il lavoro.
PRESS_SERVICE: dict[str, tuple[str, str]] = {
    "button": ("button", "press"),
    "input_button": ("input_button", "press"),
    "switch": ("switch", "turn_on"),
    "light": ("light", "turn_on"),
    "lock": ("lock", "unlock"),
    "cover": ("cover", "open_cover"),
    "script": ("script", "turn_on"),
    "scene": ("scene", "turn_on"),
    "automation": ("automation", "trigger"),
}

IOS = "ios"
ANDROID = "android"
_NO_STATE = ("unavailable", "unknown")


def _svc_name(service) -> str:
    """Nome canonico del servizio notify, come lo usa HA (senza dominio, minuscolo):
    "notify.Mobile_App_X" -> "mobile_app_x"."""
    return str(service or "").strip().split(".")[-1].lower()


def _platform(entry: ConfigEntry) -> str | None:
    """iOS o Android, dalla registrazione dell'app Companion (None = non si sa)."""
    app_id = str(entry.data.get("app_id") or "")
    if app_id.startswith("io.robbie.HomeAssistant"):
        return IOS
    if app_id.startswith("io.homeassistant.companion.android"):
        return ANDROID
    if str(entry.data.get("manufacturer") or "") == "Apple":
        return IOS
    return None


def _action(base: str, code: str) -> str:
    return f"{base}{ACTION_CODE_SEP}{code}"


def _answer_uri(dash: str, ring_ms: int) -> str:
    """Plancia con il segno "rispondi" e l'ora della suonata (letti e tolti dal guardiano)."""
    sep = "&" if "?" in dash else "?"
    return f"{dash}{sep}{ANSWER_PARAM}={ANSWER_PARAM_VALUE}&{ANSWER_PARAM_TS}={ring_ms}"


class NotifyManager:
    """Ascolta la chiamata e dispatcha le notifiche azionabili."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self._unsub: list = []
        self._last_floor: float | None = None  # ultimo fuoriporta (monotonic), per il debounce
        self._last_kiosk: float | None = None  # ultima sveglia kiosk (monotonic), anti-raffica
        self._ring_at: float | None = None  # ultima notifica di chiamata (monotonic)
        # Codici dei pulsanti: codice -> {svc, until (monotonic), used (azioni gia' eseguite:
        # un evento doppio non preme due volte)}.
        self._codes: dict[str, dict] = {}
        self._warned: set[str] = set()  # destinatari gia' segnalati nel log come non-Companion
        # Cresce a ogni suonata e a ogni clear: una notifica di chiamata Android ancora in attesa
        # dell'istantanea non parte piu' se nel frattempo e' stata tolta o sostituita.
        self._gen = 0
        # Notifiche di risveglio dei kiosk in giro, per tag: quando sono partite (monotonic) e la
        # cancellazione programmata (da annullare se ne parte un'altra).
        self._wake_at: dict[str, float] = {}
        self._wake_timer: dict[str, object] = {}
        # A chi e' arrivata: la cancellazione va a loro, anche se nel frattempo la lista dei
        # kiosk e' cambiata.
        self._wake_to: dict[str, list[str]] = {}

    def _opt(self, key: str, default):
        """Legge un'opzione (options prevale su data, poi default)."""
        if key in self.entry.options:
            return self.entry.options[key]
        return self.entry.data.get(key, default)

    def _now(self) -> float:
        return self.hass.loop.time()

    def _addon_entity(self, key: str) -> str | None:
        """Entita' del ponte risolta per unique_id (None senza ponte o se non registrata)."""
        if not uses_addon({**self.entry.data, **self.entry.options}):
            return None
        dom, uid = ADDON_UNIQUE_IDS.get(key, (None, None))
        return er.async_get(self.hass).async_get_entity_id(dom, "mqtt", uid) if uid else None

    async def async_start(self) -> None:
        call_sensor = self._opt(CONF_CALL_SENSOR, DEFAULT_CALL_SENSOR)
        self._unsub.append(
            async_track_state_change_event(self.hass, [call_sensor], self._on_call_state)
        )
        self._unsub.append(self.hass.bus.async_listen(EVENT_ACTION, self._on_action))
        # Rispondi: dalla notifica apre la plancia, quindi la risposta la preme la plancia (o la
        # card), non questa integrazione. Si guarda il pulsante di risposta (lo stato di un button
        # e' l'ora dell'ultima pressione): quando cambia, la notifica si toglie da tutti i telefoni.
        # Col ponte si guarda anche il pulsante risolto per unique_id, quello che usa la plancia.
        answers = {e for e in (self._ent(CONF_ANSWER_BUTTON), self._addon_entity("answer")) if e}
        if answers:
            self._unsub.append(
                async_track_state_change_event(self.hass, sorted(answers), self._on_answered)
            )
        # Fuoriporta (campanello alla porta di casa, solo col ponte/plugin Vimar): EVENT
        # risolto per unique_id. Assente (altre marche / add-on senza plugin) -> nessun ascolto.
        floor = self._addon_entity("floor_ring")
        if floor:
            self._unsub.append(
                async_track_state_change_event(self.hass, [floor], self._on_floor_ring)
            )
            _LOGGER.debug("Nexus Videocitofono: fuoriporta in ascolto su %s", floor)
        _LOGGER.debug("Nexus Videocitofono in ascolto su %s", call_sensor)

    @callback
    def async_stop(self) -> None:
        while self._unsub:
            self._unsub.pop()()
        for annulla in self._wake_timer.values():
            annulla()
        self._wake_timer.clear()
        # Una ricarica (opzioni salvate) non lascia sui kiosk un risveglio in giro: il gestore
        # nuovo non lo conosce. Al riavvio di HA lo sostituisce la suonata dopo (stesso tag).
        for tag in list(self._wake_at):
            self.hass.async_create_background_task(
                self._clear_wake(tag), f"nexus_videocitofono_clear_{tag}"
            )

    # ------------------------------------------------------------------ telefoni
    def _mobile_entries(self, name: str, loaded_only: bool = True) -> list[ConfigEntry]:
        """Registrazioni Companion del servizio notify `name`.

        Il nome lo calcola come HA: slugify("mobile_app_" + device_name della registrazione).
        Due telefoni con lo stesso nome finiscono nello stesso servizio: tornano entrambi.
        """
        out = []
        for e in self.hass.config_entries.async_entries("mobile_app"):
            if loaded_only and e.state is not ConfigEntryState.LOADED:
                continue
            dn = e.data.get("device_name")
            if dn and slugify(f"mobile_app_{dn}") == name:
                out.append(e)
        return out

    def _platform_of(self, name: str) -> str | None:
        found = {_platform(e) for e in self._mobile_entries(name)}
        return found.pop() if len(found) == 1 else None

    def _users_of(self, name: str) -> set[str]:
        return {
            e.data["user_id"]
            for e in self._mobile_entries(name, loaded_only=False)
            if e.data.get("user_id")
        }

    def _kiosk_names(self) -> set[str]:
        return {_svc_name(t) for t in self._opt(CONF_KIOSK_TARGETS, []) or [] if t}

    def _targets(self) -> list[str]:
        names = []
        for svc in self._opt(CONF_NOTIFY_TARGETS, []) or []:
            name = _svc_name(svc)
            if name and name not in names:
                names.append(name)
                if name not in self._warned and not self._mobile_entries(name, loaded_only=False):
                    self._warned.add(name)
                    _LOGGER.warning(
                        "Nexus Videocitofono: notify.%s non e' un'app Companion registrata (un "
                        "gruppo?): niente anteprima, e i pulsanti valgono col solo codice della "
                        "notifica, senza il controllo dell'utente",
                        name,
                    )
        return names

    # ------------------------------------------------------------------ codici
    def _new_code(self, name: str) -> str:
        now = self._now()
        for c in [c for c, r in self._codes.items() if r["until"] <= now]:
            del self._codes[c]
        code = secrets.token_urlsafe(9)  # 12 caratteri [A-Za-z0-9_-]
        self._codes[code] = {"svc": name, "until": now + ACTION_CODE_TTL_SEC, "used": set()}
        return code

    # ------------------------------------------------------------------ anteprima
    def _azione(self, key: str, conf: str) -> str | None:
        """Entita' di un'azione (Rispondi, Apriporta, Riaggancia): col ponte la sua, risolta per
        unique_id come nel WS di card e guardiano (le entita' del ponte vincono); senza, quella
        delle opzioni."""
        return self._addon_entity(key) or self._ent(conf)

    def _ent(self, key: str):
        """Entita' di un'azione dalle opzioni; vuota/assente -> None (nessuna azione)."""
        return self.entry.options.get(key) or None

    def _cam_ok(self, camera: str | None) -> bool:
        if not camera:
            return False
        st = self.hass.states.get(camera)
        return st is not None and st.state not in _NO_STATE

    def _call_camera(self) -> str | None:
        """Telecamera dell'anteprima della targa (None = niente anteprima).

        Quella scelta nelle opzioni, se c'e' adesso. Senza scelta e col ponte, lo stream
        dell'integrazione, ma solo se la marca ha il video prima della risposta (attributo
        preview_before_answer del sensore Stato: falso su Vimar, dove prima della risposta lo
        stream e' nero). Lo stream del ponte non da' istantanee: su Android niente immagine
        (la verifica dell'istantanea fallisce), su iOS il video dal vivo tenendo premuto.
        """
        cam = self._ent(CONF_CAMERA)
        if cam:
            return cam if self._cam_ok(cam) else None
        status = self._addon_entity("status_sensor")
        if not status:
            return None
        st = self.hass.states.get(status)
        if st is None or st.state in _NO_STATE or st.attributes.get("preview_before_answer") is False:
            return None
        cam = er.async_get(self.hass).async_get_entity_id(
            "camera", DOMAIN, f"{self.entry.entry_id}_camera"
        )
        return cam if self._cam_ok(cam) else None

    async def _snapshot_ok(self, camera: str) -> bool:
        """L'istantanea arriva entro PREVIEW_CHECK_SEC? Android la scarica prima di mostrare la
        notifica: con una telecamera lenta o senza istantanee la notifica parte senza."""
        try:
            from homeassistant.components.camera import async_get_image

            async with asyncio.timeout(PREVIEW_CHECK_SEC):
                img = await async_get_image(self.hass, camera)
            return bool(img and img.content)
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Nexus Videocitofono: istantanea di %s non pronta: %s", camera, err)
            return False

    async def _deliver(self, items: list[tuple[str, dict]], camera: str | None) -> None:
        """Manda le notifiche con l'anteprima per piattaforma. iOS (e telefoni sconosciuti):
        subito, iOS con il video dal vivo tenendo premuto (attachment lazy: senza, l'app
        scaricherebbe l'istantanea PRIMA di mostrare la notifica). Android: dopo la verifica
        dell'istantanea, con l'immagine se e' arrivata in tempo."""
        android: list[tuple[str, dict]] = []
        for name, payload in items:
            platform = self._platform_of(name) if camera else None
            if platform == ANDROID:
                android.append((name, payload))
                continue
            if platform == IOS:
                payload["data"]["entity_id"] = camera
                payload["data"]["attachment"] = {"lazy": True}
            await self._call_notify(name, payload)
        if not android:
            return
        gen = self._gen
        image = f"/api/camera_proxy/{camera}" if await self._snapshot_ok(camera) else None
        for name, payload in android:
            if self._gen != gen and payload["data"].get("tag") == NOTIFY_TAG:
                # Durante l'attesa qualcuno ha risposto o premuto un pulsante (clear gia' partito),
                # oppure e' arrivata un'altra suonata: questa notifica resterebbe orfana.
                continue
            if image:
                payload["data"]["image"] = image
            await self._call_notify(name, payload)

    # ------------------------------------------------------------------ suonata
    async def _on_call_state(self, event: Event) -> None:
        new = event.data.get("new_state")
        old = event.data.get("old_state")
        if new is None:
            return
        # Fine della chiamata (anche un buco del sensore): via la notifica di risveglio dei kiosk.
        if old is not None and old.state == "on" and new.state != "on":
            await self._end_wake(KIOSK_WAKE_TAG)
            return
        # Solo sul fronte di salita della suonata. Non togliamo la notifica quando il
        # sensore torna a OFF: cosi' funziona sia coi sensori "di stato" (Vimar, resta ON
        # per tutta la chiamata) sia con quelli "a impulso" (un campanello che pulsa
        # ON/OFF). La notifica si chiude quando si preme un'azione o qualcuno risponde,
        # oppure viene sostituita dalla suonata successiva (stesso tag).
        if not (new.state == "on" and (old is None or old.state != "on")):
            return
        # Sveglia il kiosk PRIMA e INDIPENDENTEMENTE da enable_notify: un tablet a muro
        # di solito non riceve la notifica ma deve mostrare la plancia.
        await self._wake_kiosk(KIOSK_WAKE_TAG)
        if not self._opt(CONF_ENABLE_NOTIFY, True):
            return
        await self._send()

    def _common_data(self, name: str, dash: str | None) -> dict:
        """Chiavi che dipendono dal telefono: tocco sulla notifica e banner dei kiosk."""
        data: dict = {}
        if dash:
            # iOS: url a dizionario con la sola chiave "_" = vale SOLO per il tocco sulla notifica.
            # Come stringa varrebbe anche per i pulsanti senza uri proprio (Apriporta, Riaggancia),
            # che aprirebbero la plancia. Android legge clickAction (il relay toglie url).
            data["url"] = {"_": dash}
            data["clickAction"] = dash
        if name in self._kiosk_names():
            data["presentation_options"] = list(KIOSK_PRESENTATION)
        return data

    def _notify_data(self, name: str, code: str, ring_ms: int) -> dict:
        dash = notify_dashboard(self.entry.options)
        answer = self._azione("answer", CONF_ANSWER_BUTTON)
        door = self._azione("door", CONF_DOOR_BUTTON)
        hangup = self._azione("hangup", CONF_HANGUP_BUTTON)
        # Mostra SOLO le azioni che esistono davvero (brand-agnostico).
        actions = []
        # Rispondi: apre la plancia (l'app in primo piano); il guardiano apre la plancia della
        # chiamata e la risposta parte dal tocco su Rispondi, dove l'audio puo' partire. Una
        # risposta premuta dalla notifica, in background, prenderebbe la chiamata senza che
        # l'utente senta o veda niente. Senza plancia resta il pulsante di risposta diretto.
        if dash:
            actions.append({"action": "URI", "title": "Rispondi", "uri": _answer_uri(dash, ring_ms)})
        elif answer:
            actions.append({"action": _action(ACTION_ANSWER, code), "title": "Rispondi"})
        if door:
            actions.append({"action": _action(ACTION_DOOR, code), "title": "Apriporta"})
        if hangup:
            actions.append({"action": _action(ACTION_HANGUP, code), "title": "Riaggancia"})
        data: dict = {
            "tag": NOTIFY_TAG,
            "channel": "Videocitofono",
            "importance": "high",
            "priority": "high",
            "ttl": 0,
            "sticky": True,
            "notification_icon": "mdi:doorbell-video",
            "actions": actions,
            "push": self._push_ios(self._opt(CONF_IOS_SOUND_CALL, DEFAULT_IOS_SOUND_CALL)),
        }
        data.update(self._common_data(name, dash))
        return data

    def _push_ios(self, sound: str) -> dict:
        """Dict `push` (iOS) con suoneria + notifica critica, dalle opzioni. Android ignora
        `push` (usa i canali di notifica), quindi non ne risente. Il valore `default` (o un
        campo vuoto) = suono standard di sistema; un altro nome = quel file importato nella
        app Companion iOS (se non importato, iOS usa comunque lo standard)."""
        # Mai stringa vuota: con la notifica critica `name` DEVE esserci, altrimenti rischia di
        # restare MUTA (la doc Companion per gli avvisi critici usa sempre `name`, default
        # "default"). Il campo Optional, se svuotato, torna al .wav di default: per il "suono di
        # sistema" l'utente scrive `default`, non lascia vuoto.
        sound = (sound or "").strip() or "default"
        if self._opt(CONF_IOS_CRITICAL, DEFAULT_IOS_CRITICAL):
            try:
                volume = float(self._opt(CONF_IOS_VOLUME, DEFAULT_IOS_VOLUME))
            except (TypeError, ValueError):
                volume = DEFAULT_IOS_VOLUME
            return {
                "interruption-level": "critical",
                "sound": {"name": sound, "critical": 1, "volume": max(0.0, min(1.0, volume))},
            }
        return {"interruption-level": "time-sensitive", "sound": sound}

    async def _send(self) -> None:
        self._gen += 1
        self._ring_at = self._now()
        ring_ms = int(dt_util.utcnow().timestamp() * 1000)
        title = self._opt(CONF_TITLE, DEFAULT_TITLE)
        message = self._opt(CONF_MESSAGE, DEFAULT_MESSAGE)
        items = [
            (name, {"title": title, "message": message,
                    "data": self._notify_data(name, self._new_code(name), ring_ms)})
            for name in self._targets()
        ]
        await self._deliver(items, self._call_camera())

    async def _clear(self) -> None:
        self._gen += 1
        payload = {"message": "clear_notification", "data": {"tag": NOTIFY_TAG}}
        for name in self._targets():
            await self._call_notify(name, payload)
        await self._clear_wake(KIOSK_WAKE_TAG)

    async def _on_answered(self, event: Event) -> None:
        """Il pulsante di risposta e' stato premuto (dalla plancia, dalla card o dalla notifica):
        la notifica di chiamata si toglie da tutti i telefoni, come quando si preme un suo pulsante."""
        new = event.data.get("new_state")
        old = event.data.get("old_state")
        # Una pressione cambia lo stato; il ritorno da "non disponibile" (riavvio) non e' una
        # pressione. "unknown" -> ora invece si': un button mai premuto e' "unknown".
        if new is None or old is None or new.state in _NO_STATE or old.state == "unavailable":
            return
        if new.state == old.state:
            return
        # Il risveglio dei kiosk si toglie con la risposta anche a notifiche spente (non prima
        # di KIOSK_WAKE_MIN_SEC, perche' arrivi). Con le notifiche, _clear lo toglie subito.
        if KIOSK_WAKE_TAG in self._wake_at:
            await self._end_wake(KIOSK_WAKE_TAG)
        if self._ring_at is None or self._now() - self._ring_at > ANSWER_CLEAR_SEC:
            return
        self._ring_at = None  # una volta per suonata
        await self._clear()

    # ------------------------------------------------------------------ fuoriporta
    async def _on_floor_ring(self, event: Event) -> None:
        """EVENT "Fuoriporta": notifica DISTINTA dalla targa, col debounce (il core non lo fa)."""
        new = event.data.get("new_state")
        old = event.data.get("old_state")
        if new is None or new.state in ("unknown", "unavailable"):
            return
        # Un EVENT entity "spara" cambiando stato (timestamp del fire): solo un cambio verso un
        # timestamp nuovo con event_type "ring".
        if old is not None and old.state == new.state:
            return
        if (new.attributes.get("event_type") or "ring") != "ring":
            return
        # Niente falsi positivi da restore/avvio: l'EVENT conserva l'ultimo timestamp, che al
        # riavvio puo' rifiltrare come "cambio" -> notifica solo se il fire e' RECENTE.
        ts = dt_util.parse_datetime(new.state)
        if ts is None or (dt_util.utcnow() - ts).total_seconds() > 30:
            return
        # Da qui: un fuoriporta GENUINO e recente. Sveglia il kiosk INDIPENDENTEMENTE da
        # enable_notify (anti-raffica proprio), poi la notifica col suo debounce.
        await self._wake_kiosk(KIOSK_WAKE_FLOOR_TAG, str(new.attributes.get("msg") or "").strip())
        if not self._opt(CONF_ENABLE_NOTIFY, True):
            return
        # DEBOUNCE: un altro ring entro FLOOR_DEBOUNCE_SEC (rimbalzi/doppi invii) si ignora.
        now = self.hass.loop.time()
        if self._last_floor is not None and (now - self._last_floor) < FLOOR_DEBOUNCE_SEC:
            return
        self._last_floor = now
        await self._send_floor(str(new.attributes.get("msg") or "").strip())

    async def _send_floor(self, msg: str) -> None:
        dash = notify_dashboard(self.entry.options)
        camera = self._ent(CONF_FLOOR_CAMERA)
        title = DEFAULT_FLOOR_TITLE + (f": {msg}" if msg else "")
        items = []
        for name in self._targets():
            data: dict = {
                "tag": FLOOR_NOTIFY_TAG,  # tag DIVERSO dalla targa: non la sostituisce ne' la cancella
                "channel": "Fuoriporta",
                "importance": "high",
                "priority": "high",
                "ttl": 0,
                "notification_icon": "mdi:doorbell",
                "push": self._push_ios(self._opt(CONF_IOS_SOUND_FLOOR, DEFAULT_IOS_SOUND_FLOOR)),
            }
            data.update(self._common_data(name, dash))
            # NESSUNA azione: il fuoriporta non ha rispondi/apriporta propri.
            items.append((name, {"title": title, "message": DEFAULT_FLOOR_MESSAGE, "data": data}))
        await self._deliver(items, camera if self._cam_ok(camera) else None)

    async def _wake_kiosk(self, tag: str, floor_msg: str = "") -> None:
        """Sveglia i kiosk (iPad/tablet a muro in modalita' kiosk della Companion) all'inizio
        della suonata, con anti-raffica (una sola sveglia per suonata). INDIPENDENTE da
        enable_notify: un tablet a muro di solito non riceve la notifica ma deve mostrare la
        plancia. Il message "kiosk_hide_screensaver" toglie lo screensaver; una notifica di
        risveglio accende lo schermo di un iPad in standby (il comando da solo no), tranne dove
        arriva gia' la notifica della suonata. Consegna locale solo col Local Push della
        Companion (indirizzo interno e rete Wi-Fi impostati nell'app), altrimenti dal servizio
        push (internet). Niente "show" a fine chiamata (lo screensaver torna col timer del
        kiosk); l'autoaccensione non passa di qui (non suona)."""
        targets = self._opt(CONF_KIOSK_TARGETS, [])
        if not targets:
            return
        now = self.hass.loop.time()
        if self._last_kiosk is not None and (now - self._last_kiosk) < KIOSK_DEBOUNCE_SEC:
            return
        self._last_kiosk = now
        # Chi riceve la notifica della suonata e' gia' svegliato da quella: niente doppione.
        gia = set(self._targets()) if self._opt(CONF_ENABLE_NOTIFY, True) else set()
        payload = None
        for svc in targets:
            await self._call_notify(svc, {"message": KIOSK_HIDE_MESSAGE})
            name = _svc_name(svc)
            if not name or name in gia:
                continue
            if payload is None:
                payload = self._wake_payload(tag, floor_msg)
                self._cancel_wake_timer(tag)
                self._wake_at[tag] = now
            ricevuti = self._wake_to.setdefault(tag, [])
            if name not in ricevuti:
                ricevuti.append(name)
            await self._call_notify(name, {**payload, "data": dict(payload["data"])})
        # Il fuoriporta non ha una fine: la sua notifica di risveglio dura KIOSK_WAKE_MIN_SEC.
        if payload is not None and tag == KIOSK_WAKE_FLOOR_TAG:
            await self._end_wake(tag)

    def _wake_payload(self, tag: str, floor_msg: str) -> dict:
        floor = tag == KIOSK_WAKE_FLOOR_TAG
        if floor:
            title = DEFAULT_FLOOR_TITLE + (f": {floor_msg}" if floor_msg else "")
            message = DEFAULT_FLOOR_MESSAGE
            sound = self._opt(CONF_IOS_SOUND_FLOOR, DEFAULT_IOS_SOUND_FLOOR)
        else:
            title = self._opt(CONF_TITLE, DEFAULT_TITLE)
            message = self._opt(CONF_MESSAGE, DEFAULT_MESSAGE)
            sound = self._opt(CONF_IOS_SOUND_CALL, DEFAULT_IOS_SOUND_CALL)
        data: dict = {
            "tag": tag,
            "channel": KIOSK_WAKE_CHANNEL,  # Android: canale proprio, silenziabile a parte
            "importance": "high",
            "priority": "high",
            "ttl": 0,
            "notification_icon": "mdi:doorbell" if floor else "mdi:doorbell-video",
            # App in primo piano (tablet gia' sveglio): niente banner sopra la plancia. Il suono
            # resta, perche' la Companion lo aggiunge quando la notifica ne ha uno: in Accesso
            # Guidato iOS non lo fa sentire e suona solo la pagina, fuori si sentono tutti e due.
            # In standby arriva normale e accende lo schermo.
            "presentation_options": list(KIOSK_WAKE_PRESENTATION),
            # iOS: come la notifica della suonata (critica di default, passa il «Non disturbare»).
            # In Accesso Guidato iOS non la fa suonare; fuori, il suono una volta.
            "push": self._push_ios(sound),
        }
        dash = notify_dashboard(self.entry.options)
        if dash:
            data["url"] = {"_": dash}  # il tocco apre la plancia, come la notifica della suonata
            data["clickAction"] = dash
        return {"title": title, "message": message, "data": data}

    def _cancel_wake_timer(self, tag: str) -> None:
        annulla = self._wake_timer.pop(tag, None)
        if annulla:
            annulla()

    async def _end_wake(self, tag: str) -> None:
        """Fine della suonata: la notifica di risveglio si cancella, ma non prima di
        KIOSK_WAKE_MIN_SEC dalla partenza (deve arrivare e accendere lo schermo)."""
        at = self._wake_at.get(tag)
        if at is None:
            return
        resto = at + KIOSK_WAKE_MIN_SEC - self._now()
        if resto <= 0:
            await self._clear_wake(tag)
            return
        self._cancel_wake_timer(tag)

        async def _scaduto(_now) -> None:
            self._wake_timer.pop(tag, None)
            await self._clear_wake(tag)

        self._wake_timer[tag] = async_call_later(self.hass, resto, _scaduto)

    async def _clear_wake(self, tag: str) -> None:
        """Toglie la notifica di risveglio dai kiosk che l'hanno ricevuta (se ne e' partita una)."""
        self._cancel_wake_timer(tag)
        self._wake_at.pop(tag, None)
        ricevuti = self._wake_to.pop(tag, [])  # vuoto se non e' partito nessun risveglio
        payload = {"message": "clear_notification", "data": {"tag": tag}}
        for name in ricevuti:
            await self._call_notify(name, payload)

    async def _call_notify(self, service: str, payload: dict) -> None:
        service = _svc_name(service)  # accetta "notify.mobile_app_x" o "mobile_app_x"
        if not service:
            return
        try:
            await self.hass.services.async_call("notify", service, payload, blocking=False)
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Nexus Videocitofono: notify.%s fallito: %s", service, err)

    async def _activate(self, entity: str) -> None:
        """"Preme" un'entita' qualsiasi col servizio giusto per il suo dominio."""
        if not entity:
            return
        domain = entity.split(".")[0]
        svc = PRESS_SERVICE.get(domain)
        if svc is None:
            _LOGGER.warning(
                "Nexus Videocitofono: non so come attivare %s (dominio %s); "
                "usa uno script.* se serve",
                entity,
                domain,
            )
            return
        try:
            await self.hass.services.async_call(
                svc[0], svc[1], {"entity_id": entity}, blocking=False
            )
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Nexus Videocitofono: %s.%s su %s fallito: %s", svc[0], svc[1], entity, err)

    # ------------------------------------------------------------------ pulsanti
    async def _on_action(self, event: Event) -> None:
        raw = str(event.data.get("action") or "")
        base, _, code = raw.partition(ACTION_CODE_SEP)
        mapping = {
            ACTION_ANSWER: self._azione("answer", CONF_ANSWER_BUTTON),
            ACTION_DOOR: self._azione("door", CONF_DOOR_BUTTON),
            ACTION_HANGUP: self._azione("hangup", CONF_HANGUP_BUTTON),
        }
        if base not in mapping:
            return  # azioni d'altri, o l'evento "URI" che iOS manda col Rispondi: non sono nostre
        # Qui si apre un cancello: l'azione vale solo col codice di una suonata recente, dato a
        # un telefono scelto, e mandata dall'utente HA di quel telefono.
        rec = self._codes.get(code) if code else None
        if rec is None or rec["until"] <= self._now():
            _LOGGER.info(
                "Nexus Videocitofono: %s ignorato, notifica scaduta (oltre %s s dalla suonata) "
                "o di una versione precedente",
                base,
                ACTION_CODE_TTL_SEC,
            )
            return
        # L'utente HA di chi ha mandato l'evento lo decide HA (registrazione dell'app, webhook
        # fire_event), non il telefono. Un evento senza utente non viene da un'app: mai valido.
        uid = event.context.user_id if event.context else None
        users = self._users_of(rec["svc"])
        if uid is None or (users and uid not in users):
            _LOGGER.warning(
                "Nexus Videocitofono: %s ignorato, il codice era di notify.%s ma l'evento viene "
                "da un altro utente",
                base,
                rec["svc"],
            )
            return
        if base in rec["used"]:
            _LOGGER.debug("Nexus Videocitofono: %s doppio da notify.%s, ignorato", base, rec["svc"])
            return
        rec["used"].add(base)
        _LOGGER.debug("Nexus Videocitofono: %s dalla notifica di notify.%s", base, rec["svc"])
        await self._activate(mapping[base])
        self._ring_at = None  # notifica tolta qui: la pressione del pulsante non la ritoglie
        await self._clear()
