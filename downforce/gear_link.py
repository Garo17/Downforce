"""Resolve the active team, circuit and practice sheet for gearbox edits."""

from dataclasses import replace

from .brake_link import context
from .championship import CALENDAR
from .gear_setup import check_pair, setup_at
from .track import Track


def open_desk(app):
    from .gear_desk import GearDesk

    origin = app.state
    if origin not in ("garage", "season", "era", "gp"):
        return
    if not any(cmd == "gear-setup" for cmd, *_ in app.buttons()):
        return
    pair, track, recall = app.gear_setup, app.current, None
    if origin == "gp":
        desk = app.desk
        if desk.waiting or desk.phase not in ("entry", "briefing") or desk.weekend.grid:
            return
        pair, track = desk.gear_setup, desk.track
        recall = desk.weekend.best_gears[desk.weekend.weather]
    elif origin == "era":
        pair = app.era_desk.gear_setup
    elif origin == "season":
        book = app.book
        if book is app.championship and book.page == "setup":
            pair = book.proposed_gear_setup
        else:
            pair = book.season.gear_setup
    if origin == "season" or (origin == "era" and app.era_desk.career):
        book = app.book
        season = None if book.page == "setup" else book.season
        index = len(season.records) if season and not season.complete else 0
        track = season.circuit(book.assets, index) if season else Track(book.assets / (CALENDAR[index] + ".png"))
    with context(app, origin) as team:
        app.gear_desk = GearDesk(
            origin, pair, year=team.year, track=track, recall=recall
        )
    app.state = "gear-setup"
    app.dirty_clock = True


def finish(app, fit):
    page = app.gear_desk
    origin, pair = page.origin, page.pair
    if fit:
        check_pair(pair, page.year)
    app.state, app.gear_desk = origin, None
    app.dirty_clock = True
    if not fit:
        return
    if origin == "garage":
        app.gear_setup = pair
        app._garage()
    elif origin == "era":
        app.era_desk.gear_setup = pair
    elif origin == "season":
        book = app.book
        if book is app.championship and book.page == "setup":
            book.proposed_gear_setup = pair
        else:
            team = book.career if book is app.career else book.season
            team.set_gear_setup(pair)
            book.save()
    elif origin == "gp":
        desk = app.desk
        if desk.season:
            desk.season.set_gear_setup(pair)
        elif not desk.exhibition:
            app.gear_setup = pair
        if desk.launch_plans is not None:
            # Keep explicit starting orders unless the engineer actually moved the bite point.
            desk.launch_plans = tuple(
                replace(plan, bite=setup_at(pair, i).bite)
                if setup_at(pair, i).bite != setup_at(desk.gear_setup, i).bite else plan
                for i, plan in enumerate(desk.launch_plans)
            )
        desk.gear_setup = pair
        with app._programme():
            if desk.phase == "entry":
                desk.entry_sheet()
            else:
                desk.weekend.briefing(desk.weekend.is_q)
        if desk.season:
            app.book.save_weekend(desk)
