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
   - Il codice non deve contenere indirizzi email o id personali: i canali si
     configurano solo tramite secret o variabili del repo.
   - Autore dei commit neutro: niente nome o email personali (anche l'indirizzo
     `noreply` di GitHub contiene lo username). Usa per esempio
     `git -c user.name="Claude" -c user.email="noreply@anthropic.com" commit ...`.
   - Prima di ogni push controlla autori e contenuto:
     `git log --format='%an <%ae>' origin/main..HEAD` e `git diff origin/main..HEAD`.
   - Anche titoli e testi di issue, PR e commenti sono pubblici: stesse regole.
3. **Rispetto delle fonti**: al massimo una richiesta per fonte ogni 10 minuti,
   nessun login, nessuna prenotazione o acquisto automatico.
4. Niente SMTP e niente server propri. Le notifiche passano dalle issue GitHub
   (email di GitHub a chi segue il repo); ntfy e Telegram sono facoltativi via secret.
5. Nessuna dipendenza esterna: solo libreria standard di Python 3.11+ (e Node per i
   test della versione Apps Script). Esegui i test prima di ogni push:
   `python3 -m unittest tests/test_monitor.py` e `node --test apps-script/code.test.js`.

## Struttura

- `monitor.py`: scarica le due fonti, individua gli eventi speciali, li raggruppa
  per film e notifica solo quelli nuovi. Stato (eventi gia' visti) in `state.json`,
  aggiornato e committato dal workflow come `github-actions[bot]`.
- `.github/workflows/monitor.yml`: cron ogni 10 minuti, 24 ore su 24 (scelta del proprietario);
  avvio manuale con opzione "notifica di prova". Permessi: `contents: write`, `issues: write`.
- `tests/test_monitor.py`: test con dati finti nel formato reale delle fonti.
- `apps-script/`: versione alternativa per Google Apps Script (email con MailApp,
  stato in PropertiesService). Non usabile sull'account del proprietario perche' la
  Protezione avanzata di Google blocca gli script non verificati. `.clasp.json` e'
  in `.gitignore` (contiene lo scriptId personale).

## Logica

- Evento speciale: titolo che corrisponde ai pattern speciali, oppure film uscito
  da almeno 2 anni, oppure nuovo evento nella pagina Eventi del sito.
- Raggruppamento per film tramite titolo originale normalizzato, confronto tollerante.
  Un avviso per film; nuove versioni di un film gia' annunciato non generano avvisi.
  Se un evento appare prima sul sito e poi su Webtic (o viceversa) non viene
  annunciato due volte.
- Primo avvio: notifica "monitoraggio attivo" con l'elenco, nessun avviso singolo.
- 3 errori consecutivi di una fonte: notifica "monitoraggio in errore" e job fallito.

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
