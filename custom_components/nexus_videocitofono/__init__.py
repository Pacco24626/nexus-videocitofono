"""Nexus Videocitofono — integrazione brand-agnostica per videocitofoni IP.

Si appoggia alle entita' che il videocitofono espone a Home Assistant (sensore di
chiamata, pulsanti, stream) e aggiunge le funzioni d'uso:
- A: notifica azionabile sul telefono quando suonano;
- B: la plancia che compare DA SOLA sui dispositivi scelti quando suonano
     (guardiano caricato su ogni pannello, come il tastierino allarme in preallarme).
Tutto configurabile dal pannello Opzioni.
"""
from __future__ import annotations

from functools import partial
import hashlib
import logging
import os
from urllib.parse import quote

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.start import async_at_started
from homeassistant.util import dt as dt_util

from .const import (
    ADDON_UNIQUE_IDS,
    CONF_ANSWER_BUTTON,
    CONF_CALL_SENSOR,
    CONF_CAMERA,
    CONF_DASHBOARD_PATH,
    CONF_DOOR_BUTTON,
    CONF_FLOOR_CAMERA,
    CONF_FLOOR_DOOR,
    CONF_FLOOR_TIMEOUT,
    CONF_HANGUP_BUTTON,
    CONF_IOS_SOUND_CALL,
    CONF_IOS_SOUND_FLOOR,
    CONF_RING_HOLD_SEC,
    CONF_TALK_TIMEOUT,
    CONF_TITLE,
    CONF_USE_ADDON,
    DEFAULT_CALL_SENSOR,
    DEFAULT_FLOOR_TIMEOUT,
    DEFAULT_FLOOR_TITLE,
    DEFAULT_IOS_SOUND_CALL,
    DEFAULT_IOS_SOUND_FLOOR,
    DEFAULT_RING_HOLD_SEC,
    DEFAULT_TALK_TIMEOUT,
    DEFAULT_TITLE,
    BUNDLED_SOUNDS,
    DOMAIN,
    GUARDIAN_URL,
    SOUNDS_DIR,
    SOUNDS_URL,
    VERSION,
    WS_CONFIG,
    notify_dashboard,
    uses_addon,
)
from .dashboard import async_ascolta_modifiche, async_assicura_dashboard
from .notify_manager import NotifyManager

_LOGGER = logging.getLogger(__name__)
_FRONTEND = f"{DOMAIN}_frontend_registered"
_WS = f"{DOMAIN}_ws_registered"
_SOUNDS_WWW = f"{DOMAIN}_suoni_www"  # nome del suono dell'utente -> si puo' servire da /local?
_SOUNDS_WARNED = f"{DOMAIN}_suoni_avvisati"  # avvisi gia' scritti nel registro (uno per nome)
# Versione del guardiano registrata come modulo del frontend (il «v» del suo indirizzo): una
# pagina che ne ha caricato un'altra si ricarica da sola, a riposo (vedi guardian.js).
_GUARDIAN_V = f"{DOMAIN}_guardian_v"


