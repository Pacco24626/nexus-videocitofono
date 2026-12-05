"""Dashboard «Videocitofono» creata dall'integrazione quando manca.

Regole, tutte a protezione di cio' che ha fatto il cliente:
- si crea SOLO se al percorso della plancia (opzione dashboard_path) non c'e' niente: ne'
  una dashboard (di archivio o YAML) ne' un altro pannello. La collezione di HA rifiuta da
  se' un percorso gia' usato, e prima di scrivere il contenuto si controlla che sia vuoto;
- UNA volta per percorso: i percorsi gia' visti stanno in .storage/nexus_videocitofono.dashboard,
  cosi' una dashboard cancellata dal cliente non riappare al riavvio successivo;
- una dashboard esistente NON si modifica mai, nemmeno per aggiungere l'interruttore: puo'
  essere in YAML, impaginata a modo suo, o aperta in modifica in quel momento. Se non contiene
  ne' la plancia ne' l'interruttore per-dispositivo, una Riparazione lo dice (sola lettura), e
  si riverifica a ogni salvataggio di quella dashboard.

HA non offre alle integrazioni un'API pubblica per creare dashboard: la collezione delle
dashboard e' una variabile locale del setup di lovelace. Si usa la STESSA collezione
dell'interfaccia, raggiunta dal comando WS «lovelace/dashboards/list» registrato da HA, con
gli stessi controlli (trattino nel percorso, percorso libero). Se un giorno HA cambia e non
la si trova, non si scrive niente e una Riparazione spiega come crearla a mano.
"""
from __future__ import annotations

import asyncio
import inspect
import logging
import re
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.storage import Store

from .const import (
    BRAND_VIMAR,
    CONF_ANSWER_BUTTON,
    CONF_BRAND,
    CONF_CALL_SENSOR,
    CONF_CAMERA,
    CONF_DASHBOARD_PATH,
    CONF_DOOR_BUTTON,
    CONF_HANGUP_BUTTON,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)

PLANCIA = "custom:vimar-videocitofono-card"
GUARDIANO = "custom:nexus-videocitofono-guardian"
TITOLO = "Videocitofono"
ICONA = "mdi:doorbell-video"
VISTA_PREDEFINITA = "citofono"
PANORAMICA = "lovelace"

ISSUE_MANUALE = "dashboard_manuale"
ISSUE_SENZA_INTERRUTTORE = "dashboard_senza_interruttore"

_STORE_KEY = f"{DOMAIN}.dashboard"
_STORE_VERSION = 1
_LOCK = f"{DOMAIN}_dashboard_lock"
_PROPRIO = f"{DOMAIN}_dashboard_scrivo"  # percorso che l'integrazione sta scrivendo adesso
_PANNELLI = "frontend_panels"  # hass.data del frontend, anche dove async_panel_exists manca

# Percorso di una dashboard come lo accetta HA (minuscole, cifre, trattini). Per CREARLA serve
# anche un trattino (HA rifiuta i percorsi di una sola parola); per verificarla no: la
# Panoramica «lovelace» o «map» sono dashboard come le altre.
_URL = re.compile(r"^[a-z0-9]+(?:[-_][a-z0-9]+)*$")
_VISTA = re.compile(r"^[a-z0-9_-]+$")


def percorso(dashboard_path: Any) -> tuple[str, str] | None:
    """(url_path, vista) da «/videocitofono-vimar/citofono»; None se vuoto o malformato."""
    testo = str(dashboard_path or "").strip().strip("/")
    if not testo:
        return None
    parti = testo.split("/")
    url = parti[0]
    if not _URL.match(url):
        return None
    vista = parti[1] if len(parti) > 1 and _VISTA.match(parti[1] or "") else VISTA_PREDEFINITA
    return url, vista


def creabile(url: str) -> bool:
    """HA crea dashboard solo con un trattino nel percorso (come dall'interfaccia)."""
    return "-" in url


