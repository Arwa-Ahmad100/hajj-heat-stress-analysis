"""Representative points for the three study sites.

Status: VERIFIED AGAINST SOURCE (GeoNames and OpenStreetMap Nominatim, accessed 2026-12-01).
Full comparison of reference points: docs/data_sources.md, section "Coordinates".

Three kinds of coordinate must not be confused:
    landmark point       a single feature inside a site (for example a mosque or a peak)
    area/place point     the point a gazetteer uses for the named place (not a computed centroid)
    representative point the point WE chose to request weather for (the values below)

Each site is an area. The weather API does not return a value for this point. It returns
the value of a model grid cell chosen near it (see src/ingestion/open_meteo_historical.py).
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Location:
    key: str
    name: str
    latitude: float
    longitude: float
    point_role: str
    source: str
    source_id: str
    source_feature_type: str
    accessed: str


REPRESENTATIVE_POINT = "representative point for weather requests"

LOCATIONS = {
    "mina": Location(
        key="mina",
        name="Mina",
        # GeoNames 103915 "Miná": N 21°24'48", E 39°53'38". OSM place node 7758270150 is 0.27 km away.
        latitude=21.413333,
        longitude=39.893889,
        point_role=REPRESENTATIVE_POINT,
        source="GeoNames",
        source_id="103915",
        source_feature_type="PPL (populated place)",
        accessed="2026-12-01",
    ),
    "muzdalifah": Location(
        key="muzdalifah",
        name="Muzdalifah",
        # GeoNames 410077 "Muzdalifah": N 21°22'04", E 39°56'33". OSM place node 4543956102 is
        # 3.5 km away. Both points select the same Open-Meteo grid cell (checked 2026-12-01).
        latitude=21.367778,
        longitude=39.942500,
        point_role=REPRESENTATIVE_POINT,
        source="GeoNames",
        source_id="410077",
        source_feature_type="SRLG (religious site)",
        accessed="2026-12-01",
    ),
    "arafat": Location(
        key="arafat",
        name="Arafat",
        # GeoNames 411337 "'Arafat": N 21°21'13", E 39°58'44". Inside the bounding box of the
        # OSM religious-area way 1377422823 "عرفات"; 0.5 km from Jabal al-Rahmah (landmark).
        latitude=21.353611,
        longitude=39.978889,
        point_role=REPRESENTATIVE_POINT,
        source="GeoNames",
        source_id="411337",
        source_feature_type="SRLG (religious site)",
        accessed="2026-12-01",
    ),
}
