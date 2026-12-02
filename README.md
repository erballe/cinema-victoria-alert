# Alert eventi Victoria Cinema (Modena)

Script Google Apps Script che ogni 10 minuti controlla la programmazione del
Victoria Cinema e ti manda un'email quando compare un nuovo evento speciale:
premiere, anteprime, riedizioni e anniversari, eventi live, ospiti in sala e
tutto cio' che appare nella pagina [Eventi](https://www.victoriacinema.it/content/eventi).

Un solo avviso per film, con tutte le versioni (Atmos, O.V., I.V...) e il link per prenotare.
L'email arriva all'account Google che installa lo script: nessun indirizzo nel codice,
nessun server, nessun costo.

## Installazione (copia e incolla)

1. Vai su <https://script.google.com> e clicca **Nuovo progetto**. Rinominalo, per esempio "Alert Victoria".
2. Nel file `Code.gs` cancella tutto e incolla il contenuto di [`src/Code.js`](src/Code.js). Salva.
3. Facoltativo: in **Impostazioni progetto** spunta "Mostra il file manifest appsscript.json"
   e sostituiscilo con [`src/appsscript.json`](src/appsscript.json) (fuso orario e permessi minimi).
4. In alto scegli la funzione **`testEmail`** e premi **Esegui**. Google chiede le autorizzazioni:
   accesso a servizi esterni, invio email a tuo nome, trigger e il tuo indirizzo email.
   Siccome lo script e' tuo e non verificato, appare "Google non ha verificato questa app":
   clicca *Avanzate* > *Vai a Alert Victoria (non sicuro)* > *Consenti*.
   Ti arriva l'email di prova.
5. Scegli la funzione **`setup`** e premi **Esegui**. Crea il trigger ogni 10 minuti e fa il
   primo controllo: ricevi l'email "monitoraggio attivo" con gli eventi gia' in programma,
   che non verranno riannunciati.

Fatto. In **Trigger** (icona sveglia) vedi il trigger, in **Esecuzioni** i log di ogni controllo.

## Funzioni utili
| Funzione | A cosa serve |
|---|---|
| `setup` | Crea (o ricrea) il trigger e fa un controllo |
| `check` | Un controllo singolo |
| `testEmail` | Email di prova |
| `resetState` | Dimentica gli eventi gia' visti |
| `uninstall` | Ferma il monitoraggio |

## Fonti
- JSON pubblico della biglietteria Webtic (`localid=5103`, `wtid=getFullScheduling`):
  se un evento c'e', e' gia' prenotabile.
- Pagina Eventi di victoriacinema.it come seconda fonte.

## Cosa conta come "speciale"
Titolo con premiere, anteprima, re-release, riedizione, restaurato, anniversario,
4K, live, ospiti, evento, maratona, rassegna, party, talk, incontro, concerto;
oppure un film uscito almeno 2 anni fa; oppure un nuovo evento nella pagina Eventi.
Le parole sono in `SPECIAL_RE` in `src/Code.js`.

## Errori
Se una fonte non risponde per 3 controlli di fila ricevi un'email "monitoraggio in errore".

## Quote Google (account gratuito)
144 controlli al giorno, 2 richieste ciascuno, pochi secondi di esecuzione:
ben sotto i limiti (20.000 fetch, 90 minuti di trigger e 100 email al giorno).

## Sviluppo
- Test della logica: `node --test tests/*.test.js` (Node 18+, nessuna dipendenza).
- Con [clasp](https://github.com/google/clasp): copia `.clasp.json.example` in `.clasp.json`
  (ignorato da git), inserisci lo scriptId e usa `clasp push`.
