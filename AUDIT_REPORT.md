# Audit tecnico del bot Telegram "Rifiuti Taino"

- **Ramo:** `audit/ottimizzazione`, creato dal commit `4675591` (ramo `refactoring`).
- **Data:** 16/12/2026. Aggiornato il 17/12/2026: su tua richiesta ("Prosegui con le modifiche") ho applicato le opzioni raccomandate di cinque decisioni (sezione 4).
- **Nessun push, merge o deploy eseguito.** Il bot non è mai stato avviato con il token reale: i test simulano le API di Telegram.

Convenzione per `File:riga`: le righe si riferiscono al ramo finale. Per i problemi corretti, tra parentesi, c'è la riga del commit di partenza `4675591`.

## 1. Sintesi audit

### Esito

- **Problemi corretti:** 13, ciascuno con un commit e una verifica: un test automatico per le correzioni al codice, comandi di controllo per configurazione e documentazione (sezione 2).
  - 5 sono di priorità Media, tra cui la causa della lentezza che si trova nel codice (ASY-01).
- **Decisioni applicate il 17/12/2026:** 5, con l'opzione raccomandata, un commit ciascuna:
  - UX-02: bottone "🔄 Cambia medico" nel messaggio di errore di `/medico`;
  - UX-04: `/help` mostra l'elenco dei comandi;
  - UX-05: `/stop` toglie la chat dalla notifica serale, e `/start` lo cita insieme a una riga sui dati salvati;
  - UX-06: il bot risponde solo in chat privata;
  - SEC-01 (A): il medico scelto non compare più nei log.
- **Test:** la suite passa da 85 a 109 test, tutti verdi su Python 3.10, 3.11, 3.12 e 3.14 (2 saltati perché richiedono la rete). Nessun test che passava all'inizio ora fallisce.
- **Comportamento:** le correzioni dell'audit non lo cambiano. Le 5 decisioni lo cambiano di proposito, e solo dove previsto:
  - due comandi nuovi, `/help` e `/stop`;
  - nuovo testo di `/start`;
  - messaggi di gruppi e canali ignorati;
  - un bottone in più nel messaggio di errore di `/medico`.
  
  Callback, job, tastiera, formato dei dati e variabili d'ambiente restano invariati. La mappa di confronto è nella sezione 3.2.
- **Un solo problema di priorità Alta (DAT-01):** il calendario della raccolta finisce il 31/12/2026, cioè tra 15 giorni.
  - **Il file del 2027 è pronto:** `data/trash/2027.json`, ricavato dal calendario ufficiale di Taino. Le due versioni pubblicate dal consorzio che gestisce la raccolta, PDF stampato e sito, coincidono al 100% sul 2027 (sezione 3.7).
  - **Non è attivo.** Per usarlo va impostato `"calendar_file": "2027.json"` nel `config.json` del Raspberry e va riavviato il bot entro la sera del 31/12/2026. Contiene anche tutte le date del 2026, quindi si può attivare da subito.
- **Da verificare entro il 29/12/2026 (DAT-05):** per la raccolta di fine dicembre le due fonti ufficiali non coincidono.
  - Il calendario stampato, seguito dal bot, indica Umido, Carta e Plastica giovedì 31/12.
  - Il sito del consorzio indica Carta e Plastica mercoledì 30/12.
  
  Serve una telefonata al consorzio.
- **Lentezza:** nel codice la causa era il download delle pagine del Comune mentre l'utente aspettava. Riguarda solo /medico (dott. Htet) e /biblioteca. `/trash` ed `/ecocentro` fanno una sola chiamata a Telegram. Se anche questi sono lenti, la causa è fuori dal codice: rete, scheda SD o alimentazione del Raspberry, oppure due istanze del bot attive. I comandi per la diagnosi sono nella sezione 3.4.

### Stack

| Voce | Valore |
|---|---|
| Linguaggio | Python 3.9 o superiore per il bot; i test richiedono 3.10 o superiore. La versione in produzione non è verificata. |
| Libreria Telegram | python-telegram-bot 21.10 con `[job-queue]`. Dipendenze indirette risolte al 16/12/2026: httpx 0.29.0, APScheduler 3.11.3, anyio 4.16.0. |
| Ricezione aggiornamenti | Long polling (`run_polling`), `concurrent_updates(True)` (256 aggiornamenti in parallelo) |
| Dati | Nessun database. File JSON: `config.json`, `data/trash/<anno>.json`, `subscribers.json`, `medici_utenti.json`, `page_cache.json` e log giornalieri in `logs/`. |
| Servizi esterni | Bot API di Telegram. Pagine del Comune (medico Htet, biblioteca), lette con `urllib` in un thread e interpretate con espressioni regolari. |
| Deploy | Servizio systemd su Raspberry Pi, secondo il README (non verificabile). Nessun Dockerfile e nessuna CI. |
| Test | `unittest`, 109 test (2 saltati: richiedono la rete e `RUN_LIVE_TESTS=1`). Snapshot dei testi: 26 scenari, 30 messaggi. |

### Assunzioni

1. **Copia di lavoro principale.** Nella cartella principale c'erano 18 file modificati solo nei fine riga (CRLF): `git diff --ignore-cr-at-eol` è vuoto. Non li ho toccati. Ho lavorato in un worktree separato (`../rifiutitaino-audit`) sul ramo `audit/ottimizzazione`.
2. **Base dell'audit.** Ho usato il ramo corrente `refactoring` (25 commit avanti rispetto a `origin/main`), non `main`.
3. **Produzione.** È quella descritta dal README: Raspberry Pi con systemd e polling. Non ho accesso alla macchina, quindi unit installata, versione di Python, fuso di sistema e latenze reali sono **non verificati**.
4. **ASY-01.** Considero accettabile mostrare una copia della pagina vecchia al massimo di 24 ore, perché gli orari cambiano di rado: la pagina della biblioteca risulta aggiornata al 18 febbraio 2026. Oltre le 24 ore il bot aspetta la pagina nuova, come prima.
5. **DAT-02.** Una pagina del medico senza orari è un errore, come già succedeva per la biblioteca, e non significa "il medico non riceve".
6. **ARC-01.** Ho tolto la riga che non aveva effetto invece di renderla efficace con `time.tzset()`, per non cambiare gli orari dei log.
7. **UX-01.** Le regole del Markdown v1 vengono dalla documentazione della Bot API. Le ho verificate con un parser nei test, non sui server di Telegram.
8. **Test live** (`RUN_LIVE_TESTS=1`). Li ho eseguiti una volta. Fanno solo letture (GET) delle pagine pubbliche del Comune, come il bot.
9. **Strumenti.** ruff, mypy e pip-audit sono stati usati tramite `uvx`, senza aggiungerli al progetto.
10. **Calendario 2027 (DAT-01).** Preparare il file non è una decisione sui dati: i dati vengono dalle fonti ufficiali, non li ho scelti io, e il file resta inattivo finché non cambi `calendar_file`. Quando le fonti non coincidono, come per il 30-31/12/2026 (DAT-05), lascio il calendario stampato, che è quello già usato in `2026.json`. Il PDF e la pagina del consorzio li ho scaricati con poche richieste GET, una al secondo.
11. **"Prosegui con le modifiche" (17/12/2026).** L'ho interpretato come approvazione delle opzioni raccomandate nella sezione 4, solo per le decisioni che si risolvono nel codice senza dati esterni: UX-02, UX-04, UX-05, UX-06 (A) e SEC-01 (A). Non ho applicato:
    - DAT-01 e DAT-05: si fanno sul Raspberry e con il consorzio;
    - DAT-04 e DAT-03: servono dati del Comune;
    - UX-07: la raccomandazione è lasciare così;
    - SEC-01 (C) e UX-06 (B): si fanno sul Raspberry e in BotFather, e sono nella checklist (3.5).
    
    Dove la decisione lasciava dettagli aperti ho scelto la soluzione più conservativa:
    - `/stop` non ricorda chi è uscito, perché servirebbe un nuovo file di dati: un comando successivo reiscrive la chat, come oggi, e il messaggio di `/stop` lo dice;
    - `/stop` non cancella il medico scelto;
    - `/help` iscrive alla notifica come `/start`, come già succedeva quando `/help` finiva nel gestore dei messaggi;
    - i gruppi già in `subscribers.json` continuano a ricevere la notifica serale;
    - i bottoni inline già inviati in un gruppo continuano a funzionare, perché il `CallbackQueryHandler` non ha il filtro.

### Aree senza problemi o non applicabili

**Non applicabili:**
- database: i dati sono in file JSON, quindi non ci sono schema SQL, indici, N+1, transazioni, migrazioni né SQL injection;
- comandi e callback di amministrazione: non esistono;
- webhook e secret token: il bot usa il polling;
- Mini App e pannello web;
- Dockerfile;
- ConversationHandler e stati di conversazione.

