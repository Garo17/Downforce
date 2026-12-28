"""Single-seater dynamics with optional wings and underfloor tunnels.

Lengths in metres, velocities in m/s and angles in radians. The world follows
the PNG axes: +x to the right, +y down, clockwise positive. The origin of the
car is the centre of mass. Step the model at 120 Hz, independently of drawing.
"""

from dataclasses import astuple, dataclass
from math import atan, atan2, cos, floor, hypot, sin, tau
from typing import ClassVar

from .aerodynamics import Wing
from .boost import TurboState, torque_factor
from .brakes import DiscHeat
from .clutch import Clutch
from .combustion import solve
from .contact_data import Strike
from .driver_head import Neck
from .engine_pool import POWER as ENGINE_POWER
from .gear_setup import GearSetup, torque_curve
from .grime import CLEAN
from .ground_effect import OFF, Floor
from .pedal_inputs import PEDALS_REST, PedalInputs
from .steering import Steering
from .suspension import Suspension, SuspensionState, factory
from .tyre_1989 import Scrub, lock_amount
from .visor import CLEAR
from .wheel_data import Wheel

_STANDARD = GearSetup()
_FREE_WHEELS = (0.0,) * 4


def _limit(x, low, high):
    return min(high, max(low, x))


def _approach(value, target, step):
    return value + _limit(target - value, -step, step)


def _yaw_damping(speed):
    return 115 + 8 * abs(speed)


@dataclass(frozen=True, slots=True)
class Impact:
    """Closing speed normal to the contact patch and location on this car."""

    speed: float
    end: str
    side: str


