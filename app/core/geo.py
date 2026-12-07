"""Shared name normalisation (aliases only, no decision logic)."""

CITY_ALIASES = {
    "bangalore": "bengaluru", "bombay": "mumbai", "madras": "chennai",
    "calcutta": "kolkata", "gurgaon": "gurugram", "new delhi": "delhi",
}
COUNTRY_ALIASES = {
    "usa": "united states", "us": "united states", "u.s.": "united states",
    "united states of america": "united states", "america": "united states",
    "uk": "united kingdom", "britain": "united kingdom", "great britain": "united kingdom",
    "uae": "united arab emirates",
}


def norm_city(s: str) -> str:
    n = s.casefold().split(",")[0].strip()
    return CITY_ALIASES.get(n, n)


def norm_country(s: str) -> str:
    n = s.casefold().strip()
    return COUNTRY_ALIASES.get(n, n)