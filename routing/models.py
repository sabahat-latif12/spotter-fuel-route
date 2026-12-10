from django.db import models


class Place(models.Model):
    """A US city or town, used to look up coordinates without calling a geocoder."""

    city_key = models.CharField(max_length=100)  # normalised name, e.g. "saint louis" -> "saintlouis"
    state = models.CharField(max_length=2)
    city = models.CharField(max_length=100)
    lat = models.FloatField()
    lon = models.FloatField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["city_key", "state"], name="unique_city_per_state"),
        ]

    def __str__(self):
        return f"{self.city}, {self.state}"


class FuelStation(models.Model):
    opis_id = models.PositiveIntegerField(unique=True)
    name = models.CharField(max_length=200)
    address = models.CharField(max_length=200)
    city = models.CharField(max_length=100)
    state = models.CharField(max_length=2)
    price = models.FloatField(help_text="US dollars per gallon")
    lat = models.FloatField()
    lon = models.FloatField()

    def __str__(self):
        return f"{self.name} ({self.city}, {self.state})"