**Verificate senza problemi:**
- **Scritture JSON:** atomiche (file temporaneo, poi `fsync`, poi `os.replace`).
- **Callback:** ogni callback riceve `answer()` come prima istruzione (`handlers.py:166`). I valori sconosciuti vengono ignorati e i bottoni già inviati continuano a funzionare. Nella cronologia è sempre esistito un solo formato di `callback_data` (`medico:*`).
- **Utenti che bloccano il bot:** vengono rimossi alla notifica successiva (`handlers.py:126-128`).
- **RetryAfter:** gestito nella notifica (`handlers.py:139-144`). È presente un gestore globale degli errori.
- **Arresto:** `run_polling` gestisce il SIGTERM di systemd. Le scritture atomiche evitano file danneggiati.
- **Job:** ne viene registrato uno solo. Le notifiche doppie sono possibili solo con due istanze attive; ora il README lo segnala.
- **Limiti di Telegram:**
  - il messaggio più lungo negli scenari è di 434 caratteri, su un limite di 4096;
  - `callback_data` è di 13 byte al massimo, su un limite di 64;
  - il bot non invia media né didascalie.
- **Stato globale:** viene modificato solo dall'event loop. I download in thread non lo toccano. L'unica race condition era ASY-02.
- **Segreti:** nessuno nei 41 commit della cronologia. Ci sono solo segnaposti: `123456789:ABC-IL-TUO-TOKEN` nel README e `123:TEST` nei test. `config.json` e i file con i dati degli utenti non sono mai stati committati.
- **Dipendenze:** nessuna vulnerabilità nota (pip-audit su PyPI e OSV, 16/12/2026).
- **Tono, emoji e input imprevisti:** tono ed emoji sono coerenti in tutti i messaggi. Testo libero, foto e comandi sconosciuti finiscono al gestore generico, che cancella il messaggio e mostra il promemoria: nessuna conversazione resta senza uscita (UX-02, ora corretto).

### Problemi