class Car:
    MASS = 600.0
    POWER = 440 * 745.7  # mechanical hp to W
    TYRE_GRIP = 1.0  # GP stints override grip, mass, inertia and power per car
    REDLINE_RPM = 10_500
    IDLE_RPM = 1_800
    SHIFT_TIME = 0.105
    FRONT = 1.42
    REAR = 1.03
    HALF_TRACK = 0.72
    CG_HEIGHT = 0.32
    YAW_INERTIA = 760.0
    # Stints start from the fitted specification throughout the weekend.
    dry_mass = MASS
    dry_inertia = YAW_INERTIA
    rated_power = POWER
    chassis_grip = corner_factor = wear_factor = 1.0
    build_drive = build_grip = build_braking = 1.0
    build_stress = None
    impact_transfer = 1.0
    flex = None
    supplier_wear = 1.0
    base_supplier_wear = tune_heat = 1.0
    engine_tune = None
    engine_trim = (0, 0)
    fuel_map = 1
    combustion = None
    ignition = None
    delivery = None
    electrical = None
    hydraulics = None
    ignition_count = 0
    steering_rate_scale = 1.0
    tread_grip = (1.0, 1.0, 1.0, 1.0)
    pickup = (0.0, 0.0, 0.0, 0.0)
    tyre_drag = (0.0, 0.0, 0.0, 0.0)
    spots = (0.0, 0.0, 0.0, 0.0)
    wing = Wing()
    floor = None
    floor_reading = OFF
    suspension = None
    brakes = None
    thermal = None
    lube = None
    internals = None
    engine_unit = None
    engine_mode = 1
    engine_spec = None
    estimated_coolant = None
    turbo = None
    boost_limit = cooling_limit = 1.0
    gear_setup = None
    factory_paddles = False
    lever_shift = None
    _paddle_shifts = (None, None)
    _pedal_inputs = None
    gear_wear = diff_scrub = 0.0
    # Road speed in m/s at 10,500 rpm. Reverse, neutral and five forward gears.
    REDLINE_SPEED: ClassVar[dict[int, float]] = {
        -1: 12.0,
        0: 0.0,
        1: 29.0,
        2: 41.0,
        3: 54.0,
        4: 67.0,
        5: 82.0,
    }

    def __init__(self, x, y, heading):
        self.x, self.y, self.heading = float(x), float(y), float(heading)
        self.vx = self.vy = self.yaw_rate = 0.0
        self.pitch = self.roll = 0.0
        self.road_height = 0.0
        self.steering = self._steer_input = 0.0
        self.rack = Steering()
        self.physio = None
        self.mind = None
        self.rpm = float(self.IDLE_RPM)
        self.gear = 1
        # Chassis with their own historical transmissions keep their rules.
        self.gear_failures = self.REDLINE_SPEED is Car.REDLINE_SPEED
        self.clutch = Clutch() if self.gear_failures else None
        self.wheel_spin = 0.0
        self.wheel_spin_offsets = ()
        self._wheel_lock = ()
        self.disc_heat = DiscHeat() if getattr(self.wing, "year", None) == 1989 else None
        self.grime = CLEAN
        self.tyre_scrub = None
        self.visor = CLEAR
        self.slip = self._spin = self._shift_time = 0.0
        self._long_g = self._lat_g = 0.0
        self.neck = Neck()
        self.contact = False
        self.contact_gesture_at = float("-inf")
        self.impact: Impact | None = None
        self._impact_axle = "rear"
        self.loose_wheel = self.wheel_loss = None
        self.strikes = ()
        # These multipliers survive tyre and fuel updates. Stints can still
        # change nominal power and grip without overwriting a mechanical loss.
        self.drive_factor = self.brake_factor = 1.0
        self.front_grip = self.rear_grip = self.surface_factor = 1.0
        self.front_wing_factor = self.rear_wing_factor = 1.0
        self.puncture: str | None = None
        self._contacts = []
        self._bumps = [(0.0, 0.0)] * 4

    def fit_floor(self, floor):
        if floor is not None and type(floor) is not Floor:
            raise ValueError("Supply a floor specification or None.")
        if self.suspension:
            self.suspension.setup.check(floor)
        self.floor = floor
        if self.flex:
            self.flex.stock = SuspensionState(factory(floor))
        self.floor_reading = self.floor_at(self.speed, None) if self.suspension else (
            floor.sample(self.speed) if floor else OFF
        )

    def fit_suspension(self, setup):
        if setup is not None:
            if type(setup) is not Suspension:
                raise ValueError("Supply an adjustable suspension or None.")
            setup.check(self.floor)
            self.suspension = SuspensionState(setup)
            self.pitch, self.roll = self.suspension.pitch, self.suspension.roll
        elif self.suspension:
            self.suspension = None
            self.pitch = self.roll = 0.0
        else:
            return
        self.floor_reading = self.floor_at(self.speed, None)

    @property
    def front_angles(self):
        if self.rack is None or not self.rack.tick:
            return self.steering, self.steering
        return self.rack.front_angles

    @property
    def alignment(self):
        """Road-relative FL, FR, RL, RR angles, including the steering rack."""
        rig = self.suspension
        if rig is None or rig.setup.geometry is None:
            return None
        return rig.setup.geometry.sample(self.steering, rig.roll, rig.travel_mm, self.front_angles, twist=rig.twist)

    def floor_at(self, speed, track):
        """Instantaneous tunnel forces at actual or anticipated forward speed.

        Use the sprung part of pitch and roll from the load transfer model
        below. Following a constant slope or bank does not break the seal.
        Sample under the two pod edges independently of wheel audio history.
        """
        if self.floor is None or not self.floor.active:
            return OFF
        c, s = cos(self.heading), sin(self.heading)
        lateral = self.vy * c - self.vx * s
        bump = 0.0
        bump_at = getattr(track, "bump_at", None)
        if bump_at:
            x, y = -self.HALF_TRACK * s, self.HALF_TRACK * c
            bump = max(abs(bump_at(self.x + x, self.y + y)), abs(bump_at(self.x - x, self.y - y)))
        platform = self.suspension or (self.flex.stock if self.flex else None)
        if platform:
            return platform.floor_at(
                self.floor, speed, bump / 0.05, lateral / max(3.0, 0.35 * speed), self.flex
            )
        return self.floor.sample(
            speed, 0.031 * self._long_g, 0.046 * self._lat_g,
            bump / 0.05, lateral / max(3.0, 0.35 * speed),
        )

    def fit_engine(self, engine):
        """Keep the chassis and its base power. A fresh turbo starts cold."""
        self.engine_spec = engine
        self.lever_shift = None
        self._paddle_shifts = (None, None)
        self._reset_pedal_inputs()
        self.supplier_wear = 1.0
        self.base_supplier_wear = self.tune_heat = 1.0
        self.engine_tune = None
        self.engine_trim = (0, 0)
        self.fuel_map = 1
        self.combustion = None
        self.ignition = None
        self.delivery = None
        self.ignition_count = getattr(engine, "cylinders", 0)
        self.turbo = TurboState(engine.turbo) if engine and engine.turbo else None
        self.boost_limit = self.cooling_limit = 1.0

    def fit_gears(self, setup: GearSetup | None):
        """Change the forward ratios and shift cut without repairing wear."""
        if setup is None:
            if self.gear_setup is None:
                return
            self.REDLINE_SPEED, self.SHIFT_TIME = self._stock_gears
            del self._stock_gears
        else:
            if type(setup) is not GearSetup:
                raise ValueError("Supply a gearbox setup or None.")
            if self.gear_setup is None:
                # Some chassis have their own factory speeds and shift cut.
                self._stock_gears = self.REDLINE_SPEED, self.SHIFT_TIME
            self.REDLINE_SPEED = {-1: self.REDLINE_SPEED[-1], 0: 0.0}
            self.REDLINE_SPEED.update(enumerate(setup.speeds, 1))
            self.SHIFT_TIME = 0.055 if setup.paddles else Car.SHIFT_TIME
        self.gear_setup = setup
        self.lever_shift = None
        self._paddle_shifts = (None, None)
        self._reset_pedal_inputs()
        if self.clutch:
            clutch = self.clutch
            clutch.mode, clutch.bite = (setup or _STANDARD).mode, (setup or _STANDARD).bite
            if clutch.retry not in self.REDLINE_SPEED:
                clutch.retry = 0
            if clutch.lost not in self.REDLINE_SPEED:
                clutch.lost = 0
        self.gear = min(self.gear, max(self.REDLINE_SPEED))
        self._shift_time = min(self._shift_time, self.SHIFT_TIME)
        self.diff_scrub = 0.0

    def _reset_pedal_inputs(self):
        from .gear_lever import manual_1989, paddle_1989

        manual = manual_1989(self)
        self._pedal_inputs = PedalInputs(manual) if manual or paddle_1989(self) else None

    @property
    def pedal_pose(self):
        motion = self._pedal_inputs
        return motion.pose if motion is not None else (PEDALS_REST, 0.0)

    def advance_pedals(self, dt, throttle, brake, *, clutch):
        """Animate explicit pedal commands while the vehicle physics is held."""
        motion = self._pedal_inputs
        if motion is not None:
            motion.advance(dt, throttle, brake, clutch)

    @property
    def turbo_reading(self):
        return self.turbo.snapshot() if self.turbo else None

    @property
    def boost_factor(self):
        """Multiplier on available crank torque before clutch and tyre limits."""
        return torque_factor(self.turbo.boost) if self.turbo else 1.0

    def _compressor(self, dt, throttle):
        # A closed throttle, gear change or loss of fuel cuts turbine drive.
        # The rotor can coast and the plenum bleeds down between gears.
        if self._shift_time or self.POWER <= 0 or self.gear <= 0:
            throttle = 0.0
        # Part pedal opens a butterfly into a curved flow area. Keep this
        # compressor demand separate from the driver's actual torque request.
        if self.delivery:
            throttle *= self.delivery.power
        flow = throttle * (2 - throttle)
        self.turbo.step(
            dt, self.rpm / self.REDLINE_RPM, flow,
            damage=1 - self.drive_factor, limit=min(self.boost_limit, self.cooling_limit),
        )

    @property
    def wheels(self):
        """FL, FR, RL, RR. Only build snapshots at the mixer's sample rate."""
        return tuple(Wheel(*row) for row in self._contacts)

    @wheels.setter
    def wheels(self, values):
        """Supply the test stand's synthetic contacts without moving the car."""
        self._contacts = [astuple(wheel) for wheel in values]

    @property
    def strikes(self):
        """Unheard contacts since the last mixer submission, outside save state."""
        return tuple(hit for _, hit in self._strikes)

    @strikes.setter
    def strikes(self, values):
        self._strike_time = 0.0
        self._strikes = [(0.0, hit) for hit in values[-8:]]

    def record_strike(self, hit):
        """Keep one wall hit per side per tick and refresh a continuous scrape."""
        log = self._strikes
        if log and hit.kind != "debris":
            when, old = log[-1]
            if hit.kind == old.kind and hit.side == old.side:
                if when == self._strike_time and hit.kind == "wall":
                    if (old.speed, old.slide) >= (hit.speed, hit.slide):
                        return
                    log.pop()
                elif max(old.speed, hit.speed) < 1 and self._strike_time - when < 0.04:
                    log.pop()
        log.append((self._strike_time, hit))
        if len(log) > 8:
            # Preserve a hard strike through a long fast-forward frame.
            weakest = min(range(len(log)), key=lambda i: log[i][1].speed)
            log.pop(weakest)

    def record_impact(self, closing, rx, ry, kind="wall", slide=0.0):
        """Damage uses the hardest blow. Audio also hears glancing contact."""
        if closing < 0 or (not closing and not slide):
            return
        c, s = cos(self.heading), sin(self.heading)
        forward = rx * c + ry * s
        lateral = ry * c - rx * s
        # Split at the inner edges of the two axle regions.
        end = "front" if forward > 0.9 else "rear" if forward < -0.65 else "side"
        side = "left" if lateral < -1e-8 else "right"
        if closing > 0 and (not self.impact or closing > self.impact.speed):
            self.impact = Impact(closing, end, side)
            self._impact_axle = "front" if forward >= 0 else "rear"
        if closing > 0.02 or abs(slide) > 0.1:
            patch = "centre" if abs(lateral) < 0.08 else side
            self.record_strike(Strike(kind, closing, abs(slide), end, patch))

    @property
    def speed(self):
        """Signed forward velocity. Sliding sideways does not drive the gearbox."""
        return self.vx * cos(self.heading) + self.vy * sin(self.heading)

    def clear_of_barriers(self, track):
        walls = _barriers(track, self.x, self.y, 2.6, self.road_height)
        return _wall_overlap(self.x, self.y, self.heading, walls) is None

    def secure_after_crash(self):
        """Cut the ignition and leave the car stationary for the rescue crew."""
        self.rpm = self.vx = self.vy = self.yaw_rate = 0.0
        self._contacts.clear()

    def shift(self, delta):
        """Change one gear per keypress. Q through neutral into reverse, E up."""
        clutch = self.clutch
        if not delta or (clutch and (clutch.retry or clutch.failure)):
            return
        direction = 1 if delta > 0 else -1
        target = self.gear + direction
        if clutch and clutch.lost and target == clutch.lost:
            target += direction
        if target not in self.REDLINE_SPEED:
            return
        if target:
            speed = self.speed * (1 if target > 0 else -1)
            if speed < -1.5 or speed > self.REDLINE_SPEED[target] * 1.10:
                return
        old = self.gear
        if clutch:
            clutch.select(self, target)
        else:
            self.gear = target
            self._shift_time = self.SHIFT_TIME
        from .gear_lever import LeverShift, PaddleShift, manual_1989, paddle_1989

        if self.gear != old and manual_1989(self):
            self.lever_shift = LeverShift(old, self.gear, self.lever_shift)
        elif self.gear == target and not (clutch and clutch.failure) and paddle_1989(self):
            left, right = self._paddle_shifts
            self._paddle_shifts = (
                PaddleShift(left) if direction < 0 else left,
                PaddleShift(right) if direction > 0 else right,
            )
        self._spin = 0.0

    def _drive(self, dt, u, throttle, start_rpm=0.0):
        """V12 torque curve, clutch take-up, manual gearbox and engine braking."""
        self._shift_time = max(0.0, self._shift_time - dt)
        self.combustion = None
        clutch = self.clutch
        if clutch:
            clutch.advance(self, dt, u, throttle)
        if self.lever_shift and not self.lever_shift.advance(dt, self.gear, self._shift_time):
            self.lever_shift = None
        if any(self._paddle_shifts):
            left, right = self._paddle_shifts
            self._paddle_shifts = (
                left if left and left.advance(dt) else None,
                right if right and right.advance(dt) else None,
            )
        if clutch and (clutch.stalled or clutch.failure):
            self.rpm = 0.0
            if self.turbo:
                self._compressor(dt, 0)
            return 0.0
        ceiling = self.lube.rpm_limit if self.lube else 1.0
        if not self.gear:
            free_rev = self.IDLE_RPM + throttle * (ceiling * self.REDLINE_RPM - self.IDLE_RPM)
            self.rpm = _approach(self.rpm, free_rev, 17_000 * dt)
            if self.turbo:
                self._compressor(dt, 0)
            return 0.0

        direction = 1 if self.gear > 0 else -1
        top = self.REDLINE_SPEED[self.gear]
        ratio = max(u * direction, 0.0) / top
        if clutch and self._shift_time:
            # Blip on the way down, lift on the way up. A rushed shift
            # leaves a larger speed difference for the plates to absorb.
            matched = max(self.IDLE_RPM, ratio * self.REDLINE_RPM)
            rate = (28 + 20 * clutch.skill) * (1 - 0.5 * clutch.sync)
            self.rpm += (matched - self.rpm) * min(1.0, rate * dt)
            if self.turbo:
                self._compressor(dt, 0)
            return 0.0
        if clutch:
            rev = clutch.engage(self, dt, ratio, start_rpm)
            if clutch.stalled:
                self.rpm = 0.0
                if self.turbo:
                    self._compressor(dt, 0)
                return 0.0
        else:
            rev = max(ratio, (self.IDLE_RPM + 1_200 * throttle) / self.REDLINE_RPM)
        rev += self._spin * 0.17 * max(0, 1 - rev)
        self.rpm += (rev * self.REDLINE_RPM - self.rpm) * min(1.0, 23 * dt)
        # The limiter cuts engine torque, never RPM imposed by the wheels.
        limiter = _limit((ceiling - ratio) * 60.0, 0.0, 1.0)
        if self.turbo:
            self._compressor(dt, throttle * limiter)
        if self._shift_time:
            return 0.0
        # Torque peaks before the redline. POWER is measured at the crank.
        torque = torque_curve(rev)
        if self.engine_tune is not None:
            tune = self.engine_tune
            torque *= tune.torque(rev)
            mixture = tune.mixture + self.engine_trim[0]
            ignition = tune.ignition + self.engine_trim[1]
            if mixture or ignition:
                self.combustion = solve(
                    rev * self.REDLINE_RPM, self.REDLINE_RPM, throttle * limiter,
                    self.turbo.boost if self.turbo else 0, self.thermal.coolant if self.thermal else 90,
                    self.fuel_map, mixture, ignition, tune.compression,
                )
                torque *= self.combustion.power
        efficiency = 0.92
        force = self.POWER * efficiency * torque / top
        if self.thermal is not None:
            force *= self.thermal.power
        if self.lube:
            force *= self.lube.power
        if self.internals:
            force *= self.internals.power * ENGINE_POWER[self.engine_mode]
        if self.ignition:
            force *= self.ignition.power
        if self.delivery:
            force *= self.delivery.power
        if self.electrical:
            # Rated crank output already includes the standard accessory load.
            # Charge recovery absorbs more power. Saving trims rev demand.
            force *= self.electrical.drive_factor(self.POWER)
        if direction < 0:
            force *= 0.30
        else:
            if self.turbo:
                force *= self.boost_factor
            # The limiter cuts fuel but cannot stop the wheels driving
            # the shaft past redline on a descent or after a downshift.
            if self.gear_failures and ratio > 1:
                self.gear_wear = min(1.0, self.gear_wear + dt * 0.55 * (ratio - 1))
            if self.gear_wear:
                force *= 1 - 0.12 * self.gear_wear
        overrun = 39_000 / top * ratio * (1.0 - throttle)
        force = direction * (throttle * force * limiter - overrun)
        return clutch.work(self, dt, force, rev) if clutch else force

    def _differential(self, drive, speed, left, right):
        """Split axle thrust in newtons using the two rear grip limits."""
        setup = self.gear_setup
        half = 0.5 * drive
        ramp = setup.power if drive > 0 else setup.coast
        stock = _STANDARD.power if drive > 0 else _STANDARD.coast
        # The ramp sets the maximum torque difference as a share of axle
        # torque. The stock split and yaw damping already include the
        # factory calibration. Apply only the change in plate capacity.
        change = abs(half) * (ramp - stock) * 0.01 + (setup.preload - _STANDARD.preload) / 0.33
        weak = min(left, right)
        thrust_l = thrust_r = half
        if half > weak and left != right:
            # Opening the diff loses thrust to spin at the unloaded tyre.
            # Tightening it redistributes demand up to the split that would
            # give both tyres equal fractional slip at full lock.
            imbalance = min(half - weak, half * abs(left - right) / (left + right))
            if change < 0:
                base = half * stock * 0.01 + _STANDARD.preload / 0.33
                transfer = imbalance * (change / base)
            else:
                transfer = min(imbalance, change)
                change -= transfer
            low, high = half - transfer, half + transfer
            thrust_l, thrust_r = (low, high) if left < right else (high, low)

        # Spare locking torque resists the outside wheel rolling faster.
        # Equal and opposite forces oppose yaw, with work lost at the tyres.
        difference = 2 * self.HALF_TRACK * self.yaw_rate
        slip = _limit(10 * difference / max(4.0, abs(speed)), -1.0, 1.0)
        bind = slip * change * weak / (abs(change) + weak)
        if change < 0:
            # An open diff can release part of the standard yaw damping
            # without turning it into a source of rotational energy.
            rolling = _limit(1 - half / weak, 0, 1)
            bound = rolling * abs(self.yaw_rate) * _yaw_damping(speed) / (4 * self.HALF_TRACK)
            bind = _limit(bind, -bound, bound)
        self.diff_scrub = _limit(bind * difference / 1100, 0.0, 1.0)
        return thrust_l - bind, thrust_r + bind

    def _advance_lock_spin(self, dt, spin_step):
        # Subtract the lost rotation from the visual phase only. The tyre
        # solver still uses the reference phase for flat-spot vibration.
        standalone = self.brakes is None
        # A fully locked wheel takes about 0.13 seconds to spin back up.
        recovery = dt * 7.5
        previous_lock = self._wheel_lock or _FREE_WHEELS
        lock = tuple(
            max(lock_amount(contact, standalone), previous - recovery)
            for contact, previous in zip(self._contacts, previous_lock, strict=True)
        )
        self._wheel_lock = lock if any(lock) else ()
        if self._wheel_lock:
            offsets = self.wheel_spin_offsets or _FREE_WHEELS
            self.wheel_spin_offsets = tuple(
                (offset - spin_step * loss) % tau
                for offset, loss in zip(offsets, lock, strict=True)
            )

    def step(self, dt, throttle, brake, steer, track, *, run=None, start_rpm=0.0, start_grip=1.0):
        """Advance one fixed simulation step with pedals 0..1 and steer -1..1."""
        self.impact = None
        if dt <= 0.0:
            return
        if self._strikes:
            # Muted and headless sessions do not drain the mixer's mailbox.
            self._strike_time += dt
            while self._strikes and self._strike_time - self._strikes[0][0] > 0.4:
                self._strikes.pop(0)
        throttle, brake_demand = _limit(throttle, 0, 1), _limit(brake, 0, 1)
        missing = self.wheel_loss.corner if self.wheel_loss else None
        if missing:
            throttle, brake_demand = 0, max(brake_demand, 0.48)
        brake = brake_demand * self.brake_factor
        c, s = cos(self.heading), sin(self.heading)
        u = self.vx * c + self.vy * s
        v = self.vy * c - self.vx * s
        # Caster adds aligning torque at speed. Geometry stores hundredths of a degree.
        geometry = self.suspension.setup.geometry if self.suspension else None
        caster = 0.01 * geometry.caster if geometry else 0.0
        rate = 3.1 if steer * self._steer_input >= 0 and steer else 5.0
        if not steer:
            rate += caster * 0.15 * _limit(u / 20, 0, 1)
        wheelbase = self.FRONT + self.REAR
        lock = min(0.50, 0.052 + atan(wheelbase * 17.0 / (u * u + 50.0)))
        command = _limit(steer, -1, 1)
        if self.rack is None:
            # Keep the reference lap used by saved weather forecasts reproducible.
            self._steer_input = _approach(self._steer_input, command, rate * dt)
            self.steering = self._steer_input * lock
            fronts = self.steering, self.steering
        else:
            fronts = self.rack.advance(self, dt, u, command, lock, rate * self.steering_rate_scale, caster)
        cs, sn = cos(self.steering), sin(self.steering)
        drive = self._drive(dt, u, throttle, start_rpm) * self.drive_factor * self.build_drive
        brake *= self.build_braking
        motion = self._pedal_inputs
        if motion is not None:
            motion.advance(dt, throttle, brake_demand, motion.clutch_demand(self, dt, throttle))
        if self.estimated_coolant is not None:
            # Instrument only, for sessions without Grand Prix thermal simulation.
            # At sustained full load the engine heats faster than at idle.
            load = throttle * min(1.0, self.rpm / self.REDLINE_RPM)
            target = 88 + 38 * load - 12 * min(1.0, abs(u) / 60)
            self.estimated_coolant += (target - self.estimated_coolant) * dt / 45
        mass_g = self.MASS * 9.81
        # Brake effort drops to a static hold at zero speed. Braking alone
        # must not cause the car to oscillate between forward and reverse.
        # The brake hardware produces a fixed force at a given pedal input.
        # Carrying a heavier fuel load does not increase available brake torque.
        brakes = self.brakes
        power = [0.0] * 4 if brakes or self.disc_heat else None
        if brakes:
            # Limit pedal travel, then convert to line pressure in 100 bar
            # units. The static hold limit below applies even above 100 bar.
            brake = min(1.0, brake * brakes.compensation) * brakes.pressure_scale
        if self.hydraulics:
            self.hydraulics.pedal = brake
        decel = min(brake * 16.2 * (Car.MASS / self.MASS), abs(u) / dt + abs(drive) / self.MASS)
        braking = decel * self.MASS * (1 if u >= 0 else -1)

        # Quasi-static load transfer from the previous step's accelerations.
        front = _limit((self.REAR - self.CG_HEIGHT * self._long_g) / wheelbase, 0.22, 0.67)
        left = _limit(0.5 + self.CG_HEIGHT * self._lat_g / (2 * self.HALF_TRACK), 0.15, 0.85)
        grip_at = getattr(track, "grip_at", None)
        height_at = getattr(track, "height_at", None)
        bump_at = getattr(track, "bump_at", None)
        layered = bool(getattr(track, "decks", ()))
        contacts = []
        fx = fy = yaw = skid = spin = grade = bank = bump_step = 0.0
        wing = self.wing if self.wing.fitted else None
        tunnels = self.floor and self.floor.active
        if tunnels:
            # Diagnostic only. Re-evaluate before every use, including on resume.
            self.floor_reading = self.floor_at(u, track)
        # A manufactured shell needs reacting springs even on the standard setup.
        flex = self.flex
        platform = self.suspension or (flex.stock if flex else None)
        if platform:
            bumps = (
                tuple(
                    bump_at(self.x + x * c - y * s, self.y + x * s + y * c)
                    for x in (self.FRONT, -self.REAR)
                    for y in (-self.HALF_TRACK, self.HALF_TRACK)
                )
                if bump_at else (0.0,) * 4
            )
            loads = platform.step(
                dt, self.MASS, self._long_g, self._lat_g, u, bumps, wing,
                self.floor_reading.load, self.floor, flex,
            )
        alignment = self.alignment if platform else None
        for is_front in (True, False):
            if is_front:
                x, axle_load, ca, sa = self.FRONT, front, cs, sn
                wheel_brake = (brakes.front_share if brakes else 0.30) * braking
                axle_grip = self.front_grip
                left_wheel, right_wheel = "FL", "FR"
            else:
                x, axle_load, ca, sa = -self.REAR, 1 - front, 1.0, 0.0
                wheel_brake = (brakes.rear_share if brakes else 0.20) * braking
                axle_grip = self.rear_grip * start_grip
                left_wheel, right_wheel = "RL", "RR"
            normal = mass_g * axle_load
            if tunnels:
                # Centre of pressure at the mass centre. Braking transfers
                # weight, but it does not shift this load towards the nose.
                normal += self.floor_reading.load * (self.REAR if is_front else self.FRONT) / wheelbase
            if wing and u > 0:
                # Aerodynamic pressure increases wheel load without increasing
                # inertia. Each axle can run at a different angle or fully bare.
                normal += (wing.front_force(u) * self.front_wing_factor if is_front
                           else wing.rear_force(u) * self.rear_wing_factor)
            # Resolve the two patch limits before allocating shaft torque.
            patches = []
            for is_left in (True, False):
                y = -self.HALF_TRACK if is_left else self.HALF_TRACK
                wx = self.x + x * c - y * s
                wy = self.y + x * s + y * c
                if layered:
                    surface = track.surface_at(wx, wy, self.road_height)
                    h = track.driving_height(wx, wy, self.road_height)
                else:
                    surface = track.surface_at(wx, wy)
                    h = height_at(wx, wy) if height_at else 0.0
                road = surface == 1
                # Wider rear tyres carry a little more cornering load.
                mu = (1.285 if is_front else 1.37) * self.TYRE_GRIP if road else 0.60
                if grip_at:
                    mu *= grip_at(wx, wy)
                mu *= axle_grip * self.surface_factor * self.build_grip
                corner = left_wheel if is_left else right_wheel
                flat = self.puncture == corner
                if flat:
                    # A rear flat leaves both propulsion and lateral load on
                    # the other driven wheel. Avoid a snap spin at crawl pace.
                    mu *= 0.50 if is_front else 0.75
                grade += h if is_front else -h
                bank += -h if is_left else h
                index = len(contacts) + len(patches)
                if road:
                    mu *= self.tread_grip[index]
                    if run is not None:
                        mu *= run.surface.grip_at(wx, wy, run.weather, self.pickup[index])
                if platform:
                    load, bump = loads[index], bumps[index]
                    # Load-sensitive tyres give up grip as lateral transfer
                    # concentrates an axle's normal force on its outside tyre.
                    fraction = load / max(1.0, 0.5 * normal)
                    mu *= _limit(1.0 - 0.10 * (fraction - 1.0), 0.76, 1.10)
                else:
                    load = normal * (left if is_left else 1 - left)
                    bump = 0.0
                    if bump_at:
                        bump = bump_at(wx, wy)
                        load *= _limit(1 - abs(bump) * abs(u) * 0.24, 0.45, 1.0)
                if flex:
                    # Compliance at the pickup points costs contact area. Flex
                    # also redistributes the four spring loads above.
                    movement = abs(flex.state.side) + abs(flex.state.fore) * (1.0 if is_front else 0.6)
                    mu *= 1 - min(0.09, movement * 0.002 + abs(flex.state.angle) * 0.65)
                # Local contact velocity includes yaw and the steering angle.
                if alignment:
                    direction = alignment[index]
                    ca, sa = cos(direction.steer), sin(direction.steer)
                elif is_front:
                    ca, sa = cos(fronts[index]), sin(fronts[index])
                vu = u - self.yaw_rate * y
                vv = v + self.yaw_rate * x
                long_speed = vu * ca + vv * sa
                spot = self.spots[index]
                if spot and not flat:
                    # A shaved sector briefly unloads the contact patch once
                    # per revolution. Reuse the persisted rolling phase so
                    # that the vibration survives pause and race reload.
                    pulse = max(0.0, (cos(self.wheel_spin) - 0.5) * 2)
                    load *= 1 - 0.23 * spot * pulse * min(1.0, abs(long_speed) / 18)
                side_speed = vv * ca - vu * sa
                angle = atan2(side_speed, max(abs(long_speed), 4.0))
                # Combined slip: each patch shares one friction circle for
                # acceleration, braking and lateral cornering force.
                side = -angle * (8.5 if is_front else 14.0)
                if alignment:
                    patch, side = direction.tyre(is_left, long_speed, side)
                    mu *= patch
                limit = max(1.0, load * mu)
                patches.append((limit, y, ca, sa, vu, load, side, long_speed, bump, surface, flat))

            if is_front:
                thrust = (0.0, 0.0)
            elif self.gear_setup and self.gear > 0:
                thrust = self._differential(drive, u, patches[0][0], patches[1][0])
            else:
                thrust = (0.5 * drive, 0.5 * drive)
                self.diff_scrub = 0.0
            for i, (limit, y, ca, sa, vu, load, side, long_speed, bump, surface, flat) in enumerate(patches):
                index = len(contacts)
                if missing == (right_wheel if i else left_wheel):
                    contacts.append((long_speed, 0.0, 0.0, 0.0, 0.0, 0.0, surface == 0, False, 0.0))
                    # The unsupported corner scrapes along the surface as the driver stops.
                    scrape = 0.33 * load * _limit(vu, -1, 1)
                    fx -= scrape
                    yaw += y * scrape
                    continue
                effort = wheel_brake * brakes.efficiency[index] if brakes else wheel_brake
                if self.hydraulics and effort:
                    effort *= self.hydraulics.brake_factor[index // 2]
                long = (thrust[i] - effort) / limit
                # Count both edges of a narrow bump even if the wheel has
                # already cleared it when the mixer next asks for contacts.
                previous, strike = self._bumps[index]
                if bump != previous:
                    bump_step += bump - previous
                    strike += abs(bump - previous)
                    self._bumps[index] = bump, strike
                contacts.append((long_speed, load, side, long, brake, bump, surface == 0, flat, strike))
                if not is_front and throttle and abs(long) > 1.0:
                    spin = max(spin, abs(long) - 1.0)
                skid = max(skid, abs(long) - 1.0, abs(side) - 1.0)
                # Past peak tractive effort, extra torque spins the driven
                # wheel instead of adding arbitrarily large road force.
                if throttle and not brake:
                    long = _limit(long, -1.05, 1.05)
                traction = limit / max(1.0, hypot(long, side))
                if power is not None and effort:
                    # A sliding tyre dissipates part of the work at the road.
                    rolling = max(0.0, 1 - max(0.0, abs(long) - 1) * 0.8)
                    power[index] = abs(effort * long_speed) * (traction / limit) * rolling
                tx = (long * ca - side * sa) * traction
                ty = (long * sa + side * ca) * traction
                if alignment:
                    # Toe scrub already acts through the force projection.
                    # Resist rolling on a shoulder even when toe cancels thrust.
                    tx -= 0.45 * load * alignment[index].camber**2 * _limit(vu, -1, 1)
                if surface != 1:
                    tx -= load * 0.12 * _limit(vu, -1, 1)
                if flat:
                    # A collapsed sidewall drags on just this corner and
                    # produces a small yaw moment towards the failed tyre.
                    tx -= load * 0.055 * _limit(vu, -1, 1)
                elif self.tyre_drag[index]:
                    tx -= load * self.tyre_drag[index] * _limit(vu, -1, 1)
                fx += tx
                fy += ty
                yaw += x * ty - y * tx

        self._contacts = contacts
        wet = 0.0
        if brakes:
            if run is None:
                brakes.step(dt, power, abs(u), failures=False)
            else:
                weather = run.weather
                if weather.enabled:
                    rain = weather.rain_at(self.x, self.y)
                    wet = min(1.0, float(weather.water_at(self.x, self.y)) + 0.55 * rain)
                brakes.step(
                    dt, power, abs(u), run.climate.ambient, wet,
                    failures=run.brake_failures, wear=self.wear_factor,
                )
        elif self.disc_heat:
            self.disc_heat.step(dt, power, abs(u))
        grade = _limit(grade / (2 * wheelbase), -0.4, 0.4)
        bank = _limit(bank / (4 * self.HALF_TRACK), -0.4, 0.4)
        # Load transfer comes from forces at ground level. Drag and gravity
        # act through the body, so apply them after calculating the moments.
        self._spin += (min(1, spin) - self._spin) * min(1, dt * 12)
        self.slip = _limit(skid * 1.7, 0, 1)
        vintage = getattr(self.wing, "year", None) == 1989
        if vintage or getattr(self.engine_spec, "voice_1989", False):
            metres = hypot(u, v) * dt
            if metres > 0:
                self.grime = self.grime.advance(metres, contacts, self.pickup, self.slip, wet)
            if run is None:
                if self.tyre_scrub is None:
                    self.tyre_scrub = Scrub()
                self.tyre_scrub.advance(contacts, metres, dt)
            if self.visor is not None:
                self.visor = self.visor.advance(self, dt, u, metres, wet, brake_demand)
        spin_step = (u + 12 * self._spin) * dt / 0.33
        self.wheel_spin = (self.wheel_spin + spin_step) % tau
        if vintage and (brake > 0.02 or self._wheel_lock):
            self._advance_lock_spin(dt, spin_step)
        smooth = min(1, dt * 15)
        self._long_g += (fx / mass_g - self._long_g) * smooth
        self._lat_g += (fy / mass_g - self._lat_g) * smooth
        if platform:
            self.pitch += (grade + platform.pitch - self.pitch) * smooth
            self.roll += (bank + platform.roll - self.roll) * smooth
            if platform.bottomed:
                fx -= 320 * _limit(u, -1, 1)
        else:
            self.pitch += (grade + 0.031 * self._long_g - self.pitch) * smooth
            self.roll += (bank + 0.046 * self._lat_g - self.roll) * smooth
        drag = 0.52 + brakes.duct_drag if brakes else 0.52
        if self.thermal is not None:
            drag += self.thermal.drag
        fx -= mass_g * grade + drag * u * abs(u) + 105 * _limit(u, -1, 1)
        if wing:
            fx -= wing.drag(u) if u > 0 else -wing.drag(u)
        if tunnels:
            fx -= self.floor_reading.drag
        fy -= mass_g * bank + 0.90 * v * abs(v)
        # The driver feels the belts and seat, including aerodynamic braking.
        # Gravity along the road acts equally on the chassis and the driver.
        self.neck.advance(dt, self, u, fx / mass_g + grade, fy / mass_g + bank, bump_step)
        yaw -= self.yaw_rate * _yaw_damping(u)
        self.vx += (fx * c - fy * s) * dt / self.MASS
        self.vy += (fx * s + fy * c) * dt / self.MASS
        self.yaw_rate += yaw * dt / self.YAW_INERTIA
        if brake and not throttle and hypot(self.vx, self.vy) < 0.10 and abs(self.yaw_rate) < 0.05:
            self.vx = self.vy = self.yaw_rate = 0.0
        self._move(dt, track)
        if layered:
            self.road_height = track.driving_height(self.x, self.y, self.road_height)

    def _move(self, dt, track):
        """Sweep the car in sub-pixel steps when any wall is within reach."""
        self.contact = False
        travel = dt * (hypot(self.vx, self.vy) + abs(self.yaw_rate) * 2.6)
        walls = _barriers(track, self.x, self.y, 2.6 + travel, self.road_height)
        if not walls:
            self.x += self.vx * dt
            self.y += self.vy * dt
            self.heading += self.yaw_rate * dt
            return
        steps = 1 + int(travel / 0.22)
        sub = dt / steps
        for _ in range(steps):
            safe = self.x, self.y, self.heading
            self.x += self.vx * sub
            self.y += self.vy * sub
            self.heading += self.yaw_rate * sub
            for _ in range(4):
                hit = _wall_overlap(self.x, self.y, self.heading, walls)
                if hit is None:
                    break
                self.contact = True
                overlap, nx, ny, rx, ry = hit
                closing = -(self.vx * nx + self.vy * ny + self.yaw_rate * (rx * ny - ry * nx))
                slide = self.vy * nx - self.vx * ny + self.yaw_rate * (rx * nx + ry * ny)
                self.record_impact(closing, rx, ry, "wall", slide)
                self.x += nx * (overlap + 0.0001)
                self.y += ny * (overlap + 0.0001)
                # Lose the normal velocity. Scale rubbing friction by impact
                # speed so a glancing contact does not glue us to the rail.
                normal = min(0.0, self.vx * nx + self.vy * ny)
                retain = 1.0 + 0.12 * normal / max(0.1, hypot(self.vx, self.vy))
                before_x, before_y = self.vx, self.vy
                self.vx = (self.vx - 1.13 * normal * nx) * retain
                self.vy = (self.vy - 1.13 * normal * ny) * retain
                self.neck.impulse(self.heading, self.vx - before_x, self.vy - before_y)
                # A scrape at the nose pivots the car away from the wall.
                # Hitting the same wall with the tail gives the opposite yaw.
                c, s = cos(self.heading), sin(self.heading)
                end = _limit(-5 * (nx * c + ny * s), -1, 1)
                twist = -normal * (ny * c - nx * s) * end
                self.yaw_rate = 0.5 * self.yaw_rate + _limit(twist * 0.14, -0.8, 0.8)
            else:
                # In a concave corner, prefer the last known clear pose.
                self.x, self.y, self.heading = safe
                self.vx = self.vy = self.yaw_rate = 0.0
                break


def _barriers(track, x, y, radius, road_height=0.0):
    """Gather centres of possible 0.5 m barrier cells once per physics tick."""
    walls = _ground_barriers(track, x, y, radius)
    for deck in getattr(track, "decks", ()):
        upper = deck.walls_near(x, y, radius, road_height, 2)
        if upper:
            walls = [*walls, *upper]
    return walls


def _ground_barriers(track, x, y, radius):
    x0, x1 = floor(2 * (x - radius)), floor(2 * (x + radius)) + 1
    y0, y1 = floor(2 * (y - radius)), floor(2 * (y + radius)) + 1
    cells = getattr(track, "cells", None)
    if cells is not None and x0 >= 0 and y0 >= 0 and x1 <= cells.shape[1] and y1 <= cells.shape[0]:
        window = cells[y0:y1, x0:x1]
        if window.max() < 2:
            return ()
        ys, xs = (window == 2).nonzero()
        return [
            ((x0 + i) * 0.5 + 0.25, (y0 + j) * 0.5 + 0.25) for i, j in zip(xs.tolist(), ys.tolist())
        ]
    return [
        (i * 0.5 + 0.25, j * 0.5 + 0.25)
        for i in range(x0, x1)
        for j in range(y0, y1)
        if track.surface_at(i * 0.5 + 0.25, j * 0.5 + 0.25) == 2
    ]


def _wall_overlap(x, y, heading, walls):
    """Separating-axis test for the 4.1 x 1.76 m car against square pixels."""
    c, s = cos(heading), sin(heading)
    x += 0.35 * c
    y += 0.35 * s
    reach_x = 0.25 + abs(c) * 2.05 + abs(s) * 0.88
    reach_y = 0.25 + abs(s) * 2.05 + abs(c) * 0.88
    pixel = 0.25 * (abs(c) + abs(s))
    # Include nearby pixels to locate the patch. Only actual positive
    # penetration can trigger a contact or alter its resolution.
    margin = 0.02
    best = None
    patches = []
    for bx, by in walls:
        dx, dy = x - bx, y - by
        if abs(dx) >= reach_x + margin or abs(dy) >= reach_y + margin:
            continue
        along = c * dx + s * dy
        across = c * dy - s * dx
        if abs(along) >= 2.05 + pixel + margin or abs(across) >= 0.88 + pixel + margin:
            continue
        gap, ax, ay, proj = min(
            (reach_x - abs(dx), 1.0, 0.0, dx),
            (reach_y - abs(dy), 0.0, 1.0, dy),
            (2.05 + pixel - abs(along), c, s, along),
            (0.88 + pixel - abs(across), -s, c, across),
            key=lambda p: p[0],
        )
        nx, ny = (ax, ay) if proj >= 0 else (-ax, -ay)
        if gap > 0 and (best is None or gap > best[0]):
            best = gap, nx, ny
        patches.append((gap, nx, ny, dx, dy))
    if best is None:
        return None
    # Average coplanar contacts within 2 cm of the deepest point. Tiny yaw
    # or raster rounding would otherwise turn a broadside into a nose hit.
    depth, nx, ny = best
    sum_x = sum_y = count = 0
    for gap, ax, ay, dx, dy in patches:
        if depth - gap <= margin and ax * nx + ay * ny > 0.99:
            sum_x -= dx
            sum_y -= dy
            count += 1
    # Clamp the pixel centre to the body and convert back to an arm from
    # the centre of mass for the rotational part of the closing velocity.
    longitudinal = 0.35 + _limit((sum_x * c + sum_y * s) / count, -2.05, 2.05)
    lateral = _limit((sum_y * c - sum_x * s) / count, -0.88, 0.88)
    return (*best, longitudinal * c - lateral * s, longitudinal * s + lateral * c)
