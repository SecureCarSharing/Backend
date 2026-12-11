# Prenotazioni (`reservations/`) – guida per il gruppo

Punti 2 e 3 (Francesco M.): modello `Reservation`, avvio della corsa, calcolo del prezzo.
Questo file raccoglie quello che serve sapere a chi usa questa app. Se cambia qualcosa, lo aggiorno qui.

## Per tutti

### Come provarlo
```
git fetch
git checkout feature/prenotazione-prezzo
pip install valid8 typeguard      # PRIMA di migrate
python manage.py migrate
```
Se nel vostro db locale avete righe in `reservations`, svuotate la tabella prima di `migrate`.

### Gli stati di una prenotazione
```
RESERVED ──avvio──> ACTIVE ──fine──> COMPLETED
    │                  │
 annulla         admin annulla
    └──> CANCELLED <───┘
```
- **RESERVED** = prenotata ma non ancora partita. **Scade dopo 2 minuti** (`RESERVATION_TTL`) se l'utente non avvia la corsa.
- **ACTIVE** = corsa in corso. L'utente NON può più annullarla, altrimenti guiderebbe gratis.
- Ogni utente e ogni veicolo può avere **una sola** prenotazione "aperta" (`OPEN_STATUSES` = RESERVED o ACTIVE). Lo garantisce il database: un secondo inserimento dà `IntegrityError`, che va trasformato in 409.
- I campi devono essere coerenti con lo stato, altrimenti il database rifiuta la riga:

| Stato | `starts_at` | `ends_at` | `dropoff_address` | `total_cents` |
|---|---|---|---|---|
| RESERVED | vuoto | vuoto | vuoto | vuoto |
| ACTIVE | pieno | vuoto | vuoto | vuoto |
| COMPLETED | pieno | pieno | pieno | pieno |
| CANCELLED | libero | pieno | libero | vuoto |

### Regola d'oro per cambiare stato
Niente `reservation.status = ...; save()`: se due richieste arrivano insieme, passano entrambe.
Si usa un solo UPDATE che controlla anche lo stato di partenza, come `start()` in `models.py`:
```python
done = Reservation.objects.filter(pk=self.pk, status='RESERVED').update(
    status='CANCELLED', ends_at=now, updated_at=now)
validate('reservation', done, equals=1, help_msg='Reservation cannot be cancelled')
```
Se `done` vale 0 (stato sbagliato o richiesta doppia) parte un errore → 409.
`updated_at=now` va scritto a mano, perché `.update()` non lo aggiorna da solo.

### Soldi
Sempre **centesimi interi**, mai float: `total_cents=125` vuol dire 1,25 €.
Tariffa 25 cent/min, si paga ogni minuto iniziato (61 secondi = 2 minuti = 0,50 €). Corsa massima: 7 giorni.

### Errori
Le funzioni di `value_objects.py` e del modello sollevano `valid8.ValidationError` o `typeguard.TypeCheckError`.
**Non sono `ValueError`**: catturatele tutte e due, altrimenti l'utente riceve un 500.
Nei messaggi d'errore non rimandate indietro l'input dell'utente.

### Modello e migration
Non modificate `models.py` né le migration senza dirlo nel gruppo. Se serve un campo nuovo, lo concordiamo e facciamo una 0004.
Gli esempi da copiare sono `start()` in `models.py` e i suoi test in `tests/reservations/test_models.py`.

## API di prenotazione e avvio (punto 2)
Stanno nel `ReservationViewSet` di Ilenia (le righe aggiunte al suo file sono spiegate in `MODIFICHE_AI_FILE_DEI_COMPAGNI.md`). Tutte richiedono il token: header `Authorization: Token <key>`. Senza token o con un token non valido → **401**.

### Prenotare un veicolo
`POST /api/v1/reservations/` con body `{"vehicle": 3}`. Gli altri campi inviati vengono ignorati: utente, indirizzo di partenza, stato e tariffa li decide il server.