| ID | Priorità | Area | File:riga | Problema e impatto | Stato |
|---|---|---|---|---|---|
| DAT-01 | Alta | Dati | `data/trash/2026.json:117`, `sources.py:13-29`, `handlers.py:110-116` | Il calendario finisce il 31-12-26 e mancava quello del 2027. Dalla sera del 31/12/2026, `/trash` risponderà "Domani non c'è niente da esporre!" e la notifica delle 20:00 non partirà. Gli utenti non vengono avvisati: compare solo un avviso nel log. Mancano 15 giorni.<br>Ora `data/trash/2027.json` è pronto, verificato su due fonti ufficiali (sezione 3.7), ma resta da attivare in `config.json`. | In sospeso: file pronto (`3a8b2b2`), da attivare |
| DAT-05 | Media | Dati | `data/trash/2026.json:117`, `data/trash/2027.json:117` | Per la settimana di fine anno le due fonti ufficiali del consorzio non coincidono:<br>• **calendario stampato** (PDF di agosto 2025), seguito da `2026.json`: Umido, Carta e Plastica giovedì 31/12;<br>• **sito del consorzio**: Carta e Plastica mercoledì 30/12, nessuna raccolta il 31/12 e nessun Umido.<br>Sul sito lo stesso spostamento al 30/12 compare anche per altri comuni con il giro del giovedì. Per esempio Travedona Monate e Ranco hanno il 31/12 nel PDF e il 30/12 sul sito. Sembra quindi una variazione successiva alla stampa, ma per Taino manca l'Umido e potrebbe essere un errore.<br>**Se vale il sito,** la sera del 29/12 il bot non avvisa e la sera del 30/12 indica il giorno sbagliato. Chi segue il bot perde la raccolta di carta e plastica della settimana. | In sospeso, entro il 29/12/2026 |
| ASY-01 | Media | Async / prestazioni | `web.py:31-92` (29-55) | **Lentezza.** Nei casi seguenti `/medico` (Htet) e `/biblioteca` scaricavano la pagina del Comune mentre l'utente aspettava: cache scaduta (6 h), riavvio, sito lento. L'attesa arrivava a 15 s con una copia di riserva e a 31 s senza (2 tentativi da 15 s più 1 s di pausa). Chi chiedeva la stessa pagina nel frattempo restava in coda sullo stesso lock.<br>Ora una copia scaduta da meno di 24 h si usa subito e la pagina si riscarica in background.<br>**Resta un caso:** la prima richiesta dopo un riavvio aspetta ancora il download, perché la copia su disco non ha data. L'attesa arriva a 15 s solo se il sito non risponde. Per eliminarla bisognerebbe salvare la data nella copia, ma questo cambia il formato di `page_cache.json`. | Corretto (`733e6ef`) |
| ASY-02 | Media | Async | `handlers.py:21-23, 70-91` (44-72) | Con `concurrent_updates`, i messaggi della stessa chat che arrivano insieme (album di foto, inoltri) erano elaborati in parallelo. Ognuno leggeva `chat_data` prima che gli altri lo aggiornassero, così in chat restavano più promemoria: 3 messaggi producevano 3 promemoria (riprodotto nei test). L'obiettivo era tenerne uno solo. | Corretto (`2669f81`) |
| DAT-02 | Media | Dati | `sources.py:78-81` (32-78) | Se la pagina del medico cambia impaginazione e non contiene più orari, il bot rispondeva "Spiacente, oggi il medico non riceve" anche nei giorni di ricevimento. Inoltre sovrascriveva su disco l'ultima copia valida. | Corretto (`07c64af`) |
| UX-01 | Media | UX Telegram | `messages.py:59-64, 84, 111, 116, 125, 142, 170` (65, 92, 97, 106, 123, 151) | Il testo dinamico dentro `*grassetto*` e `_corsivo_` passava da `escape_markdown`, che nel Markdown v1 vale solo fuori dalle entità. Due conseguenze:<br>• la barra di escape restava visibile: con la pagina di oggi i contatti del dott. Htet mostravano `e-mail: \[email protetta]`;<br>• un `_` o un `*` nel testo (per esempio un'email con trattino basso) faceva rifiutare a Telegram tutto il messaggio ("Can't find end of the entity"), e `/medico` non rispondeva. | Corretto (`f5925dd`) |
| DEP-01 | Media | Config / deploy | `config.py:31, 43` (29, 37) | `config.json` e il calendario venivano aperti senza indicare la codifica. Il bot non partiva in due casi:<br>• locale non UTF-8 (`LANG=C`, Windows) e calendario con lettere accentate (`UnicodeDecodeError`);<br>• file salvato "con BOM" da un editor Windows (`JSONDecodeError`).<br>È un rischio concreto per il calendario 2027, da scrivere a mano (DAT-01). | Corretto (`170864c`) |
| DAT-04 | Media | Dati | `sources.py:51-56, 111`, `messages.py:142` | Il sito del Comune ora nasconde le email: mostra "[email protetta]" e le decodifica con JavaScript. Effetti:<br>• `/biblioteca` non mostra più l'email (prima la leggeva da un link `mailto:`);<br>• i contatti del dott. Htet mostrano "e-mail: [email protetta]";<br>• il test live `test_fetch_biblioteca_info_live_page` fallisce, già sul commit di partenza. | In sospeso |
| UX-05 | Media | UX / privacy | `handlers.py:49-60`, `messages.py:32-45`, `app.py:23` (`handlers.py:27, 42, 57`) | Qualsiasi chat che scrive qualcosa viene iscritta alla notifica serale. Non esisteva un modo per disiscriversi, se non bloccare il bot o togliere la chat a mano da `subscribers.json`.<br>Ora c'è `/stop`. Resta un limite: un comando successivo reiscrive la chat (Assunzione 11). | Corretto (`5b90d92`), opzione A |
| UX-06 | Media | UX / sicurezza | `app.py:16-31` (16-23) | Il bot non era limitato alle chat private. Se viene aggiunto come amministratore a un gruppo o a un canale, il gestore generico cancella ogni messaggio dei membri, pubblica un promemoria e iscrive il gruppo alla notifica. Non verificato su Telegram: dipende dalla privacy mode e dai permessi.<br>Ora tutti gli handler di messaggi e comandi hanno il filtro `ChatType.PRIVATE`. | Corretto (`9ec96a6`), opzione A. Resta l'opzione B in BotFather (3.5) |
| ASY-03 | Media | Affidabilità | `handlers.py:122-144` | La notifica serale riprova solo dopo un RetryAfter. Un errore di rete o un timeout su una chat (per esempio connessione del Raspberry instabile alle 20:00) fa perdere a quella chat il promemoria del giorno. Nel log resta solo una riga di errore. | Proposto |
| SEC-02 | Bassa | Sicurezza | `logs.py:51-53` (50) | httpx scrive a livello INFO l'URL di ogni chiamata a Telegram, e l'URL contiene il token. Oggi quei log non finiscono da nessuna parte, perché il logger radice non ha handler. Basterebbe però abilitare INFO, per esempio con `logging.basicConfig(level=logging.INFO)` come negli esempi di PTB, per scrivere il token nel journal. È un rischio latente. | Corretto (`b93ea82`) |
| ARC-01 | Bassa | Architettura | `app.py:60-61` (54) | `os.environ['TZ'] = 'Europe/Rome'` veniva impostata dopo l'import di `time` e senza `time.tzset()`, quindi non aveva effetto (verificato). Era fuorviante: sembrava fissare il fuso dei log, che invece seguono l'ora di sistema. | Corretto (`72f9be8`) |
| DEP-05 | Bassa | Config | `config.py:37-40, 55-57` (23-49) | Senza token o senza `calendar_file` il bot si fermava con errori poco chiari (`KeyError`, `InvalidToken` di PTB). Erano visibili solo nel journal e non nel log del bot. | Corretto (`e1418c3`) |
| DEP-02 | Bassa | Build | `.gitignore` | Mancavano `venv/`, `.venv/`, `.env` e `*.tmp`: c'era il rischio di committare il virtualenv o un `.env` con il token. C'era anche una riga ridondante per un `.pyc`. | Corretto (`50b14f1`) |
| DEP-04 | Bassa | Config | `.env.example` (nuovo) | Le variabili d'ambiente `TELEGRAM_TOKEN` e `BOT_DATA_DIR` non avevano un file modello. | Corretto (`50b14f1`) |
| DEP-03 | Bassa | Build | `.gitattributes` (nuovo) | I fine riga non erano normalizzati. Nella copia di lavoro principale 18 file risultano modificati solo per CRLF, e un commit fatto da Windows porterebbe i CRLF nel repository. | Corretto (`4158b04`) |
| DEP-06 | Bassa | Documentazione | `README.md` (77, 122, 124-134, 181, 231, 244) | Il README non era allineato al codice:<br>• la procedura annuale del calendario non diceva che il bot legge un solo file: cambiando file prima di fine anno, `/trash` perde le date di dicembre;<br>• l'esempio di orari "dalle 9 alle 12" non viene letto dal codice, e quel giorno risulterebbe chiuso;<br>• la unit systemd non aveva `Restart=`;<br>• `page_cache.json` non era citato;<br>• mancavano i requisiti Python dei test. | Corretto (`6d8c292`, `028988d`) |
| ARC-02 | Bassa | Architettura | `test/test_trash_bot.py` (911) | Import inutilizzato (ruff F401). | Corretto (`ae8f7e1`) |
| UX-02 | Bassa | UX Telegram | `handlers.py:192-193` (177) | Il messaggio di errore di `/medico` non aveva il bottone "🔄 Cambia medico". Chi ha scelto il dott. Htet, se la pagina non si legge e non c'è nessuna copia salvata, non può passare all'altro medico: resta senza uscita. È raro, perché serve che manchi anche `page_cache.json`. | Corretto (`fbab68d`) |
| UX-04 | Bassa | UX Telegram | `app.py:21-22` (16-20) | Non esisteva `/help`, che Telegram consiglia a tutti i bot insieme a `/start`: chi lo scrive vede il messaggio cancellato e il promemoria. Il menu dei comandi non è impostato dal codice ma da BotFather (non verificato). | Corretto (`e87fbdd`). Il menu di BotFather va aggiornato (3.5) |
| UX-07 | Bassa | Dati | `sources.py:98` | Gli orari della biblioteca si leggono solo se hanno i minuti: una riga come "dalle 9 alle 12" viene ignorata e quel giorno risulta chiuso. Oggi la pagina usa i minuti. | In sospeso |
| DAT-03 | Bassa | Dati | `data.py:8`, `messages.py:91` | I giorni festivi non sono considerati per l'ecocentro (né per biblioteca e medico). `/ecocentro` risponde "APERTO" sabato 26/12/2026 (Santo Stefano) e mercoledì 06/01/2027 (Epifania): non ho verificato se in quei giorni sia chiuso. Il calendario dei rifiuti invece gestisce i festivi con date esplicite, per esempio venerdì 02-01-26. | In sospeso |
| SEC-01 | Bassa | Privacy | `handlers.py:30, 32, 44, 73, 154, 179, 200, 205`, `logs.py:10` (`handlers.py:164, 185`) | Il chat_id compare in ogni riga di log e la scelta del medico pure ("Chat … ha impostato il medico: htet"). I log restano 7 giorni. I permessi di `subscribers.json` e `medici_utenti.json` dipendono dall'umask del servizio (non verificati).<br>Ora nei log resta il chat_id, che serve per la diagnosi, ma non il medico. | In parte: A corretto (`e6cd739`); C (permessi) da fare sul Raspberry (3.5) |
| ASY-04 | Bassa | Affidabilità | `app.py:38-43` | Se il bot è fermo alle 20:00 (riavvio, blackout), la notifica di quella sera si perde. Verificato sul trigger: con un riavvio alle 20:05, la notifica successiva è il giorno dopo alle 20:00. | Proposto |
| ASY-05 | Bassa | Prestazioni | `storage.py:14-21` | `save_json` esegue `fsync` nel thread dell'event loop. Su una scheda SD lenta blocca tutte le risposte per la durata della scrittura. Succede solo quando il bot scrive: nuovo iscritto, scelta del medico, copia di una pagina. | Proposto |
| ARC-03 | Bassa | Log | `logs.py:50-69` | Solo il logger `trash_bot` scrive in `logs/bot_*.log`. Avvisi ed errori di PTB e APScheduler, come gli errori di rete del polling, finiscono solo nel journal di systemd. | Proposto |
| ARC-04 | Bassa | Gestione errori | `app.py:46-47` | Se l'orario in `notifications.time` è malformato, il bot registra l'errore nel log e parte senza notifica serale. Gli altri `except Exception` (`handlers.py:98, 129, 190, 209`) sono voluti: servono per il best effort, per isolare ogni chat o per mostrare un messaggio all'utente, e registrano l'errore. | Proposto |
| UX-03 | Bassa | UX Telegram | `messages.py:31, 38, 42, 45` | L'orario "20:00" è scritto nei testi, mentre quello reale viene da `config.json` (`notifications.time`). Se si cambia la configurazione, i messaggi indicano un'ora sbagliata. | Proposto |
| DEP-07 | Bassa | Build | `requirements.txt:1` | È fissata solo python-telegram-bot. httpx, APScheduler e le altre dipendenze indirette vengono scelte al momento dell'installazione, entro i limiti di PTB: reinstallando sul Raspberry si possono ottenere versioni mai provate. | Proposto |
| DEP-08 | Bassa | Build | `requirements.txt:1` | PTB 21.10 non ha vulnerabilità note, ma è indietro: l'ultima della serie 21 è la 21.11.1, l'ultima in assoluto la 22.8. La suite passa con entrambe (verificato). Con la 22.x compare un avviso di deprecazione su `retry_after`, che il codice già gestisce. | Proposto |
| DEP-09 | Bassa | Build | (assente) | Non c'è CI: i test si eseguono solo a mano. | Proposto |
| DEP-10 | Bassa | Deploy | Raspberry (non verificabile) | La versione di Python in produzione non è nota. Se è la 3.9 (Raspberry Pi OS Bullseye), non riceve aggiornamenti di sicurezza da ottobre 2025. | Proposto |

### Correzioni proposte, non applicate

| ID | Correzione proposta | Perché non è applicata |
|---|---|---|
| ASY-03 | In `send_with_retry`, riprovare una volta anche dopo `NetworkError`, aspettando qualche secondo. | Dopo un `TimedOut` il messaggio potrebbe essere già arrivato, quindi riprovare rischia un doppione. Meglio decidere quale dei due errori si preferisce. |
| ASY-04 | Salvare la data dell'ultima notifica inviata. All'avvio, se l'invio della sera è stato saltato e si è ancora entro un orario limite (per esempio le 22:00), inviarlo. | È un comportamento nuovo: va scelto l'orario limite. |
| ASY-05 | Eseguire `save_json` con `await asyncio.to_thread(...)` nei punti in cui viene chiamata. | Le funzioni di `storage` diventerebbero asincrone e le scritture sono rare. Ha senso solo se la diagnosi (3.4) mostra una SD lenta. |
| ARC-03 | Aggiungere l'handler del bot anche ai logger `telegram` e `apscheduler`, a livello WARNING. | Cambia il contenuto dei log: proposta a basso rischio. |
| ARC-04 | Validare `notifications.time` in `load_config` e fermare l'avvio se è malformato, come per DEP-05. | Oggi il bot preferisce partire comunque: forse è voluto. |
| UX-03 | Costruire il testo dell'orario a partire da `notifications.time`. | Con la configurazione del README il testo resterebbe identico, ma va verificato il `config.json` di produzione. |
| DEP-07 | Sul Raspberry, dopo un deploy riuscito, eseguire `pip freeze > constraints.txt`. Poi installare con `pip install -r requirements.txt -c constraints.txt`. | Va generato nell'ambiente di produzione. |
| DEP-08 | Passare prima alla 21.11.1 (stessa serie), poi alla 22.x in un ramo dedicato. Per provare il comportamento futuro, avviare con `PTB_TIMEDELTA=1`. | L'aggiornamento di versione principale è da proporre, non da applicare (vincolo dell'audit). |
| DEP-09 | Aggiungere un workflow GitHub Actions che esegua `python -m unittest discover test` su Python 3.10-3.13 a ogni push. | Il repository è su GitHub; la CI ha costi e impostazioni da decidere. |
| DEP-10 | Eseguire `python3 --version` sul Raspberry. Se la versione è 3.9, pianificare il passaggio a Raspberry Pi OS Bookworm (Python 3.11). | Riguarda la macchina di produzione. |

