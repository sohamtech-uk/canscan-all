"""Invented serial panels for software testing. Intervals are part of each fictional report."""

from .blood_counts import HORIZON, Episode, Report, Result, ReviewNote


def east(accession, version, collected, issued, status, hb, wbc, platelets, anc):
    return Report(
        accession,
        version,
        collected,
        issued,
        "East laboratory",
        "E1 automated count",
        status,
        {"hb": hb, "wbc": wbc, "plt": platelets, "anc": anc},
        reference_age_band=(6, 12),
    )


def count(value, low, high, flag=None):
    return Result(value, "10*9/L", (low, high), flag)


ASTER = Episode(
    "Aster",
    8,
    (
        east(
            "E-101",
            1,
            0,
            1,
            "final",
            Result("12.4", "g/dL", ("11.0", "15.0")),
            count("8.0", "4", "13"),
            count("230", "150", "400"),
            count("3.2", "1.5", "8"),
        ),
        east(
            "E-108",
            1,
            5,
            5,
            "final",
            Result("116", "g/L", ("110", "150")),
            count("7.2", "4", "13"),
            count("142", "150", "400", "Low"),
            count("2.4", "1.5", "8"),
        ),
        east(
            "E-108",
            2,
            5,
            7,
            "corrected",
            Result("116", "g/L", ("110", "150")),
            count("7.2", "4", "13"),
            count("174", "150", "400"),
            count("2.4", "1.5", "8"),
        ),
        east(
            "E-119",
            1,
            12,
            13,
            "final",
            Result("11.8", "g/dL", ("11.0", "15.0")),
            Result("7100", "/uL", ("4000", "13000")),
            count("182", "150", "400"),
            Result("2.6", "10*3/uL", ("1.5", "8")),
        ),
    ),
    (
        ReviewNote("E-101", 1, 2, "Practice result inbox"),
        ReviewNote("E-108", 1, 6, "Duty clinician note"),
        ReviewNote("E-108", 2, 9, "Amendment review log"),
    ),
)

HAZEL = Episode(
    "Hazel",
    5,
    (
        Report(
            "N-204",
            1,
            0,
            1,
            "North laboratory",
            "N1 automated count",
            "final",
            {
                "hb": Result("119", "g/L"),
                "wbc": Result("8.1", "10*9/L"),
                "plt": Result("225", "10*9/L"),
            },
        ),
        Report(
            "S-023",
            1,
            4,
            4,
            "South laboratory",
            "S2 automated count",
            "preliminary",
            {
                "hb": Result("7.0", "mmol/L"),
                "wbc": Result("7.4", "10*9/L"),
                "plt": Result(None, "10*9/L", missing_reason="Specimen clotted"),
            },
        ),
        Report(
            "S-023",
            2,
            4,
            6,
            "South laboratory",
            "S2 automated count",
            "final",
            {
                "hb": Result("7.0", "mmol/L"),
                "wbc": Result("7.4", "10*9/L"),
                "plt": Result(None, "10*9/L", missing_reason="Specimen clotted"),
            },
        ),
        Report(
            "S-029",
            1,
            8,
            9,
            "South laboratory",
            "S2 automated count",
            "final",
            {
                "hb": Result("7.1", "mmol/L"),
                "wbc": Result("7600", "/uL"),
                "plt": Result("216", "10*9/L"),
            },
        ),
        Report(
            "S-038",
            1,
            11,
            12,
            "South laboratory",
            "S2 automated count",
            "final",
            {
                "hb": Result("115", "g/L"),
                "wbc": Result("7.5", "10*9/L"),
                "plt": Result("218", "10*9/L"),
                "anc": Result("2.4", "10*9/L"),
            },
        ),
    ),
    (
        ReviewNote("N-204", 1, 1, "Clinic results log"),
        ReviewNote("S-029", 1, 10, "Practice inbox"),
    ),
)

EPISODES = {"aster": ASTER, "hazel": HAZEL}


def catalog(horizon=HORIZON):
    return {
        "horizon": horizon,
        "episodes": [
            {"key": key, "title": episode.title, "age_years": episode.age_years}
            for key, episode in EPISODES.items()
        ],
    }
