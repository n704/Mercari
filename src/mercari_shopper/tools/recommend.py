"""The `present_recommendations` tool: the only way to finish with picks.

The model chooses and explains. This code checks the facts it can check, and
takes names, prices, and links from Mercari's data rather than the model's text.
"""

from collections import Counter
from collections.abc import Mapping
from typing import Annotated

from pydantic import Field, StringConstraints

from mercari_shopper.errors import MercariError
from mercari_shopper.models import ListingDetail
from mercari_shopper.tools.base import Recommendation, RecommendationSet, ToolInput, ToolResult
from mercari_shopper.tools.session import ShoppingSession

PICK_COUNT = 3

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class Pick(ToolInput):
    item_id: Annotated[str, Field(description="An item already opened with get_item_details.")]
    reasons: Annotated[
        list[Text],
        Field(
            min_length=1,
            description="Why this item fits this user's request. Specific, in the user's language.",
        ),
    ]
    drawbacks: Annotated[
        list[Text],
        Field(
            description="What the user should know before buying, in the user's language. "
            "Empty only if there is nothing to mention."
        ),
    ]


class RecommendInput(ToolInput):
    # Required, so the model has to decide what the budget is, even if it is null.
    budget_max_yen: Annotated[
        int | None,
        Field(ge=0, description="The user's maximum budget in yen, or null if they gave none."),
    ]
    picks: Annotated[
        list[Pick],
        Field(min_length=1, max_length=PICK_COUNT, description="Different items, best first."),
    ]
    shortfall_reason: Annotated[
        Text | None,
        Field(
            description=f"Required with fewer than {PICK_COUNT} picks: why there are no more, "
            "in the user's language."
        ),
    ] = None


class RecommendTool:
    name = "present_recommendations"
    description = (
        f"Show the user your final picks and finish the request. Give {PICK_COUNT} picks, or fewer "
        "with a shortfall_reason if too few items truly fit. Every pick must be opened, available, "
        "and within budget. The user sees each item's name, price, and link automatically, so "
        "don't repeat them in the reasons. If nothing fits, don't call this: tell the user instead."
    )
    input_model = RecommendInput
    recoverable: Mapping[type[MercariError], str] = {}  # never touches Mercari

    def __init__(self, session: ShoppingSession) -> None:
        self._session = session

    def run(self, tool_input: RecommendInput) -> ToolResult:
        budget = tool_input.budget_max_yen
        accepted: list[Recommendation] = []
        problems: list[str] = []

        for pick in tool_input.picks:
            listing = self._session.opened(pick.item_id)
            if listing is None:
                problems.append(
                    f"{pick.item_id}: not opened for this request; call get_item_details first"
                )
                continue
            problems.extend(f"{pick.item_id}: {p}" for p in _problems_with(listing, budget))
            accepted.append(Recommendation(listing, tuple(pick.reasons), tuple(pick.drawbacks)))

        counts = Counter(pick.item_id for pick in tool_input.picks)
        problems.extend(f"{item_id}: picked twice" for item_id, n in counts.items() if n > 1)

        is_short = len(tool_input.picks) < PICK_COUNT
        if is_short and tool_input.shortfall_reason is None:
            problems.append(f"fewer than {PICK_COUNT} picks: add more, or give a shortfall_reason")

        if problems:
            # All at once, so the model can fix everything in one more turn.
            return ToolResult.error("Not shown to the user. Fix: " + "; ".join(problems))

        outcome = RecommendationSet(
            picks=tuple(accepted),
            budget_max_yen=budget,
            shortfall_reason=tool_input.shortfall_reason if is_short else None,
        )
        return ToolResult("Shown to the user.", recommendations=outcome)


def _problems_with(listing: ListingDetail, budget: int | None) -> list[str]:
    problems = []
    if not listing.is_available:
        problems.append("no longer on sale")
    if listing.is_auction:
        problems.append("an auction, so its price is not final")
    if budget is not None and listing.price_yen > budget:
        problems.append(f"costs {listing.price_yen} yen, over the budget of {budget} yen")
    return problems
