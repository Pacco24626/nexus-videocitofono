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
| Telecamera per il fuoriporta | Opzionale, solo col ponte: il video che compare quando suonano alla porta di casa (senza, sui dispositivi abilitati compare la scritta «Qualcuno sta suonando alla porta») |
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
- **Tablet a muro**: un iPad che è sia tra i telefoni da avvisare sia tra i kiosk (in tutti e
  due col suo `mobile_app_…`) riceve la notifica senza banner quando l'app è aperta (suono e
  Centro Notifiche restano): sopra la plancia non compare niente. Ad app chiusa la notifica
  arriva normale. Per lo standby e lo squillo vedi la sezione seguente.

## Tablet a muro: standby e suoneria (dalla 0.3.16)

Un iPad a muro con l'app Companion in **Accesso Guidato** può restare in standby (schermo
spento): una notifica accende lo schermo direttamente sull'app, senza chiedere il codice, e la
plancia compare in circa un secondo. In Accesso Guidato però **iOS non fa suonare le
notifiche**, e non c'è un'impostazione per cambiarlo: lo squillo lo fa la pagina.

- A svegliarlo è l'opzione **«Kiosk da svegliare (screensaver e standby)»**: ai tablet di
  quell'elenco, alla suonata della targa e al fuoriporta, arrivano il comando che toglie lo
  screensaver e una notifica di risveglio che accende lo schermo anche dallo standby. Chi è
  anche tra i telefoni da avvisare riceve solo la notifica della suonata, che lo accende già
  (se in tutti e due gli elenchi è indicato col suo `mobile_app_…`, non tramite un gruppo).
  Con l'app in primo piano la notifica di risveglio non mostra il banner ma porta ancora il
  suono: in Accesso Guidato iOS non lo fa sentire e suona solo la pagina, fuori dall'Accesso
  Guidato si sente anche quello di iOS. Si cancella
  con la risposta o con un pulsante della notifica, a fine chiamata (non prima di 30 secondi,
  perché arrivi) e, per il fuoriporta, dopo 30 secondi. Lo stesso tablet va abilitato anche
  per il guardiano, perché è lì che la pagina suona. Comando e notifica passano in locale se
  nell'app Companion del tablet sono impostati l'indirizzo interno e la rete Wi-Fi di casa
  (Local Push); altrimenti passano dal servizio di notifiche push, che vuole internet.

- Sui dispositivi dove il **guardiano è abilitato** il campanello della targa suona **due volte**
  di fila all'apertura della plancia, poi tace. Smette prima al primo tocco sulla plancia
  (Rispondi, Apriporta, Riaggancia, altoparlante, video…), quando da un altro telefono si
  preme Apriporta o Riaggancia (anche dalla notifica) o si risponde, alla chiusura della
  plancia e a fine chiamata. Sul dispositivo aperto col Rispondi della notifica non parte.
  Apriporta e Riaggancia possono essere anche serrature, relè o script (Dahua & co.): conta il
  loro passaggio ad aperto/acceso o l'avvio, non la richiusura da sola.
- Il fuoriporta suona **una volta** a ogni suonata (anche senza la telecamera del fuoriporta;
  due suonate entro 12 secondi contano come una, come per la notifica). Durante una
  conversazione con la targa non suona, e nemmeno appena premuto Rispondi; mentre suona il
  campanello della targa aspetta che finisca e poi suona. Un tocco sul suo riquadro lo ferma.
- I due suoni, `nexus_campanello.wav` e `nexus_fuoriporta.wav`, sono **inclusi
  nell'integrazione**: non c'è niente da copiare. Sono quelli dei campi «Suono iOS della targa» e
  «Suono iOS del fuoriporta» (con «default» la pagina usa quelli inclusi). Per un suono tuo
  mettilo nella cartella `www` di Home Assistant (`/config/www`) e scrivi il suo nome nel campo
  (un `.wav` vale sia per la pagina sia per la notifica degli iPhone; un `.mp3` la pagina lo
  suona, ma come suono di notifica iOS potrebbe non valere e gli iPhone userebbero quello
  standard; `.caf` e `.aiff` la pagina li suona solo nei browser Apple). Se la cartella `www`
  non c'era, dopo averla creata va riavviato Home Assistant: la serve solo se c'era all'avvio.
  Il file si controlla quando l'integrazione parte (avvio di Home Assistant, ricarica
  dell'integrazione, modifica delle opzioni): se allora non c'è, o la cartella non è ancora
  servita (per esempio un suono importato solo nell'app Companion), la pagina usa quello incluso
  e il registro di Home Assistant lo segnala. Se poi aggiungi, rinomini o togli il file,
  ricarica l'integrazione (menu ⋮ → Ricarica): fino ad allora la pagina resta sull'indirizzo di
  prima, e un file tolto vuol dire suoneria muta.
- Sui telefoni e sui PC dove il guardiano non è abilitato la pagina non suona mai.

Gli stessi file servono per il suono della **notifica** sugli iPhone, che va importato nell'app
Companion (Impostazioni → Notifiche → Suoni). Si scaricano da Home Assistant stesso, aggiungendo
all'indirizzo con cui lo apri `/nexus_videocitofono/suoni/nexus_campanello.wav` (o
`.../nexus_fuoriporta.wav`), oppure da questo repository, cartella
`custom_components/nexus_videocitofono/suoni/`.