| Caso | Risposta |
|---|---|
| ok | **201** + la prenotazione (`ReservationSerializer`, come la `GET`) |
| veicolo mancante, inesistente o non valido | **400** `{"vehicle": ["Veicolo inesistente."]}` (messaggi di `VEHICLE_ERRORS`) |
| veicolo già prenotato, oppure l'utente ha già una prenotazione aperta | **409** `{"detail": "Il veicolo o l'utente ha già una prenotazione aperta."}` |
| veicolo cancellato durante la richiesta | **409** `{"detail": "Il veicolo scelto non è disponibile."}` |

Prima di inserire, `expire(now)` chiude le RESERVED scadute di quell'utente e di quel veicolo.

### Avviare la corsa
`PATCH /api/v1/reservations/<id>/start/`, body vuoto (un eventuale body viene ignorato).

| Caso | Risposta |
|---|---|
| ok | **200** + la prenotazione con `status: "ACTIVE"` e `starts_at` |
| prenotazione di un altro utente o inesistente | **404** |
| già avviata, annullata o scaduta | **409** `{"detail": "La prenotazione non si può avviare: è già avviata, chiusa o scaduta."}` |

## Le mie prenotazioni: visualizzazione, modifica, annullamento
Già pronte in `views.py` (`ReservationViewSet`), tutte con login obbligatorio. La prenotazione di un altro utente dà **404**.

| Richiesta | Cosa fa | Errori |
|---|---|---|
| `GET /api/v1/reservations/` | le mie prenotazioni, dalla più recente | |
| `GET /api/v1/reservations/<id>/` | una mia prenotazione | 404 |
| `PATCH /api/v1/reservations/<id>/` con `{"vehicle": 5}` | cambio veicolo (solo RESERVED non scaduta) | 400 veicolo inesistente, 409 veicolo occupato o prenotazione non modificabile |
| `PATCH /api/v1/reservations/<id>/cancel/` | annulla (solo RESERVED) | 409 |

- Nessun `DELETE`: una prenotazione annullata resta nello storico come CANCELLED.
- Il `PATCH` legge solo `vehicle`: `status`, `user`, `total_cents` ecc. nel body vengono ignorati.
- La risposta è `ReservationSerializer`: veicolo annidato, `expires_at` (solo per RESERVED) e importi in centesimi.

### Scadenza: `Reservation.objects.expire(now)`
Una RESERVED scaduta resta RESERVED nel database e **blocca ancora** utente e veicolo (vincoli unici), anche se la lista veicoli la mostra libera.
`expire(now)` la porta a CANCELLED con `ends_at = created_at + RESERVATION_TTL`. La chiamano già la lista/dettaglio (sulle mie) e il cambio veicolo (sul nuovo veicolo).
La chiama anche la creazione, prima dell'INSERT, altrimenti chi ha lasciato scadere una prenotazione prenderebbe 409 per sempre.

## Gestione prenotazioni (admin)
`AdminReservationViewSet` in `views.py`, solo per lo staff (`IsAdminUser`, come `/api/v1/admin/vehicles/`): un utente normale prende **403**.

| Richiesta | Cosa fa | Errori |
|---|---|---|
| `GET /api/v1/admin/reservations/` | tutte le prenotazioni, dalla più recente, con `user` (`id`, `email`, `name`, `surname`) | 400 filtro non valido |
| `GET /api/v1/admin/reservations/<id>/` | una prenotazione qualsiasi | 404 |
| `PATCH /api/v1/admin/reservations/<id>/` con `{"vehicle": 5}` e/o `{"cents_per_minute": 20}` | cambio veicolo (solo RESERVED non scaduta) e/o tariffa (RESERVED non scaduta o ACTIVE) | 400 dati non validi, 409 veicolo occupato o prenotazione chiusa |
| `PATCH /api/v1/admin/reservations/<id>/cancel/` | annulla una RESERVED non scaduta **o una ACTIVE**: `ends_at=now`, `total_cents` vuoto (nessun addebito) | 409 |

