"""Drive the ordinary qualifying and race simulations without camera or sound."""

from time import perf_counter

from . import politics, psychology, race_save
from .allocation import Allocation
from .driver_learning import circuit_key
from .engine_pool import EnginePool
from .grand_prix import GrandPrix
from .paddock import handover
from .practice import Practice
from .race_learning import results
from .timed_checkpoint import fingerprint
from .timed_runs import TimedRun


class Delegation:
    """One round at a time. Only a completed classification can be banked."""

    def __init__(self, career, assets, *, team_engine=None):
        if not career.can_simulate:
            raise ValueError("Choose an unstarted race to delegate.")
        self.season = s = career.season
        # Use the same locked entry for both sessions, independent of Sound Lab.
        self.options = s.race_options()
        self.options["personnel_setup"] = s.staff.crew().record()
        self.options["mind_setup"] = psychology.for_round(s)
        if "era" not in self.options:
            self.options["team_engine"] = team_engine
        self.track = s.calendar[len(s.records)]
        self.saved = career.world.interruption if career.world else None
        self.replaying = bool(self.saved)
        track = s.circuit(assets)
        self.course = circuit_key(track) if career.world else None
        self.practice = Practice(track)
        self.practice.start()
        self.qualifying = self.gp = None

    @property
    def marker(self):
        if not self.qualifying or self.replaying:
            return None
        if self.gp:
            return "race", self.gp.lap, self.gp.steps // 3600
        return "qualifying", self.qualifying.pack.ticks // 3600

    def checkpoint(self, multiple):
        """Capture the report and race independently. Qualifying has no human inputs."""
        if self.marker is None:
            return dict(self.saved, multiple=multiple) if self.saved else None
        q = self.qualifying
        state = {"seed": q.seed, "circuit": self.course, "multiple": multiple}
        if self.gp is None:
            state.update(kind="qualifying", ticks=q.pack.ticks, fingerprint=fingerprint(q))
        else:
            state.update(kind="race", grid={
                "times": q.times, "status": q.status, "reasons": q.reasons,
                "pool": q.engines.to_dict(), "stock": q.allocation.to_dict(),
                "mind": [list(row) for row in self.options["mind_setup"]],
            }, race=race_save.snapshot(self.gp))
        return state

    def _qualify(self):
        s = self.season
        self.qualifying = q = TimedRun(
            self.practice, s.round_seed(), qualifying=True, reliability=s.reliability,
            engines=s.engine_allocation(), delegate=True, **self.options
        )
        if self.saved:
            handover.check_course(self.saved, q.track, q.seed)
            if self.saved["kind"] == "race":
                report = self.saved["grid"]
                q.restore_grid(report)
                q.engines = EnginePool.from_dict(report["pool"])
                q.allocation = Allocation.from_dict(report["stock"])
                q._banked = True
                self.options["mind_setup"] = psychology.read_setup(report["mind"])
                self._race()
                handover.resume(self.gp, self.saved)
                self.replaying = False
            else:
                self._check_replay()

    def _check_replay(self):
        q = self.qualifying
        target = self.saved["ticks"]
        if q.done or q.pack.ticks > target:
            raise ValueError("The saved qualifying session is no longer reproducible.")
        if q.pack.ticks == target:
            if fingerprint(q) != self.saved["fingerprint"]:
                raise ValueError("Qualifying has changed since the save.")
            self.replaying = False

    def _race(self):
        s, q = self.season, self.qualifying
        self.gp = GrandPrix(
            self.practice, s.laps, s.round_seed(), weather=s.weather, reliability=s.reliability,
            order=q.order, relationship_setup=s.relationship_setup,
            politics_setup=politics.for_round(s).to_dict(), mechanics_setup=s.mechanics.record(),
            strategist_setup=s.strategist.record(), allocation=q.allocation, engines=q.engines,
            delegate=True, surface=q.surface, **self.options,
        )

    def run_slice(self, seconds=0.026):
        if not self.practice.done.is_set():
            return False
        if self.practice.error:
            raise ValueError(self.practice.error)
        if self.qualifying is None:
            try:
                self._qualify()
            except (TypeError, KeyError, AttributeError, IndexError, OverflowError) as exc:
                raise ValueError("Invalid delegated session.") from exc
            if self.saved and not self.replaying:
                return False
        until = perf_counter() + seconds
        while True:
            for _ in range(40):
                if self.gp:
                    self.gp.step()
                    if self.gp.race.done:
                        return True
                else:
                    self.qualifying.step()
                    if self.replaying:
                        self._check_replay()
                        if not self.replaying:
                            return False
                    elif self.qualifying.done:
                        self.qualifying.finish_sets()
                        if self.qualifying.training is not None:
                            self.options["training"] = results(self.qualifying)
                        self.options["mind_setup"] = psychology.between(self.qualifying)
                        self._race()
            if perf_counter() >= until:
                return False
