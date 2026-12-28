"""Keep the proposed setup separate from an entered team or a running session."""

from dataclasses import replace

from .ground_effect import FloorGrid
from .suspension import check_pair, minimum_height


def for_year(pair, ground):
    """Raise a preview at scrutineering without changing the original entry."""
    if not pair:
        return None

    def legal(car, spec):
        low = minimum_height(ground.floors[car])
        if not spec or min(spec.front.height, spec.rear.height) >= low:
            return spec
        return replace(
            spec,
            front=replace(spec.front, height=max(spec.front.height, low)),
            rear=replace(spec.rear, height=max(spec.rear.height, low)),
        )

    return tuple(legal(i, setup) for i, setup in enumerate(pair))


def open_desk(app):
    from .suspension_desk import SuspensionDesk

    if app.state not in ("garage", "season", "era", "gp"):
        return
    if not any(row[0] == "suspension" for row in app.buttons()):
        return
    pair, era, ground, career = app.suspension, None, None, None
    year = 1967
    if app.state == "era":
        panel = app.era_desk
        pair, era, ground, career = (
            panel.suspension,
            panel.grid,
            panel.ground,
            panel.career,
        )
    elif app.state == "gp":
        d = app.desk
        if d.waiting or d.phase not in ("entry", "briefing") or d.weekend.grid:
            return
        pair, era, ground = d.suspension, d.era, d.ground
        if d.exhibition:
            year = d.exhibition[0]
        if d.season and app.book is app.career:
            career = app.career.career
    elif app.state == "season":
        b = app.book
        if b.page == "setup":
            pair, era, ground = b.proposed_suspension, b.proposed, b.proposed_ground
        elif b is app.career:
            career = b.career
            pair, era, ground = career.suspension, career.era, career.ground
        else:
            pair, era, ground = b.season.suspension, b.season.formula, b.season.ground
    ground = ground or FloorGrid(era.year if era else year, False)
    app.suspension_desk = SuspensionDesk(app.state, pair, ground, era, career)
    if app.state == "gp":
        w = app.desk.weekend
        app.suspension_desk.best = w.best[:2]
        app.suspension_desk.recall = w.best_suspensions[w.weather]
    app.state = "suspension"
    app.dirty_clock = True


def finish(app, fit):
    page = app.suspension_desk
    dst, pair = page.origin, page.pair
    if fit:
        check_pair(pair, page.ground)
    app.state = dst
    app.suspension_desk = None
    app.dirty_clock = True
    if not fit:
        return
    if dst == "garage":
        app.suspension = pair
        app._garage()
    elif dst == "era":
        app.era_desk.suspension = pair
    elif dst == "season":
        b = app.book
        if b.page == "setup":
            b.proposed_suspension = pair
        else:
            (page.career or b.season).set_suspension(pair)
            b.save()
    elif dst == "gp":
        d = app.desk
        if d.season:
            (page.career or d.season).set_suspension(pair)
        elif d.era is None:
            app.suspension = pair
        d.suspension = pair
        with app._programme():
            if d.phase == "entry":
                d.entry_sheet()
            else:
                d.weekend.briefing(d.weekend.is_q)
        if d.season:
            app.book.save_weekend(d)