Filtri della lista (query string, combinabili, in `filters.py`):
- `user`: email, nome o cognome; ogni parola deve comparire (`?user=Mario Rossi`).
- `vehicle`: targa, marca o modello; anche la targa con spazi o trattini (`?vehicle=AB 123 CD`).
- `status`: `RESERVED`, `ACTIVE`, `COMPLETED`, `CANCELLED`.
- `date_from`, `date_to`: giorno di prenotazione (`created_at`) in formato `AAAA-MM-GG`, estremi inclusi, in UTC.

Se nel `PATCH` ci sono sia veicolo sia tariffa, o passano entrambi o nessuno. La nuova tariffa vale per tutta la corsa, perché il prezzo si calcola alla fine.
In `models.py` ci sono due metodi nuovi, senza migration: `cancel_by_admin(now)` e `change_tariff(cents, now)`, entrambi con la regola d'oro.

## Chi fa cosa
Ognuno scrive il codice del proprio punto, tutto dentro `reservations/`.

### Francesco M. (punti 2 e 3)
Modello, vincoli, `start()`, prezzo, API di prenotazione e avvio (vedi "API di prenotazione e avvio" sopra).

### Ilenia (punti 5 e 8)
- Prenotazioni dell'utente: `Reservation.objects.filter(user=request.user)`. Una prenotazione di un altro deve dare **404**, non 403: basta filtrare il queryset.
- `cancel()` va in `models.py`: è l'esempio della regola d'oro, solo da RESERVED.
- **Cambio veicolo**: solo se RESERVED e non scaduta. Aggiorna anche `pickup_address` con l'indirizzo del nuovo veicolo e **non** rinnovare `created_at`, altrimenti uno tiene un'auto all'infinito cambiandola di continuo. Veicolo occupato → `IntegrityError` → 409.
- **Admin**: può mettere CANCELLED anche una ACTIVE, con `ends_at=now` e `total_cents` vuoto.
- Le view vanno negli stessi `views.py` e `urls.py`. Niente `ModelViewSet`, perché farebbe modificare lo `status` dal client. Tutte con `permission_classes = [IsAuthenticated]`.

### Samuele (punto 6 + TUI)
- **Fine corsa** solo da ACTIVE. `reservation.price(ends_at)` restituisce un `Money`: in `total_cents` va `prezzo.value_in_cents`. Poi, con un UPDATE condizionale su `status='ACTIVE'`, si impostano `ends_at`, `dropoff_address`, `total_cents` e `status='COMPLETED'`.
- Oltre 7 giorni `price()` dà errore: quella corsa la chiude l'admin con CANCELLED.
- **TUI**: per "Prenota veicolo" e "Le mie prenotazioni" servono 2 voci in `__current_user_entries` di `app.py`, che passino il token, ad esempio `('Book a vehicle', lambda: book_vehicle(self.__token))`. Da concordare.

### Francesco S. (punto 1)
I **veicoli liberi** devono escludere anche quelli prenotati e non ancora avviati (codice provato):
```python
from django.db.models import Q
from django.utils import timezone
from reservations.models import RESERVATION_TTL, Reservation

now = timezone.now()
busy = Reservation.objects.filter(
    Q(status='ACTIVE') | Q(status='RESERVED', created_at__gt=now - RESERVATION_TTL)
).values('vehicle')
Vehicle.objects.exclude(pk__in=busy)
```

## Da sistemare insieme
- Le API dei veicoli ora chiedono il login (`IsAuthenticated` in `vehicles/views.py`) e il DELETE è solo per l'admin (`IsAdminUser`). Resta la cascata: se l'admin cancella un veicolo o un utente, spariscono anche le sue prenotazioni con gli importi (`on_delete=CASCADE`, D19). `settings.py` non ha ancora `DEFAULT_PERMISSION_CLASSES`.
- `db.sqlite3` è nel repo pubblico e contiene un token e gli hash delle password. Proposta: toglierlo dal repo e metterlo in `.gitignore`.
