# Nexus Videocitofono

Integrazione **Home Assistant** che aggiunge le comodità d'uso a un videocitofono IP:
per ora la **notifica azionabile sul telefono** quando qualcuno suona (Rispondi /
Apriporta / Riaggancia direttamente dalla notifica, e tocco = apre la plancia). In
arrivo: la **plancia che compare da sola** sui tablet scelti e la distinzione
**targa / fuori porta**.

## Funziona con qualsiasi videocitofono IP

L'integrazione **non è legata a Vimar**: lavora su entità Home Assistant standard.
Ti basta che il tuo citofono esponga a HA:

1. un **sensore di chiamata** (`binary_sensor` che va a `on` quando suonano);
2. un **apriporta** (button, switch, lock, relè o uno `script`); facoltativi
   **rispondi** e **riaggancia**;
3. (per il video) uno **stream** / entità `camera`, usato dalla card.

I valori preimpostati puntano al bridge **Vimar By-me** (add-on `vimar_vdc_intercom`),
ma sono **tutti modificabili** dal pannello Configura. Esempi di citofoni che
espongono già queste entità: **Vimar By-me, Dahua VTO, Doorbird, 2N, Hikvision,
Reolink, Akuvox/Fanvil (SIP)**, o un generico **SIP via go2rtc**.

> L'**apriporta/rispondi/riaggancia** accettano entità di qualsiasi tipo (button,
> switch, lock, cover, script…): così un apriporta-relè Dahua o uno script personale
> funzionano come un button Vimar. Per casi esotici, punta a uno `script.*`.

## Installazione

1. Marketplace (ex HACS) → **⋮ → Repository personalizzati** → URL del repo con token
   di sola lettura, **Tipo: Integrazione** → Installa.
2. Riavvia Home Assistant.
3. **Impostazioni → Dispositivi e servizi → Aggiungi integrazione → Nexus
   Videocitofono**.
4. Premi **Configura** e imposta telefoni, sensore di chiamata e pulsanti.

## Prerequisito per le notifiche

Sul telefono da avvisare serve l'app **Home Assistant Companion** installata e
collegata a questo impianto: è lei a creare il servizio `notify.mobile_app_…`.

## Configurazione (pannello Configura)

| Campo | A cosa serve |
|---|---|
| Attiva le notifiche | Interruttore generale |
| Telefoni da avvisare | Uno o più telefoni con l'app Companion |
| Sensore «chiamata in arrivo» | Il `binary_sensor` del citofono |
| Apriporta | Il comando che apre la porta |
| Rispondi / Riaggancia | Opzionali (lascia vuoti se il citofono non li ha) |
| Plancia da aprire al tocco | Es. `/videocitofono-vimar/citofono` |
| Titolo / Testo | Il testo della notifica |

## Dashboard «Videocitofono» (dalla 0.3.12)

Dopo il primo salvataggio del pannello **Configura**, se al percorso della **plancia** (per
esempio `/videocitofono-vimar/citofono`) non c'è ancora niente, l'integrazione crea da sola
la dashboard **Videocitofono**: una vista con, una sopra l'altra, la plancia
(`custom:vimar-videocitofono-card`) e la scheda **«Apri il videocitofono su questo
dispositivo»**.

- La crea **una sola volta** per percorso: se la cancelli non riappare.
- **Non modifica mai** una dashboard che esiste già, compresa la Panoramica (`/lovelace/…`).
  Se quella scelta come plancia non contiene né la plancia né la scheda dell'interruttore, lo
  segnala in **Impostazioni → Riparazioni**; l'avviso sparisce da solo quando aggiungi una
  delle due e salvi.
- Home Assistant crea dashboard solo con un trattino nel percorso: con un percorso di una
  parola sola (per esempio `/citofono/…`) che non esiste, non crea niente e lo scrive nel log.
- Se una versione futura di Home Assistant non permettesse più di crearla, non scrive niente e
  in **Riparazioni** spiega come crearla a mano.
- La plancia nella dashboard creata porta `integrazione: true`: prende le entità da
  **Configura**, quindi se le cambi la dashboard non va ritoccata (card 0.3.7 o successiva).
- La plancia viene dalla card *Videocitofono Vimar*: se non è ancora installata, la dashboard
  mostra un errore finché non la installi.

L'interruttore «su questo dispositivo» vale per il singolo dispositivo e indirizzo. Dalla card
0.3.7 c'è anche **dentro la plancia**: l'icona del telefono nell'angolo in alto apre la riga
con l'interruttore. Verde = la plancia compare da sola su questo dispositivo quando suonano.

## Licenza / stato

Prodotto Nexus-T. Versione 0.1.0 — funzione A (notifica). B (plancia automatica) e
C (sorgenti targa/fuori porta) in arrivo nello stesso pannello.