@callback
def resolve_addon(hass: HomeAssistant) -> dict[str, str]:
    """entity_id REALI delle entita' dell'add-on, risolti per UNIQUE_ID (platform mqtt).

    Gli entity_id non sono deducibili dal nome (HA puo' conservare vecchi id), quindi
    si parte sempre dagli unique_id stabili. Chiavi assenti = entita' non (ancora)
    registrata.
    """
    reg = er.async_get(hass)
    out: dict[str, str] = {}
    for key, (domain, uid) in ADDON_UNIQUE_IDS.items():
        eid = reg.async_get_entity_id(domain, "mqtt", uid)
        if eid:
            out[key] = eid
    return out


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Avvia l'integrazione."""
    manager = NotifyManager(hass, entry)
    await manager.async_start()
    # Con l'add-on (use_addon ON) esponiamo anche la camera "intercom".
    platforms = [Platform.CAMERA] if uses_addon(entry.options) else []
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = {
        "manager": manager,
        "platforms": platforms,  # salvato: l'unload deve usare lo STESSO set
    }
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    await _async_check_sounds(hass, entry)
    await _async_register_frontend(hass)
    _async_register_ws(hass)
    # Dashboard «Videocitofono»: creata se manca, a HA avviato (lovelace pronto). Best-effort.
    entry.async_on_unload(async_ascolta_modifiche(hass, entry))
    entry.async_on_unload(async_at_started(hass, partial(_async_dashboard, entry)))
    if platforms:
        await hass.config_entries.async_forward_entry_setups(entry, platforms)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Ferma l'integrazione (il guardiano frontend resta registrato finche' si riavvia)."""
    data = hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
    if not data:
        return True
    platforms = data.get("platforms") or []
    if platforms:
        await hass.config_entries.async_unload_platforms(entry, platforms)
    manager: NotifyManager | None = data.get("manager")
    if manager is not None:
        manager.async_stop()
    return True


async def _async_dashboard(entry: ConfigEntry, hass: HomeAssistant) -> None:
    """Crea o verifica la dashboard della plancia: un errore qui non deve fermare niente."""
    try:
        await async_assicura_dashboard(hass, entry)
    except Exception as err:  # noqa: BLE001
        _LOGGER.warning("Nexus Videocitofono: controllo della dashboard non riuscito: %s", err)


async def _async_sync_addon_timeout(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Allinea `talk_timeout_s` nelle opzioni dell'add-on (via Supervisor) alla scelta dell'utente.

    BEST-EFFORT: qualsiasi errore viene solo loggato, non deve mai rompere il setup. Scrive e
    riavvia l'add-on SOLO se: use_addon ON, siamo su HAOS/Supervisor, l'add-on esiste, ha gia' il
    campo talk_timeout_s nello schema (>=0.3.4) e il valore e' DIVERSO (cosi' al default non si
    tocca nulla e non si riavvia l'add-on inutilmente).
    """
    opt = dict(entry.options)
    if not uses_addon(opt):
        return
    timeout = int(opt.get(CONF_TALK_TIMEOUT, DEFAULT_TALK_TIMEOUT))
    try:
        # Supervisor presente? Gate robusto che non dipende da import che cambiano di
        # versione: in HA 2026.11 `is_hassio` e' sparito da components.hassio (ora in
        # helpers.hassio) -> uso hass.config.components, che vale su tutte le versioni.
        if "hassio" not in hass.config.components:
            return
        try:  # get_supervisor_info: regge sia la nuova (helpers) che la vecchia collocazione
            from homeassistant.helpers.hassio import get_supervisor_info
        except ImportError:
            from homeassistant.components.hassio import get_supervisor_info
        info = get_supervisor_info(hass) or {}
        slug = next(
            (
                a["slug"]
                for a in info.get("addons", [])
                if str(a.get("slug", "")).endswith("_vimar_vdc_intercom")
            ),
            None,
        )
        if not slug:
            return
        try:
            from homeassistant.helpers.hassio.addon_manager import AddonManager
        except ImportError:
            try:
                from homeassistant.components.hassio import AddonManager
            except ImportError:
                from homeassistant.components.hassio.addon_manager import AddonManager

        mgr = AddonManager(hass, _LOGGER, "Nexus Videocitofono (ponte)", slug)
        addon = await mgr.async_get_addon_info()
        options = dict(addon.options or {})
        if "talk_timeout_s" not in options:
            return  # add-on troppo vecchio: non infilare una chiave fuori schema
        if options.get("talk_timeout_s") == timeout:
            return  # gia' allineato
        options["talk_timeout_s"] = timeout
        await mgr.async_set_addon_options(options)
        if getattr(addon, "state", None) == "started":
            await mgr.async_restart_addon()
        _LOGGER.info(
            "Nexus Videocitofono: talk_timeout_s=%s scritto nell'add-on %s", timeout, slug
        )
    except Exception as err:  # noqa: BLE001
        _LOGGER.warning(
            "Nexus Videocitofono: sync talk_timeout_s con l'add-on non riuscita: %s", err
        )


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Ricarica quando l'utente cambia le opzioni dal pannello Configura."""
    await _async_sync_addon_timeout(hass, entry)  # propaga la durata max all'add-on (best-effort)
    await hass.config_entries.async_reload(entry.entry_id)