**Da fare su ogni iPad a muro** (una volta):

1. Nell'app Home Assistant: **Impostazioni → Debug**, scorri in fondo e tocca **10 volte il logo
   della casetta**; compare la sezione sviluppatore.
2. Apri **«WKWebView Media Playback»** e **spegni «Audio»** (acceso vuol dire che l'audio della
   pagina parte solo dopo un tocco).
3. Chiudi l'app dal multitasking e riaprila, poi rientra in Accesso Guidato.
4. Metti il volume dell'iPad al livello voluto prima di avviare l'Accesso Guidato (lì i tasti del
   volume possono essere bloccati).

Senza il passo 2 iOS blocca il suono: in basso compare «Suono bloccato: tocca qui per attivarlo»
e il suono parte toccando l'avviso. Se lo vedi durante una prova, il passo 2 manca o l'app non è
stata chiusa e riaperta.

### Dopo un aggiornamento la pagina si ricarica da sola

Una pagina sempre aperta, come quella di un tablet a muro, continua a usare la versione con cui
si è aperta. Dalla 0.3.16, dopo un aggiornamento dell'integrazione e il riavvio di Home
Assistant, sui dispositivi dove il guardiano è abilitato la pagina si ricarica da sola, una
volta, appena è a riposo: Home Assistant avviato e collegato, nessuna plancia o riquadro
aperti, nessuna chiamata o conversazione, nessuna suonata recente (della targa negli ultimi 3
minuti, del fuoriporta nel tempo del suo riquadro), nessun suono (nemmeno dell'allarme di Nexus
Tecnoalarm), tastierino dell'allarme chiuso e nessun tocco sullo schermo nell'ultimo minuto
(anche lo schermo che si sveglia conta come un tocco). Senza il sensore Stato del ponte (per
esempio con Dahua) una conversazione si riconosce solo nei 3 minuti dalla suonata: dopo conta
il minuto senza tocchi. Succede solo nelle plance e nella Panoramica, mai mentre si modifica
una plancia, con una finestra di Home Assistant aperta (impostazioni di un'entità o di
un'area, «Modifica Panoramica») né col fuoco in una pagina web dentro una card: nelle
Impostazioni, negli Strumenti per sviluppatori, nei componenti aggiuntivi e negli altri
pannelli la pagina resta com'è finché non la ricarichi tu.
Con Home Assistant precedente al 2026.11 la pagina ricaricata può arrivare ancora dalla cache
del browser, con la versione di prima: non riprova (niente ricariche a catena) e la versione
nuova arriva alla prossima ricarica fatta a mano. Dove il suono parte solo dopo un tocco
(«Suono bloccato: tocca qui per attivarlo»), dopo la ricarica il tocco serve di nuovo.

**Aggiornando alla 0.3.16** la pagina già aperta non sa ancora ricaricarsi: dopo l'aggiornamento
e il riavvio di Home Assistant, sugli iPad a muro chiudi l'app Home Assistant e riaprila **una
volta**, poi rientra in Accesso Guidato. Dagli aggiornamenti successivi non serve più.

## Fuoriporta con telecamera (dalla 0.3.13)

Col ponte Vimar il **fuoriporta** (il campanello alla porta di casa) manda già la sua notifica.
Se in **Configura** scegli una **telecamera per il fuoriporta**, alla suonata sui dispositivi
abilitati compare anche un riquadro col video di quella telecamera, sopra qualunque pagina, come
la plancia della targa:

- niente Rispondi né Autoaccensione: c'è il tasto **Chiudi** e, se l'hai scelto, **Apriporta**;
- si chiude da solo dopo i secondi impostati (predefinito 60), contati dalla suonata; una nuova
  suonata fa ripartire il conto, mentre una seconda suonata subito dopo una chiusura a mano non
  lo riapre;
- la **targa** ha la precedenza: se suona (salvo che la sua plancia sia stata chiusa a mano), o
  se si sta parlando con la targa, il riquadro del fuoriporta non compare (e se era aperto si
  chiude);
- toccando il video si apre la finestra della telecamera di Home Assistant e il riquadro si
  chiude; la finestra resta finché non la chiudi o non arriva una nuova suonata;
- aprendo l'app dalla notifica il riquadro compare per il tempo che resta;
- se la telecamera non dà il video dal vivo, mostra la sua istantanea, aggiornata ogni 2 secondi.

Vale sui dispositivi dove è acceso l'interruttore «Apri il videocitofono su questo dispositivo».
Sugli altri il riquadro compare solo nella plancia che si apre toccando la notifica.
La telecamera dell'integrazione (quella della targa) non è fra quelle che si possono scegliere.

**Senza telecamera del fuoriporta** (dalla 0.3.16) il riquadro compare lo stesso sui dispositivi
abilitati, con la scritta grande **«Qualcuno sta suonando alla porta»** al posto del video: stessi
tasti (Chiudi e, se l'hai scelto, Apriporta), stesso conto alla rovescia, e un tocco sulla
scritta lo chiude e ferma il suono. Sugli altri dispositivi, senza telecamera, resta solo la
notifica.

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