## 2. File modificati

| File | Motivo | ID | Commit |
|---|---|---|---|
| `taino_bot/web.py` | Copia scaduta servita subito, aggiornamento in background, annotazione di tipo | ASY-01 | `733e6ef`, `aca333f` |
| `taino_bot/sources.py` | Pagina del medico senza orari trattata come errore | DAT-02 | `07c64af` |
| `taino_bot/messages.py` | `grassetto()` e `corsivo()` per il testo dinamico dentro le entità; `/stop` in `MSG_START`, nuovi `MSG_STOP` e `MSG_STOP_NON_ISCRITTO` | UX-01, UX-05 | `f5925dd`, `5b90d92` |
| `taino_bot/handlers.py` | Lock per chat in `handle_message`, annotazione di tipo; tastiera del messaggio di errore di `/medico`; medico tolto dai log; handler `stop` | ASY-02, UX-02, SEC-01, UX-04, UX-05 | `2669f81`, `aca333f`, `fbab68d`, `e6cd739`, `e87fbdd`, `5b90d92` |
| `taino_bot/app.py` | Rimossa `os.environ['TZ']`; filtro sulle chat private; comandi `/help` e `/stop` | ARC-01, UX-06, UX-04, UX-05 | `72f9be8`, `9ec96a6`, `e87fbdd`, `5b90d92` |
| `taino_bot/logs.py` | Logger `httpx` fisso a WARNING | SEC-02 | `b93ea82` |
| `taino_bot/config.py` | Token e `calendar_file` obbligatori; lettura in UTF-8, con o senza BOM | DEP-05, DEP-01 | `e1418c3`, `170864c` |
| `test/test_trash_bot.py` | 24 test nuovi; rete bloccata nei test; rimosso import inutilizzato | tutti, ARC-02 | ogni commit di codice, `ae8f7e1`, `733ab3f`, `3a8b2b2` |
| `test/snapshots/messaggi.json` | Rigenerato per i testi cambiati di proposito: tastiera dell'errore di `/medico`, testo di `/start`, due scenari nuovi per `/stop` | UX-02, UX-05 | `fbab68d`, `5b90d92` |
| `.gitignore` | `venv/`, `.venv/`, `.env`, `*.env`, `*.tmp` | DEP-02 | `50b14f1` |
| `.env.example` (nuovo) | Modello delle variabili d'ambiente, senza valori reali | DEP-04 | `50b14f1` |
| `.gitattributes` (nuovo) | `* text=auto`: fine riga LF nel repository | DEP-03 | `4158b04` |
| `README.md` | Allineato al codice; unit systemd completa; cambio di calendario a fine anno; fonte ufficiale del calendario; `/help`, `/stop`, solo chat private | DEP-06, DAT-01, UX-04, UX-05, UX-06 | `6d8c292`, `028988d`, `bede654`, `be17811` |
| `data/trash/2027.json` (nuovo) | Calendario 2027 dalle fonti ufficiali, preceduto da tutte le date di `2026.json` copiate senza modifiche. Non è attivo. | DAT-01 | `3a8b2b2` |
| `AUDIT_REPORT.md` (nuovo) | Questo report | — | ultimo commit del ramo |

**Test aggiunti** (ognuno falliva prima della correzione, salvo dove indicato):

| ID | Test |
|---|---|
| ASY-01 | `test_expired_copy_is_served_without_waiting_for_the_site`, `test_biblioteca_answers_immediately_when_site_is_slow` |
| ASY-01 (protezione da regressioni, passano anche prima) | `test_concurrent_requests_on_expired_copy_download_once`, `test_copy_older_than_stale_max_age_waits_for_fresh_page`, `test_copy_older_than_stale_max_age_is_still_used_if_site_is_down` |
| ASY-02 | `test_handle_message_keeps_one_hint_with_concurrent_messages` |
| DAT-02 | `test_fetch_medico_info_page_without_hours`, `test_htet_page_without_hours_keeps_last_valid_copy` |
| UX-01 | `test_dynamic_text_inside_bold_and_italic`, `test_htet_contact_with_underscore_is_sent_correctly` |
| UX-01 (supporto) | `test_markdown_parser_follows_telegram_rules`, `test_all_markdown_messages_parse` |
| SEC-02 | `test_bot_token_never_logged_by_httpx` |
| DEP-05 | `test_missing_token_or_calendar_file_fails_clearly` |
| DEP-05 (protezione da regressioni) | `test_token_only_in_environment` |
| DEP-01 | `test_calendar_with_accents_is_read_as_utf8_with_any_system_encoding`, `test_config_and_calendar_saved_with_bom_are_read` |
| UX-02 | Due verifiche aggiunte a `test_htet_page_error_sends_error_message`, più lo snapshot `medico_htet_errore` |
| SEC-01 | `test_doctor_choice_is_not_written_to_logs` |
| UX-06 | `test_handlers_answer_only_in_private_chats`. Usa update veri di PTB e lo stesso criterio del dispatch: il primo handler del gruppo che accetta l'update. Sul codice di prima passa per le chat private e fallisce per gruppi e canali. |
| UX-04, UX-05 | `test_stop_unsubscribes_and_keeps_doctor`, `test_stop_when_not_subscribed`, `test_no_notification_after_stop`, `test_start_mentions_stop_and_privacy`, più gli scenari `stop_iscritto` e `stop_non_iscritto` dello snapshot |
| DAT-01 | `test_calendar_2027_also_contains_all_2026_dates`. Senza il file fallisce. Fallisce anche se manca una data di dicembre 2026 o se compare un rifiuto che il bot non conosce: l'ho provato modificando il file e poi l'ho ripristinato. |

Nei test esistenti:
- nessuna asserzione è stata tolta: sono passate da 189 a 253. In `test_main_registers_handlers_and_daily_job` due asserzioni sono state aggiornate, non tolte, per i comandi nuovi: l'elenco ora contiene `help` e `stop` e gli handler sono 9;
- lo snapshot dei testi è stato rigenerato due volte (UX-02, UX-05): ho controllato il diff, e cambiano solo i messaggi indicati;
- i tre test della cache ora aspettano anche l'aggiornamento in background e hanno più verifiche;
- un blocco della rete in `setUp` fa fallire ogni download non simulato;
- i due test live lo disattivano esplicitamente.

**Verifiche delle correzioni senza test automatico:**
- **ARC-01:** con `os.environ['TZ']` cambiato dopo l'import di `time` il fuso resta lo stesso (CET → CET); cambia solo dopo `time.tzset()` (CET → EST). La suite completa passa.
- **ARC-02:** `uvx ruff check --select F .` restituisce "All checks passed!".
- **DEP-02:**
  - `git ls-files -ci --exclude-standard` è vuoto: nessun file già tracciato diventa ignorato;
  - `git check-ignore` ignora `.env`, `segreti.env`, `venv/`, `.venv/` e `*.tmp`, ma non `.env.example`.
- **DEP-03:** in un clone temporaneo, un file con CRLF finisce nell'indice come LF (`git ls-files --eol`: `i/lf`); senza `.gitattributes` finiva come `i/crlf`. Nel ramo i 20 file di testo sono `i/lf` e il PDF è `-text`.
- **DEP-04:** `.env.example` contiene solo segnaposti commentati, nessun valore reale.
- **DEP-06:** gli esempi del README sono stati confrontati con il codice. Per esempio, "dalle 9 alle 12" non produce orari: verificato con `fetch_biblioteca_info` su una pagina di prova.

### Estratti significativi