def _file_tag(path: str) -> str:
    """Prime 8 cifre dello SHA-1 del file (nell'executor: lettura da disco)."""
    with open(path, "rb") as f:
        return hashlib.sha1(f.read()).hexdigest()[:8]


async def _async_register_frontend(hass: HomeAssistant) -> None:
    """Serve il guardiano e lo carica su OGNI pannello (via add_extra_js_url)."""
    if hass.data.get(_FRONTEND):
        return
    hass.data[_FRONTEND] = True
    path = os.path.join(os.path.dirname(__file__), "guardian.js")
    suoni = os.path.join(os.path.dirname(__file__), SOUNDS_DIR)
    # Suoni inclusi (dalla 0.3.16): la suoneria della pagina non chiede di copiare niente in
    # /config/www. A parte dal guardiano: se mancassero, il guardiano deve partire lo stesso.
    try:
        await hass.http.async_register_static_paths([StaticPathConfig(SOUNDS_URL, suoni, False)])
    except Exception as err:  # noqa: BLE001
        _LOGGER.warning("Nexus Videocitofono: suoni inclusi non serviti: %s", err)
    try:
        await hass.http.async_register_static_paths(
            [StaticPathConfig(GUARDIAN_URL, path, False)]
        )
        # Impronta del contenuto nell'indirizzo: un guardiano cambiato (anche a parita' di
        # versione, per esempio copiato a mano) non viene servito dalla cache del telefono.
        try:
            tag = await hass.async_add_executor_job(_file_tag, path)
        except OSError:
            tag = ""
        versione = f"{VERSION}-{tag}" if tag else VERSION
        add_extra_js_url(hass, f"{GUARDIAN_URL}?v={versione}")
        hass.data[_GUARDIAN_V] = versione
        _LOGGER.debug("Nexus Videocitofono: guardiano registrato su %s", GUARDIAN_URL)
    except Exception as err:  # noqa: BLE001
        hass.data[_FRONTEND] = False
        _LOGGER.warning("Nexus Videocitofono: guardiano non registrato: %s", err)


def _sound_name(name: object, default: str) -> str:
    """Il file suono di un'opzione iOS: se vale «default» (suono di sistema, che una pagina non
    puo' suonare), se e' vuoto o se contiene un percorso, vale il file predefinito."""
    nome = str(name or "").strip()
    if not nome or nome.lower() == "default" or "/" in nome or "\\" in nome or ".." in nome:
        nome = default
    return nome


def _page_sound(name: object, default: str, in_www: dict[str, bool] | None = None) -> str:
    """Indirizzo del file suono per la pagina. I suoni inclusi si servono dall'integrazione; un
    nome diverso e' un file dell'utente in /config/www (/local). Se all'avvio quel file non si
    poteva servire (`in_www`: non c'era, per esempio un suono importato solo nella app
    Companion, o /local non ancora servito) la pagina usa il predefinito, invece di restare
    muta su un indirizzo che non risponde."""
    nome = _sound_name(name, default)
    if nome not in BUNDLED_SOUNDS and (in_www or {}).get(nome) is False:
        nome = default
    if nome in BUNDLED_SOUNDS:
        return f"{SOUNDS_URL}/{nome}"
    return "/local/" + quote(nome)


def _sounds_in_www(cartella: str, nomi: list[str]) -> dict[str, bool]:
    """Quali suoni dell'utente ci sono davvero in /config/www (nell'executor: disco)."""
    return {n: os.path.isfile(os.path.join(cartella, n)) for n in nomi}


