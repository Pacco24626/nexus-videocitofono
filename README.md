# Nexus Videocitofono

Integrazione **Home Assistant** che aggiunge le comodità d'uso a un videocitofono IP:
per ora la **notifica azionabile sul telefono** quando qualcuno suona (Apriporta /
Riaggancia direttamente dalla notifica, Rispondi e tocco = apre la plancia). In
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
| Telecamera per il fuoriporta | Opzionale, solo col ponte: il video che compare quando suonano alla porta di casa |
| Apriporta del fuoriporta | Opzionale: il comando che apre la porta di casa, come tasto nel riquadro |
| Chiudi il riquadro del fuoriporta dopo | Secondi, predefinito 60 |

## Notifica di chiamata (dalla 0.3.14)

- **Rispondi** apre l'app sulla plancia (quella del campo «Plancia da aprire al tocco»). Se
  quella pagina mostra già, a schermo, la card del videocitofono si risponde da lì; se no la
  plancia della chiamata compare da sola in sovraimpressione, anche sui dispositivi dove il
  guardiano non è abilitato. Dove il guardiano è abilitato la plancia automatica si apre
  comunque a ogni suonata, come sempre. La conversazione parte toccando **Rispondi**: l'audio
  di una pagina non parte
  senza un tocco, né su iPhone né su Android. Su iPhone, la prima volta, l'app chiede se aprire
  il collegamento: scegli «Apri sempre». Con il campo della plancia lasciato vuoto, Rispondi
  preme direttamente il pulsante di risposta.
- Appena qualcuno risponde (dalla notifica, dalla plancia o dalla card) la notifica sparisce
  da tutti i telefoni.
- **Apriporta** e **Riaggancia** funzionano per **5 minuti** dalla suonata e solo dal telefono a
  cui è arrivata la notifica (ogni suonata dà a ogni telefono un codice suo, controllato insieme
  all'utente Home Assistant dell'app). Una notifica rimasta nell'elenco più a lungo non apre più.
  Col ponte premono le sue entità, le stesse della card e della plancia automatica (dalla
  0.3.15; prima premevano quelle delle opzioni, che col ponte possono essere altre o mancare).
  Con la card 0.3.10 o successiva, dopo un Riaggancia dalla notifica la card non riapre
  microfono e audio della conversazione che si sta chiudendo.
  Su iPhone non aprono più l'app: la plancia si apre solo toccando la notifica. Se tra i
  destinatari c'è un gruppo di notifiche invece dei singoli telefoni, il controllo dell'utente
  non si può fare (vale il solo codice) e manca l'anteprima: il log lo segnala.
- **Anteprima**: su iPhone, tenendo premuta la notifica, si vede il video dal vivo della
  telecamera scelta; senza telecamera scelta, col ponte, quello della targa, ma solo dove c'è
  video prima della risposta (Dahua sì, Vimar no). Su Android l'immagine è un'istantanea e
  serve una telecamera scelta (lo stream del ponte non dà istantanee): Home Assistant la
  chiede prima di mandare la notifica e, se la telecamera non risponde entro 2 secondi, la
  notifica parte senza; con l'immagine il telefono la scarica prima di mostrare la notifica.
  Vale anche per il fuoriporta, con la sua telecamera.
- **Tablet a muro**: un iPad che è sia tra i telefoni da avvisare sia tra i kiosk riceve la
  notifica senza banner quando l'app è aperta (suono e Centro Notifiche restano): sopra la
  plancia non compare niente. Ad app chiusa la notifica arriva normale. Serve lo schermo sempre
  acceso nelle impostazioni kiosk dell'app.

## Fuoriporta con telecamera (dalla 0.3.13)

Col ponte Vimar il **fuoriporta** (il campanello alla porta di casa) manda già la sua notifica.
Se in **Configura** scegli una **telecamera per il fuoriporta**, alla suonata sui dispositivi
abilitati compare anche un riquadro col video di quella telecamera, sopra qualunque pagina, come
la plancia della targa:

- niente Rispondi né Autoaccensione: c'è il tasto **Chiudi** e, se l'hai scelto, **Apriporta**;
- si chiude da solo dopo i secondi impostati (predefinito 60), contati dalla suonata; una nuova
  suonata fa ripartire il conto, mentre una seconda suonata subito dopo una chiusura a mano non
  lo riapre;
- la **targa** ha la precedenza: se suona, o se si sta parlando con la targa, il riquadro del
  fuoriporta non compare (e se era aperto si chiude);
- toccando il video si apre la finestra della telecamera di Home Assistant e il riquadro si
  chiude; la finestra resta finché non la chiudi o non arriva una nuova suonata;
- aprendo l'app dalla notifica il riquadro compare per il tempo che resta;
- se la telecamera non dà il video dal vivo, mostra la sua istantanea, aggiornata ogni 2 secondi.

Vale sui dispositivi dove è acceso l'interruttore «Apri il videocitofono su questo dispositivo».
Sugli altri il riquadro compare solo nella plancia che si apre toccando la notifica.
Senza telecamera del fuoriporta resta tutto come prima: solo la notifica. La telecamera
dell'integrazione (quella della targa) non è fra quelle che si possono scegliere.

Nella 0.3.13 anche nella plancia della **targa** il tocco sul video apre davvero la finestra
della telecamera di Home Assistant (prima non si apriva): la plancia resta sotto, coi suoi tasti,
e se il suo altoparlante era acceso si zittisce finché la finestra è aperta, per non sentire la
voce due volte. A fine chiamata la finestra si chiude con la plancia. In generale, quando si apre
una plancia o un riquadro nuovo, la finestra aperta prima dal videocitofono si chiude, così non
resta sopra a coprirla; una finestra aperta da te su un'altra entità non viene toccata.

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

## WebRTC e microfono dopo un riavvio di Home Assistant (dalla 0.3.13)

Da Home Assistant 2025.12, dopo un riavvio la telecamera **Videocitofono** può restare senza
WebRTC, mentre altre telecamere, per esempio quelle RTSP, possono andare: niente microfono, e la
finestra della telecamera prova il solo HLS, che con questa sorgente non funziona. L'integrazione
go2rtc di Home Assistant legge **una volta sola**, quando la sua voce si avvia, l'elenco dei tipi
di sorgente che il server go2rtc sa aprire, e può leggerlo mentre il server li sta ancora
registrando: nell'elenco c'è già l'RTSP ma non ancora il `webrtc:` del videocitofono. È un
difetto di Home Assistant, segnalato in
[home-assistant/core#196147](https://github.com/home-assistant/core/issues/196147).

Dalla 0.3.13 l'integrazione se ne accorge da sola: se la telecamera è senza WebRTC, fa rileggere
l'elenco al go2rtc e la rimette a posto. Controlla pochi secondi dopo l'avvio, a fine avvio di Home
Assistant e poi ogni 5 minuti, senza fare niente se è tutto a posto. Quando ripara lo scrive nel
log, con i tipi di sorgente che mancavano. Non serve riavviare Home Assistant; una pagina che
mostrava già la telecamera prima della riparazione passa al WebRTC quando la riapri.

Sempre dalla 0.3.13 la telecamera non apre più un flusso HLS. ffmpeg non sa leggere la sorgente
`webrtc:`: fino alla 0.3.12 il tentativo si ripeteva all'infinito e lasciava la telecamera «non
disponibile» fino al riavvio. Ora la finestra della telecamera passa subito al WebRTC. A ogni
apertura il registro di Home Assistant può mostrare una riga «Error requesting stream» con il nome
della telecamera: è la richiesta HLS rifiutata, non un guasto.

## Licenza / stato

Prodotto Nexus-T. Versione 0.1.0 — funzione A (notifica). B (plancia automatica) e
C (sorgenti targa/fuori porta) in arrivo nello stesso pannello.
