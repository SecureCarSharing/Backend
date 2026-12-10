import django_filters
from django.db.models import Q

from .models import Reservation


class ReservationFilter(django_filters.FilterSet):
    user = django_filters.CharFilter(method='filter_user', max_length=100)
    vehicle = django_filters.CharFilter(method='filter_vehicle', max_length=100)
    status = django_filters.ChoiceFilter(choices=Reservation.Status.choices)
    date_from = django_filters.DateFilter(field_name='created_at', lookup_expr='date__gte')
    date_to = django_filters.DateFilter(field_name='created_at', lookup_expr='date__lte')

    class Meta:
        model = Reservation
        fields = ['user', 'vehicle', 'status', 'date_from', 'date_to']

    def filter_user(self, queryset, name, value):
        for word in value.split():
            queryset = queryset.filter(Q(user__email__icontains=word) | Q(user__first_name__icontains=word)
                                       | Q(user__last_name__icontains=word))
        return queryset

    def filter_vehicle(self, queryset, name, value):
        for word in value.split():
            queryset = queryset.filter(Q(vehicle__plate__icontains=word.replace('-', ''))
                                       | Q(vehicle__brand__icontains=word) | Q(vehicle__model__icontains=word))
        return queryset