ASY-01, `taino_bot/web.py`: la copia scaduta da meno di `STALE_MAX_AGE` (24 h) viene restituita subito e la pagina si riscarica in background, una sola volta per pagina:

```python
salvato = _page_cache.get(nome)
if salvato:
    eta = monotonic() - salvato[0]
    if eta < PAGE_CACHE_TTL:
        return salvato[1]
    if eta < STALE_MAX_AGE:
        _aggiorna_in_background(nome, fetch_fn)
        return salvato[1]
async with _page_cache_locks.setdefault(nome, asyncio.Lock()):
    return await _scarica(nome, fetch_fn)   # logica di prima, invariata
```

ASY-02, `taino_bot/handlers.py`: il corpo di `handle_message`, senza altre modifiche, ora si esegue sotto un lock per chat:

```python
async with _hint_locks.setdefault(chat_id, asyncio.Lock()):
    ...  # iscrizione, cancellazione del messaggio, nuovo promemoria, cancellazione del precedente
```

DAT-02, `taino_bot/sources.py`:

```python
if not any(studio["orari"] for studio in studi):
    raise ValueError("Nessun orario trovato nella pagina del medico")
```

UX-01, `taino_bot/messages.py`. Si applica la ricetta della documentazione di Telegram: l'entità si chiude e si riapre attorno al carattere speciale, come in `_snake_\__case_`.

```python
def grassetto(testo):
    return "*" + testo.replace("*", "*\\**") + "*"

def corsivo(testo):
    return "_" + testo.replace("_", "_\\__") + "_"

-        messaggio += f"ℹ️ _{escape_markdown(contatto)}_\n"
+        messaggio += f"ℹ️ {corsivo(contatto)}\n"
```

DEP-01 e DEP-05, `taino_bot/config.py`:

```python
with open(data_path('config.json'), 'r', encoding='utf-8-sig') as f:
...
if not config.get('token'):
    raise ValueError("Token del bot mancante: imposta la variabile d'ambiente TELEGRAM_TOKEN o \"token\" in config.json")
if not config.get('calendar_file'):
    raise ValueError("Campo \"calendar_file\" mancante in config.json")
```

SEC-02, `taino_bot/logs.py`, prima riga di `setup_logging`:

```python
logging.getLogger('httpx').setLevel(logging.WARNING)
```

ARC-01, `taino_bot/app.py`:

```python
-    os.environ['TZ'] = 'Europe/Rome'
+    # Il fuso di Roma è esplicito dove conta (utils.adesso, orario della notifica serale);
+    # i log usano l'ora di sistema (sul Raspberry: timedatectl set-timezone Europe/Rome)
```

### Comandi per vedere il diff completo

```bash
git log --oneline 4675591..audit/ottimizzazione           # elenco dei commit
git diff 4675591..audit/ottimizzazione                    # diff completo
git diff 4675591..audit/ottimizzazione -- taino_bot/      # solo il codice del bot
git show 733e6ef                                          # un singolo commit
```

## 3. Verifica e deploy

### 3.1 Partenza e risultato finale

**Ambiente:**
- WSL2 (Ubuntu), con virtualenv creati con `uv` fuori dal repository;
- dipendenze da `requirements.txt`.

**Comandi eseguiti** (dalla radice del repository, se non indicato altrimenti):
- **suite:** `python -W default -m unittest discover test`;
- **test live:** `RUN_LIVE_TESTS=1 python -m unittest discover test -k live`;
- **ruff solo regole F:** `uvx ruff check --select F .`;
- **ruff esteso:** `uvx ruff check --select F,E,W,B,ASYNC,BLE,S,PLE,PLW,RUF,UP --ignore E501,RUF001,RUF002,RUF003,UP015 taino_bot trash_bot.py`;
- **mypy:** `uvx --with "python-telegram-bot[job-queue]==21.10" mypy --ignore-missing-imports --check-untyped-defs taino_bot trash_bot.py`;
- **vulnerabilità:** `uvx pip-audit -r <file di pip freeze> --no-deps`, una volta con il database di PyPI e una con OSV (`--vulnerability-service osv`);
- **mappa del comportamento:** uno script costruisce l'`Application` con `build_application` ed elenca handler, job, tastiere e `callback_data`.

| Controllo | Partenza (`4675591`) | Finale |
|---|---|---|
| Suite, Python 3.12.3 | 85 test, OK (2 saltati) | 109 test, OK (2 saltati) |
| Suite, Python 3.10, 3.11, 3.14 | 85 test, OK (2 saltati) | 109 test, OK (2 saltati) |
| Suite, Python 3.9.25 | 2 errori in `test_calendar_is_read_from_data_trash` (`assertNoLogs` non esiste in 3.9) | gli stessi 2 errori, nessun altro; il bot funziona su 3.9 |
| Suite con PTB 21.11.1 e PTB 22.8 | non eseguita | 109 test, OK (2 saltati) |
| Test live (rete reale) | medico OK; biblioteca **FAIL** (`info["email"]` è None) | identico: è DAT-04, causato da una modifica del sito |
| ruff, solo regole F (tutto il repository) | 1 errore (F401) | 0 errori |
| ruff esteso (`taino_bot`, `trash_bot.py`) | 8 segnalazioni | le stesse 8 (sotto) |
| mypy | 34 errori | 34, nessuno nuovo |
| pip-audit | nessuna vulnerabilità nota | invariato (`requirements.txt` non cambia) |
| Mappa del comportamento | 12 voci | identica dopo le correzioni dell'audit (`diff` vuoto). Dopo le decisioni del 17/12 cambiano solo 3 righe: due comandi nuovi e il filtro del gestore generico (3.2) |

**Segnalazioni ruff rimaste:**
- 5 `BLE001`: vedi ARC-04;
- 1 `E701` in `logs.py:24`, solo stile;
- 2 `S310` in `web.py:26-27`: falsi positivi, perché gli URL sono costanti `https`.

**Errori mypy:** sono soprattutto `union-attr` teorici sugli Optional dei tipi PTB, per esempio `update.effective_chat`.

**Vulnerabilità (pip-audit):** controllate le versioni risolte:
- python-telegram-bot 21.10;
- httpx 0.29.0, httpcore 1.0.9;
- APScheduler 3.11.3, anyio 4.16.0;
- certifi 2026.11.20, h11 0.16.0, idna 3.22;
- tzlocal 5.4.5, typing-extensions 4.16.0.

### 3.2 Mappa del comportamento

Le correzioni dell'audit non cambiano nessuna voce. Le voci in **grassetto** sono cambiate di proposito con le decisioni del 17/12/2026.

| Elemento | Valore |
|---|---|
| Comandi | `/start` → `start`<br>**`/help` → `start` (UX-04)**<br>**`/stop` → `stop` (UX-05)**<br>`/trash` → `send_trash_exposure`<br>`/ecocentro` → `send_ecocentro_openings`<br>`/medico` → `send_medico_hours`<br>`/biblioteca` → `send_biblioteca_hours`<br>**Tutti con filtro `UpdateType.MESSAGES & ChatType.PRIVATE` (UX-06).** `UpdateType.MESSAGES` era già il filtro predefinito: i messaggi modificati restano gestiti. |
| Callback | pattern `^medico:` → `handle_medico_choice`<br>`callback_data`: `medico:htet`, `medico:marzo`, `medico:cambia` |
| Altri messaggi | **`MessageHandler(filters.ChatType.PRIVATE)`** (prima `filters.ALL`) → `handle_message`, registrato per ultimo |
| Errori | `error_handler` |
| Job | `daily_trash_notification` → `send_daily_notification`: tutti i giorni all'ora di `config.json`, fuso Europe/Rome |
| Tastiera | `/trash`, `/ecocentro`, `/medico`, `/biblioteca` |
| Stato per chat | `chat_data["hint_message_id"]`. Non ci sono ConversationHandler. |
| Dati | `config.json`, `data/trash/<file>.json`, `subscribers.json`, `medici_utenti.json`, `page_cache.json`, `logs/`, con formati invariati |
| Variabili d'ambiente | `TELEGRAM_TOKEN`, `BOT_DATA_DIR`, invariate |
| Testi | Snapshot `test/snapshots/messaggi.json`: invariato dopo le correzioni dell'audit. Dopo le decisioni: **testo di `/start`, tastiera dell'errore di `/medico`, 2 scenari nuovi per `/stop`** (26 scenari) |

### 3.3 Come ritestare