def config_plancia(options: dict[str, Any]) -> dict[str, Any]:
    """La plancia, configurata dalle opzioni dell'integrazione.

    `integrazione: true` fa prendere alla card (>= 0.3.7) le entita' dal WS dell'integrazione
    anche senza add-on: cosi' la plancia segue i cambi del pannello Configura, anche di marca,
    senza che l'integrazione debba mai riscrivere la dashboard. Le entita' scritte qui servono
    alle card piu' vecchie. Vimar: bastano i nomi predefiniti della card (entita' del ponte a
    nome fisso). Altre marche: le entita' scelte, e "" dove non ci sono, cosi' la card non
    mostra tasti o interruttori Vimar inesistenti (come la plancia Dahua di casa).
    """
    card: dict[str, Any] = {"type": PLANCIA, "title": TITOLO, "integrazione": True}
    if options.get(CONF_BRAND) == BRAND_VIMAR:
        return card
    card.update(
        {
            "call": options.get(CONF_CALL_SENSOR) or "",
            "answer": options.get(CONF_ANSWER_BUTTON) or "",
            "door": options.get(CONF_DOOR_BUTTON) or "",
            "hangup": options.get(CONF_HANGUP_BUTTON) or "",
            "camera": options.get(CONF_CAMERA) or "",
            "sip": "",
            "dnd": "",
            "voicemail": "",
        }
    )
    return card


def config_dashboard(options: dict[str, Any], vista: str) -> dict[str, Any]:
    """Una vista con la plancia e, SOTTO, l'interruttore per-dispositivo.

    In una pila verticale: in una vista a colonne (masonry) due card separate finirebbero
    affiancate sugli schermi larghi.
    """
    return {
        "title": TITOLO,
        "views": [
            {
                "title": "Citofono",
                "path": vista,
                "icon": ICONA,
                "cards": [
                    {"type": "vertical-stack", "cards": [config_plancia(options), {"type": GUARDIANO}]}
                ],
            }
        ],
    }


def ha_interruttore(config: Any) -> bool:
    """La configurazione di una dashboard contiene la plancia o il guardiano?

    La plancia porta con se' l'interruttore per-dispositivo (card >= 0.3.7), quindi basta una
    delle due. Si cerca a qualunque profondita' (sezioni, pile, griglie, condizionali).
    """
    if isinstance(config, dict):
        if config.get("type") in (PLANCIA, GUARDIANO):
            return True
        return any(ha_interruttore(v) for v in config.values())
    if isinstance(config, list):
        return any(ha_interruttore(v) for v in config)
    return False


def _dashboards(hass: HomeAssistant) -> dict | None:
    """Le dashboard caricate da lovelace (url_path -> configurazione).

    hass.data["lovelace"] e' un dataclass dalle versioni recenti e un dict in quelle vecchie.
    """
    dati = hass.data.get("lovelace")
    if dati is None:
        return None
    dash = getattr(dati, "dashboards", None)
    if dash is None and isinstance(dati, dict):
        dash = dati.get("dashboards")
    return dash if isinstance(dash, dict) else None


def _dashboard(hass: HomeAssistant, url: str) -> Any | None:
    """La dashboard al percorso; la Panoramica prima della migrazione sta sotto la chiave None."""
    dash = _dashboards(hass) or {}
    if url in dash:
        return dash[url]
    if url == PANORAMICA:
        return dash.get(None)
    return None


def _pannello_esiste(hass: HomeAssistant, url: str) -> bool:
    try:
        from homeassistant.components.frontend import async_panel_exists
    except ImportError:  # manca nelle versioni prima della 2026.6
        async_panel_exists = None
    try:
        if async_panel_exists is not None:
            return bool(async_panel_exists(hass, url))
        return url in (hass.data.get(_PANNELLI) or {})
    except Exception:  # noqa: BLE001
        return False


def _esiste(hass: HomeAssistant, url: str) -> bool:
    return _dashboard(hass, url) is not None or _pannello_esiste(hass, url)


def _collezione(hass: HomeAssistant) -> Any | None:
    """La collezione delle dashboard usata dall'interfaccia, o None se non si trova."""
    try:
        voce = (hass.data.get("websocket_api") or {}).get("lovelace/dashboards/list")
        if not voce:
            return None
        gestore = inspect.unwrap(voce[0])
        proprietario = getattr(gestore, "__self__", None)
        coll = getattr(proprietario, "storage_collection", None)
        if coll is None or not callable(getattr(coll, "async_create_item", None)):
            return None
        return coll
    except Exception:  # noqa: BLE001
        return None


