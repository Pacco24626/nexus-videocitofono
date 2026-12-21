/*
 * Nexus Videocitofono — GUARDIANO
 * Caricato su OGNI pannello di Home Assistant (add_extra_js_url dall'integrazione).
 * Se QUESTO dispositivo e' abilitato, quando il videocitofono squilla apre la plancia
 * sopra qualunque pagina (come il tastierino allarme in preallarme) e la chiude a
 * fine chiamata. Definisce anche la card "nexus-videocitofono-guardian" =
 * l'interruttore per-dispositivo (ricordato in localStorage, per-origine).
 * Dalla 0.3.5: se nell'integrazione c'e' una telecamera per il fuoriporta, alla suonata del
 * fuoriporta apre un riquadro col suo video (Chiudi, Apriporta se impostato, chiusura a tempo).
 * Dalla 0.3.8, senza telecamera, sui dispositivi abilitati il riquadro c'e' lo stesso, con la
 * scritta «Qualcuno sta suonando alla porta» al posto del video.
 * La targa ha sempre la precedenza sul fuoriporta.
 * Dalla 0.3.6: il Rispondi della notifica apre la plancia con il segno ?nexus_vdc=rispondi; il
 * guardiano lo toglie dall'indirizzo e apre la plancia della chiamata (anche dove non e'
 * abilitato) finche' la chiamata e' in corso. La risposta parte dal tocco su Rispondi.
 * Dalla 0.3.8 (integrazione 0.3.16): suoneria nella pagina sui dispositivi abilitati, perche' sugli
 * iPad in Accesso Guidato la notifica di iOS non suona. Vedi «Suoneria in pagina» piu' sotto.
 * Sempre dalla 0.3.8: dopo un aggiornamento dell'integrazione la pagina si ricarica da sola, a
 * riposo, per prendere il guardiano nuovo. Vedi «Ricarica dopo un aggiornamento».
 */
