from enum import StrEnum


class ReviewType(StrEnum):
    SYSTEMATIC = "systematic"
    SCOPING = "scoping"
    RAPID = "rapid"
    LITERATURE = "literature"
    STATE_OF_ART = "state_of_art"


class ExclusionReason(StrEnum):
    """Why an article was excluded at full-text stage (PRISMA 2020 item 16b)."""

    WRONG_POPULATION = "wrong_population"
    WRONG_INTERVENTION = "wrong_intervention"
    WRONG_COMPARATOR = "wrong_comparator"
    WRONG_OUTCOME = "wrong_outcome"
    WRONG_STUDY_DESIGN = "wrong_study_design"
    WRONG_PUBLICATION_TYPE = "wrong_publication_type"
    DUPLICATE_REPORT = "duplicate_report"
    NOT_IN_LANGUAGE = "not_in_language"
    OTHER = "other"