async def _persisti_indice(coll: Any) -> None:
    """Scrive subito l'indice delle dashboard, che HA salva con 10 s di ritardo.

    Senza, un blackout subito dopo la creazione lascerebbe il percorso segnato come gestito e
    la dashboard sparita dall'indice: non la si ricreerebbe mai piu'. Interno quanto la
    collezione stessa; se non c'e', si resta col salvataggio differito di HA.
    """
    store = getattr(coll, "store", None)
    dati = getattr(coll, "_data_to_save", None)
    if store is None or not callable(dati) or not callable(getattr(store, "async_save", None)):
        return
    try:
        await store.async_save(dati())
    except Exception as err:  # noqa: BLE001
        _LOGGER.debug("Nexus Videocitofono: indice delle dashboard non scritto subito: %s", err)


async def _gestiti(hass: HomeAssistant) -> set[str]:
    dati = await Store(hass, _STORE_VERSION, _STORE_KEY).async_load() or {}
    return set(dati.get("gestiti") or [])


async def _segna(hass: HomeAssistant, url: str) -> None:
    gestiti = await _gestiti(hass)
    if url not in gestiti:
        gestiti.add(url)
        await Store(hass, _STORE_VERSION, _STORE_KEY).async_save({"gestiti": sorted(gestiti)})


def _issue(hass: HomeAssistant, chiave: str, segnaposti: dict[str, str]) -> None:
    ir.async_create_issue(
        hass,
        DOMAIN,
        chiave,
        is_fixable=False,
        is_persistent=False,
        severity=ir.IssueSeverity.WARNING,
        translation_key=chiave,
        translation_placeholders=segnaposti,
    )


def _togli_issue(hass: HomeAssistant, *chiavi: str) -> None:
    for chiave in chiavi:
        ir.async_delete_issue(hass, DOMAIN, chiave)


async def _contenuto(lc: Any) -> Any | None:
    """La configurazione salvata di una dashboard; None se vuota o illeggibile."""
    try:
        return await lc.async_load(False)
    except Exception:  # noqa: BLE001  (ConfigNotFound = vuota o generata in automatico)
        return None


async def _verifica_esistente(hass: HomeAssistant, url: str) -> None:
    """Sola lettura: la dashboard esistente ha la plancia o l'interruttore?"""
    lc = _dashboard(hass, url)
    if lc is None:
        # Al percorso c'e' un pannello che non e' una dashboard: non e' affar nostro.
        _togli_issue(hass, ISSUE_SENZA_INTERRUTTORE)
        return
    if ha_interruttore(await _contenuto(lc)):
        _togli_issue(hass, ISSUE_SENZA_INTERRUTTORE)
    else:
        _issue(hass, ISSUE_SENZA_INTERRUTTORE, {"url": url})


def _lock(hass: HomeAssistant) -> asyncio.Lock:
    return hass.data.setdefault(_LOCK, asyncio.Lock())