(function () {
  "use strict";
  var VERSION = "0.3.8";
  var LS_KEY = "nexus_vdc_guardian"; // "1" = abilitato su questo dispositivo
  // Avviso di cambio dell'interruttore: lo stesso interruttore sta anche nella plancia
  // (vimar-videocitofono-card >= 0.3.7), che usa la stessa chiave e lo stesso evento. Cosi'
  // scheda e plancia sulla stessa pagina restano allineate.
  var EVT = "nexus-vdc-guardian-changed";
  if (window.__nexusVdcGuardian) return;
  window.__nexusVdcGuardian = true;
  try {
    console.info(
      "%c NEXUS-VDC GUARDIANO %c v" + VERSION + " ",
      "background:#2E9E6B;color:#fff;border-radius:3px 0 0 3px",
      "background:#333;color:#fff;border-radius:0 3px 3px 0"
    );
  } catch (e) {}

  function lsGet() { try { return localStorage.getItem(LS_KEY) === "1"; } catch (e) { return false; } }
  function lsSet(v) {
    try { localStorage.setItem(LS_KEY, v ? "1" : "0"); } catch (e) {}
    try { window.dispatchEvent(new CustomEvent(EVT, { detail: { on: !!v } })); } catch (e) {}
  }
  function getHass() { var el = document.querySelector("home-assistant"); return el && el.hass; }
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  // ====================== Suonatore comune Nexus (v2) ======================
  // STESSO BLOCCO nel guardiano di Nexus Videocitofono e in quello di Nexus Tecnoalarm: va tenuto
  // identico nei due file. Il primo che si carica crea il suonatore su window, l'altro lo riusa;
  // una versione piu' nuova sostituisce la vecchia (chi lo usa lo richiede a ogni giro, mai una
  // copia tenuta da parte). Un solo suono alla volta: ogni fonte chiede il suo con una priorita'
  // (allarme 40, tempo di ingresso 30, targa 20, fuoriporta 10) e suona la richiesta piu' alta.
  // Il suono a ripetizione dura finche' la fonte non lo lascia; quello da suonare un numero di
  // volte (una, due...) si toglie da solo dopo l'ultima, se la fonte lo lascia, se un suono piu'
  // importante lo interrompe, o se resta fermo oltre la sua attesa (8 s se la fonte non ne da'
  // un'altra): fino ad allora, se fermo, si riprova come quello a ripetizione.
  // iPad con la Companion: serve «WKWebView Media Playback» con Audio spento (Impostazioni ->
  // Debug, 10 tocchi sulla casetta in fondo, poi chiusura forzata dell'app). Senza, iOS rifiuta
  // play() senza un tocco: compare in basso l'avviso «Suono bloccato» e toccandolo il suono parte.
  // A pagina nascosta un rifiuto non conta come blocco (Safari non fa partire un suono da nascosta
  // senza un tocco): si riprova, e al ritorno in primo piano riparte.
  // Un play() riuscito a pagina nascosta non garantisce che si senta: al ritorno in primo piano il
  // suono a ripetizione riparte (quello a volte, se iOS l'ha fermato), e ogni 3 s si riprova se
  // risulta fermo.
  function nexusSuonatore() {
    var VER = 2; // 2: occupato()
    var vec = window.__nexusSuonatore;
    if (vec && vec.ver >= VER) return vec;
    var S = { ver: VER };
    var richieste = {}; // fonte -> { fonte, url, prio, loop, id, volte, fatte, scade, seq }
    var fatti = {}; // fonte -> id dell'ultimo suono «a volte» gia' preso in carico
    var audio = null, src = null, corrente = null, bloccato = false, avviso = null;
    var prossimoTentativo = 0, seq = 0;
    var RIPROVA_MS = 3000, DOPO_ERRORE_MS = 15000, UNA_VOLTA_MAX_MS = 8000;
    function mostraAvviso(si) {
      if (!si) { if (avviso) { try { avviso.remove(); } catch (e) {} avviso = null; } return; }
      if (avviso || !document.body) return;
      // Sopra tutto (anche la plancia del videocitofono) e toccabile: il tocco resta suo, non
      // arriva alla pagina sotto (lo sfondo della plancia, toccato, la chiuderebbe).
      avviso = document.createElement("div");
      avviso.id = "nexus-suonatore-avviso";
      avviso.textContent = "\uD83D\uDD07 Suono bloccato: tocca qui per attivarlo";
      avviso.style.cssText = "position:fixed;left:50%;bottom:24px;transform:translateX(-50%);" +
        "z-index:2147483600;background:#DE4A51;color:#fff;padding:14px 20px;border-radius:24px;" +
        "font:600 16px/1.3 system-ui,-apple-system,sans-serif;box-shadow:0 4px 16px rgba(0,0,0,.35);" +
        "cursor:pointer;white-space:nowrap";
      document.body.appendChild(avviso);
    }
    function elemento() {
      if (audio) return audio;
      audio = new Audio();
      audio.preload = "auto";
      audio.addEventListener("ended", function () {
        var r = corrente;
        if (!r || r.loop) return;
        r.fatte += 1;
        if (r.fatte < r.volte && richieste[r.fonte] === r) { suona(r); return; } // giro successivo
        if (richieste[r.fonte] === r) delete richieste[r.fonte];
        corrente = null;
        scegli();
      });
      audio.addEventListener("error", function () {
        // File mancante o illeggibile (anche solo per un attimo, rete appena tornata): si riprova
        // piu' di rado, non una richiesta ogni 3 s. Quello a volte, finita la sua attesa, si toglie.
        if (corrente) prossimoTentativo = Date.now() + DOPO_ERRORE_MS;
        // Il browser dopo l'errore lascia paused falso: senza questo il suono muto risulterebbe
        // in corso (niente riprova, niente scadenza, chi e' in coda aspetterebbe per sempre).
        try { audio.pause(); } catch (e) {}
      });
      return audio;
    }
    function suona(r) {
      var a = elemento();
      prossimoTentativo = Date.now() + RIPROVA_MS;
      try {
        // Dopo un errore (file che mancava) l'elemento non riprova da solo: si ricarica.
        if (src !== r.url || a.error) { a.src = r.url; src = r.url; }
        a.loop = !!r.loop;
        try { a.currentTime = 0; } catch (e) {}
        var p = a.play();
        if (p && typeof p.then === "function") {
          p.then(function () {
            if (corrente === r) { bloccato = false; mostraAvviso(false); }
          }, function (err) {
            if (corrente !== r) return;
            if (err && err.name === "NotAllowedError" && !document.hidden) { bloccato = true; mostraAvviso(true); }
            // File che non si legge: il permesso c'era (il browser lo guarda prima della sorgente),
            // l'avviso manderebbe a cercare la causa sbagliata. AbortError (pause, cambio di file)
            // non dice niente sul permesso.
            else if (err && err.name === "NotSupportedError") { bloccato = false; mostraAvviso(false); }
          });
        }
      } catch (e) {}
    }
    function ferma() {
      if (audio) { try { audio.pause(); } catch (e) {} }
      corrente = null; bloccato = false; mostraAvviso(false);
    }
    function fermo() { return !audio || audio.paused; }
    function scegli() {
      var now = Date.now(), best = null, f, r;
      for (f in richieste) {
        r = richieste[f];
        // In coda dietro un suono a volte che sta suonando davvero (il fuoriporta dietro il
        // campanello della targa): aspetta che finisca, anche oltre la sua attesa.
        if (!r.loop && r !== corrente && corrente && !corrente.loop && !bloccato && !fermo() &&
            r.scade < now + RIPROVA_MS) r.scade = now + RIPROVA_MS;
        // Suono a volte fermo oltre la sua attesa (mai partito, bloccato da iOS, fermato a meta'
        // o file mancante) si toglie: un tocco dopo farebbe suonare un campanello ormai vecchio.
        // Quello che sta suonando arriva in fondo.
        if (!r.loop && now > r.scade && (r !== corrente || bloccato || fermo())) { delete richieste[f]; continue; }
        if (!best || r.prio > best.prio || (r.prio === best.prio && r.seq > best.seq)) best = r;
      }
      if (!best) { if (corrente) ferma(); return; }
      if (best !== corrente) {
        // Un suono a volte interrotto non riprende dopo (sarebbe un campanello fuori tempo).
        if (corrente && !corrente.loop && richieste[corrente.fonte] === corrente) delete richieste[corrente.fonte];
        corrente = best;
        suona(best);
        return;
      }
      // Stessa richiesta ferma (pagina sospesa da iOS, file che mancava) si riprova; se iOS l'ha
      // bloccato si aspetta un tocco, inutile riprovare a vuoto.
      if (!bloccato && fermo() && now >= prossimoTentativo) suona(best);
    }
    // Suono a ripetizione: chiamata a ogni giro finche' serve (idempotente).
    S.chiedi = function (fonte, url, prio) {
      if (!url) { S.lascia(fonte); return; }
      var r = richieste[fonte];
      if (!r || !r.loop || r.url !== url || r.prio !== prio) {
        richieste[fonte] = { fonte: fonte, url: url, prio: prio, loop: true, seq: ++seq };
      }
      scegli();
    };
    // Suono da fare `volte` volte di fila: lo stesso id della stessa fonte non risuona (si puo'
    // chiamare a ogni giro). Un id nuovo ricomincia da capo. `attesaMs`: fin quando, se fermo, si
    // riprova (predefinita 8 s); la fonte che lo lascia quando non serve piu' puo' darne di piu'.
    S.suonaVolte = function (fonte, url, prio, id, volte, attesaMs) {
      if (!url || fatti[fonte] === id) return;
      fatti[fonte] = id;
      richieste[fonte] = { fonte: fonte, url: url, prio: prio, loop: false, id: id,
        volte: Math.max(1, Math.floor(volte) || 1), fatte: 0,
        scade: Date.now() + (attesaMs > 0 ? attesaMs : UNA_VOLTA_MAX_MS), seq: ++seq };
      if (corrente && corrente.fonte === fonte) corrente = null; // suonata nuova: riparte da capo
      scegli();
    };
    S.unaVolta = function (fonte, url, prio, id) { S.suonaVolte(fonte, url, prio, id, 1); };
    S.lascia = function (fonte) {
      if (!richieste[fonte]) return;
      delete richieste[fonte];
      scegli();
    };
    S.spegni = function () { richieste = {}; ferma(); };
    // Un suono in corso o in attesa? (la ricarica della pagina dopo un aggiornamento aspetta)
    S.occupato = function () { return Object.keys(richieste).length > 0; };
    // Tocco con l'audio bloccato da iOS: dentro il gesto play() e' permesso. Prima si toglie un
    // «una volta» scaduto; se l'elemento e' gia' partito (tocco precedente) non si ricomincia.
    function gesto() {
      if (!bloccato) return;
      scegli();
      if (bloccato && corrente && audio && audio.paused) suona(corrente);
    }
    // Pagina tornata in primo piano: il suono a ripetizione riparte anche se risultava in corso;
    // quello a volte solo se iOS l'ha fermato ed e' ancora nella sua attesa (giro da capo).
    function visibile() {
      if (document.hidden || !corrente || bloccato) return;
      if (corrente.loop || (fermo() && Date.now() <= corrente.scade)) suona(corrente);
    }
    // Giro proprio: scadenze e riprese non dipendono da quando le fonti chiamano.
    var timer = setInterval(scegli, 1000);
    document.addEventListener("pointerdown", gesto, true);
    document.addEventListener("touchend", gesto, true);
    document.addEventListener("click", gesto, true);
    document.addEventListener("visibilitychange", visibile);
    // Sostituito da una versione piu' nuova: si ferma e toglie i suoi ascoltatori.
    S.ritira = function () {
      clearInterval(timer);
      document.removeEventListener("pointerdown", gesto, true);
      document.removeEventListener("touchend", gesto, true);
      document.removeEventListener("click", gesto, true);
      document.removeEventListener("visibilitychange", visibile);
      S.spegni();
      if (audio) { try { audio.removeAttribute("src"); audio.load(); } catch (e) {} }
    };
    if (vec) { try { (vec.ritira || vec.spegni)(); } catch (e) {} } // le fonti richiedono al giro dopo
    window.__nexusSuonatore = S;
    return S;
  }
  // ==================== fine Suonatore comune Nexus (v2) ====================

  var PRESS = {
    button: ["button", "press"], input_button: ["input_button", "press"],
    switch: ["switch", "turn_on"], light: ["light", "turn_on"],
    lock: ["lock", "unlock"], cover: ["cover", "open_cover"],
    script: ["script", "turn_on"], scene: ["scene", "turn_on"],
    automation: ["automation", "trigger"]
  };
  function activate(hass, ent) {
    if (!ent) return;
    var s = PRESS[ent.split(".")[0]];
    if (s) try { hass.callService(s[0], s[1], { entity_id: ent }); } catch (e) {}
  }
  // Vista di HA di un'entita' (more-info). <home-assistant> ascolta "hass-more-info" solo su se
  // stesso: mandato da un elemento fuori (l'overlay sta in document.body) non arriva. true se
  // c'era a riceverlo.
  function openMoreInfo(entityId) {
    var ha = document.querySelector("home-assistant");
    if (!ha || !entityId) return false;
    ha.dispatchEvent(new CustomEvent("hass-more-info", { detail: { entityId: entityId }, bubbles: true, composed: true }));
    moreInfoEnt = entityId;
    return true;
  }
  // Chiude la vista di HA aperta DAL GUARDIANO, se mostra ancora quella entita'. Il dialogo di HA
  // e' nel top layer: lasciato aperto coprirebbe la plancia nuova (inerte sotto di lui) e alla
  // fine della chiamata continuerebbe a dare l'audio della porta. Una vista che l'utente ha
  // aperto per conto suo, su un'altra entita', non si tocca.
  function closeOurMoreInfo() {
    var ent = moreInfoEnt;
    moreInfoEnt = null;
    if (!ent) return;
    var ha = document.querySelector("home-assistant");
    var d = ha && ha.shadowRoot && ha.shadowRoot.querySelector("ha-more-info-dialog");
    if (!d) return;
    if (d._entityId !== undefined && d._entityId !== ent) return;
    try {
      if (typeof d.closeDialog === "function") d.closeDialog();
      else d.dispatchEvent(new CustomEvent("close-dialog"));
    } catch (e) {}
  }

  // Player WebRTC incorporato: una RTCPeerConnection NOSTRA + l'API WS di HA
  // (camera/webrtc/offer). Gli elementi ha-camera-stream/ha-web-rtc-player non si
  // cablano in un overlay; questo invece riproduce una qualsiasi camera entity
  // (Dahua grezza oggi, lo stream go2rtc dell'add-on domani). Restituisce {stop()}.
  // listenOnly: audio solo in ricezione (riquadro del fuoriporta: nessuno parla, e una
  // telecamera qualunque non ha il canale di ritorno).
  function startWebRTC(hass, entityId, videoEl, onFail, listenOnly) {
    var H = { stopped: false, pc: null, unsub: null, sid: null, candQ: [], micStream: null, audioSender: null };
    var pc;
    try { pc = new RTCPeerConnection({ iceServers: [{ urls: "stun:stun.l.google.com:19302" }] }); }
    catch (e) { if (onFail) onFail(); return H; }
    H.pc = pc;
    var stream = new MediaStream();
    try { videoEl.srcObject = stream; } catch (e) {}
    pc.addTransceiver("video", { direction: "recvonly" });
    // Audio SENDRECV: riceve l'audio della targa E puo' inviare il microfono (backchannel del
    // go2rtc dell'add-on). Senza mic agganciato invia silenzio -> la sola ricezione resta come
    // prima. Due vie NON ancora provato (browser->go2rtc HA->add-on->VTO): validare alla targa.
    var atx = pc.addTransceiver("audio", { direction: listenOnly ? "recvonly" : "sendrecv" });
    H.audioSender = atx.sender;
    pc.ontrack = function (e) {
      try { stream.addTrack(e.track); } catch (x) {}
      if (videoEl.play) videoEl.play().catch(function () {});
    };
    function sendCand(c) {
      if (H.stopped || !H.sid) return;
      try {
        hass.connection.sendMessagePromise({
          type: "camera/webrtc/candidate", entity_id: entityId, session_id: H.sid,
          candidate: { candidate: c.candidate, sdpMid: c.sdpMid, sdpMLineIndex: c.sdpMLineIndex }
        }).catch(function () {});
      } catch (x) {}
    }
    pc.onicecandidate = function (e) {
      if (!e.candidate) return;
      if (H.sid) sendCand(e.candidate); else H.candQ.push(e.candidate);
    };
    pc.oniceconnectionstatechange = function () {
      if (pc.iceConnectionState === "failed" && onFail) onFail();
    };
    pc.createOffer().then(function (offer) {
      return pc.setLocalDescription(offer).then(function () { return offer; });
    }).then(function () {
      if (H.stopped) return;
      return hass.connection.subscribeMessage(function (msg) {
        if (H.stopped) return;
        if (msg.type === "session") { H.sid = msg.session_id; H.candQ.forEach(sendCand); H.candQ = []; }
        else if (msg.type === "answer") { pc.setRemoteDescription({ type: "answer", sdp: msg.answer }).catch(function () {}); }
        else if (msg.type === "candidate") { try { pc.addIceCandidate(msg.candidate); } catch (x) {} }
        else if (msg.type === "error") { if (onFail) onFail(); }
      }, { type: "camera/webrtc/offer", entity_id: entityId, offer: pc.localDescription.sdp }).then(
        function (unsub) { if (H.stopped) { try { unsub(); } catch (x) {} } else H.unsub = unsub; },
        function () { if (onFail) onFail(); }
      );
    }).catch(function () { if (onFail) onFail(); });
    // Microfono (audio a due vie): startMic() SU GESTO UTENTE (Rispondi). echoCancellation/
    // noiseSuppression/autoGainControl. Richiede contesto sicuro (app Companion/https).
    H.startMic = function () {
      if (H.micStream) return Promise.resolve(true);
      // Richiesta gia' in corso (doppio tocco): la stessa, non una seconda traccia che resterebbe
      // aperta anche dopo Riaggancia.
      if (H.micPending) return H.micPending;
      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) return Promise.resolve(false);
      H.micPending = navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      }).then(function (ms) {
        H.micPending = null;
        // Player chiuso mentre si aspettava il permesso: null = annullata (il permesso pero' c'e').
        if (H.stopped) { try { ms.getTracks().forEach(function (t) { t.stop(); }); } catch (e) {} return null; }
        H.micStream = ms;
        var tr = ms.getAudioTracks()[0];
        if (tr && H.audioSender) { try { H.audioSender.replaceTrack(tr); } catch (e) {} }
        return true;
      }).catch(function () { H.micPending = null; return false; });
      return H.micPending;
    };
    H.setMicMuted = function (muted) {
      if (H.micStream) H.micStream.getAudioTracks().forEach(function (t) { t.enabled = !muted; });
    };
    H.stopMic = function () {
      if (H.micStream) { try { H.micStream.getTracks().forEach(function (t) { t.stop(); }); } catch (e) {} H.micStream = null; }
      if (H.audioSender) { try { H.audioSender.replaceTrack(null); } catch (e) {} }
    };
    H.stop = function () {
      H.stopped = true;
      H.stopMic();
      try { if (H.unsub) H.unsub(); } catch (e) {}
      try { pc.close(); } catch (e) {}
    };
    return H;
  }

  // ====================== card: interruttore per-dispositivo ======================
  var CARD_CSS =
    "ha-card{padding:14px;display:block}" +
    ".row{display:flex;align-items:center;justify-content:space-between;gap:14px}" +
    ".t{font-size:14px;font-weight:500;color:var(--primary-text-color)}" +
    ".s{font-size:12px;color:var(--secondary-text-color);margin-top:3px;line-height:1.3}" +
    ".sw{width:46px;height:26px;border-radius:999px;background:var(--switch-unchecked-track-color,#CFD6DE);position:relative;cursor:pointer;flex:none;transition:background .15s}" +
    ".sw .k{position:absolute;top:2px;left:2px;width:22px;height:22px;border-radius:50%;background:#fff;transition:left .14s;box-shadow:0 1px 2px rgba(0,0,0,.3)}" +
    ".sw.on{background:#2E9E6B}.sw.on .k{left:22px}";

  function GuardianCard() { return HTMLElement.apply(this, arguments) || this; }
  GuardianCard.prototype = Object.create(HTMLElement.prototype);
  GuardianCard.prototype.constructor = GuardianCard;
  GuardianCard.prototype.setConfig = function (c) { this._c = c || {}; };
  Object.defineProperty(GuardianCard.prototype, "hass", {
    set: function (h) { this._h = h; if (!this._r) this._render(); }
  });
  GuardianCard.prototype._render = function () {
    this._r = this.attachShadow({ mode: "open" });
    this._r.innerHTML =
      "<style>" + CARD_CSS + "</style><ha-card><div class='row'>" +
      "<div><div class='t'>Apri il videocitofono su questo dispositivo</div>" +
      "<div class='s'>Quando qualcuno suona, la plancia compare qui sopra qualunque pagina. Vale solo per questo dispositivo/indirizzo.</div></div>" +
      "<div class='sw' id='sw'><span class='k'></span></div></div></ha-card>";
    var sw = this._r.getElementById("sw");
    function sync() { sw.className = "sw" + (lsGet() ? " on" : ""); }
    this._sync = sync;
    sync();
    sw.onclick = function () { lsSet(!lsGet()); sync(); };
    this._listen();
  };
  // Allineata a chi cambia l'interruttore altrove: la plancia sulla stessa pagina (evento)
  // o un'altra scheda del browser sullo stesso indirizzo (storage).
  GuardianCard.prototype._listen = function () {
    if (this._ascolta || !this._sync) return;
    this._ascolta = this._sync;
    window.addEventListener(EVT, this._ascolta);
    window.addEventListener("storage", this._ascolta);
  };
  GuardianCard.prototype.connectedCallback = function () { if (this._sync) { this._sync(); this._listen(); } };
  GuardianCard.prototype.disconnectedCallback = function () {
    if (!this._ascolta) return;
    window.removeEventListener(EVT, this._ascolta);
    window.removeEventListener("storage", this._ascolta);
    this._ascolta = null;
  };
  GuardianCard.prototype.getCardSize = function () { return 1; };
  if (!customElements.get("nexus-videocitofono-guardian")) {
    customElements.define("nexus-videocitofono-guardian", GuardianCard);
    window.customCards = window.customCards || [];
    window.customCards.push({
      type: "nexus-videocitofono-guardian",
      name: "Videocitofono: abilita su questo dispositivo",
      description: "Interruttore per-dispositivo: apre la plancia qui quando suonano.",
      preview: false
    });
  }

  // ====================== guardiano ======================
  var OVERLAY_CSS =
    ".bd{position:fixed;inset:0;background:rgba(0,0,0,.72);display:flex;align-items:center;justify-content:center;padding:16px;box-sizing:border-box}" +
    ".plancia{background:var(--card-background-color,#fff);color:var(--primary-text-color,#1F2933);border-radius:18px;padding:16px;width:100%;max-width:460px;box-shadow:0 18px 50px rgba(0,0,0,.5);font-family:var(--paper-font-body1_-_font-family,inherit)}" +
    ".hdr{display:flex;align-items:center;justify-content:space-between;margin-bottom:12px}" +
    ".ttl{font-size:18px;font-weight:600}" +
    ".ttlbox{display:flex;flex-direction:column;min-width:0}" +
    ".sub{font-size:12px;color:var(--secondary-text-color,#6B7785);margin-top:2px}" +
    ".x{border:0;background:var(--secondary-background-color,#eee);width:34px;height:34px;border-radius:50%;cursor:pointer;display:flex;align-items:center;justify-content:center;color:var(--primary-text-color)}" +
    ".video{position:relative;background:#141414;border-radius:14px;aspect-ratio:16/10;overflow:hidden;display:flex;align-items:center;justify-content:center;color:#8A8A8A;cursor:pointer}" +
    ".video img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;display:block}" +
    ".video video{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;display:none;background:#141414}" +
    ".video video.nxon{display:block}" +
    ".parla{position:absolute;bottom:10px;left:50%;transform:translateX(-50%);display:flex;align-items:center;gap:6px;background:rgba(0,0,0,.55);color:#fff;padding:4px 12px;border-radius:999px;font-size:11px}" +
    ".parla ha-icon{--mdc-icon-size:15px}" +
    ".mic{position:absolute;bottom:10px;left:50%;transform:translateX(-50%);display:none;align-items:center;gap:6px;background:#2E9E6B;color:#fff;padding:4px 12px;border-radius:999px;font-size:11px;cursor:pointer}" +
    ".mic.on{display:inline-flex}.mic.muted{background:#DE4A51}.mic ha-icon{--mdc-icon-size:15px}" +
    ".spk{position:absolute;top:10px;right:12px;width:30px;height:30px;border-radius:50%;background:rgba(0,0,0,.45);display:flex;align-items:center;justify-content:center;cursor:pointer;color:#F2F2F2}" +
    ".spk ha-icon{--mdc-icon-size:17px}" +
    ".spk.on{background:#2E9E6B;color:#fff}" +
    ".vbg{color:#555;--mdc-icon-size:46px}" +
    ".msg{background:var(--secondary-background-color,#F2F4F7);color:var(--primary-text-color,#1F2933);border-radius:14px;aspect-ratio:16/10;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:14px;padding:20px;box-sizing:border-box;text-align:center;font-size:22px;font-weight:600;line-height:1.3;cursor:pointer}" +
    ".msg ha-icon{--mdc-icon-size:56px;color:#E39B32}" +
    ".conn{position:absolute;inset:0;display:none;align-items:center;justify-content:center;gap:8px;background:rgba(20,20,20,.55);color:#E8E8E8;font-size:12px}" +
    ".conn.on{display:flex}" +
    ".conn .dot{width:8px;height:8px;border-radius:50%;background:#2E9E6B;animation:nxblink 1s ease-in-out infinite}" +
    "@keyframes nxblink{0%,100%{opacity:1}50%{opacity:.4}}" +
    ".cmd.disab{opacity:.45;cursor:default}.cmd.disab:active{transform:none}" +
    ".cmds{display:grid;gap:10px;margin-top:14px}" +
    ".cmd{display:flex;flex-direction:column;align-items:center;gap:8px;border:0;background:transparent;cursor:pointer;font-size:13px;font-weight:500;color:var(--primary-text-color,#1F2933)}" +
    ".cmd .cer{width:56px;height:56px;border-radius:50%;display:flex;align-items:center;justify-content:center}" +
    ".cmd .cer ha-icon{--mdc-icon-size:28px;color:#fff}" +
    ".cmd:active{transform:scale(.96)}";

  var cfg = null, host = null, sr = null, dismissed = false, shownAt = 0, rtc = null, audioOn = false, micActive = false, micMuted = false;
  var guardConnecting = false, lastPreview = true, rang = false;
  // Cosa mostra l'overlay aperto: "call" (plancia della targa) o "floor" (riquadro del fuoriporta).
  var mode = null;
  // Fuoriporta. floorTs = stato dell'EVENT (ora della suonata) gia' considerato: ogni valore
  // nuovo e' una suonata. floorCloseAt = quando il riquadro si chiude da solo (orologio locale).
  // floorPrevMs = ora (di HA) dell'ultima suonata accettata; floorUserClosed = chiuso a mano:
  // una suonata entro FLOOR_BOUNCE_MS dalla precedente non lo riapre (rimbalzi/doppi invii,
  // come il debounce della notifica). skewMs = orologio di questo dispositivo meno quello di HA.
  var floorTs = null, floorCloseAt = 0, floorPrevMs = 0, floorUserClosed = false, skewMs = 0;
  // Ripiego senza video dal vivo: istantanee in catena (la successiva parte 2 s dopo che la
  // precedente e' arrivata o e' fallita). snapToken != null = ripiego in corso.
  var snapToken = null, snapTimer = null;
  var playerToken = null; // player del riquadro in corso (vedi startPlayer)
  var floorNote = "", floorNoteUntil = 0; // esito dell'apriporta, al posto del conto per 4 s
  var hiddenAt = 0; // quando la pagina e' andata in background (per riavviare il video al ritorno)
  var audioPaused = false; // altoparlante della plancia spento finche' e' aperta la vista di HA
  var moreInfoEnt = null; // entita' della vista di HA aperta dal guardiano (null = nessuna)
  // Configurazione riletta da sola (ogni 5 minuti, al ritorno in primo piano, alla riconnessione e
  // se l'orologio salta): cosi' un kiosk sempre aperto vede le opzioni nuove e lo scarto giusto.
  var cfgBusy = false, cfgAt = 0, skewStale = false, connSeen = null, lastWall = 0, lastPerf = 0;
  var FLOOR_BOUNCE_MS = 12000;
  var FLOOR_MIN_LEFT_MS = 3000; // meno di cosi' rimasto: non vale la pena aprirlo
  var FLOOR_FIRST_FRAME_MS = 10000; // senza un fotogramma entro questo tempo: istantanee
  var CFG_REFRESH_MS = 300000;
  var micWanted = false; // Rispondi toccato: il microfono parte appena c'e' il collegamento
  var micMuteChoice = false; // muto scelto in questa chiamata: vale anche sul player riaperto
  function perfNow() { try { return performance.now(); } catch (e) { return Date.now(); } }

  // ====================== Rispondi dalla notifica ======================
  // La notifica apre la plancia con ?nexus_vdc=rispondi&nexus_vdc_t=<ora della suonata, ms, HA>.
  // Il segno si toglie subito dall'indirizzo (HA lo porterebbe nelle altre viste, e la vista di
  // un'entita' lo rimetterebbe chiudendosi) senza toccare il resto (external_auth=1 delle app).
  // Si ricorda in sessionStorage: una ricarica della pagina non lo perde, e lo stesso segno vale
  // una volta sola. La risposta NON parte da sola: l'audio di una pagina non parte senza un tocco
  // (iOS e Android, impostazioni di fabbrica), quindi si apre la plancia e si aspetta Rispondi.
  var ANS_KEY = "nexus_vdc_rispondi";
  var ANS_MAX_MS = 300000; // oltre 5 minuti dalla suonata il segno non vale (come i pulsanti)
  var intent = null; // ora della suonata (ms, orologio di HA) da aprire; null = niente
  var forced = false; // plancia della chiamata aperta dal segno (anche dove non e' abilitato)
  // Se la pagina aperta dalla notifica mostra gia' la plancia del videocitofono (la card), si
  // risponde da li': niente seconda plancia in sovraimpressione (due Rispondi uno sopra l'altro
  // confondono). La card puo' comparire qualche centinaio di ms dopo la pagina, quindi prima di
  // aprire la sovraimpressione si aspetta INTENT_CARD_WAIT_MS; se la card compare dopo, la
  // sovraimpressione non ancora toccata si chiude (CARD_LATE_MS dall'apertura).
  var CARD_TAGS = { "VIMAR-VIDEOCITOFONO-CARD": true };
  var INTENT_CARD_WAIT_MS = 2500;
  var CARD_LATE_MS = 10000;
  var intentSince = 0; // perfNow() del primo giro in cui il segno poteva aprire (0 = non ancora)
  var forcedAt = 0, forcedTouched = false; // apertura della plancia forzata e primo tocco su di essa
  // Elemento piu' in alto in un punto, scendendo negli shadow root; la sovraimpressione del
  // guardiano non conta (copre la pagina proprio mentre si controlla se la card e' arrivata).
  // A ogni livello elementsFromPoint e salto dell'host: elementFromPoint di uno shadow root fa
  // l'hit test di tutto il documento e ridarebbe la sovraimpressione che sta sopra.
  function deepHit(x, y) {
    function top(root) {
      var list = [];
      try { list = root.elementsFromPoint(x, y) || []; } catch (e2) { return null; }
      for (var i = 0; i < list.length; i++) { if (!host || list[i] !== host) return list[i]; }
      return null;
    }
    var e = top(document);
    for (var n = 0; e && e.shadowRoot && n < 64; n++) {
      var d = top(e.shadowRoot);
      if (!d || d === e) break;
      e = d;
    }
    return e;
  }
  function inside(node, el) {
    for (var n = 0; node && n < 500; n++) {
      if (node === el) return true;
      node = node.parentNode && node.parentNode.nodeType === 11 ? node.parentNode.host : node.parentNode;
    }
    return false;
  }
  // La card si VEDE adesso col suo Rispondi attivo: il tasto e' nella finestra, non e' nascosto e
  // il punto centrale della parte visibile cade proprio sulla card (non coperta, non tagliata
  // da un contenitore chiuso). Una card in fondo alla pagina, fuori schermo, o senza un Rispondi
  // utile non conta: li' la sovraimpressione serve.
  function cardShown(el) {
    try {
      var a = el.shadowRoot && el.shadowRoot.getElementById("answer");
      if (!a) return false;
      // Rispondi disabilitato perche' manca l'entita' da premere: la card non serve. Disabilitato
      // perche' la chiamata e' gia' in conversazione (risposta altrove): conta, la sovraimpressione
      // avrebbe anche lei Rispondi disabilitato e sarebbe solo un doppione.
      if (a.classList && a.classList.contains("disab")) {
        var hh = getHass();
        if (!(hh && hh.states && convActive(hh))) return false;
      }
      var r = el.getBoundingClientRect();
      if (!(r.width > 0 && r.height > 0)) return false;
      // Nomi vecchi e nuovi delle opzioni (WebView 105-120 conoscono solo i vecchi).
      if (el.checkVisibility && !el.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true, visibilityProperty: true, opacityProperty: true })) return false;
      var t = a.getBoundingClientRect();
      if (!(t.width > 0 && t.height > 0)) return false;
      var vw = window.innerWidth || document.documentElement.clientWidth;
      var vh = window.innerHeight || document.documentElement.clientHeight;
      var x0 = Math.max(t.left, 0), x1 = Math.min(t.right, vw), y0 = Math.max(t.top, 0), y1 = Math.min(t.bottom, vh);
      if (x1 - x0 < 1 || y1 - y0 < 1) return false; // fuori dalla finestra
      return inside(deepHit((x0 + x1) / 2, (y0 + y1) / 2), el);
    } catch (e) { return false; }
  }
  function cardInPage() {
    var ha = document.querySelector("home-assistant");
    var stack = ha && ha.shadowRoot ? [ha.shadowRoot] : [];
    var roots = 0;
    while (stack.length && roots < 3000) {
      var all = stack.pop().querySelectorAll("*");
      roots++;
      for (var i = 0; i < all.length; i++) {
        var el = all[i];
        if (CARD_TAGS[el.tagName] && cardShown(el)) return true;
        if (el.shadowRoot) stack.push(el.shadowRoot);
      }
    }
    return false;
  }
  function ssGet() { try { return JSON.parse(sessionStorage.getItem(ANS_KEY) || "null"); } catch (e) { return null; } }
  function ssSet(v) { try { sessionStorage.setItem(ANS_KEY, JSON.stringify(v)); } catch (e) {} }
  function captureIntent() {
    var u;
    try { u = new URL(location.href); } catch (e) { return; }
    var p = u.searchParams;
    if (!p.has("nexus_vdc") && !p.has("nexus_vdc_t")) return;
    var v = p.get("nexus_vdc"), ts = parseInt(p.get("nexus_vdc_t") || "", 10);
    p.delete("nexus_vdc"); p.delete("nexus_vdc_t");
    try { history.replaceState(history.state, "", u.pathname + u.search + u.hash); } catch (e) {}
    if (v !== "rispondi" || !(ts > 0)) return;
    var s = ssGet();
    if (s && s.ts === ts) { if (!s.done) intent = ts; return; } // gia' visto: vale una volta
    ssSet({ ts: ts, done: false });
    intent = ts;
    intentSince = 0;
  }
  function intentDone() { if (intent) ssSet({ ts: intent, done: true }); intent = null; intentSince = 0; }
  (function () { var s = ssGet(); if (s && !s.done && s.ts > 0) intent = s.ts; })();
  captureIntent();
  window.addEventListener("location-changed", captureIntent);
  window.addEventListener("popstate", captureIntent);

  // Telecamera dell'overlay aperto (targa o fuoriporta).
  function activeCam() {
    if (!cfg) return null;
    return mode === "floor" ? (cfg.floor_camera || null) : (cfg.camera || null);
  }

  // Origine della chiamata attiva, dall'attributo stabile `origin` del sensore Stato
  // ("incoming" = squillo entrante, "monitor" = autoaccensione). null se l'add-on non lo espone
  // ancora (si ricade su rang). Vale per TUTTA la chiamata, azzerato a riposo dall'add-on.
  function originNow(hass) {
    if (!cfg || !cfg.status_sensor) return null;
    var s = hass.states[cfg.status_sensor];
    if (!s || !s.attributes || s.attributes.origin === undefined) return null;
    return s.attributes.origin;
  }

  // Anteprima disponibile? Flag esposto dall'add-on (>=0.3.3) come attributo del sensore
  // Stato. Assente (add-on vecchio / nessun ponte) o true => anteprima presente (Dahua).
  // False (Vimar): il video esiste solo in chiamata -> player aperto a "in conversazione".
  // Stato giu' (unavailable/unknown): attributi persi -> uso l'ultimo valore noto, NON
  // assumo anteprima (aprirebbe la camera Vimar fuori conversazione).
  function previewAvail(hass) {
    if (!cfg || !cfg.status_sensor) return true;
    var s = hass.states[cfg.status_sensor];
    if (s && (s.state === "unavailable" || s.state === "unknown")) return lastPreview;
    var v = s && s.attributes ? s.attributes.preview_before_answer : undefined;
    var res = v === undefined ? true : !!v;
    lastPreview = res;
    return res;
  }
  function liveVid() { return sr && sr.getElementById("live"); }
  function renderConnecting() {
    var el = sr && sr.getElementById("conn");
    var v = liveVid();
    if (el) el.className = "conn" + ((guardConnecting && v && v.videoWidth === 0) ? " on" : "");
  }
  function startPlayer(hass) {
    if (rtc) return;
    var v = liveVid();
    var cam = activeCam();
    if (!v || !cam) return;
    if (mode === "floor") {
      // Telecamera qualunque: audio solo in ricezione; "collegamento in corso" sopra l'istantanea
      // finche' non arriva il primo fotogramma. Se il video dal vivo non parte (camera senza
      // stream, WebRTC rifiutato, nessun fotogramma entro 10 s) restano le istantanee.
      guardConnecting = true;
      renderConnecting();
      // Il gettone scarta i fallimenti tardivi di un player gia' chiuso (overlay successivo).
      var token = {};
      playerToken = token;
      rtc = startWebRTC(hass, cam, v, function () { if (playerToken === token) startSnapshots(); }, true);
      setTimeout(function () {
        var lv = liveVid();
        if (playerToken === token && mode === "floor" && lv && !(lv.videoWidth > 0)) startSnapshots();
      }, FLOOR_FIRST_FRAME_MS);
      return;
    }
    guardConnecting = !previewAvail(hass);
    renderConnecting();
    rtc = startWebRTC(hass, cam, v, null);
    // Marche senza anteprima (Vimar): al tocco su Rispondi il collegamento non c'era ancora e il
    // microfono non poteva partire; parte adesso, col collegamento aperto "in conversazione".
    if (micWanted) startOverlayMic();
  }
  function stopPlayer() {
    playerToken = null;
    if (rtc) { try { rtc.stop(); } catch (e) {} rtc = null; }
    // Col collegamento si chiude anche il microfono: l'indicatore deve dirlo (la scelta del muto
    // resta in micMuteChoice per la riapertura).
    if (micActive || micMuted) { micActive = false; micMuted = false; renderOverlayMic(); }
    guardConnecting = false; renderConnecting();
  }
  // Player voluto quando l'overlay e' aperto E (anteprima presente, oppure in conversazione).
  // Il riquadro del fuoriporta lo vuole sempre.
  function syncPlayer(hass) {
    if (!host) return;
    if (mode === "floor" || previewAvail(hass) || convActive(hass)) startPlayer(hass); else stopPlayer();
  }
  // Ripiego del fuoriporta: niente video dal vivo -> istantanee della telecamera, in catena.
  // Ognuna si carica a parte (new Image) e sostituisce quella a schermo solo quando e' arrivata:
  // una camera lenta (istantanea da ffmpeg in 2-4 s) non resta mai a schermo nero, e non si
  // accumulano richieste. Una che non arriva in 10 s si abbandona e si passa alla successiva.
  function startSnapshots() {
    if (snapToken || mode !== "floor" || !sr) return;
    guardConnecting = false;
    renderConnecting();
    var v = liveVid();
    if (v) v.classList.remove("nxon");
    var tok = {};
    snapToken = tok;
    var next = function () { if (snapToken === tok) snapTimer = setTimeout(load, 2000); };
    var load = function () {
      snapTimer = null;
      if (snapToken !== tok) return;
      var hass = getHass();
      var cam = activeCam();
      var st = hass && cam && hass.states[cam];
      var pic = st && st.attributes && st.attributes.entity_picture;
      if (!pic) { next(); return; }
      var url = pic + (pic.indexOf("?") >= 0 ? "&" : "?") + "_nx=" + Date.now();
      var im = new Image();
      var done = false;
      var watch = setTimeout(function () { settle(false); }, 10000);
      var settle = function (ok) {
        if (done) return;
        done = true;
        clearTimeout(watch);
        im.onload = im.onerror = null;
        if (snapToken !== tok) return;
        if (ok) showSnapshot(im);
        next();
      };
      im.onload = function () { settle(true); };
      im.onerror = function () { settle(false); };
      im.src = url;
    };
    load();
  }
  // Mette a schermo l'istantanea gia' caricata al posto del poster (o la aggiunge se mancava).
  function showSnapshot(im) {
    var box = sr && sr.getElementById("video");
    if (!box) return;
    var old = sr.getElementById("img");
    im.id = "img";
    if (old) old.parentNode.replaceChild(im, old);
    else box.insertBefore(im, sr.getElementById("live"));
  }
  function stopSnapshots() {
    snapToken = null;
    if (snapTimer) { clearTimeout(snapTimer); snapTimer = null; }
  }
  // Il video del riquadro e' morto (pagina sospesa, rete persa, ripiego in corso)? Allora alla
  // prossima occasione (nuova suonata o ritorno in primo piano) si riprova il dal vivo.
  function floorPlayerBad() {
    if (snapToken) return true;
    var pc = rtc && rtc.pc;
    if (!pc) return !rtc;
    var bad = ["disconnected", "failed", "closed"];
    return bad.indexOf(pc.iceConnectionState) >= 0 || bad.indexOf(pc.connectionState) >= 0;
  }
  function restartFloorPlayer(hass) {
    if (!host || mode !== "floor") return;
    stopSnapshots();
    var v = liveVid();
    if (v) v.classList.remove("nxon");
    stopPlayer();
    startPlayer(hass);
  }

  // Audio della targa nell'overlay: il <video> parte muto (l'autoplay muto non viene
  // bloccato); si smuta solo su gesto utente (Rispondi o il tasto altoparlante).
  function setOverlayAudio(on) {
    audioOn = !!on;
    var v = sr && sr.getElementById("live");
    if (v) { try { v.muted = !audioOn; } catch (e) {} }
    var spk = sr && sr.getElementById("spk");
    if (spk) {
      spk.className = "spk" + (audioOn ? " on" : "");
      var ic = spk.querySelector("ha-icon");
      if (ic) ic.setAttribute("icon", audioOn ? "mdi:volume-high" : "mdi:volume-off");
    }
  }
  // Microfono dell'overlay (audio a due vie): parte ACCESO su Rispondi (gesto utente),
  // silenziabile col suo tasto; si chiude con l'overlay. Da provare alla targa (Companion/https).
  function startOverlayMic() {
    if (!rtc || !rtc.startMic) return;
    var r = rtc;
    r.startMic().then(function (ok) {
      // Permesso negato, prompt chiuso o niente microfono: non si riprova da soli.
      if (ok === false) micWanted = false;
      // Player gia' chiuso: niente da fare qui. Se se n'e' aperto un altro nella stessa chiamata, ha
      // la sua richiesta (startPlayer e Rispondi la fanno con micWanted).
      if (r !== rtc) return;
      micActive = !!ok;
      // Traccia nuova (nasce accesa): riprende la scelta del muto fatta in questa chiamata.
      micMuted = ok ? micMuteChoice : false;
      if (ok && r.setMicMuted) r.setMicMuted(micMuted);
      renderOverlayMic();
    });
  }
  function setOverlayMicMuted(muted) {
    micMuted = !!muted;
    micMuteChoice = micMuted; // resta anche se il player si chiude e si riapre
    if (rtc && rtc.setMicMuted) rtc.setMicMuted(micMuted);
    renderOverlayMic();
  }
  function renderOverlayMic() {
    var el = sr && sr.getElementById("mic");
    if (!el) return;
    el.className = "mic" + (micActive ? " on" : "") + (micMuted ? " muted" : "");
    var ic = el.querySelector("ha-icon");
    if (ic) ic.setAttribute("icon", micMuted ? "mdi:microphone-off" : "mdi:microphone");
    var tx = el.querySelector("#mictxt");
    if (tx) tx.textContent = micMuted ? "microfono muto" : "microfono acceso";
  }
  function convActive(hass) {
    if (!cfg || !cfg.status_sensor) return false;
    var s = hass.states[cfg.status_sensor];
    return !!(s && /convers/.test((s.state || "").toLowerCase()));
  }
  function refreshButtons(hass) {
    if (!sr) return;
    var a = sr.getElementById("answer");
    if (a) { if (convActive(hass)) a.classList.add("disab"); else a.classList.remove("disab"); }
  }

  // Per quanti ms tenere aperta la plancia dopo l'apertura, anche se il sensore di
  // chiamata e' gia' tornato OFF (dato dall'integrazione via WS: molti citofoni, es.
  // Dahua, tengono il sensore ON solo ~5 s per suonata). 0 = chiudi appena va OFF.
  function holdMs() {
    var h = (cfg && typeof cfg.hold_sec === "number") ? cfg.hold_sec : 60;
    return h * 1000;
  }

  // Legge (o rilegge) la configurazione. Non rimette mai cfg a null: una rilettura che va male
  // lascia quella di prima. Ricalcola lo scarto d'orologio a ogni lettura riuscita.
  function fetchCfg(hass) {
    if (cfgBusy) return;
    cfgBusy = true;
    var t0 = Date.now();
    var fine = function () { cfgBusy = false; cfgAt = perfNow(); skewStale = false; };
    hass.connection.sendMessagePromise({ type: "nexus_videocitofono/config" }).then(
      function (r) {
        // Scarto d'orologio: ora locale a meta' del giro meno l'ora di HA della risposta.
        var srv = r && r.now ? Date.parse(r.now) : NaN;
        if (!isNaN(srv)) skewMs = Math.round((t0 + Date.now()) / 2 - srv);
        if (r) cfg = r; else if (!cfg) cfg = {};
        fine();
      },
      function () { fine(); }
    );
  }
  function ensureCfg(hass) { if (!cfg) fetchCfg(hass); }
  // Rilettura quando serve: ogni 5 minuti, se l'orologio di questo dispositivo e' saltato o la
  // pagina e' stata sospesa (tempo di parete e tempo trascorso non tornano), alla riconnessione
  // a HA (riavvio di HA compreso) e al ritorno in primo piano (skewStale messo dal listener).
  function maybeRefreshCfg(hass) {
    var w = Date.now(), p = perfNow();
    if (lastPerf && Math.abs((w - lastWall) - (p - lastPerf)) > 2000) {
      skewStale = true;
      segnaTocco(); // risveglio senza visibilitychange: conta come un tocco (ricarica)
    }
    lastWall = w; lastPerf = p;
    var c = hass.connection;
    if (c && c !== connSeen && typeof c.addEventListener === "function") {
      connSeen = c;
      try { c.addEventListener("ready", function () { skewStale = true; }); } catch (e) {}
    }
    if (skewStale || p - cfgAt > CFG_REFRESH_MS) fetchCfg(hass);
  }

  function callIsOn(hass) {
    if (!cfg || !cfg.call_sensor) return false;
    var s = hass.states[cfg.call_sensor];
    return !!(s && s.state === "on");
  }

  function videoHTML(hass, c) {
    if (!c.camera) {
      // Fuoriporta senza telecamera: la scritta, grande, al posto del video. Un tocco chiude.
      if (c.text) {
        return '<div class="msg" id="msg"><ha-icon icon="mdi:bell-ring"></ha-icon><span>' + esc(c.text) + '</span></div>';
      }
      return '<div class="video" id="video"><ha-icon icon="mdi:cctv" style="--mdc-icon-size:46px;color:#bbb"></ha-icon></div>';
    }
    // Poster = snapshot istantaneo (entity_picture) mostrato subito; sopra, il <video>
    // WebRTC che lo copre appena parte il live. Cosi' niente schermo nero in attesa.
    var cam = hass.states[c.camera];
    var pic = cam && cam.attributes && cam.attributes.entity_picture;
    var poster = pic ? '<img id="img" src="' + esc(pic) + '">' : "";
    // Sfondo = icona cctv (lo still intercom non c'e' -> onerror nasconde l'img, niente
    // icona immagine rotta); sopra il <video> live; in alto a dx il tasto altoparlante.
    return '<div class="video" id="video">' +
      '<ha-icon class="vbg" icon="mdi:cctv"></ha-icon>' + poster +
      '<video id="live" autoplay playsinline muted></video>' +
      '<div class="conn" id="conn"><span class="dot"></span>collegamento in corso…</div>' +
      '<div class="spk" id="spk"><ha-icon icon="mdi:volume-off"></ha-icon></div>' +
      // Microfono solo dove si puo' rispondere (targa): il fuoriporta non ha Rispondi.
      (c.answer ? '<div class="mic" id="mic"><ha-icon icon="mdi:microphone"></ha-icon><span id="mictxt">microfono acceso</span></div>' : "") +
      '</div>';
  }

  function overlayHTML(hass, c) {
    var cmds = [];
    if (c.answer) cmds.push(["answer", "#2E9E6B", "mdi:phone", "Rispondi"]);
    if (c.door) cmds.push(["door", "#E39B32", "mdi:door-open", "Apriporta"]);
    if (c.hangup) cmds.push(["hangup", "#DE4A51", "mdi:phone-hangup", "Riaggancia"]);
    if (c.closeBtn) cmds.push(["chiudi", "#6B7785", "mdi:close", "Chiudi"]);
    var buttons = cmds.map(function (x) {
      return '<button class="cmd" id="' + x[0] + '"><span class="cer" style="background:' + x[1] + '">' +
        '<ha-icon icon="' + x[2] + '"></ha-icon></span><span>' + x[3] + '</span></button>';
    }).join("");
    var cmdsBox = buttons
      ? '<div class="cmds" style="grid-template-columns:repeat(' + cmds.length + ',1fr)">' + buttons + '</div>'
      : "";
    return "<style>" + OVERLAY_CSS + "</style>" +
      '<div class="bd" id="bd"><div class="plancia">' +
      '<div class="hdr"><div class="ttlbox"><span class="ttl">' + esc(c.title || "Videocitofono") + '</span>' +
      (c.sub ? '<span class="sub" id="sub"></span>' : "") + '</div>' +
      '<button class="x" id="close"><ha-icon icon="mdi:close"></ha-icon></button></div>' +
      videoHTML(hass, c) + cmdsBox + "</div></div>";
  }

  // Contenuto del riquadro del fuoriporta: telecamera e apriporta suoi, niente Rispondi ne'
  // Riaggancia, tasto Chiudi e conto alla rovescia sotto il titolo (col messaggio, se c'e').
  // Senza telecamera, al posto del video la scritta (text).
  function floorView(hass) {
    var c = cfg || {};
    var s = c.floor_ring && hass.states[c.floor_ring];
    var msg = s && s.attributes && s.attributes.msg ? String(s.attributes.msg).trim() : "";
    return {
      title: (c.floor_title || "Fuoriporta") + (msg ? ": " + msg : ""),
      camera: c.floor_camera || null,
      text: c.floor_camera ? null : "Qualcuno sta suonando alla porta",
      door: c.floor_door || null,
      closeBtn: true,
      sub: true
    };
  }

  function show(hass, kind) {
    closeOurMoreInfo(); // la plancia nuova non deve finire sotto una vista aperta prima
    mode = kind === "floor" ? "floor" : "call";
    if (mode === "call") {
      chiamataN++; // ogni plancia della targa ha il suo campanello (soundTick)
      // Rispondi della notifica consumato dalla card della pagina un attimo prima: chi l'ha
      // premuto e' qui, niente campanello (vedi handleIntent).
      if (rispostaCardAt && perfNow() - rispostaCardAt < RISPOSTA_MS) planciaToccata = true;
      rispostaCardAt = 0;
    }
    var c = mode === "floor" ? floorView(hass) : (cfg || {});
    host = document.createElement("div");
    host.id = "nexus-vdc-overlay";
    host.style.cssText = "position:fixed;inset:0;z-index:2147483000;";
    sr = host.attachShadow({ mode: "open" });
    sr.innerHTML = overlayHTML(hass, c);
    document.body.appendChild(host);
    audioOn = false; micActive = false; micMuted = false; audioPaused = false; micWanted = false; micMuteChoice = false; // ogni overlay nuovo parte muto, mic spento
    var $ = function (id) { return sr && sr.getElementById(id); };
    // Un tocco qualsiasi sulla plancia: e' in uso, una card comparsa dopo non la chiude.
    // Anche il campanello tace al primo tocco sulla plancia: c'e' qualcuno (vedi soundTick).
    // Sul riquadro del fuoriporta il tocco ferma il suo suono; su Rispondi anche un fuoriporta in
    // coda non parte (sta per cominciare la conversazione).
    var tocco = function (e) {
      forcedTouched = true;
      if (mode === "floor") {
        try { nexusSuonatore().lascia("vdc_fuoriporta"); } catch (x) {}
        return;
      }
      if (mode !== "call") return;
      var t = e && e.target;
      if (c.answer && t && t.closest && t.closest("#answer")) { rispostaVista(); return; }
      if (!planciaToccata) {
        planciaToccata = true;
        try { nexusSuonatore().lascia("vdc_targa"); } catch (x) {}
      }
    };
    sr.addEventListener("pointerdown", tocco, true);
    sr.addEventListener("click", tocco, true);
    if ($("bd")) $("bd").addEventListener("click", function (e) { if (e.target === $("bd")) userDismiss(); });
    if ($("close")) $("close").onclick = userDismiss;
    // Rispondi = gesto utente -> smuto l'audio; bloccato se gia' "in conversazione"
    // (due dispositivi che rispondono riavviano il relay audio dell'add-on).
    // Gli stati si leggono da getHass(): HA sostituisce hass a ogni cambio, quello di show() e'
    // vecchio. Il <video> si smuta e si avvia DENTRO il tocco (lo sblocco dell'audio vale per
    // quell'elemento); il microfono, se il collegamento non c'e' ancora (Vimar senza anteprima),
    // parte quando si apre (micWanted, vedi startPlayer).
    var lastAnswer = 0;
    if (c.answer && $("answer")) $("answer").onclick = function () {
      var h = getHass() || hass;
      if (convActive(h)) return;
      // Doppio tocco: una sola pressione (lo Stato cambia solo al giro dopo).
      var ora = Date.now();
      if (ora - lastAnswer < 1500) return;
      lastAnswer = ora;
      activate(h, c.answer);
      setOverlayAudio(true);
      var lv = liveVid();
      if (lv && lv.play) { try { var pr = lv.play(); if (pr && pr.catch) pr.catch(function () {}); } catch (e) {} }
      micWanted = true;
      micMuteChoice = false; // Rispondi = microfono acceso, anche se prima era stato messo muto
      startOverlayMic();
    };
    if (c.door && $("door")) $("door").onclick = mode === "floor"
      ? function () { floorDoor(getHass() || hass, c.door); }
      : function () { activate(getHass() || hass, c.door); };
    if (c.hangup && $("hangup")) $("hangup").onclick = function () { activate(getHass() || hass, c.hangup); userDismiss(); };
    if ($("chiudi")) $("chiudi").onclick = userDismiss;
    // Fuoriporta senza telecamera: un tocco sulla scritta chiude il riquadro (il suono si ferma
    // gia' col tocco, qui sopra).
    if ($("msg")) $("msg").onclick = userDismiss;
    // Tocco sul video: la vista della telecamera di HA (more-info). L'evento va mandato a
    // <home-assistant>, che lo ascolta solo su se stesso: l'overlay sta fuori, in document.body.
    if (c.camera && $("video")) $("video").onclick = mode === "floor"
      // Fuoriporta: il riquadro si chiude e resta la vista di HA.
      ? function () {
        var cam = c.camera;
        userDismiss();
        openMoreInfo(cam);
      }
      // Targa: la plancia resta sotto coi suoi tasti (il dialogo di HA e' nel top layer, sopra
      // qualunque z-index). Il dialogo ha l'audio acceso: se la plancia aveva l'altoparlante
      // acceso lo spengo finche' il dialogo e' aperto (niente voce doppia), poi lo riaccendo.
      : function () {
        if (audioOn) { setOverlayAudio(false); audioPaused = true; }
        if (!openMoreInfo(c.camera)) { if (audioPaused) { audioPaused = false; setOverlayAudio(true); } }
      };
    // Tasto altoparlante: smuta/muta senza rispondere; stopPropagation per non aprire
    // la vista nativa (click sul .video). Still mancante (camera intercom): lo nascondo.
    // Una scelta a mano vale piu' del ripristino alla chiusura della vista di HA.
    if ($("spk")) $("spk").onclick = function (e) { e.stopPropagation(); audioPaused = false; setOverlayAudio(!audioOn); };
    if ($("mic")) $("mic").onclick = function (e) { e.stopPropagation(); setOverlayMicMuted(!micMuted); };
    var img0 = $("img");
    if (img0) img0.onerror = function () { img0.style.display = "none"; };
    // Video live via WebRTC. Rivela il video a frame arrivati; con anteprima al "playing".
    // Su marche senza anteprima (Vimar) il player si apre solo "in conversazione" (syncPlayer,
    // chiamato qui e dal tick). Il video arriva subito grazie alla traccia calda dell'add-on
    // (>=0.3.14): niente watchdog di riapertura (lasciava upstream webrtc:ws appesi su HA).
    var vid = c.camera && $("live");
    if (vid) {
      var reveal = function () {
        if (mode === "floor") {
          // Fuoriporta: il video copre l'istantanea solo a fotogrammi arrivati (anche se nel
          // frattempo erano partite le istantanee: il dal vivo, se arriva, vince).
          if (vid.videoWidth > 0) { stopSnapshots(); vid.classList.add("nxon"); guardConnecting = false; renderConnecting(); }
          return;
        }
        if (previewAvail(hass)) { vid.classList.add("nxon"); }
        else if (vid.videoWidth > 0) { vid.classList.add("nxon"); guardConnecting = false; renderConnecting(); }
      };
      vid.addEventListener("playing", reveal);
      vid.addEventListener("resize", reveal);
      syncPlayer(hass);
    }
  }

  function refreshVideo(hass) {
    var camId = activeCam();
    if (!sr || !camId || snapToken) return; // con le istantanee ci pensa startSnapshots
    var img = sr.getElementById("img");
    var cam = hass.states[camId];
    var pic = cam && cam.attributes && cam.attributes.entity_picture;
    if (img && pic && img.getAttribute("src") !== pic) img.setAttribute("src", pic);
  }

  function close() {
    // La vista di HA aperta dalla plancia della targa finisce con la chiamata. Quella aperta dal
    // riquadro del fuoriporta resta all'utente (il riquadro si e' chiuso apposta per lei).
    if (mode === "call") closeOurMoreInfo();
    stopSnapshots();
    playerToken = null;
    if (rtc) { try { rtc.stop(); } catch (e) {} rtc = null; }
    if (host) { host.remove(); host = null; sr = null; }
    audioOn = false; guardConnecting = false; micActive = false; micMuted = false;
    audioPaused = false; micWanted = false; micMuteChoice = false;
    if (mode === "call") rispostaAt = 0; // chiamata finita: il fuoriporta torna a suonare
    mode = null;
    forced = false;
    planciaToccata = false;
    try { nexusSuonatore().lascia("vdc_targa"); } catch (e) {} // plancia chiusa: niente squillo
  }
  // Chiusura utente. Targa: non riaprire finche' squilla. Fuoriporta: un rimbalzo o un doppio
  // invio subito dopo non lo riapre (vedi floorTick).
  function userDismiss() {
    if (mode === "floor") floorUserClosed = true; else dismissed = true;
    close();
  }

  // Con l'add-on: il sensore STATO comanda. Torna true (in corso) / false (a riposo)
  // / null (sconosciuto -> usa il fallback sul sensore di chiamata). Serve perche' con
  // l'add-on il binary_sensor va OFF appena si RISPONDE, mentre la conversazione
  // continua: chiudere sul binary OFF farebbe sparire la plancia mentre si parla.
  function statoActive(hass) {
    if (!cfg || !cfg.status_sensor) return null;
    var s = hass.states[cfg.status_sensor];
    if (!s || s.state === "unavailable" || s.state === "unknown") return null;
    return s.state !== "a riposo";
  }

  // ====================== fuoriporta ======================
  // Ora della suonata = stato dell'EVENT "Fuoriporta" (timestamp ISO del fire). null se non c'e'
  // il fuoriporta, se l'entita' non e' disponibile o se l'evento non e' una suonata.
  function floorStamp(hass) {
    if (!cfg || !cfg.floor_ring) return null;
    var s = hass.states[cfg.floor_ring];
    if (!s || !s.state || s.state === "unknown" || s.state === "unavailable") return null;
    var et = s.attributes ? s.attributes.event_type : undefined;
    if (et && et !== "ring") return null;
    return s.state;
  }
  // Segna come gia' considerata la suonata attuale (non aprira' il riquadro piu' tardi).
  function floorSeen(hass) { var ts = floorStamp(hass); if (ts) floorTs = ts; }
  function floorMs() {
    var t = (cfg && typeof cfg.floor_timeout_s === "number") ? cfg.floor_timeout_s : 60;
    return Math.max(1, t) * 1000;
  }
  function renderFloorLeft(now) {
    var el = sr && sr.getElementById("sub");
    if (!el) return;
    if (floorNote && now < floorNoteUntil) { el.textContent = floorNote; return; }
    var left = Math.max(0, Math.ceil((floorCloseAt - now) / 1000));
    el.textContent = "si chiude tra " + left + " s";
  }
  // Apriporta del fuoriporta: stessa mappatura per dominio degli altri tasti, ma con l'esito
  // scritto sotto il titolo (la porta di casa: chi preme deve sapere se il comando e' partito).
  function floorDoor(hass, ent) {
    var s = PRESS[String(ent).split(".")[0]];
    if (!s) return;
    var nota = function (t) { floorNote = t; floorNoteUntil = Date.now() + 4000; renderFloorLeft(Date.now()); };
    var p;
    try { p = hass.callService(s[0], s[1], { entity_id: ent }); } catch (e) { p = Promise.reject(e); }
    nota("apriporta…");
    Promise.resolve(p).then(
      function () { nota("apriporta inviato"); },
      function () { nota("apriporta non riuscito"); }
    );
  }
  // La pagina aperta e' la plancia della notifica (dove porta il tocco sulla notifica)?
  function onNotifyDashboard() {
    var u = cfg && cfg.notify_url;
    if (!u || typeof u !== "string") return false;
    u = u.split("?")[0].split("#")[0].replace(/\/+$/, "");
    if (!u || u.charAt(0) !== "/") return false;
    var p = String(location.pathname || "").replace(/\/+$/, "");
    return p === u || p.indexOf(u + "/") === 0;
  }
  function floorTick(hass, now) {
    var shown = !!host && mode === "floor";
    if (!cfg.floor_ring) { if (shown) close(); return; }
    // Senza telecamera il riquadro e' solo la scritta: serve ai tablet a muro (dispositivi
    // abilitati), non a chi apre la plancia della notifica (la notifica l'ha appena letta, e la
    // card mostra gia' il fuoriporta).
    if (!cfg.floor_camera && !lsGet()) { if (shown) close(); floorSeen(hass); return; }
    var ts = floorStamp(hass);
    var fresh = !!ts && ts !== floorTs;
    // Scarto d'orologio in rilettura (orologio saltato, ritorno in primo piano, riconnessione):
    // una suonata nuova si giudica al giro dopo, con lo scarto aggiornato.
    if (fresh && (skewStale || cfgBusy)) fresh = false;
    var ok = false, left = 0, bounce = false;
    if (fresh) {
      floorTs = ts;
      var tsMs = Date.parse(ts);
      if (!isNaN(tsMs)) {
        // Eta' della suonata con l'orologio di HA (corretto dello scarto): aprendo l'app dalla
        // notifica il riquadro compare per il tempo che resta; una suonata vecchia non apre.
        var age = Math.max(0, (now - skewMs) - tsMs);
        left = floorMs() - age;
        ok = left >= FLOOR_MIN_LEFT_MS;
        // Rimbalzo come il debounce della notifica: rispetto all'ultima suonata NON rimbalzo.
        bounce = !!floorPrevMs && (tsMs - floorPrevMs) >= 0 && (tsMs - floorPrevMs) < FLOOR_BOUNCE_MS;
        if (ok && !bounce) floorPrevMs = tsMs;
      }
    }
    if (shown) {
      if (ok) {
        floorCloseAt = now + left; // nuova suonata col riquadro aperto: riparte il conto
        var t = sr && sr.querySelector(".ttl");
        if (t) t.textContent = floorView(hass).title; // il messaggio della suonata nuova
        if (floorPlayerBad()) restartFloorPlayer(hass); // video morto: si riprova il dal vivo
      }
      if (now >= floorCloseAt) { close(); return; }
      refreshVideo(hass);
      syncPlayer(hass);
      renderFloorLeft(now);
      return;
    }
    if (!ok) return;
    if (bounce && floorUserClosed) return; // appena chiuso a mano: rimbalzo o doppio invio
    floorUserClosed = false;
    floorCloseAt = now + left;
    floorNote = ""; floorNoteUntil = 0;
    show(hass, "floor");
    renderFloorLeft(now);
  }

  // Segno "rispondi" in attesa: apre la plancia della chiamata se la chiamata e' ancora in corso,
  // anche dove il guardiano non e' abilitato. true = aperta adesso (il resto del giro non serve).
  function handleIntent(hass, now) {
    if (skewStale || cfgBusy) return false; // scarto d'orologio da rileggere: al giro dopo
    var age = (now - skewMs) - intent;
    if (age > ANS_MAX_MS || age < -60000) { intentDone(); return false; }
    if (host && mode === "call") { // gia' aperta (abilitato qui): chi ha premuto Rispondi c'e'
      rispostaVista();
      intentDone(); return false;
    }
    // Un'autoaccensione (aperta da qualcuno in casa) non e' la chiamata della notifica.
    if (originNow(hass) === "monitor") { intentDone(); return false; }
    var sa = statoActive(hass);
    // Con lo Stato del ponte: in corso finche' non torna "a riposo". Senza: sensore di chiamata
    // acceso, oppure entro il tempo della suonata (sensori a impulso), contato DALLA suonata.
    var live = sa !== null ? sa : (callIsOn(hass) || age < holdMs());
    if (!live) {
      if (sa === false || (sa === null && age >= holdMs())) intentDone(); // chiamata finita
      return false;
    }
    // Sensore a impulso gia' spento e pochi secondi rimasti: la plancia comparirebbe per un
    // lampo e si chiuderebbe prima del tocco. Meglio non aprirla.
    if (sa === null && !callIsOn(hass) && holdMs() - age < FLOOR_MIN_LEFT_MS) {
      intentDone();
      return false;
    }
    // La plancia c'e' gia' nella pagina (card): si risponde da li', il segno e' consumato. Se sopra
    // c'era il riquadro del fuoriporta si chiude come chiuso a mano: chi ha toccato Rispondi vuole
    // la targa, e un rimbalzo del fuoriporta non lo riapre sopra la card.
    // Sul dispositivo abilitato la plancia si apre lo stesso sopra la card (giro normale): chi ha
    // premuto Rispondi e' qui, quella plancia non deve squillare (show) e un fuoriporta non parte.
    if (cardInPage()) {
      if (host && mode === "floor") { floorUserClosed = true; close(); }
      rispostaCardAt = rispostaAt = perfNow();
      intentDone(); return false;
    }
    if (!intentSince) intentSince = perfNow();
    // La card puo' arrivare dopo: si aspetta. Salvo quando, senza Stato e col sensore a impulso
    // gia' spento, l'attesa si mangerebbe il tempo rimasto della suonata: allora si apre subito.
    var urgente = sa === null && !callIsOn(hass) &&
      holdMs() - age < FLOOR_MIN_LEFT_MS + INTENT_CARD_WAIT_MS + 1000;
    if (!urgente && perfNow() - intentSince < INTENT_CARD_WAIT_MS) return false;
    if (host) close(); // era aperto il riquadro del fuoriporta: la targa ha la precedenza
    show(hass, "call");
    planciaToccata = true; // aperta dal Rispondi della notifica: c'e' qualcuno, niente campanello
    rispostaAt = perfNow(); // e un fuoriporta non parte sopra la conversazione che comincia
    forced = true;
    forcedAt = perfNow(); forcedTouched = false;
    dismissed = false; rang = true;
    shownAt = sa === null ? Math.min(now, intent + skewMs) : now;
    floorSeen(hass);
    intentDone();
    return true;
  }

  function tick() {
    var hass = getHass();
    if (!hass || !hass.states) return; // all'avvio di HA gli stati arrivano dopo
    captureIntent(); // il segno puo' arrivare anche dopo il caricamento (navigazione interna)
    if (!cfg) { ensureCfg(hass); return; }
    maybeRefreshCfg(hass);
    if (intent && handleIntent(hass, Date.now())) return;
    // Plancia forzata non ancora toccata e la card e' comparsa dopo (pagina lenta): resta la card.
    // Solo dove il guardiano non e' abilitato: li' la plancia automatica si comporta come sempre.
    if (forced && host && mode === "call" && !forcedTouched && !lsGet() &&
        perfNow() - forcedAt < CARD_LATE_MS && cardInPage()) {
      close();
    }
    if (!lsGet() && !(forced && host && mode === "call")) { // non abilitato qui
      dismissed = false; shownAt = 0; rang = false;
      // Eccezione del fuoriporta: sulla plancia dove porta la sua notifica il riquadro compare
      // anche qui (chi tocca la notifica vuole vedere chi c'e'), salvo che la targa sia occupata.
      // La plancia automatica della targa resta solo sui dispositivi abilitati, come prima.
      var saOff = statoActive(hass);
      var targaBusy = saOff !== null ? saOff : callIsOn(hass);
      if (onNotifyDashboard() && !targaBusy) {
        if (host && mode !== "floor") close();
        floorTick(hass, Date.now());
        return;
      }
      if (host) close();
      floorSeen(hass); // riabilitandolo non riapre una suonata gia' passata
      return;
    }
    var now = Date.now();
    var sa = statoActive(hass);
    var on = callIsOn(hass);
    if (on) rang = true; // ha SQUILLATO in questo ciclo (chiamata in arrivo = incoming)
    var callShown = !!host && mode === "call";
    var active;
    if (sa !== null) {
      // add-on: "in corso" finche' lo Stato non torna "a riposo" (NON sul binary OFF).
      active = sa;
    } else {
      // fallback: mentre il sensore di chiamata e' ON, OPPURE — una volta aperta — per
      // almeno hold_sec dall'apertura (copre i sensori a impulso ~5 s). La finestra
      // parte da shownAt (non si aggiorna mentre e' ON: niente scia dopo una chiamata lunga).
      active = on || (callShown && shownAt && now < shownAt + holdMs());
    }
    if (!active) {
      if (callShown) close(); // fine: reset + chiudi
      dismissed = false; shownAt = 0; rang = false;
      floorTick(hass, now);
      return;
    }
    if (callShown) {
      refreshVideo(hass); refreshButtons(hass); syncPlayer(hass);
      floorSeen(hass); // la targa ha la precedenza: un fuoriporta intanto non si apre dopo
      return;
    }
    // Apri la plancia automatica SOLO per una chiamata IN ARRIVO. Segnale, in ordine di
    // preferenza: l'attributo stabile `origin` del sensore Stato ("incoming"|"monitor", valido
    // per TUTTA la chiamata, azzerato a riposo), se l'add-on lo espone; altrimenti `rang` (il
    // binary "chiamata in arrivo" e' andato ON nel ciclo). Un'autoaccensione ha origin="monitor"
    // / binary SEMPRE OFF -> non apre. NB: l'attributo `dialing` NON serve (dura <1s, il tick da
    // 1s lo manca: provato dal vivo 22/11). Col solo rang, a reload a chiamata gia' in corso la
    // plancia non si riapre (edge stretto, kiosk); con `origin` invece si riapre.
    var origin = originNow(hass);
    var incoming = (origin !== null) ? (origin === "incoming") : rang;
    if (!dismissed && incoming) {
      if (host) close(); // era aperto il riquadro del fuoriporta: la targa ha la precedenza
      show(hass, "call"); shownAt = now;
      floorSeen(hass);
      return;
    }
    // Conversazione con la targa in corso (risposta dalla card, autoaccensione): la targa ha la
    // precedenza anche qui, il riquadro del fuoriporta non copre la card (resta la notifica).
    if (convActive(hass)) {
      if (host && mode === "floor") close();
      floorSeen(hass);
      return;
    }
    // Targa che squilla ma con la plancia chiusa a mano: il fuoriporta puo' aprirsi.
    floorTick(hass, now);
  }

  // ====================== Suoneria in pagina (dalla 0.3.8) ======================
  // Solo dove il guardiano e' abilitato (i tablet a muro). In Accesso Guidato iOS non fa suonare
  // le notifiche: lo squillo lo fa la pagina, col suonatore comune.
  // - Targa: il campanello suona DUE volte di fila all'apertura della plancia di una chiamata in
  //   arrivo, e tace prima se qualcuno tocca la plancia (Rispondi, Apriporta, Riaggancia,
  //   altoparlante, video: c'e' qualcuno), se Rispondi, Apriporta o Riaggancia vengono premuti da
  //   un altro dispositivo, se qualcuno sta parlando (Stato del ponte «in conversazione») o se la
  //   plancia si chiude (fine chiamata, Riaggancia, chiusa a mano).
  //   Chi preme Rispondi sulla notifica e apre la pagina c'e': li' il campanello non parte.
  // - Fuoriporta: il suo suono UNA volta per ogni suonata nuova (doppi invii entro 12 s: una),
  //   anche senza la telecamera del riquadro; non mentre si parla con la targa ne' appena premuto
  //   Rispondi (lo Stato «in conversazione» arriva dopo). Mentre suona il campanello della targa
  //   aspetta che finisca (priorita' piu' bassa). Un tocco sul suo riquadro lo ferma.
  // Si giudica dopo il giro del guardiano, su quello che il giro ha deciso (plancia aperta o no).
  var PRIO_TARGA = 20, PRIO_FUORIPORTA = 10;
  // Rispondi visto (perfNow): per un po' un fuoriporta non suona, la conversazione sta per
  // cominciare. rispostaCardAt: Rispondi della notifica consumato dalla card (vedi show).
  var rispostaAt = 0, rispostaCardAt = 0, RISPOSTA_MS = 10000;
  function rispostaRecente() { return rispostaAt > 0 && perfNow() - rispostaAt < RISPOSTA_MS; }
  // Rispondi visto (tocco su Rispondi, notifica, altro dispositivo): il campanello tace e un
  // fuoriporta in coda non parte. Prima il fuoriporta: lasciata la targa partirebbe subito.
  function rispostaVista() {
    rispostaAt = perfNow();
    if (mode === "call") planciaToccata = true;
    try { var S = nexusSuonatore(); S.lascia("vdc_fuoriporta"); S.lascia("vdc_targa"); } catch (e) {}
  }
  var CICLI_TARGA = 2; // giri del file del campanello per ogni chiamata
  var chiamataN = 0; // contatore delle plance della targa aperte (id del campanello)
  // Suonata del fuoriporta piu' vecchia di cosi' non suona (pagina appena aperta o ricaricata).
  // Largo abbastanza per un iPad svegliato dallo standby (nella prova del 20/12: 4 s).
  var FLOOR_SOUND_MAX_AGE_MS = 20000;
  var floorSoundTs = null; // ultima suonata del fuoriporta gia' considerata per il suono
  var floorSoundPrevMs = 0; // ora (HA) dell'ultima suonata del fuoriporta che ha suonato
  var planciaToccata = false; // primo tocco sulla plancia della chiamata: il campanello tace
  // Rispondi, Apriporta o Riaggancia premuti da un altro dispositivo (anche dalle azioni della
  // notifica, che premono le stesse entita'): lo stato di un button e' l'ora dell'ultima pressione.
  // Premuto = ora della pressione dall'inizio della chiamata in poi (orologio di HA, niente
  // scarto da correggere), anche prima che la plancia di QUESTA pagina si aprisse (iPad che si
  // sveglia dopo); in piu' un'ora nuova rispetto alla foto presa all'apertura.
  var tastiPlancia = null, tastiFoto = null, tastiDa = NaN;
  var IMPULSO_MAX_MS = 10000;
  // Inizio della chiamata (ms, orologio di HA): ultimo cambio dello Stato del ponte; senza Stato,
  // del sensore di chiamata (gia' spento: impulso di pochi secondi, si conta da prima).
  function inizioChiamata(hass) {
    var s = cfg.status_sensor && statoActive(hass) !== null ? hass.states[cfg.status_sensor] : null;
    if (s) return Date.parse(s.last_changed);
    var c = cfg.call_sensor ? hass.states[cfg.call_sensor] : null;
    if (!c) return NaN;
    return Date.parse(c.last_changed) - (c.state === "on" ? 0 : IMPULSO_MAX_MS);
  }
  // Le entita' a stato-ora: lo stato e' l'ora dell'ultima pressione (scene: dell'ultima attivazione).
  function aStatoOra(d) { return d === "button" || d === "input_button" || d === "scene"; }
  // Firma di una pressione. Entita' a stato-ora: lo stato. Script e automation: l'ora dell'ultimo
  // avvio. Lock, switch, light, cover (Dahua & co.): l'ora del passaggio ad aperto/acceso, vuota
  // se chiusi/spenti (la richiusura da sola non e' una pressione).
  function firmaTasto(d, s) {
    if (!s) return "";
    if (aStatoOra(d)) return String(s.state);
    var a = s.attributes || {};
    if (d === "script" || d === "automation") return a.last_triggered ? String(a.last_triggered) : "";
    var v = s.state;
    var attivo = d === "lock" ? (v === "unlocked" || v === "unlocking" || v === "open" || v === "opening")
      : d === "cover" ? (v === "open" || v === "opening") : v === "on";
    return attivo && s.last_changed ? String(s.last_changed) : "";
  }
  function tastiTarga(hass) {
    var foto = {};
    [cfg.answer, cfg.door, cfg.hangup].forEach(function (id) {
      if (!id) return;
      var d = String(id).split(".")[0];
      if (!PRESS[d]) return;
      foto[id] = firmaTasto(d, hass.states[id]);
    });
    return foto;
  }
  // L'entita' premuta altrove ("" = nessuna).
  function tastoPremutoAltrove(hass) {
    var ora = tastiTarga(hass);
    if (tastiPlancia !== host) { tastiPlancia = host; tastiFoto = ora; tastiDa = inizioChiamata(hass); }
    for (var id in ora) {
      var t = Date.parse(ora[id]);
      if (isNaN(t)) continue; // unknown, unavailable, chiusa/spenta: nessuna pressione
      // Una pressione per QUESTA chiamata viene dopo la notifica, quindi dopo l'inizio.
      if (ora[id] !== tastiFoto[id] || t >= tastiDa) return id;
    }
    return "";
  }
  function soundTick() {
    var S = nexusSuonatore();
    var hass = getHass();
    if (!hass || !hass.states || !cfg) { S.lascia("vdc_targa"); return; }
    if (!lsGet()) {
      S.lascia("vdc_targa");
      floorSoundTs = floorStamp(hass) || floorSoundTs; // riabilitandolo non suona una suonata passata
      return;
    }
    var conv = convActive(hass);
    if (host && mode === "call" && !planciaToccata) {
      var premuto = tastoPremutoAltrove(hass);
      if (rispostoDallaNotifica() || (premuto && premuto === cfg.answer)) rispostaVista();
      else if (premuto) planciaToccata = true;
    }
    var squilla = !!host && mode === "call" && !planciaToccata && !conv;
    // Si parla con la targa (o si e' appena risposto): niente fuoriporta sopra la voce. Prima
    // della targa: lasciata la targa, un fuoriporta in attesa partirebbe per un attimo.
    var risposto = conv || rispostaRecente();
    if (risposto) S.lascia("vdc_fuoriporta");
    // Chiamato a ogni giro: per la stessa plancia il suonatore lo prende una volta sola. Attesa =
    // durata della suonata: se iOS lo ferma (iPad che si sveglia) si riprova finche' la plancia
    // e' aperta; qui lo si lascia appena non serve piu'.
    if (squilla) S.suonaVolte("vdc_targa", cfg.sound_call, PRIO_TARGA, "targa" + chiamataN, CICLI_TARGA, holdMs());
    else S.lascia("vdc_targa");
    var ts = floorStamp(hass);
    if (!ts || ts === floorSoundTs) return;
    if (skewStale || cfgBusy) return; // scarto d'orologio in rilettura: si giudica al giro dopo
    floorSoundTs = ts;
    if (risposto) return;
    var tsMs = Date.parse(ts);
    if (isNaN(tsMs)) return;
    var age = (Date.now() - skewMs) - tsMs;
    if (age < -5000 || age > FLOOR_SOUND_MAX_AGE_MS) return;
    // Rimbalzo o doppio invio (entro 12 s dall'ultima che ha suonato): come notifica e riquadro.
    var d = tsMs - floorSoundPrevMs;
    if (floorSoundPrevMs && d >= 0 && d < FLOOR_BOUNCE_MS) return;
    floorSoundPrevMs = tsMs;
    // Col campanello della targa in corso aspetta che finisca (priorita' piu' bassa: il suonatore
    // lo tiene in coda finche' il campanello suona); con la plancia della targa muta suona subito.
    S.unaVolta("vdc_fuoriporta", cfg.sound_floor, PRIO_FUORIPORTA, ts);
  }
  // Segno «Rispondi» della notifica ancora da consumare (al ritorno in primo piano handleIntent
  // aspetta lo scarto d'orologio, e intanto la plancia puo' aprirsi dal giro normale).
  function rispostoDallaNotifica() {
    if (!intent) return false;
    var age = (Date.now() - skewMs) - intent;
    return age <= ANS_MAX_MS && age >= -60000;
  }

  // ====================== Ricarica dopo un aggiornamento ======================
  // Una pagina sempre aperta (tablet a muro) continua a usare il guardiano con cui si e' aperta:
  // dopo un aggiornamento dell'integrazione si ricarica da sola, per prendere quello nuovo.
  // La versione di questa pagina e' quella nell'indirizzo che Home Assistant ha messo nella
  // pagina (import("...guardian.js?v=...") in uno script, o il src di un tag <script>); quella
  // attuale la dice la configurazione (guardian_v). Una volta per versione (sessionStorage: se la
  // pagina ricaricata avesse ancora il guardiano vecchio, niente giri a vuoto), solo dove il
  // guardiano e' abilitato e solo a riposo:
  // - Home Assistant avviato del tutto e collegato, e 10 s di quiete dopo ogni momento di
  //   passaggio (ritorno in primo piano, riconnessione, orologio saltato, rilettura della
  //   config): intanto si decide una suonata arrivata mentre la pagina dormiva, e il guardiano
  //   dell'allarme riconferma i suoi stati;
  // - videocitofono non occupato (vdcOccupato): niente plancia, riquadro o vista aperti, niente
  //   chiamata ne' conversazione, nessuna suonata recente;
  // - nessun suono del suonatore comune, tastierino dell'allarme chiuso;
  // - nessun tocco ne' tasto nell'ultimo minuto (tempo di parete: il sonno conta come quiete;
  //   lo schermo che si sveglia conta come un tocco, perche' il tocco che lo sveglia non
  //   arriva alla pagina: visibilitychange, o l'orologio saltato visto da maybeRefreshCfg);
  // - solo nelle plance e nella Panoramica (pannelli «lovelace» e «home» coi suoi riepiloghi),
  //   mai con una plancia in modifica, con una finestra di Home Assistant aperta ne' col fuoco
  //   in un riquadro esterno (iframe, dove i tocchi non si vedono): altrove ci puo' essere
  //   lavoro non salvato;
  // - tre giri di fila cosi': una pagina gelata senza che il guardiano se ne accorga (niente
  //   visibilitychange) riprende con un giro che arriva prima dei messaggi rimasti in coda.
  var GUARDIAN_PATH = "/nexus_videocitofono/guardian.js";
  var RICARICA_KEY = "nexus_vdc_ricarica";
  var RIPOSO_TOCCO_MS = 60000;
  var RIPOSO_PASSAGGIO_MS = 10000;
  var RIPOSO_TARGA_MS = 180000;
  var GIRI_A_RIPOSO = 3;
  var PANNELLI_RICARICABILI = { lovelace: true, home: true, light: true, security: true, climate: true, maintenance: true };
  var ultimoTocco = Date.now(); // apertura della pagina: il primo minuto vale come un tocco
  var quieteDa = perfNow(); // ultimo momento di passaggio (perfNow)
  var giriRiposo = 0; // giri di fila con la pagina a riposo
  function versioneCaricata(percorso) {
    try {
      var tutti = document.getElementsByTagName("script");
      for (var i = 0; i < tutti.length; i++) {
        var t = tutti[i].src || tutti[i].textContent || "";
        var k = t.indexOf(percorso + "?v=");
        if (k < 0) continue;
        var m = /^[^"'`\s)&#]+/.exec(t.slice(k + percorso.length + 3));
        if (m) return m[0];
      }
    } catch (e) {}
    return null;
  }
  var MY_V = versioneCaricata(GUARDIAN_PATH);
  function segnaTocco() { ultimoTocco = Date.now(); }
  document.addEventListener("pointerdown", segnaTocco, true);
  document.addEventListener("keydown", segnaTocco, true);
  document.addEventListener("visibilitychange", function () { if (!document.hidden) segnaTocco(); });
  // Il fuoco e' dentro un riquadro esterno (iframe), anche dentro gli shadow root.
  function fuocoInRiquadro() {
    var a = document.activeElement;
    for (var n = 0; a && a.shadowRoot && a.shadowRoot.activeElement && n < 64; n++) a = a.shadowRoot.activeElement;
    return !!a && a.tagName === "IFRAME";
  }
  function paginaRicaricabile(hass) {
    var p = hass.panels && hass.panelUrl ? hass.panels[hass.panelUrl] : null;
    if (!p || !PANNELLI_RICARICABILI[p.component_name]) return false;
    if (/[?&]edit=1(&|$)/.test(String(location.search || ""))) return false;
    // Finestra di Home Assistant aperta (impostazioni di un'entita' o di un'area, «Modifica
    // Panoramica», vista di un'entita'): il suo gestore la segna nella history della pagina.
    var hs = window.history ? history.state : null;
    if (hs && hs.dialog) return false;
    return !fuocoInRiquadro();
  }
  // Suoni in corso o in attesa (anche dell'allarme) e tastierino dell'allarme aperto dal
  // guardiano di Nexus Tecnoalarm (sta direttamente nel body).
  function altriAlLavoro() {
    var S = window.__nexusSuonatore;
    if (S && typeof S.occupato === "function" && S.occupato()) return true;
    return !!document.querySelector("body > nexus-tecnoalarm-allarme");
  }
  // Suonata recente. Targa: tre minuti dall'ultimo cambio del sensore di chiamata (o il tempo di
  // tenuta, se piu' lungo): senza lo Stato del ponte non si sa quando finisce la conversazione, e
  // chi ha svegliato il tablet puo' stare per rispondere dalla card. Fuoriporta: il tempo del suo
  // riquadro, cosi' la pagina ricaricata non lo riapre per una suonata gia' vista.
  function suonataRecente(hass) {
    var t = Date.now() - skewMs;
    var c = cfg.call_sensor ? hass.states[cfg.call_sensor] : null;
    if (c && t - Date.parse(c.last_changed) < Math.max(RIPOSO_TARGA_MS, holdMs())) return true;
    return t - Date.parse(floorStamp(hass)) < floorMs();
  }
  // Videocitofono occupato: plancia, riquadro o vista aperti, Rispondi della notifica in attesa,
  // chiamata o conversazione in corso, suonata recente. Vale anche dove il guardiano non e'
  // abilitato (risposta dalla card): lo chiede da fuori anche la ricarica di Nexus Tecnoalarm.
  function vdcOccupato(hass) {
    if (host || intent || moreInfoEnt) return true;
    if (!cfg || !hass || !hass.states) return false;
    return statoActive(hass) === true || callIsOn(hass) || suonataRecente(hass);
  }
  window.__nexusVdcOccupato = function () {
    try { return vdcOccupato(getHass()); } catch (e) { return false; }
  };
  // Versione nuova e pagina a riposo, in questo giro.
  function ricaricaAmmessa(hass) {
    if (!hass || !hass.states) return false;
    var hc = hass.config;
    if (skewStale || cfgBusy || hass.connected === false || (hc && hc.state && hc.state !== "RUNNING")) {
      quieteDa = perfNow();
      return false;
    }
    if (!MY_V || !cfg || !cfg.guardian_v || cfg.guardian_v === MY_V || !lsGet()) return false;
    if (perfNow() - quieteDa < RIPOSO_PASSAGGIO_MS) return false;
    if (Date.now() - ultimoTocco < RIPOSO_TOCCO_MS) return false;
    return !vdcOccupato(hass) && !altriAlLavoro() && paginaRicaricabile(hass);
  }
  function forseRicarica(hass) {
    if (!ricaricaAmmessa(hass)) { giriRiposo = 0; return; }
    if (++giriRiposo < GIRI_A_RIPOSO) return;
    var v = String(cfg.guardian_v);
    try {
      if (sessionStorage.getItem(RICARICA_KEY) === v) return;
      sessionStorage.setItem(RICARICA_KEY, v);
      if (sessionStorage.getItem(RICARICA_KEY) !== v) return;
    } catch (e) { return; }
    try { location.reload(); } catch (e) {}
  }

  function giro() {
    tick();
    try { soundTick(); } catch (e) {}
    try { forseRicarica(getHass()); } catch (e) {}
  }

  setInterval(giro, 1000);
  // Chiusa la vista di HA aperta dalla plancia della targa: si riaccende l'altoparlante spento
  // all'apertura. HA la manda (bubbles + composed) dal dialogo nello shadow di <home-assistant>.
  window.addEventListener("dialog-closed", function (e) {
    var d = e && e.detail && e.detail.dialog;
    if (d !== "ha-more-info-dialog") return;
    moreInfoEnt = null; // la vista non c'e' piu': niente da chiudere dopo
    if (!audioPaused) return;
    audioPaused = false;
    if (host && mode === "call") setOverlayAudio(true);
  });
  document.addEventListener("visibilitychange", function () {
    if (document.hidden) { hiddenAt = Date.now(); return; }
    skewStale = true; // al ritorno: rileggi la config e lo scarto prima di giudicare una suonata
    var lontano = hiddenAt && Date.now() - hiddenAt > 5000;
    hiddenAt = 0;
    setTimeout(function () {
      giro();
      // Riquadro rimasto aperto mentre la pagina era sospesa (iOS): il video e' quasi certamente
      // fermo anche se il browser lo dice ancora collegato. Si riparte, una volta.
      if (lontano && host && mode === "floor") restartFloorPlayer(getHass());
    }, 150);
  });
})();
