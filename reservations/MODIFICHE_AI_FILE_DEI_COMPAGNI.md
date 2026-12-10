# Modifiche ai file dei compagni

Qui Francesco M. registra **ogni** modifica fatta a file scritti da altri, solo quando era l'unica soluzione: cosa è stato aggiunto, perché e come si collega al vostro codice. Se qualcosa non vi torna, ditelo nel gruppo.

## `reservations/views.py` (Ilenia) – merge del 10/12
`views.py` è di Ilenia (`ReservationViewSet`, `AdminReservationViewSet`). Per non avere due view sullo stesso URL `/api/v1/reservations/` (la nostra `ListCreateAPIView` e il suo ViewSet), creazione e avvio sono stati spostati **dentro il suo `ReservationViewSet`** (decisione D26). Nessun altro suo file è stato toccato: `urls.py`, `serializers.py`, `models.py` e i suoi test restano come su `main`.

Righe aggiunte in `reservations/views.py`, nient'altro cambia:

| Riga | Cosa | Perché | A cosa si collega |
|---|---|---|---|
| `from django.db.models import Q` | import | serve a `create` per chiudere in un'unica query le RESERVED scadute dell'utente **o** del veicolo | `Reservation.objects.filter(...).expire(now)` |
| `from .value_objects import DEFAULT_TARIFF` | import, messo **prima** di `from .filters ...` | la tariffa la decide il server (25 cent/min, punto 3), mai il client. Sta lì e non dopo l'import dei serializer perché Samuele cambia quella riga in `feat/roles-and-end-reservation`: così il merge non va in conflitto | `value_objects.py` (nostro) |
| `def create(self, request)` | `POST /api/v1/reservations/` | prenotare un veicolo (punto 2) | il router `SimpleRouter` di `urls.py` lo espone come `reservations-list` senza cambiare `urls.py` |
| `ChangeVehicleSerializer(data=request.data)` | validazione del body | legge **solo** `vehicle`: utente, stato, indirizzo e tariffa nel body vengono ignorati | serializer di Ilenia, lo stesso del cambio veicolo (400 con i messaggi di `VEHICLE_ERRORS`) |
| `transaction.atomic()` + `expire(now)` + `objects.create(...)` | scadenza e INSERT nella stessa transazione | una RESERVED scaduta bloccherebbe per sempre utente e veicolo (vincoli unici) | `expire()` di `ReservationQuerySet`, come nel cambio veicolo di Ilenia |
| `except IntegrityError: raise Conflict(...)` | 409 | due prenotazioni aperte sullo stesso veicolo o dello stesso utente: lo impediscono i vincoli del DB anche con richieste concorrenti | la classe `Conflict` di Ilenia |
| `from django.core.exceptions import ObjectDoesNotExist` + `vehicle.refresh_from_db()` dopo `expire(now)` + `except ObjectDoesNotExist: raise Conflict(...)` | rilettura del veicolo nella transazione (10/12, N-M2) | l'indirizzo di ritiro deve essere quello attuale del veicolo, non quello letto prima della transazione (TOCTOU); veicolo cancellato nel frattempo → **409** "Il veicolo scelto non è disponibile." | `Vehicle` di `vehicles/`, stesso messaggio del suo `partial_update` |
| `ReservationSerializer(reservation).data`, `HTTP_201_CREATED` | risposta | stessa forma della `GET` (veicolo annidato), così il front-end usa un solo tipo `Reservation` | serializer di Ilenia |
| `@action(detail=True, methods=['patch']) def start` | `PATCH /api/v1/reservations/<id>/start/` | avviare la corsa (punto 2) | il router lo espone come `reservations-start`, come il suo `cancel` |
| `self.get_object()` | lettura | usa il suo `get_queryset()` filtrato su `request.user`: la prenotazione di un altro dà **404** | `get_queryset` di Ilenia |
| `reservation.start(timezone.now())` + `except (valid8.ValidationError, TypeCheckError)` | cambio di stato | la regola d'oro (UPDATE condizionale) è nel modello; se non si può avviare → 409 | `start()` in `models.py` (nostro), stesso schema del suo `cancel` |
| `@extend_schema(...)` su entrambi | documentazione | Swagger (`/api/docs/`) mostra body e risposta corretti | `drf_spectacular`, già usato da Ilenia |

I test di queste due API sono in `tests/reservations/test_urls.py` (nostro); i test di Ilenia (`test_views.py`, `test_admin_views.py`) non sono stati modificati e passano.