async def async_assicura_dashboard(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Crea la dashboard se manca (una volta per percorso), altrimenti la verifica soltanto."""
    async with _lock(hass):
        await _assicura(hass, entry)


async def _assicura(hass: HomeAssistant, entry: ConfigEntry) -> None:
    opt = dict(entry.options)
    if CONF_BRAND not in opt:
        return  # pannello Configura mai salvato: il percorso e' ancora quello di fabbrica
    p = percorso(opt.get(CONF_DASHBOARD_PATH))
    if p is None:
        _togli_issue(hass, ISSUE_MANUALE, ISSUE_SENZA_INTERRUTTORE)
        return
    url, vista = p
    if _dashboards(hass) is None or getattr(hass.config, "recovery_mode", False):
        return

    if _esiste(hass, url):
        _LOGGER.info(
            "Nexus Videocitofono: al percorso /%s c'e' gia' una dashboard (o un altro pannello): "
            "non creo niente e non la modifico",
            url,
        )
        await _segna(hass, url)
        _togli_issue(hass, ISSUE_MANUALE)
        await _verifica_esistente(hass, url)
        return
    _togli_issue(hass, ISSUE_SENZA_INTERRUTTORE)
    if not creabile(url):
        _togli_issue(hass, ISSUE_MANUALE)
        _LOGGER.warning(
            "Nexus Videocitofono: la plancia /%s non esiste e HA non crea dashboard senza un "
            "trattino nel percorso: correggi il percorso in Configura",
            url,
        )
        return
    if url in await _gestiti(hass):
        # Gia' creata o vista in passato, e poi tolta dal cliente: non la si ricrea.
        _LOGGER.info(
            "Nexus Videocitofono: la dashboard /%s non c'e' piu' (tolta dopo la creazione), "
            "non la ricreo",
            url,
        )
        _togli_issue(hass, ISSUE_MANUALE)
        return

    coll = _collezione(hass)
    if coll is None:
        _LOGGER.warning(
            "Nexus Videocitofono: dashboard %s non creata, questa versione di HA non lo "
            "permette alle integrazioni (vedi Riparazioni)",
            url,
        )
        _issue(hass, ISSUE_MANUALE, {"url": url, "vista": vista})
        return
    try:
        await coll.async_create_item(
            {
                "url_path": url,
                "title": TITOLO,
                "icon": ICONA,
                "show_in_sidebar": True,
                "require_admin": False,
                "mode": "storage",
            }
        )
    except Exception as err:  # noqa: BLE001
        if _esiste(hass, url):
            # Nata nel frattempo (il cliente, o un pannello registrato nel frattempo).
            await _segna(hass, url)
            await _verifica_esistente(hass, url)
            return
        _LOGGER.warning("Nexus Videocitofono: dashboard %s non creata: %s", url, err)
        _issue(hass, ISSUE_MANUALE, {"url": url, "vista": vista})
        return

    # Indice scritto e percorso segnato PRIMA del contenuto: se la scrittura del contenuto
    # fallisce resta una dashboard vuota, che il cliente vede e che la Riparazione segnala.
    await _persisti_indice(coll)
    await _segna(hass, url)
    lc = _dashboard(hass, url)
    if lc is None:
        _LOGGER.warning("Nexus Videocitofono: dashboard %s creata ma non trovata", url)
        return
    if await _contenuto(lc) is not None:
        # Un contenuto c'era gia' (file rimasto da una dashboard persa dall'indice): non si
        # sovrascrive, si verifica soltanto.
        _LOGGER.info("Nexus Videocitofono: la dashboard /%s aveva gia' un contenuto, lo lascio", url)
        await _verifica_esistente(hass, url)
        return
    hass.data[_PROPRIO] = url
    try:
        await lc.async_save(config_dashboard(opt, vista))
    except Exception as err:  # noqa: BLE001
        _LOGGER.warning("Nexus Videocitofono: contenuto della dashboard %s non scritto: %s", url, err)
        await _verifica_esistente(hass, url)
        return
    finally:
        hass.data.pop(_PROPRIO, None)
    _togli_issue(hass, ISSUE_MANUALE)
    _LOGGER.info(
        "Nexus Videocitofono: creata la dashboard /%s/%s con la plancia e l'interruttore "
        "«Apri il videocitofono su questo dispositivo»",
        url,
        vista,
    )


async def _dopo_salvataggio(hass: HomeAssistant, entry: ConfigEntry, url: str) -> None:
    """Il cliente ha salvato la dashboard della plancia: Riparazioni riallineate, senza log."""
    try:
        async with _lock(hass):
            if CONF_BRAND not in entry.options:
                return
            if not _esiste(hass, url):
                _togli_issue(hass, ISSUE_SENZA_INTERRUTTORE)
                return
            await _segna(hass, url)
            _togli_issue(hass, ISSUE_MANUALE)
            await _verifica_esistente(hass, url)
    except Exception as err:  # noqa: BLE001
        _LOGGER.debug("Nexus Videocitofono: verifica dopo il salvataggio non riuscita: %s", err)


@callback
def async_ascolta_modifiche(hass: HomeAssistant, entry: ConfigEntry):
    """A ogni salvataggio della dashboard della plancia si riverifica: apre o toglie gli avvisi."""

    @callback
    def _cambiata(event: Event) -> None:
        p = percorso(entry.options.get(CONF_DASHBOARD_PATH))
        if p is None:
            return
        url = event.data.get("url_path") or PANORAMICA  # la Panoramica vecchia arriva come None
        if url != p[0] or hass.data.get(_PROPRIO) == url:
            return  # altra dashboard, o il salvataggio e' quello dell'integrazione stessa
        hass.async_create_task(_dopo_salvataggio(hass, entry, url))

    return hass.bus.async_listen("lovelace_updated", _cambiata)
