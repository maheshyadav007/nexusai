"""Research profiles: what kind of research a book does. The engine's rules are the same for
every profile; a profile only sets the words the model reads and what it rates.

Pick one by id when starting a book, or pass your own `Profile`.
"""

from research_engine.contracts.messages import Criterion, Profile

PATENTS_3GPP = Profile(
    id="3gpp-patents",
    domain="3GPP work",
    aim="patentable ideas",
    criteria=[
        Criterion(name="novelty", means="how new it is against the book and prior art"),
        Criterion(name="fit", means="how well it fits the 3GPP work and its timeline"),
        Criterion(name="feasibility", means="how likely it works in a real system"),
        Criterion(name="patentability", means="how likely it is to be granted and used"),
    ],
    confidential=True,
)

ML_RESEARCH = Profile(
    id="ml-research",
    domain="machine learning research",
    aim="research ideas worth a paper",
    criteria=[
        Criterion(name="novelty", means="how new it is against the papers read"),
        Criterion(name="fit", means="how well it answers the research question"),
        Criterion(name="feasibility", means="how likely an experiment can test it soon"),
        Criterion(name="impact", means="how much it would matter if it works"),
    ],
    confidential=False,
)

GENERAL = Profile(
    id="general",
    domain="the subject of the research idea below",
    aim="well-supported answers and options",
    criteria=[
        Criterion(name="relevance", means="how directly it answers the question"),
        Criterion(name="support", means="how well the sources back it"),
        Criterion(name="usefulness", means="how much it helps a decision"),
    ],
    confidential=False,
)

PROFILES: dict[str, Profile] = {p.id: p for p in (PATENTS_3GPP, ML_RESEARCH, GENERAL)}
DEFAULT = PATENTS_3GPP


def profile(choice: "str | Profile | None") -> Profile:
    """The profile for an id, a profile as is, or the default."""
    if choice is None:
        return DEFAULT
    if isinstance(choice, Profile):
        return choice
    if choice not in PROFILES:
        known = ", ".join(PROFILES)
        raise ValueError(f"no profile {choice!r}. Known: {known}.")
    return PROFILES[choice]
