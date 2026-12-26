"""What the agent has found and opened so far.

The tools share this memory. It is what lets code refuse an ID the model made up.
"""

from collections.abc import Iterable

from mercari_shopper.models import ListingDetail, ListingSummary

# Each opened page takes about 3 seconds, so this bounds how long a user waits.
MAX_OPENS_PER_REQUEST = 8


class ShoppingSession:
    def __init__(self, max_opens: int = MAX_OPENS_PER_REQUEST) -> None:
        self.max_opens = max_opens
        self._found: dict[str, ListingSummary] = {}
        self._opened: dict[str, ListingDetail] = {}
        self._opens_used = 0
        self._has_candidates = False

    def start_request(self) -> None:
        """Begin a new user request, such as the follow-up "cheaper ones".

        Search results are kept, so the user can refer back to them. Opened
        details are not: an item may have sold since, so it must be opened again.
        """
        self._opened.clear()
        self._opens_used = 0
        self._has_candidates = False

    def remember_found(self, listings: Iterable[ListingSummary]) -> None:
        new = {listing.id: listing for listing in listings}
        self._found.update(new)
        self._has_candidates = self._has_candidates or bool(new)

    def found(self, item_id: str) -> ListingSummary | None:
        return self._found.get(item_id)

    def use_open(self) -> bool:
        """Claim one page load. Returns False if none are left.

        Failed loads count too, since the user waits for those as well.
        """
        if self._opens_used >= self.max_opens:
            return False
        self._opens_used += 1
        return True

    def remember_opened(self, detail: ListingDetail) -> None:
        self._opened[detail.id] = detail
        self._has_candidates = True

    @property
    def has_candidates(self) -> bool:
        """Whether this request has found or opened anything that could be recommended."""
        return self._has_candidates

    def opened(self, item_id: str) -> ListingDetail | None:
        return self._opened.get(item_id)
