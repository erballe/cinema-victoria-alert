# AGENTS.md

Istruzioni per chiunque (persona o agente AI) lavori su questo repository.

## Regole obbligatorie

1. **Account GitHub: solo `erballe`, l'account personale proprietario del repo.**
   Non usare mai account di lavoro o altri account. Prima di qualsiasi push,
   issue o modifica alle impostazioni verifica l'identita' in uso
   (`gh api user --jq .login` deve restituire `erballe`). Se e' diversa, fermati e chiedi.
2. **Il repository e' pubblico: niente dati personali o segreti nel codice o nella storia git.**
   - Mai committare token, password, chiavi API, indirizzi email, numeri di telefono,
     nomi o username personali, ID di progetti personali (es. lo `scriptId` di Apps Script).
   - `.clasp.json` e `.clasprc.json` sono in `.gitignore` e non vanno mai aggiunti.
   - Il codice non deve contenere indirizzi email: il destinatario si ricava a runtime
     con `Session.getEffectiveUser().getEmail()`.
   - Autore dei commit neutro: niente nome o email personali (anche l'indirizzo
     `noreply` di GitHub contiene lo username). Usa per esempio
     `git -c user.name="Claude" -c user.email="noreply@anthropic.com" commit ...`.
   - Prima di ogni push controlla autori e contenuto:
     `git log --format='%an <%ae>' origin/main..HEAD` e `git diff origin/main..HEAD`.
   - Anche titoli e testi di issue, PR e commenti sono pubblici: stesse regole.
3. **Rispetto delle fonti**: al massimo una richiesta per fonte ogni 10 minuti,
   nessun login, nessuna prenotazione o acquisto automatico.
4. Niente SMTP e niente server: tutto gira in Google Apps Script (scelta del proprietario).
5. Nessuna dipendenza esterna. Esegui i test prima di ogni push: `node --test tests/*.test.js`.

## Struttura

- `src/Code.js`: tutto lo script. In alto la logica pura (`computeAlerts`, `render`,
  parser), in basso le funzioni Apps Script (`check`, `setup`, `testEmail`,
  `resetState`, `uninstall`). In fondo un `module.exports` protetto da
  `typeof module` per i test in Node; Apps Script lo ignora.
- `src/appsscript.json`: manifest (fuso Europe/Rome, V8, scope minimi).
- `tests/code.test.js`: test della logica con dati finti nel formato reale delle fonti.
- Stato (eventi gia' visti) in `PropertiesService` (Script Properties), a blocchi da
  8000 caratteri (`state_0`, `state_1`, ..., `state_count`) per il limite di 9 KB.
  Struttura: `{films: {chiave: {n: [nomi normalizzati], t: titolo, s: data}}, site: {slug: {...}}, errors, initialized}`.
  Le voci piu' vecchie di 400 giorni vengono rimosse.

## Logica

- Evento speciale: titolo che corrisponde a `SPECIAL_RE`, oppure film uscito da almeno
  2 anni, oppure nuovo evento nella pagina Eventi del sito.
- Raggruppamento per film tramite titolo originale normalizzato (`norm`), confronto
  tollerante con `sameFilm`. Un avviso per film; nuove versioni di un film gia'
  annunciato non generano avvisi. Se un evento appare prima sul sito e poi su Webtic
  (o viceversa) non viene annunciato due volte.
- Primo avvio: email "monitoraggio attivo" con l'elenco, nessun avviso singolo.
- 3 errori consecutivi di una fonte: email "monitoraggio in errore".

## Fonti (verificate il 2 dicembre 2026)

- **Webtic**, biglietteria del cinema, `localId` 5103:
  `https://secure.webtic.it/api/wtjsonservices.ashx?localid=5103&trackid=1&wtid=getFullScheduling`.
  Risposta JSON: `DS.Scheduling` (a volte una stringa JSON da decodificare di nuovo)
  con `Events[]`: `EventId`, `Title`, `OriginalTitle`, `Year`, `Days[].Performances[]`
  (`PerformanceId`, `StartTime`, `ScreenName`). Le premiere sono eventi separati con
  titolo "Premiere - ..."; non c'e' un campo categoria affidabile. Endpoint non
  documentato: puo' cambiare.
- **Sito**: `https://www.victoriacinema.it/content/eventi`, blocchi
  `div.inprogrammazione` con link `/event/<slug>` e data in `.data_uscita`.
  L'attributo `data-category` e' vuoto: la premiere si riconosce dal titolo.
- Link di acquisto: `https://www.victoriacinema.it/acquista/<slug>/5103/<EventId>/<PerformanceId>/`
  (lo slug puo' essere qualsiasi testo).
