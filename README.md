# Alert eventi Victoria Cinema (Modena)

GitHub Actions controlla la programmazione del Victoria Cinema ogni 10 minuti
(dalle 6 a mezzanotte circa, ogni ora di notte) e avvisa quando compare un nuovo
evento speciale: premiere, anteprime, riedizioni e anniversari, eventi live,
ospiti in sala e tutto cio' che appare nella pagina
[Eventi](https://www.victoriacinema.it/content/eventi).

Un solo avviso per film, con tutte le versioni (Atmos, O.V., I.V...) e il link per prenotare.

## Come arrivano gli avvisi
Ogni novita' apre una **issue** in questo repo. GitHub la notifica per email
(e come push nell'app GitHub) a chi segue il repo:

1. In alto nel repo: **Watch > All Activity**.
2. In <https://github.com/settings/notifications> verifica che per *Watching*
   sia attiva la consegna via **Email**.

Canali facoltativi, attivi solo se configurati in *Settings > Secrets and variables > Actions*:
- ntfy: secret `NTFY_TOPIC` (topic dal nome lungo e casuale).
- Telegram: secret `TELEGRAM_BOT_TOKEN` e `TELEGRAM_CHAT_ID`.
- Per spegnere le issue: variabile `NOTIFY_GITHUB=0`.

Prova: *Actions > Controllo eventi Victoria > Run workflow* con "Manda solo una notifica di prova".
Il primo controllo apre una issue "monitoraggio attivo" con gli eventi gia' in
programma, che non verranno riannunciati. Lo stato sta in `state.json`.

## Fonti
- JSON pubblico della biglietteria Webtic (`localid=5103`, `wtid=getFullScheduling`):
  se un evento c'e', e' gia' prenotabile.
- Pagina Eventi di victoriacinema.it come seconda fonte.

## Cosa conta come "speciale"
Titolo con premiere, anteprima, re-release, riedizione, restaurato, anniversario,
4K, live, ospiti, evento, maratona, rassegna, party, talk, incontro, concerto;
oppure un film uscito almeno 2 anni fa; oppure un nuovo evento nella pagina Eventi.
Le parole sono in `SPECIAL_PATTERNS` in `monitor.py`.

## Errori
Se una fonte non risponde per 3 controlli di fila arriva un avviso
"monitoraggio in errore" e il job fallisce finche' non torna a funzionare.

## In locale
```
python3 -m unittest tests/test_monitor.py
python3 monitor.py --dry-run   # stampa invece di notificare, non salva lo stato
```

## Versione Google Apps Script (alternativa)
In `apps-script/` c'e' la stessa logica per Google Apps Script con email via MailApp.
Non funziona su account Google con Protezione avanzata (blocca gli script non verificati);
puo' servire su un altro account. Test: `node --test apps-script/code.test.js`.
