"""What may be said of the published day: the words that the page and the README share.

Both are still files. Nobody rebuilds them on a day without a run, so they never say
"today": they name the day of the prices (INC-012). Everything here is read from
``runs.jsonl``: which chains were read, whose file was the old one again, whether the run
came late, was held or stopped, and on how many days a comparison was published.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

from crossprice.outputs import GOOD_STATUSES, last_published, parse_iso
from crossprice.pricelists import ZAGREB
from crossprice.schedule import slot_states, slots

NUMBERS = ("no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")


def number(n: int) -> str:
    return NUMBERS[n] if 0 <= n < len(NUMBERS) else f"{n:,}"


def listing(names: Sequence[str]) -> str:
    return " and ".join([", ".join(names[:-1]), names[-1]] if len(names) > 1 else names)


def day(stamp: str | date) -> str:
    at = parse_iso(stamp) if isinstance(stamp, str) else stamp
    return f"{at.day} {at:%b %Y}"


def moment(stamp: str | datetime) -> str:
    at = parse_iso(stamp) if isinstance(stamp, str) else stamp
    return f"{day(at)}, {at:%H:%M} UTC"


def why_left_out(reason: str) -> str:
    """The guard's or the reader's reason, in plain words."""
    if reason.startswith("its newest file is"):
        return reason.replace("its newest file is", "its newest price file was")
    if reason.startswith("only "):
        return "its price file had lost more than half of its rows"
    if "since the last run" in reason:
        return "its prices had all moved at once"
    if "that of the other chains" in reason:
        return "its prices did not fit those of the other chains"
    return "its price file could not be read"


def published(runs: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    return [
        r
        for r in runs
        if r.get("status") in GOOD_STATUSES and (r.get("comparison") or {}).get("products_matched")
    ]


@dataclass(frozen=True)
class Facts:
    runs: Sequence[dict[str, Any]]
    names: Mapping[str, str]  # chain id -> alias

    # -- the run whose prices are shown ------------------------------------------------
    @property
    def shown(self) -> dict[str, Any]:
        return last_published(list(self.runs)) or {}

    @property
    def shown_day(self) -> str:
        return day(self.shown["started_at"]) if self.shown else ""

    @property
    def time(self) -> str:
        return moment(self.shown["started_at"]) if self.shown else ""

    @property
    def reports(self) -> dict[str, dict[str, Any]]:
        return {r["retailer_id"]: r for r in self.shown.get("retailers", [])}

    def _read(self, run: Mapping[str, Any] | None) -> list[str]:
        ok = {r["retailer_id"] for r in (run or {}).get("retailers", []) if r["status"] == "ok"}
        return [c for c in self.names if c in ok]

    @property
    def chains(self) -> int:
        """How many chains the shown comparison holds; before the first one, how many we read."""
        return len(self._read(self.shown)) if self.shown else len(self.names)

    @property
    def left_out(self) -> list[str]:
        """One sentence for each chain that is not in the shown comparison."""
        read = self._read(self.shown)
        return [
            f"{alias} is not in this comparison: "
            f"{why_left_out(self.reports.get(c, {}).get('reason') or '')} on {self.shown_day}."
            for c, alias in self.names.items()
            if self.shown and c not in read
        ]

    # -- the files ---------------------------------------------------------------------
    def file_day(self, chain: str) -> date | None:
        stamp = self.reports.get(chain, {}).get("file_date")
        return datetime.fromisoformat(stamp).astimezone(ZAGREB).date() if stamp else None

    @property
    def older_files(self) -> str:
        """The chains whose newest file was not of the day of the run."""
        if not self.shown:
            return ""
        at = parse_iso(self.shown["started_at"]).astimezone(ZAGREB).date()
        old = [
            f"{self.names[c]}'s of {day(made)}"
            for c in self._read(self.shown)
            if (made := self.file_day(c)) and made < at
        ]
        return f"Not every price file was of that day: {listing(old)}." if old else ""

    @property
    def same_files(self) -> list[str]:
        """Chains whose newest file was the one that the run before had read already."""
        before = {
            r["retailer_id"]: (r.get("file"), r.get("file_date"))
            for r in (self.previous or {}).get("retailers", [])
            if r["status"] == "ok"
        }
        return [
            c
            for c in self._read(self.shown)
            if c in before
            and before[c] == (self.reports[c].get("file"), self.reports[c].get("file_date"))
        ]

    # -- against the comparison before --------------------------------------------------
    @property
    def previous(self) -> Mapping[str, Any] | None:
        """The published run that the shown one was compared with."""
        good = published(self.runs)
        return good[-2] if len(good) > 1 else None

    @property
    def since(self) -> str:
        """The day of the comparison before, or its time when that was the same day."""
        if not self.previous:
            return ""
        was = self.previous["started_at"]
        return day(was) if day(was) != self.shown_day else moment(was)

    @property
    def unknown_moves(self) -> list[str]:
        """Whose price moves cannot be known, and why: silence is no "nothing moved"."""
        if not self.previous:
            return []
        now, then = self._read(self.shown), self._read(self.previous)
        out = [
            f"{alias} is not in this comparison, so its price moves are not known."
            for c, alias in self.names.items()
            if c not in now
        ]
        out += [
            f"{self.names[c]} was not in the comparison of {self.since}, "
            "so its price moves are not known."
            for c in now
            if c not in then
        ]
        same = [self.names[c] for c in self.same_files]
        if same:
            files = "price file" if len(same) == 1 else "price files"
            out.append(
                f"{listing(same)} had published no new {files} since then, so no move can show."
            )
        return out

    # -- the last run, and the days -----------------------------------------------------
    @property
    def last(self) -> dict[str, Any]:
        return self.runs[-1] if self.runs else {}

    @property
    def stale(self) -> bool:
        """The last run did not publish: the prices are the last good run's (INC-008)."""
        return bool(self.shown) and self.last is not self.shown

    @property
    def trouble(self) -> str:
        if not self.stale:
            return ""
        what = "compared no product"
        if self.last.get("status") == "held":
            holds = "; ".join(h["message"] for h in self.last.get("guard", {}).get("holds", []))
            what = "was held by our own checks" + (f" ({holds})" if holds else "")
        elif self.last.get("status") not in GOOD_STATUSES:
            what = "stopped with an error"
        return f"The run of {moment(self.last['started_at'])} {what}, so nothing new was published."

    @property
    def late(self) -> str:
        """The shown run counts as late in status.json too: the same rule judges both."""
        if not self.shown:
            return ""
        for slot in slot_states(list(self.runs), parse_iso(self.last["started_at"])):
            if slot.state == "late" and slot.run_id == self.shown["run_id"]:
                return (
                    f"This run came late: it was planned for {moment(slot.slot)} and started "
                    f"{moment(self.shown['started_at'])}."
                )
        return ""

    @property
    def days(self) -> str:
        """On how many days a comparison was published, held and missed days counted."""
        good = [parse_iso(r["started_at"]).date() for r in published(self.runs)]
        if not good:
            return ""
        all_days = (parse_iso(self.last["started_at"]).date() - good[0]).days + 1
        if all_days == 1:
            return f"first published on {day(good[0])}"
        return f"published on {len(set(good))} of {all_days} days since {day(good[0])}"

    @property
    def next_run(self) -> str:
        if not self.last:
            return ""
        at = parse_iso(self.last["started_at"])
        planned = next(slots(at + timedelta(seconds=1), at + timedelta(days=2)), None)
        return moment(planned) if planned else ""
