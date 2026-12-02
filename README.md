# Alert eventi Victoria Cinema (Modena)

GitHub Actions controlla la programmazione del Victoria Cinema ogni 10 minuti,
giorno e notte, e avvisa quando compare un nuovo
evento speciale: premiere, anteprime, riedizioni e anniversari, eventi live,
ospiti in sala e tutto cio' che appare nella pagina
[Eventi](https://www.victoriacinema.it/content/eventi).

Un solo avviso per film, con tutte le versioni (Atmos, O.V., I.V...) e il link per prenotare.

## Come arrivano gli avvisi
Ogni novita' apre una **issue** in questo repo che menziona il proprietario del repo
(ed e' assegnata a lui). GitHub manda per la menzione un'email con tutto il testo.
In <https://github.com/settings/notifications> la consegna via **Email** deve essere
attiva, e il repo non deve essere impostato su *Watch > Ignore*.

Prova: *Actions > Controllo eventi Victoria > Run workflow* con "Apre solo una issue di prova".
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