def _local_served(hass: HomeAssistant) -> bool:
    """/local (la cartella www) e' servita? Home Assistant la registra all'avvio, e solo se la
    cartella c'era gia': creata dopo, risponde dal riavvio successivo."""
    try:
        rotte = {getattr(r, "canonical", None) for r in hass.http.app.router.resources()}
    except Exception:  # noqa: BLE001 - struttura interna diversa: non si toglie niente
        return True
    # Senza nemmeno /static (le cartelle del frontend stesso) l'elenco non e' quello atteso.
    return "/local" in rotte or "/static" not in rotte


async def _async_check_sounds(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Guarda una volta (cambiare le opzioni ricarica) se i suoni scelti che non sono fra quelli
    inclusi si possono servire da /config/www; il risultato lo usa il comando WS della
    configurazione. Gli avvisi nel registro una volta sola per nome, finche' HA resta acceso."""
    opt = entry.options
    nomi = sorted({
        n for n in (
            _sound_name(opt.get(CONF_IOS_SOUND_CALL), DEFAULT_IOS_SOUND_CALL),
            _sound_name(opt.get(CONF_IOS_SOUND_FLOOR), DEFAULT_IOS_SOUND_FLOOR),
        ) if n not in BUNDLED_SOUNDS
    })
    trovati: dict[str, bool] = {}
    if nomi:
        try:
            trovati = await hass.async_add_executor_job(_sounds_in_www, hass.config.path("www"), nomi)
        except OSError:
            trovati = {}
    servita = not any(trovati.values()) or _local_served(hass)
    avvisati: set[str] = hass.data.setdefault(_SOUNDS_WARNED, set())
    for nome, c_e in list(trovati.items()):
        if c_e and servita:
            continue
        trovati[nome] = False
        chiave = f"{nome}|{c_e}"
        if chiave in avvisati:
            continue
        avvisati.add(chiave)
        if c_e:
            _LOGGER.warning(
                "Nexus Videocitofono: il suono %s e' in /config/www, ma Home Assistant serve quella "
                "cartella solo se c'era all'avvio: riavvia Home Assistant. Intanto la suoneria dei "
                "tablet usa il suono incluso", nome,
            )
        else:
            _LOGGER.warning(
                "Nexus Videocitofono: il suono %s non e' in /config/www: la suoneria dei tablet usa "
                "il suono incluso (va bene se lo usi solo per la notifica, importato nell'app "
                "Companion). Se lo copi dopo, ricarica l'integrazione o riavvia Home Assistant",
                nome,
            )
    hass.data[_SOUNDS_WWW] = trovati


@callback
def _async_register_ws(hass: HomeAssistant) -> None:
    """Comando WS che da' al guardiano la config corrente (cosa guardare e mostrare)."""
    if hass.data.get(_WS):
        return
    hass.data[_WS] = True

    @websocket_api.websocket_command({vol.Required("type"): WS_CONFIG})
    @callback
    def _ws_config(hass, connection, msg):
        entries = hass.config_entries.async_entries(DOMAIN)
        entry = entries[0] if entries else None
        opt = dict(entry.options) if entry else {}
        hold = opt.get(CONF_RING_HOLD_SEC)
        if hold is None:
            hold = DEFAULT_RING_HOLD_SEC  # 0 e' valido ("chiudi subito"), quindi niente `or`
        use_addon = uses_addon(opt)
        floor_timeout = opt.get(CONF_FLOOR_TIMEOUT)
        try:
            floor_timeout = int(floor_timeout)
        except (TypeError, ValueError):
            floor_timeout = DEFAULT_FLOOR_TIMEOUT
        result = {
            "use_addon": use_addon,  # la card lo usa per decidere se adeguarsi al ponte
            "call_sensor": opt.get(CONF_CALL_SENSOR) or DEFAULT_CALL_SENSOR,
            "answer": opt.get(CONF_ANSWER_BUTTON) or None,
            "door": opt.get(CONF_DOOR_BUTTON) or None,
            "hangup": opt.get(CONF_HANGUP_BUTTON) or None,
            "camera": opt.get(CONF_CAMERA) or None,
            "dashboard": opt.get(CONF_DASHBOARD_PATH) or None,
            "title": opt.get(CONF_TITLE) or DEFAULT_TITLE,
            "hold_sec": hold,
            "status_sensor": None,  # sensore "Stato" dell'add-on (tiene aperto in conversazione)
            "reg_sensor": None,  # sensore "Registrazione SIP" (chip di stato della card)
            "autostart": None,  # button "Autoaccensione" (chiama la targa senza suonata); None se la marca non la supporta
            "talk_timeout_s": opt.get(CONF_TALK_TIMEOUT, DEFAULT_TALK_TIMEOUT),  # durata max conversazione: la plancia ci fa il conto alla rovescia
            "floor_ring": None,  # EVENT "Fuoriporta" (Vimar): la card ne mostra un'indicazione; None se la marca non ce l'ha
            # Riquadro del fuoriporta nel guardiano: telecamera (None = al posto del video la
            # scritta «Qualcuno sta suonando alla porta», solo sui dispositivi abilitati), apriporta
            # facoltativo, chiusura automatica e titolo (lo stesso della notifica del fuoriporta).
            "floor_camera": opt.get(CONF_FLOOR_CAMERA) or None,
            "floor_door": opt.get(CONF_FLOOR_DOOR) or None,
            "floor_timeout_s": max(1, floor_timeout),
            "floor_title": DEFAULT_FLOOR_TITLE,
            # Percorso che apre il tocco sulla notifica (stessa regola di notify_manager): li' il
            # riquadro del fuoriporta compare anche sui dispositivi non abilitati.
            "notify_url": notify_dashboard(opt),
            # Suoneria nella pagina (dalla 0.3.16), sui soli dispositivi col guardiano abilitato:
            # gli stessi file dei suoni iOS della notifica (inclusi, o dell'utente in /local).
            "sound_call": _page_sound(
                opt.get(CONF_IOS_SOUND_CALL), DEFAULT_IOS_SOUND_CALL, hass.data.get(_SOUNDS_WWW)
            ),
            "sound_floor": _page_sound(
                opt.get(CONF_IOS_SOUND_FLOOR), DEFAULT_IOS_SOUND_FLOOR, hass.data.get(_SOUNDS_WWW)
            ),
            # Ora di HA: il guardiano ne ricava lo scarto del proprio orologio, per giudicare
            # quanto e' vecchio un fuoriporta (lo stato dell'EVENT e' l'ora della suonata).
            # Millesimi come lo stato dell'EVENT: Safari (iPhone/iPad) legge sicuro questo formato.
            "now": dt_util.utcnow().isoformat(timespec="milliseconds"),
            # Versione del guardiano che Home Assistant fa caricare adesso (dalla 0.3.16): una
            # pagina aperta prima di un aggiornamento ne ha un'altra e si ricarica da sola.
            "guardian_v": hass.data.get(_GUARDIAN_V),
        }
        # Con l'add-on ON: le sue entita' (risolte per unique_id) VINCONO sui CONF_*
        # manuali, e la camera e' lo stream "intercom" dell'integrazione.
        if use_addon:
            addon = resolve_addon(hass)
            for key in ("call_sensor", "answer", "door", "hangup", "status_sensor", "reg_sensor", "autostart", "floor_ring"):
                if addon.get(key):
                    result[key] = addon[key]
            if entry:
                cam = er.async_get(hass).async_get_entity_id(
                    "camera", DOMAIN, f"{entry.entry_id}_camera"
                )
                if cam:
                    result["camera"] = cam
        connection.send_result(msg["id"], result)

    websocket_api.async_register_command(hass, _ws_config)
