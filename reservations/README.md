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

## API (punto 2)
Tutte richiedono il token: header `Authorization: Token <key>`. Senza token o con un token non valido → **401**.

### Prenotare un veicolo
`POST /api/v1/reservations/` con body `{"vehicle": 3}`. Gli altri campi inviati vengono ignorati: utente, indirizzo di partenza, stato e tariffa li decide il server.

| Caso | Risposta |
|---|---|
| ok | **201** + la prenotazione (sotto) |
| veicolo inesistente o non valido | **400** `{"vehicle": ["Invalid vehicle."]}` |
| veicolo già prenotato, oppure l'utente ha già una prenotazione aperta | **409** `{"detail": "Vehicle or user already has an open reservation."}` |

Prima di inserire, le RESERVED scadute (più di 2 minuti) di quell'utente o di quel veicolo diventano CANCELLED.

### Avviare la corsa
`PATCH /api/v1/reservations/<id>/start/`, body vuoto (un eventuale body viene ignorato; anche PUT funziona allo stesso modo).

| Caso | Risposta |
|---|---|
| ok | **200** + la prenotazione con `status: "ACTIVE"` e `starts_at` |
| prenotazione di un altro utente o inesistente | **404** |
| già avviata, annullata o scaduta | **409** `{"detail": "Reservation cannot be started."}` |

### La prenotazione nelle risposte
```json
{"id": 7, "vehicle": 3, "status": "RESERVED", "starts_at": null, "ends_at": null,
 "pickup_address": {"street": "Via Roma 1", "city": "Milano", "zip_code": "20100"},
 "dropoff_address": null, "cents_per_minute": 25, "total_cents": null,
 "created_at": "2026-12-01T10:00:00Z"}
```

## Chi fa cosa
Ognuno scrive il codice del proprio punto, tutto dentro `reservations/`.

### Francesco M. (punti 2 e 3)
Modello, vincoli, `start()`, prezzo, API di prenotazione e avvio (vedi "API" qui sotto).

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
- ⚠️ **Le API dei veicoli funzionano anche senza login.** Un anonimo può fare `DELETE /api/v1/vehicles/1/` e, a cascata, cancella anche le prenotazioni di quel veicolo. Serve `permission_classes` nella view, oppure `DEFAULT_PERMISSION_CLASSES` in `settings.py` (che però vale per tutti).
- `db.sqlite3` è nel repo pubblico e contiene un token e gli hash delle password. Proposta: toglierlo dal repo e metterlo in `.gitignore`.
