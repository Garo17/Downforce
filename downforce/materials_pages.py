"""Career materials laboratory, per-car construction and tub servicing."""

import pygame as pg

from .draw import DARK, DIM, INK, LINE, RED, TEAL, WHITE
from .factory import TUB
from .materials import LAYUPS, MATERIALS, PLIES, Sample, unlock
from .materials_art import draw_sample
from .staff_pages import BRASS, MINT


class MaterialsDesk:
    def __init__(self, c, origin):
        self.c, self.origin, self.lab = c, origin, c.materials
        self.seat = self.lab.order.seat if self.lab.order else 0
        current = self.lab.order or self.lab.fitted[self.seat]
        self.material, self.layup = divmod(current.recipe, 3) if current else (1, 1)
        self.pending = None
        self.trace = False
        self.rig = None

    def back(self):
        if self.rig:
            return "materials:rig-back", "ESC  LAB"
        return ("materials:cancel", "ESC  CANCEL") if self.pending else (self.origin, "ESC  BACK")

    @property
    def next_step(self):
        return "build" if self.lab.samples[3 * self.material + self.layup] else "test"

    def issue(self, action):
        return self.lab.issue(self.c, action, self.seat, self.material, self.layup)

    def key(self, key):
        if self.rig:
            return self.rig.key(key)
        if key == pg.K_ESCAPE:
            return self.back()[0]
        if key == pg.K_RETURN and not self.issue(self.pending or self.next_step):
            return "materials:confirm" if self.pending else "materials:" + self.next_step
        if self.pending:
            return None
        if pg.K_1 <= key <= pg.K_4:
            return f"materials:type-{key - pg.K_1}"
        if key in (pg.K_7, pg.K_8):
            return f"materials:car-{key - pg.K_7}"
        if key in (pg.K_TAB, pg.K_LEFT, pg.K_RIGHT):
            return f"materials:skin-{(self.layup + (-1 if key == pg.K_LEFT else 1)) % 3}"
        if key == pg.K_k and not self.issue("repair"):
            return "materials:repair"
        if key == pg.K_t and self.next_step == "build":
            return "materials:trace"
        if key == pg.K_v:
            return "materials:rig"
        if key == pg.K_f:
            return "factory"

    def action(self, book, cmd):
        c, lab = self.c, self.lab
        if self.rig:
            if cmd == "rig-back":
                self.seat = self.rig.seat
                self.rig = None
            elif cmd.startswith("rig-"):
                self.rig.action(cmd[4:])
        elif cmd == "rig" and not self.pending:
            from .torsion_pages import TorsionDesk

            self.rig = TorsionDesk(c, self.seat)
        elif cmd == "cancel":
            self.pending = None
        elif self.pending:
            if cmd != "confirm" or self.issue(self.pending):
                return
            if self.pending == "repair":
                lab.repair(c, self.seat)
                notice = "Repair complete. Tub life restored."
            else:
                lab.build(c, self.seat, self.material, self.layup)
                notice = "New tub fitted." if c.winter else f"Order signed. Due R{c.due_round(TUB):02}."
            self.pending = None
            book._commit("materials", f"Car 0{7 + self.seat}   /   {notice}")
        elif cmd in ("type-0", "type-1", "type-2", "type-3"):
            self.material = int(cmd[-1])
            self.trace = False
        elif cmd in ("skin-0", "skin-1", "skin-2"):
            self.layup = int(cmd[-1])
            self.trace = False
        elif cmd in ("car-0", "car-1"):
            self.seat = int(cmd[-1])
        elif cmd == "trace" and self.next_step == "build":
            self.trace = not self.trace
        elif cmd == "test" and not self.issue(cmd):
            lab.test(c, self.material, self.layup)
            book._commit("materials", "Sample certified for both cars this season.")
        elif cmd in ("build", "repair") and not self.issue(cmd):
            self.pending = cmd

    def render(self, s):
        if self.rig:
            self.rig.render(s)
            return
        c, lab = self.c, self.lab
        sample = lab.candidate(c, self.material, self.layup)
        phase = "WINTER" if c.winter else f"R{min(12, len(c.season.records) + 1):02}"
        s.t("MATERIALS LAB", 51, 120, 43, "title")
        s.t(f"{c.year}   /   {phase}   /   MONOCOQUE CONSTRUCTION", 52, 153, 15, "code", TEAL, spacing=1)
        if not self.pending:
            s.add("materials:rig", 478, 107, 190, 47, "TORSION RIG   V")
        for i, title in enumerate(("FABRICATION", "MATERIALS LAB", "SAMPLES")):
            x = 689 + 140 * i
            s.t(title, x, 109, 14, "code", DIM, spacing=1)
            value = f"Level {c.factory.levels[2 + i]}" if i < 2 else f"{sum(map(bool, lab.samples))} / 12"
            s.t(value, x, 145, 24, "strong", TEAL)
        s.t("AVAILABLE", 1221, 109, 14, "code", DIM, "right", spacing=1)
        s.t(f"£{c.available}k", 1221, 144, 33, "title", TEAL, "right")
        for i, spec in enumerate(MATERIALS):
            x = 51 + 295 * i
            selected = self.material == i
            locked = unlock(c, i)
            s.box(x, 179, 285, 44, TEAL if selected else WHITE)
            col = WHITE if selected else DIM if locked else INK
            s.t(f"{i + 1}   {spec.name.upper()}", x + 14, 201, 17, "code", col)
            if locked:
                tag = str(spec.debut) if c.year < spec.debut else "LAB 1"
                s.t(tag, x + 268, 201, 14, "code", BRASS if selected else DIM, "right")
            if not self.pending:
                s.add(f"materials:type-{i}", x, 179, 285, 44, "")
        self._sample(s, sample)
        self._bench(s, sample)
        self._cars(s)
        self._ticket(s, sample)

    def _sample(self, s, sample):
        s.box(51, 236, 390, 328, DARK)
        s.t("PANEL SECTION", 67, 259, 15, "code", BRASS, spacing=1)
        s.t(f"FIG. {self.material + 1}.{self.layup + 1}", 425, 259, 14, "code", MINT, "right")
        if s.dst is not None:
            draw_sample(s.dst, pg.Rect(66, 278, 360, 174), self.material, self.layup)
        s.t(sample.spec.detail, 246, 473, 16, "strong", WHITE, "center", 355)
        if self.material < 2:
            gauge = (1.2, 1.5, 1.9)[self.layup] * (1 if not self.material else 0.5)
            desc = f"{gauge:.2f} mm skin   /   " + ("Folded ribs" if not self.material else "Hexagonal core")
        else:
            plies = PLIES[self.layup]
            desc = f"{2 * len(plies)} plies   /   [" + " / ".join(f"{i}°" for i in plies) + "]s"
        s.t(desc, 246, 497, 14, "code", MINT, "center", 354)
        for i, name in enumerate(LAYUPS):
            x = 65 + 122 * i
            selected = self.layup == i
            s.box(x, 517, 116, 35, BRASS if selected else WHITE)
            s.t(name.upper(), x + 58, 535, 15, "code", INK, "center", 107)
            if not self.pending:
                s.add(f"materials:skin-{i}", x, 517, 116, 35, "")

    def _bench(self, s, sample):
        tested = self.next_step == "build"
        s.box(453, 236, 382, 328, WHITE)
        s.t("COUPON TEST", 472, 261, 17, "code", TEAL, spacing=1)
        s.t("CERTIFIED" if tested else "FORECAST", 815, 261, 15, "code", TEAL if tested else DIM, "right")
        s.line(284, 472, 815)
        if tested and not self.pending:
            label = "SAMPLE DATA" if self.trace else "BEND TEST"
            s.add("materials:trace", 472, 515, 343, 36, f"T    {label}")
            if self.trace:
                self._trace(s, sample)
                return
        mod = sample.effect()
        rows = (
            ("Shell mass", f"{sample.mass} kg", f"{mod.kg:+} kg"),
            ("Rigidity", f"{sample.stiffness}%", f"{mod.grip / 10:+.1f}% grip"),
            ("Impact load", f"{sample.transfer}%", f"{sample.transfer - 100:+}%"),
        )
        for i, (label, value, delta) in enumerate(rows):
            y = 311 + 42 * i
            good = (mod.kg <= 0, mod.grip >= 0, sample.transfer <= 100)[i]
            s.t(label, 472, y, 19, "strong")
            s.t(value, 685, y, 17, "code", INK, "right")
            s.t(delta, 815, y, 16, "code", TEAL if good else RED, "right")
        s.t("vs standard tub   /   Lower load is better", 472, 427, 14, "code", DIM, width=343)
        s.line(449, 472, 815)
        for i, (label, value) in enumerate((
            ("Build quality", f"{sample.quality}%"),
            ("Service interval", f"~{round(sample.life * 0.7)} km"),
            ("One repair", f"£{sample.spec.repair}k"),
        )):
            if i == 2 and tested and not self.pending:
                break
            y = 468 + i * 28
            s.t(label, 472, y, 17, "strong")
            s.t(value, 815, y, 17, "code", TEAL, "right")

    def _trace(self, s, sample):
        s.t("LOAD   kN", 472, 305, 14, "code", DIM)
        s.t(f"Peak   {sample.peak_load:.2f} kN", 815, 305, 16, "strong", TEAL, "right")
        for i in range(5):
            y = 444 - 30 * i
            s.t(str(i), 481, y, 14, "code", DIM, "center")
            s.line(y, 503, 807)
            x = 503 + 76 * i
            s.box(x, 324, 1, 120, LINE)
            s.t(str(i * 2), x, 460, 14, "code", DIM, "center")
        if s.dst is not None:
            for item, col in ((Sample(0, 1, 60), DIM), (sample, TEAL)):
                points = [(503 + i, 444 - round(30 * item.bend_load(i / 38))) for i in range(305)]
                pg.draw.lines(s.dst, col, False, points, 3)
                pg.draw.circle(s.dst, col, min(points, key=lambda p: p[1]), 5)
        s.t("DEFLECTION   mm", 815, 490, 14, "code", DIM, "right")
        s.box(472, 486, 15, 5, TEAL)
        s.t("Sample", 493, 490, 14, "code", TEAL)
        s.box(563, 486, 15, 5, DIM)
        s.t("Alloy", 586, 490, 14, "code", DIM)

    def _cars(self, s):
        s.t("FITTED TUBS", 848, 259, 17, "code", TEAL, spacing=1)
        s.t("7 / 8   SELECT", 1221, 259, 15, "code", DIM, "right")
        for seat, tub in enumerate(self.lab.fitted):
            y = 283 + seat * 124
            active = seat == self.seat
            col, sub = (WHITE, MINT) if active else (INK, DIM)
            s.box(847, y, 374, 114, TEAL if active else WHITE)
            s.t(f"0{7 + seat}", 863, y + 34, 36, "title", col)
            name = self.lab.samples[tub.recipe].name if tub else "Standard chassis"
            s.t(name, 927, y + 24, 20, "strong", col, width=277)
            mass = self.c.design_for(seat).kg
            desc = f"{mass} kg dry   /   " + (f"{tub.km} km" if tub else "Works issue")
            s.t(desc, 927, y + 53, 15, "code", sub, width=274)
            if tub:
                s.box(863, y + 84, 186, 7, DARK if active else LINE)
                bar = BRASS if active else TEAL
                s.box(863, y + 84, round(186 * tub.condition / 1000), 7, RED if tub.condition < 500 else bar)
                s.t(f"{tub.condition / 10:.1f}% life", 1204, y + 87, 15, "code", col, "right")
            else:
                s.t("64 kg shell   /   No service needed", 863, y + 87, 15, "code", sub, width=341)
            if not self.pending:
                s.add(f"materials:car-{seat}", 847, y, 374, 114, "")
        tub = self.lab.fitted[self.seat]
        if not self.pending and not self.issue("repair"):
            fee = self.lab.samples[tub.recipe].spec.repair
            s.add("materials:repair", 847, 527, 374, 37, f"K   REPAIR 0{7 + self.seat}    £{fee}k")
        else:
            note = "Repair used" if tub and tub.repaired else "Tubs retire below 30% life."
            s.t(note, 1034, 545, 15, "code", DIM, "center")

    def _ticket(self, s, sample):
        c, order = self.c, self.lab.order
        action = self.pending or self.next_step
        issue = self.issue(action)
        seat = self.seat
        if action == "repair":
            sample = self.lab.samples[self.lab.fitted[seat].recipe]
            title = f"REPAIR   /   0{7 + seat}    £{sample.spec.repair}k"
            info = f"{sample.name}   /   Restore full strength now. One repair per tub."
            button = "CONFIRM REPAIR"
        elif unlock(c, self.material):
            title = "PREVIEW"
            info = f"{sample.name}   /   £{sample.cost}k per tub"
            button = ""
        elif order:
            title = f"BUILDING   /   0{7 + order.seat}"
            info = f"{self.lab.samples[order.recipe].name}   /   Due R{c.due_round(TUB):02}"
            button = f"TEST SAMPLE   £{sample.spec.fee}k"
        else:
            title = f"NEW TUB   /   0{7 + seat}    £{sample.cost}k"
            eta = len(c.season.records) + 1 + c.project_rounds(TUB, sample.rounds)
            due = "Winter build" if c.winter else f"Fit R{eta:02}"
            if self.pending:
                due = "Fit now" if c.winter else due
                info = f"{sample.name}   /   {due}. Replaces the fitted tub."
            else:
                info = f"{due}   /   Chassis + Reliability   /   One car per order"
            button = (f"TEST SAMPLE   £{sample.spec.fee}k" if action == "test"
                      else "CONFIRM BUILD" if self.pending else "REVIEW BUILD")
        s.box(51, 577, 1170, 78, DARK)
        s.t(title, 70, 616, 23, "strong", BRASS, width=304)
        s.t(info, 393, 602, 18, "strong", WHITE, width=802)
        sub = "Esc cancels without charge." if self.pending else "Test once per construction each season. Quality may vary by 6 points."
        if action == "build" and not self.pending:
            sub = "This sample is cleared for either car."
        s.t(issue or sub, 393, 633, 16, "code", BRASS if issue else MINT, width=804)
        if not issue:
            s.act("materials:confirm" if self.pending else "materials:" + action, button)
        if not self.pending:
            s.hint("1–4  Material    ← →  Build    7 / 8  Car    F  Factory")