**Test automatici.** Basta Python 3.10 o superiore e nessun token:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m unittest discover test        # atteso: Ran 109 tests ... OK (skipped=2)
```

Singole correzioni (ognuno è atteso OK):

| ID | Comando |
|---|---|
| ASY-01 | `.venv/bin/python -m unittest discover test -k expired_copy -k slow -k stale_max_age` |
| ASY-02 | `.venv/bin/python -m unittest discover test -k concurrent_messages` |
| DAT-02 | `.venv/bin/python -m unittest discover test -k without_hours` |
| UX-01 | `.venv/bin/python -m unittest discover test -k markdown -k dynamic_text -k underscore` |
| SEC-02 | `.venv/bin/python -m unittest discover test -k never_logged` |
| DEP-05 | `.venv/bin/python -m unittest discover test -k missing_token -k token_only` |
| DEP-01 | `.venv/bin/python -m unittest discover test -k utf8 -k bom` |
| DAT-01 | `.venv/bin/python -m unittest discover test -k calendar_2027` |
| UX-02 | `.venv/bin/python -m unittest discover test -k htet_page_error` |
| SEC-01 | `.venv/bin/python -m unittest discover test -k not_written_to_logs` |
| UX-06 | `.venv/bin/python -m unittest discover test -k only_in_private` |
| UX-04, UX-05 | `.venv/bin/python -m unittest discover test -k stop -k registers_handlers` |

**Su Telegram.** Puoi usare un bot di prova creato con BotFather (`/newbot`) e una cartella di prova. Non usare mai il token di produzione mentre il servizio è attivo: due processi in polling sullo stesso token vanno in conflitto. La cartella di prova deve contenere:
- `config.json` con `{"calendar_file": "2026.json", "notifications": {"enabled": true, "time": "20:00"}}`;
- una copia di `data/trash/2026.json`.

Poi avvia:

```bash
TELEGRAM_TOKEN=<token del bot di prova> BOT_DATA_DIR=<cartella di prova> .venv/bin/python trash_bot.py
```

In alternativa, esegui gli stessi passi subito dopo il deploy, con il bot vero.

| # | Azione | Risultato atteso |
|---|---|---|
| 1 | `/start` | Benvenuto con i 4 comandi, tastiera con 4 bottoni, riga "Riceverai anche la notifica delle 20:00. Per non riceverla più: /stop" e riga sui dati salvati. Anche `/help` mostra lo stesso messaggio (UX-04). |
| 2 | `/trash` | Cosa esporre domani, secondo il calendario. Il 16/12/2026: Umido, Carta e Plastica (data `17-12-26`). |
| 3 | `/ecocentro` | "APERTO" con l'orario, oppure "CHIUSO", secondo `ECOCENTRO_ORARI` in `taino_bot/data.py`. |
| 4 | `/medico` (prima volta) | "Chi è il tuo medico di base?" con due bottoni. |
| 5 | Tocca il dott. Htet | Il messaggio diventa "✅ Medico impostato: …". Arrivano gli orari di oggi con il bottone "🔄 Cambia medico". Nei contatti non compare `\` prima di `[` (UX-01). |
| 6 | "🔄 Cambia medico", poi l'altro medico | Di nuovo la scelta, poi gli orari del dott. Marzo. |
| 7 | `/medico` di nuovo | Mostra subito gli orari del medico scelto. |
| 8 | `/biblioteca` | Stato di oggi, orari della settimana e "Orari aggiornati al 18 febbraio 2026, 17:58" in corsivo. Nessuna riga con l'email (DAT-04). |
| 9 | Scrivi "ciao", poi un altro messaggio | Ogni messaggio viene cancellato; in chat resta un solo promemoria. |
| 10 | Invia 3 foto insieme (album) | Le foto vengono cancellate; resta **un solo** promemoria (ASY-02). |
| 10a | `/stop`, poi di nuovo `/stop` | Prima "Non riceverai più la notifica delle 20:00", poi "Non sei iscritto". La sera non arriva la notifica. Un altro comando, per esempio `/trash`, reiscrive la chat (UX-05). |
| 10b | Aggiungi il bot di prova a un gruppo di prova e scrivi `/trash` e "ciao" | Nessuna risposta e nessun messaggio cancellato (UX-06). |
| 11 | Apri `logs/bot_<data>.log` | Contiene "Configurazione caricata con successo.", "Calendario caricato da …", "Bot configurato e pronto." e una riga per comando. Dopo la scelta del medico la riga è "Chat … ha impostato il medico", senza il nome (SEC-01). `grep -c "api.telegram.org/bot" logs/*.log` restituisce 0. |
| 12 | Notifica: nel `config.json` di prova metti un orario fra 2 minuti e riavvia | All'orario arriva la notifica, solo se il giorno dopo c'è una raccolta. Nel log compare "=== INIZIO INVIO NOTIFICHE GIORNALIERE ===". |
| 13 | Tempo di risposta di ASY-01 (sul Raspberry, dopo il deploy) | Eseguire `grep -hE "Ricevuto comando /(biblioteca\|medico)\|Orari (biblioteca\|medico)" logs/bot_*.log \| tail -20`. Gli orari del log hanno i millisecondi: tra richiesta e risposta deve passare meno di 1-2 s anche oltre 6 ore dall'ultima richiesta. Fa eccezione la prima richiesta dopo un riavvio (vedi ASY-01). Prima si poteva arrivare a 15-31 s. |

### 3.4 Lentezza: diagnosi da fare sul Raspberry (non verificato)

Se i comandi restano lenti dopo il deploy, e in particolare `/trash` ed `/ecocentro` che non usano il sito del Comune:

```bash
journalctl -u trash_bot --since "-2 days" | grep -iE "conflict|timed out|network|error"   # "Conflict" = due istanze con lo stesso token
ps aux | grep -c "[t]rash_bot"                                  # deve essere 1
grep -hE "Ricevuto comando|inviat" logs/bot_*.log | tail -40    # tempo tra richiesta e risposta
curl -s -o /dev/null -w '%{time_connect} %{time_total}\n' https://api.telegram.org   # latenza verso Telegram
vcgencmd get_throttled                                          # 0x0 = nessun sottovoltaggio né rallentamento della CPU
```

### 3.5 Checklist di deploy

**Prima del deploy**

1. Decidi le voci della sezione 4. Le più urgenti hanno una scadenza:
   - DAT-05, telefonata al consorzio, entro il 29/12/2026;
   - DAT-01, attivazione di `2027.json`, entro la sera del 31/12/2026.
   
   Se DAT-05 cambia il 30-31/12, correggi `2026.json` e `2027.json` prima del deploy (sezione 4).
   
   Sul Raspberry, controlla anche se tra gli iscritti c'è qualche gruppo (UX-06): `python3 -c "import json; print([c for c in json.load(open('subscribers.json')) if int(c) < 0])"`. Se l'elenco non è vuoto, quei gruppi continueranno a ricevere la notifica ma non potranno più usare i comandi: decidi se toglierli.
2. Rivedi il ramo con `git log --oneline 4675591..audit/ottimizzazione` e `git diff 4675591..audit/ottimizzazione`.
3. Nella copia di lavoro principale, i 18 file modificati solo nei fine riga bloccherebbero il merge. Procedi così:
   1. controlla che non ci siano modifiche vere: `git diff --ignore-cr-at-eol --stat` deve essere vuoto;
   2. metti da parte i file: `git stash push -m "solo-fine-riga"`;
   3. unisci il ramo: `git merge --ff-only audit/ottimizzazione` su `refactoring`, oppure con una pull request;
   4. quando hai verificato che tutto funziona, esegui `git stash drop`.
   
   Con il nuovo `.gitattributes` il problema non si ripresenta. Se git mostra ancora file modificati senza differenze, esegui `git add --renormalize .`.
4. Pubblica il ramo e porta il commit sul Raspberry come fai di solito, per esempio con `git pull`.

**Sul Raspberry** (nella cartella del servizio o in `BOT_DATA_DIR`)

5. Annota il commit attuale per l'eventuale ripristino: `git rev-parse --short HEAD`.
6. Fai il backup dei dati: `mkdir -p ~/backup-bot && cp -a config.json subscribers.json medici_utenti.json page_cache.json data/trash ~/backup-bot/`.
7. **Variabili:** nessuna nuova. `TELEGRAM_TOKEN` e `BOT_DATA_DIR` restano invariate; il modello è in `.env.example`. Verifica che:
   - il token sia in `TELEGRAM_TOKEN` o in `config.json`;
   - `config.json` contenga `calendar_file`.
   
   Ora, senza questi due valori, il bot non parte e scrive il motivo nel log.
8. **Migrazioni:** nessuna. Non c'è database e i formati dei file JSON non cambiano, `page_cache.json` compreso.
9. **Dipendenze:** `requirements.txt` non cambia, non c'è niente da installare.
10. Ferma il servizio, aggiorna e riavvia: `sudo systemctl stop trash_bot`, poi `git pull`, poi `sudo systemctl start trash_bot`. Deve girare una sola istanza: non avviare `python trash_bot.py` a mano con lo stesso token.
    
    **Se approvi DAT-01:** prima di `start`, in `config.json` imposta `"calendar_file": "2027.json"`. Il file contiene anche tutte le date del 2026, quindi va bene da subito. Se il bot usa `BOT_DATA_DIR`, il file deve trovarsi in `$BOT_DATA_DIR/data/trash/`.
11. Controlla l'avvio:
    - `systemctl status trash_bot` deve risultare `active (running)`;
    - `journalctl -u trash_bot -n 50 --no-pager` non deve mostrare traceback;
    - `tail -n 20 logs/bot_$(date +%F).log` deve contenere "Configurazione caricata con successo.", "Calendario caricato da …", "⏰ Notifiche programmate per le 20:00 …" e "Bot configurato e pronto.". Con DAT-01 attivato, la riga del calendario contiene `data/trash/2027.json`.
12. Ritesta su Telegram (3.3, passi 1-11, compresi 10a e 10b). La sera, cerca nel log le righe della notifica.
13. Facoltativo: confronta la unit installata con quella del README usando `systemctl cat trash_bot`. Se manca `Restart=on-failure`, aggiungilo ed esegui `sudo systemctl daemon-reload`.
14. **In BotFather** (UX-04, UX-06):
    - `/setcommands`: imposta `start`, `trash`, `ecocentro`, `medico`, `biblioteca`, `help` e `stop`, ciascuno con una breve descrizione;
    - `/setjoingroups` → Disable: nessuno potrà più aggiungere il bot a un gruppo.
15. **Permessi dei file** (SEC-01, opzione C), se nessun altro utente o script di backup deve leggerli: `chmod 600 subscribers.json medici_utenti.json`, `chmod 700 logs`, e `UMask=0077` nella sezione `[Service]` della unit, seguito da `sudo systemctl daemon-reload && sudo systemctl restart trash_bot`.

**Ripristino**

16. Esegui `sudo systemctl stop trash_bot && git checkout <commit annotato al punto 5> && sudo systemctl start trash_bot`. I file di dati sono compatibili nelle due direzioni: il backup serve solo se un file risulta danneggiato.
    
    **Se hai attivato `2027.json`:** il file non esiste nel commit di partenza e `git checkout` lo toglie, quindi senza di lui il bot non riparte. Copialo prima fuori dal repository, poi rimettilo in `data/trash/` dopo il checkout. Ho verificato che il codice di partenza `4675591` lo legge correttamente, anche con `LANG=C`, perché il file contiene solo caratteri ASCII.

### 3.6 Non verificato

- **Comportamento sul Raspberry.** Non ho accesso alla macchina: versione di Python, unit systemd installata, fuso di sistema, latenza reale dei comandi e velocità della scheda SD restano da controllare (sezioni 3.4 e 3.5).
- **Resa su Telegram reale.** Non ho usato nessun token. Il Markdown è verificato rispetto alle regole documentate della Bot API, con un parser nei test.
- **Questioni che dipendono da Telegram o da dati esterni:**
  - comportamento reale in gruppi e canali (UX-06): verificato solo con update simulati di PTB;
  - orari reali nei giorni festivi (DAT-03);
  - quale delle due fonti ufficiali vale per il 30-31/12/2026 (DAT-05);
  - variazioni al calendario 2027 pubblicate dopo il 16/12/2026: il file riflette le fonti a quella data (DAT-01).

### 3.7 Calendario 2027: fonti e verifica (DAT-01, DAT-05)

**Fonti.** La raccolta a Taino è gestita dalla Convenzione rifiuti Sesto Calende, raggiungibile anche dal sito del Comune. Il consorzio pubblica il calendario in due forme:
- **PDF stampato:** `https://www.convenzionerifiutisesto.it/Media/DownloadCalendarioComune?comuneUrl=taino&anno=2027`, creato il 04/09/2026. Con `anno=2026` si ottiene quello del 2026, creato il 19/08/2025.
- **Calendario del sito:** la pagina `https://www.convenzionerifiutisesto.it/taino/Calendario`, che carica i dati mese per mese da `/RaccolteDomicilio/LoadCalendarioMensile?comuneId=27&year=…&month=…`.

**Verifica:**
1. **PDF 2026 e `2026.json`.** L'estrazione automatica delle righe e delle "pillole" colorate dei rifiuti dal PDF 2026 è **identica a `2026.json`**: 105 date su 105, con gli stessi rifiuti. Quindi il metodo e la conversione dei nomi sono corretti.
2. **Sito 2026.** Coincide su 103 date su 105. Le differenze sono due:
   - il 30-31/12/2026 (DAT-05);
   - il 02/01/2026, data già passata: sul sito manca la Carta.
3. **Lettura del PDF 2027.** Il testo del calendario è convertito in tracciati, quindi ho ricavato le righe dalla griglia del PDF 2026, che ha lo stesso modello grafico. Due controlli lo confermano:
   - le righe colorate sono esattamente le domeniche e i festivi nazionali, comprese Pasquetta (29/3) e Ognissanti (1/11);
   - nessuna pillola cade fuori dalla griglia.
4. **PDF 2027 e sito 2027:** sono **identici**. 104 date, cioè 52 lunedì e 52 giovedì. Ho controllato a vista anche l'immagine della pagina di marzo 2027.
5. **Simulazione con il codice del bot** e `"calendar_file": "2027.json"`. Ho provato le sere del 16/12/26, del 29-31/12/26, del 3/1, del 6/1, del 28/3 e del 29-30/12/27: `/trash` dà le risposte attese, senza avvisi di calendario scaduto.
6. **Codice di partenza.** `4675591` legge il file anche con `LANG=C` (sezione 3.5, ripristino).

**Particolarità del 2027:**
- la raccolta resta regolare a Pasquetta (lunedì 29/3: Umido, Vetro e lattine) e a Ognissanti (lunedì 1/11: Umido, Secco), come era già per Pasquetta 2026;
- nessuna raccolta viene spostata per un festivo.

Gli script di estrazione non sono nel repository, perché usano librerie che il bot non usa. Per il 2028 basta ripetere il confronto fra PDF e sito descritto qui.

## 4. Decisioni in sospeso

Restano aperte DAT-01, DAT-05, DAT-04, UX-07 e DAT-03. UX-05, UX-06, UX-02, UX-04 e SEC-01 sono state applicate il 17/12/2026 con l'opzione raccomandata (Assunzione 11). Le lascio qui per tenere traccia delle alternative: per tornare indietro si annulla il commit indicato con `git revert`. Se un commit successivo ha toccato le stesse righe, per esempio l'elenco dei comandi nei test, git chiede di risolvere un conflitto.

### DAT-01: calendario 2027 (Alta, entro il 31/12/2026)

**Problema.** Il bot carica un solo file di calendario (`calendar_file`). Il file attuale finisce il 31-12-26 e il calendario viene letto solo all'avvio.

Dalla sera del 31/12, quando il bot cerca la data `01-01-27`:
- `/trash` risponde "Domani non c'è niente da esporre!";
- la notifica delle 20:00 non parte;
- nel log compare solo un avviso.

Il primo errore che gli utenti noteranno sarà alla vigilia della prima raccolta del 2027.

**Opzioni**

- **A. Solo dati, senza modifiche al codice.**
  1. ~~Crea `data/trash/2027.json` dal calendario ufficiale, nello stesso formato (`"GG-MM-AA": ["UMIDO", ...]`).~~ **Fatto** (`3a8b2b2`), con le fonti e le verifiche della sezione 3.7.
  2. ~~Copia dentro anche tutte le date di `2026.json`. Il bot legge un solo file, quindi se mancano le date di dicembre `/trash` sbaglia già prima di fine anno.~~ **Fatto:** un test controlla che siano tutte presenti e identiche.
  3. **Resta da fare:** imposta `"calendar_file": "2027.json"` in `config.json` e riavvia, in un giorno qualsiasi prima della sera del 31/12. Meglio dopo aver chiarito DAT-05.
- **B. Modifica al codice:** caricare tutti i file in `data/trash/`, così non serve più cambiare configurazione ogni anno.
- **C. Modifica ai testi:** se la data di domani è oltre l'ultima del calendario, rispondere "⚠️ Calendario non ancora aggiornato" invece di "niente da esporre", e farlo notare anche all'amministratore.

**Rischi**
- Il file riflette le fonti al 16/12/2026. Il consorzio può pubblicare variazioni anche dopo la stampa (vedi DAT-05): andranno riportate a mano.
- Senza l'attivazione, dalla sera del 31/12 gli utenti leggeranno che non c'è niente da esporre e potrebbero non esporre i rifiuti.
- B e C cambiano il comportamento e lo snapshot dei testi.

**Raccomandazione:** A subito, che ora richiede solo il cambio di `config.json` e un riavvio. C prima della fine del 2027, così l'errore non resta silenzioso. B è facoltativa.

### DAT-05: fine dicembre 2026, PDF e sito del consorzio non coincidono (Media, entro il 29/12/2026)

**Problema.** Le due fonti ufficiali del consorzio danno indicazioni diverse per la settimana di fine anno:

| Fonte | Mercoledì 30/12 | Giovedì 31/12 |
|---|---|---|
| Calendario stampato (PDF), usato da `2026.json` e `2027.json` | nessuna raccolta | Umido, Carta, Plastica |
| Sito del consorzio | Carta, Plastica | nessuna raccolta |

Sul sito lo spostamento al 30/12 compare per diversi comuni con il giro del giovedì. Per esempio Travedona Monate e Ranco hanno il 31/12 nel PDF e il 30/12 sul sito, con tutti i rifiuti del giorno. Sembra quindi una variazione successiva alla stampa. Per Taino però sul sito manca l'Umido, e la settimana resterebbe con una sola raccolta dell'umido: potrebbe essere un errore.

**Opzioni**
- **A. Lasciare il calendario stampato** (stato attuale).
- **B. Seguire il sito.** In **entrambi** i file `data/trash/2026.json` e `data/trash/2027.json` sostituisci la riga `"31-12-26": ["UMIDO", "CARTA", "PLASTICA"]` con `"30-12-26": [...]`, indicando i rifiuti confermati dal consorzio. Poi esegui i test e riavvia il bot prima della sera del 29/12. Il test di DAT-01 segnala se i due file non coincidono più.

**Rischi**
- Con A, se vale il sito, la sera del 29/12 il bot non avvisa e la sera del 30/12 indica il giorno sbagliato. Chi lo segue perde la raccolta di carta e plastica della settimana.
- Con B, se vale il PDF, il bot fa esporre carta e plastica un giorno prima e non ricorda l'umido del 31/12.

**Raccomandazione:** chiama il numero verde del consorzio, 800.128064 (lunedì-sabato 8.30-18.30), o scrivi al WhatsApp 379 3783266. Chiedi in quale giorno si raccolgono Carta, Plastica e Umido quella settimana. Poi A o B di conseguenza, entro il 29/12.

### DAT-04: email nascoste dal sito del Comune (Media)

**Problema.** La pagina ora mostra "[email protetta]" e decodifica l'indirizzo con JavaScript (attributi `data-u`/`data-d`). Quindi:
- `/biblioteca` non mostra più l'email;
- i contatti del dott. Htet mostrano il segnaposto;
- il test live della biblioteca fallisce.

Non ho modificato il test: i vincoli dell'audit vietano di indebolire i test, quindi serve una tua decisione.

**Opzioni**

- **A. Lasciare così:** niente email in `/biblioteca`, segnaposto nei contatti. Il test live va adeguato.
- **B. Decodificare gli attributi** in `sources.py`. Si recupera l'email, ma la soluzione è fragile e aggira una protezione anti-spam voluta dal sito.
- **C. Indirizzi fissi in `data.py`**, come già si fa per il dott. Marzo (`MARZO_CONTATTI`): li copi a mano dal sito e sostituiscono "[email protetta]".
- **D. Togliere solo il segnaposto** dai contatti.

**Rischi**
- C va aggiornata a mano se gli indirizzi cambiano.
- B può rompersi senza preavviso.

**Raccomandazione:** C, e adeguare il test live di conseguenza.

### UX-05: disiscrizione dalla notifica (Media) — applicata

**Applicata: opzione A** (`5b90d92`). Il comando `/stop` toglie la chat da `subscribers.json` e lascia il medico scelto. `/start` cita `/stop` e aggiunge: "🔒 _Il bot salva solo l'ID di questa chat e, se lo scegli, il tuo medico._" Il messaggio di `/stop` avvisa che un nuovo comando reiscrive la chat. Per evitarlo servirebbe un file con le chat uscite: è un nuovo dato, da decidere.

**Problema.** Qualsiasi messaggio iscrive la chat alla notifica e non esiste un comando per uscire. Il chat_id è un dato personale.

**Opzioni**
- **A.** Aggiungere un comando `/stop` che toglie la chat da `subscribers.json`, e citarlo nel messaggio di `/start`.
- **B.** Iscrivere solo con `/start`.
- **C.** Lasciare così: chi blocca il bot viene rimosso alla notifica successiva.

**Rischi.** A e B cambiano comandi e testi, quindi va aggiornato lo snapshot. B cambia l'esperienza attuale.

**Raccomandazione:** A, con una riga informativa sulla privacy in `/start`.

### UX-06: gruppi e canali (Media) — applicata

**Applicata: opzione A** (`9ec96a6`). L'opzione B (BotFather) resta da fare: punto 14 della checklist (3.5). Prima del deploy controlla se ci sono gruppi tra gli iscritti (punto 1).

**Problema.** Nessun handler è limitato alle chat private. Se il bot è amministratore di un gruppo, cancella i messaggi dei membri e iscrive il gruppo.

**Opzioni**
- **A.** Aggiungere `filters.ChatType.PRIVATE` a tutti gli handler.
- **B.** In BotFather, `/setjoingroups` → Disable: impedisce di aggiungere il bot ai gruppi, senza toccare il codice.
- **C.** Lasciare così.

**Rischi.** Se oggi qualcuno usa il bot in un gruppo, con A o B lo perderebbe. I gruppi hanno chat_id negativo: puoi verificarlo con `python3 -c "import json; print([c for c in json.load(open('subscribers.json')) if int(c) < 0])"`.

**Raccomandazione:** B subito, poi A come ulteriore difesa.

### UX-02: `/medico` senza uscita in caso di errore (Bassa) — applicata

**Applicata: opzione A** (`fbab68d`), oggi alla riga `handlers.py:193`.

**Opzioni**
- **A.** In `handlers.py:177`, inviare `MSG_ERRORE_MEDICO` con `CAMBIA_MEDICO_KEYBOARD` invece di `COMMANDS_KEYBOARD`. È una riga e la tastiera dei comandi resta, perché è persistente.
- **B.** Lasciare così.

**Rischi.** Con A il messaggio di errore mostra un bottone in più.

**Raccomandazione:** A.

### UX-04: `/help` e menu dei comandi (Bassa) — applicata

**Applicata: opzione A** (`e87fbdd`). Il menu di BotFather resta da aggiornare: punto 14 della checklist (3.5), con anche `/stop`.

**Opzioni**
- **A.** Aggiungere `/help` con lo stesso elenco di `/start`.
- **B.** Lasciare così: `/help` viene cancellato e compare il promemoria.

In entrambi i casi, controlla in BotFather (`/setcommands`) che il menu elenchi i 4 comandi.

**Rischi.** A aggiunge un comando visibile.

**Raccomandazione:** A, più il controllo del menu.

### UX-07: orari della biblioteca senza minuti (Bassa)

**Opzioni**
- **A.** Accettare anche "dalle 9 alle 12". C'è il rischio di leggere come orari altri numeri nella stessa voce.
- **B.** Lasciare così: oggi la pagina usa i minuti e il README ora documenta il limite.

**Raccomandazione:** B. Passare ad A solo se il Comune cambia formato.

### DAT-03: giorni festivi (Bassa)

**Opzioni**
- **A.** Aggiungere a `data.py` un elenco dei giorni di chiusura (festività nazionali più Pasquetta, calcolata). In quei giorni `/ecocentro` risponde "CHIUSO".
- **B.** Aggiungere "(salvo festivi)" al messaggio.
- **C.** Lasciare così.

**Rischi.** A richiede di conoscere le regole reali dell'ecocentro, cioè dati del Comune. B cambia un testo.

**Raccomandazione:** verifica con il Comune. Se l'ecocentro chiude nei festivi, scegli A.

### SEC-01: dati personali nei log e permessi dei file (Bassa) — applicata in parte

**Applicata: opzione A** (`e6cd739`). Ho tolto il medico anche dalla riga "Orari medico (…) inviati a …", che lo conteneva come la riga indicata qui sotto. L'opzione C si fa sul Raspberry: punto 15 della checklist (3.5).

**Opzioni**
- **A.** Togliere la scelta del medico dalla riga di log di `handlers.py:164`.
- **B.** Pseudonimizzare il chat_id nei log, per esempio con un hash. Si perde però la possibilità di ritrovare la chat in fase di diagnosi.
- **C.** Restringere i permessi:
  - `UMask=0077` nella unit systemd;
  - `chmod 600 subscribers.json medici_utenti.json`;
  - `chmod 700 logs`.

**Rischi.** C può impedire la lettura ad altri utenti, per esempio a uno script di backup.

**Raccomandazione:** C più A. B solo se servono requisiti di privacy più stretti.
