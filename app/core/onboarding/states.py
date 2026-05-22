from enum import Enum


class OnboardingState(str, Enum):
    INTRO = "intro"
    AWAITING_NAME = "awaiting_name"
    AWAITING_CITY = "awaiting_city"
    AWAITING_CITY_RETRY = "awaiting_city_retry"  # set when first city answer fails validation
    AWAITING_ORGANIZER = "awaiting_organizer"
    COMPLETE = "complete"
