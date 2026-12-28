"""Open the brake setup sheet with the current team's proposed or fitted settings."""

from .brake_setup import check_pair
from .brakes import material_for
from .identity import identity


def context(app, origin):
    if origin == "season":
        return app.book.context()
    if origin == "gp":
        return app._programme()
    if origin == "era":
        panel = app.era_desk
        if panel.career:
            return app.career.context()
        return identity(panel.grid.year)
    return identity()


def open_desk(app):
    from .brake_desk import BrakeDesk

    origin = app.state
    if origin not in ("garage", "season", "era", "gp"):
        return
    if not any(cmd == "brake-setup" for cmd, *_ in app.buttons()):
        return
    pair, recall, career = app.brake_setup, None, None
    if origin == "gp":
        d = app.desk
        if d.waiting or d.phase not in ("entry", "briefing") or d.weekend.grid:
            return
        pair = d.brake_setup
        recall = d.weekend.best_brakes[d.weekend.weather]
        if d.season and app.book is app.career:
            career = app.career.career
    elif origin == "era":
        pair, career = app.era_desk.brake_setup, app.era_desk.career
    elif origin == "season":
        if app.book is app.career:
            career = app.career.career
            pair = career.brake_setup
        elif app.book.page == "setup":
            pair = app.book.proposed_brake_setup
        else:
            pair = app.book.season.brake_setup
    with context(app, origin) as team:
        level = career.designs[0].reliability if career else 0
        material = material_for(team.year, level)
        app.brake_desk = BrakeDesk(origin, pair, material=material, recall=recall)
    app.state = "brake-setup"
    app.dirty_clock = True


def finish(app, fit):
    page = app.brake_desk
    origin, pair = page.origin, page.pair
    if fit:
        check_pair(pair)
    app.state, app.brake_desk = origin, None
    app.dirty_clock = True
    if not fit:
        return
    if origin == "garage":
        app.brake_setup = pair
        app._garage()
    elif origin == "era":
        app.era_desk.brake_setup = pair
    elif origin == "season":
        book = app.book
        if book is app.championship and book.page == "setup":
            book.proposed_brake_setup = pair
        else:
            team = book.career if book is app.career else book.season
            team.set_brake_setup(pair)
            book.save()
    elif origin == "gp":
        d = app.desk
        if d.season:
            d.season.set_brake_setup(pair)
        elif not d.exhibition:
            app.brake_setup = pair
        d.brake_setup = pair
        with app._programme():
            if d.phase == "entry":
                d.entry_sheet()
            else:
                d.weekend.briefing(d.weekend.is_q)
        if d.season:
            app.book.save_weekend(d)
