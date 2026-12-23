"""Pure policy. Availability, blocks, recent pairs and busy status are checked in SQL."""

from datetime import UTC, date, datetime
from math import fsum, isfinite
from typing import Annotated, Literal

import pycountry
from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

COUNTRIES = frozenset(c.alpha_2 for c in pycountry.countries)


def validate_country(value: str) -> str:
    if value not in COUNTRIES:
        raise ValueError("Choose a valid country.")
    return value


Country = Annotated[str, AfterValidator(validate_country)]

LANGUAGES = (
    "en",
    "hi",
    "es",
    "fr",
    "de",
    "it",
    "pt",
    "ta",
    "te",
    "bn",
    "ar",
    "ja",
    "ko",
    "zh",
    "ru",
    "tr",
    "ur",
    "id",
    "ml",
    "kn",
)
FACTORS = ("interests", "language", "semantic", "preferences", "reputation", "waiting")
DEFAULT = dict(zip(FACTORS, [0.25, 0.20, 0.20, 0.15, 0.10, 0.10], strict=True))
Tag = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=48)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)


class Profile(Input):
    name: str = Field(min_length=2, max_length=36)
    birthday: date
    languages: list[Tag] = Field(min_length=1, max_length=8)
    required: str = ""
    gender: str = Field(default="private", pattern="^(private|woman|man|nonbinary)$")
    country: Country | Literal[""] = ""
    genders: list[Tag] = Field(default_factory=list, max_length=4)
    countries: list[Country] = Field(default_factory=list, max_length=30)
    minimum: int = Field(default=18, ge=18, le=110)
    maximum: int = Field(default=110, ge=18, le=110)
    age_bands: list[Literal["18-24", "25-32", "33+"]] = Field(default_factory=list, max_length=3)
    interests: list[Tag] = Field(default_factory=list, max_length=24)
    topics: list[Tag] = Field(default_factory=list, max_length=12)
    bio: str = Field(default="", max_length=500)
    preferred: list[Tag] = Field(default_factory=list, max_length=12)
    allow_relax: bool = False
    semantic_consent: bool = False
    feedback_consent: bool = False

    @field_validator("languages", "genders", "interests", "topics", "preferred")
    @classmethod
    def canonical(cls, values):
        return list(dict.fromkeys(v.casefold() for v in values))

    @model_validator(mode="after")
    def validate_profile(self):
        if not 18 <= self.age <= 110 or self.maximum < self.minimum:
            raise ValueError("An adult birthday and valid age range are required")
        if set(self.languages) - set(LANGUAGES) or self.required and self.required not in self.languages:
            raise ValueError("Invalid languages")
        if set(self.genders) - {"woman", "man", "nonbinary", "private"}:
            raise ValueError("Invalid gender filter")
        return self

    @property
    def age(self):
        d = datetime.now(UTC).date()
        return (
            d.year - self.birthday.year - ((d.month, d.day) < (self.birthday.month, self.birthday.day))
        )

    def text(self):
        if not self.semantic_consent:
            return ""
        return ". ".join(x for x in [", ".join(self.interests), self.bio, ", ".join(self.topics)] if x)


class Settings(Input):
    weights: dict[str, float]
    model: str | None = None
    percent: int = Field(default=0, ge=0, le=100)

    @model_validator(mode="after")
    def valid(self):
        if (
            self.weights.keys() != DEFAULT.keys()
            or min(self.weights.values()) < 0
            or abs(fsum(self.weights.values()) - 1) > 1e-7
        ):
            raise ValueError("All six non-negative weights must total 100%")
        if self.percent and not self.model:
            raise ValueError("Choose a trained model")
        return self


def bounded(x):
    if not isfinite(x):
        raise ValueError("Non-finite score")
    return min(1.0, max(0.0, x))


def preference(a, b):
    if not a.preferred:
        return 1.0
    return len(set(a.preferred).intersection(b.interests + b.topics)) / len(a.preferred)


def threshold(a, wait):
    if not a.allow_relax or wait < 30:
        return 1.0
    return 0.5 if wait < 90 else 0.0


def allows(a, b):
    band = "18-24" if b.age <= 24 else "25-32" if b.age <= 32 else "33+"
    return (
        a.minimum <= b.age <= a.maximum
        and (not a.age_bands or band in a.age_bands)
        and (not a.genders or b.gender in a.genders)
        and (not a.countries or b.country in a.countries)
    )


def compatible(a, b, wa, wb):
    # Both people must agree to the SAME conversation language.
    common = [
        lang
        for lang in a.languages
        if lang in b.languages
        and (not a.required or a.required == lang)
        and (not b.required or b.required == lang)
    ]
    if not common or not allows(a, b) or not allows(b, a):
        return None
    if preference(a, b) < threshold(a, wa) or preference(b, a) < threshold(b, wb):
        return None
    return min(common, key=lambda lang: a.languages.index(lang) + b.languages.index(lang))


def factors(a, b, lang, cosine, total=0, count=0, wait=0):
    union = set(a.interests + b.interests)
    interests = len(set(a.interests) & set(b.interests)) / len(union) if union else 0.5
    language = (1 / (1 + a.languages.index(lang)) + 1 / (1 + b.languages.index(lang))) / 2
    semantic = (
        (1 + cosine) / 2 if cosine is not None and a.semantic_consent and b.semantic_consent else 0.5
    )
    preferences = (preference(a, b) + preference(b, a)) / 2
    # Prior: five ratings of three stars, on the same 1..5 scale.
    reputation = ((total + 15) / (count + 5) - 1) / 4
    return dict(
        zip(
            FACTORS,
            map(bounded, [interests, language, semantic, preferences, reputation, wait / 180]),
            strict=True,
        )
    )


def score(features, weights):
    return bounded(fsum(features[k] * weights[k] for k in FACTORS))
