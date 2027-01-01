#include "vehicle.hpp"

namespace df {

VehicleSetup VehicleSetup::club()
{
    VehicleSetup car;
    car.spec.standalone=true;
    car.engine.systems=car.engine.fuel=false;
    car.engine.clutch=true;
    car.engine.failures=false;
    car.wheels.suspension.active=false;
    car.wheels.brakes.mode=BrakeMode::fixed;
    car.wheels.tyres.mode=TyreMode::fixed;
    return car;
}

VehicleSetup VehicleSetup::adelaide(int number, bool fullGrid)
{
    VehicleSetup car;
    car.spec=performance1989(number);
    car.rack.year=1989;
    car.steeringRate=fullGrid ? 2 : 1;
    car.grip=1.18;
    car.brakeFactor=1.45;
    car.cgHeight=.28;
    car.df89=true;
    car.engine.failures=false;
    car.wheels.brakes.material=BrakeMaterial::carbon;
    car.wheels.brakes.mode=BrakeMode::standalone;
    car.wheels.tyres.mode=TyreMode::standalone;
    // The exhibition has the original DF-89 quasi-static suspension until
    // the engineer fits a sprung setup. All four contacts remain independent.
    car.wheels.suspension.active=false;
    return car;
}

VehicleSetup VehicleSetup::grandPrix(int year, int team, bool turbo, bool tunnels)
{
    VehicleSetup car;
    year=std::clamp(year,1967,1999);
    car.spec=historicalPowertrainFor(year,team,turbo);
    car.rack={year,1,int(year>=1991)};
    car.engine.steeringAssist=car.rack.mode!=0;
    car.floor={year,tunnels};
    car.wheels.brakes.material=brakeMaterialFor(year,0);
    auto& platform=car.wheels.suspension;
    if (tunnels) platform.front.height=platform.rear.height=car.floor.height();
    if (year==1981 && !tunnels) platform.front.height=platform.rear.height=60;
    // Campaign cars fit the current constructor's released designs separately.
    return car;
}

void VehicleSetup::validate() const
{
    rack.validate();
    floor.validate();
    wing.validate();
    if (!(spec.massKg>0 && spec.inertia>0 && spec.powerWatts>0 && grip>0 && brakeFactor>0
          && steeringRate>0 && cgHeight>0 && buildGrip>0 && buildDrive>0 && buildBraking>0)
        || spec.year!=rack.year || (!df89 && floor.year!=spec.year))
        throw std::invalid_argument("Inconsistent vehicle specification.");
    if (shell && (shell->material<0 || shell->material>3 || shell->condition<0 || shell->condition>1000 ||
        !(shell->nominal>0 && shell->proof>0 && shell->exponent>0 && shell->damping>0)))
        throw std::invalid_argument("Invalid fitted shell.");
    if (floor.year==1981 && (wheels.suspension.active || shell)
        && std::min(wheels.suspension.front.height,wheels.suspension.rear.height)<60)
        throw std::invalid_argument("1981 rules require 60 mm clearance at both axles.");
}

Vehicle::Vehicle(VehicleSetup fitted, unsigned seed, double ambient)
    : setup(fitted), engine(setup.spec,setup.engine,seed,ambient), rack(setup.rack), wheels(setup.wheels)
{
    setup.validate();
    if (setup.shell) {
        flex.emplace(Flex{*setup.shell});
        wheels.setup.suspension.active=true;
    }
    wheels.reset(ambient);
    resetMotion();
}

void Vehicle::resetMotion()
{
    engine.resetMotion();
    rack=Steering{static_cast<const RackSetup&>(rack)};
    auto& state=wheels.state;
    state.longitudinalG=state.lateralG=state.pitch=state.roll=state.slip=state.spin=0;
    state.suspension={};
    state.suspension.frontHeight=wheels.setup.suspension.front.height;
    state.suspension.rearHeight=wheels.setup.suspension.rear.height;
    state.suspension.pitch=(state.suspension.frontHeight-state.suspension.rearHeight)/2450;
    if (wheels.setup.suspension.active) state.pitch=state.suspension.pitch;
    state.previousBump={};
    state.wheelLock={};
    if (flex) flex->angle=flex->velocity=flex->torque=0;
    forces={}; power={}; grounded=false;
    tunnel={}; loads={};
}

double Vehicle::reserve(std::size_t axle) const
{
    if (!grounded) return 1;
    const auto& a=forces.contacts.at(2*axle);
    const auto& b=forces.contacts.at(2*axle+1);
    auto capacity=[](const WheelContact& patch) {
        return patch.load*std::max(0.,1-std::hypot(patch.lateralDemand,patch.longitudinalDemand));
    };
    return a.load+b.load>0 ? (capacity(a)+capacity(b))/(a.load+b.load) : 0.;
}

double Vehicle::stintPace() const
{
    if (wheels.setup.tyres.mode!=TyreMode::stint) return 1.;
    double lowest=2,sum=0,water=0;
    for (std::size_t i=0;i<4;++i) {
        const double grip=wheels.state.tyres[i].grip;
        lowest=std::min(lowest,grip); sum+=grip;
        water+=.25*wheels.state.film[i];
    }
    const double mix=std::array{.982,1.,1.006}[engine.setup().fuelMap];
    const double safe=std::sqrt(.2*(sum+lowest))*mix*(1-.0004*engine.state.fuel);
    return std::clamp(safe*(1-.045*water),.84-.25*water,1.025);
}

FloorReading Vehicle::sampleFloor(double u, double v, double bump) const
{
    if (!setup.floor.active) return {};
    const double slip=v/std::max(3.,.35*u);
    const auto& st=wheels.state;
    double rough=bump/.05;
    if (!wheels.setup.suspension.active)
        return setup.floor.sample(u,.031*st.longitudinalG,.046*st.lateralG,rough,slip);
    const auto& motion=st.suspension;
    constexpr double share=1.03/2.45;
    double mean=motion.frontHeight*share+motion.rearHeight*(1-share);
    if (flex) {
        mean+=.35*std::abs(flex->fore);
        rough+=std::abs(flex->angle)*.72/.10+std::abs(flex->side)/180;
    }
    return setup.floor.sample(u,motion.pitch,motion.rollAngle,rough,slip,mean);
}

void Vehicle::advance(VehicleStep& step, double& vx, double& vy, double& yaw)
{
    auto& drive=step.power;
    auto& input=step.contact;
    const double dt=drive.dt, c=std::cos(step.heading), s=std::sin(step.heading);
    const double u=vx*c+vy*s, v=vy*c-vx*s;
    const auto& st=wheels.state;
    const double weight=mass(), yawInertia=inertia();
    const auto& spec=engine.spec;
    if (setup.df89) {
        const double k=u>0 ? spec.load*u*u : 0;
        loads={.64*k,.89*k,(spec.dragCoefficient-.52)*u*u};
    } else {
        loads=setup.wing.forces(u);
        if (u<=0) loads.front=loads.rear=0;
    }
    loads.front*=step.frontWing;
    loads.rear*=step.rearWing;
    tunnel=sampleFloor(u,v,step.podBump);

    SteeringInput control;
    control.dt=dt; control.speed=u; control.command=step.steering; control.slew=setup.steeringRate;
    const auto& geometry=wheels.setup.suspension.geometry;
    control.caster=geometry ? geometry->caster*.01 : 0;
    control.mass=weight; control.longG=st.longitudinalG; control.latG=st.lateralG;
    control.frontLift=loads.front;
    control.pressure=engine.state.hydraulics.pressure;
    control.hydraulicTemperature=engine.state.hydraulics.temperature;
    control.puncture=st.tyres[0].punctured || st.tyres[1].punctured || input.corner[0].punctured || input.corner[1].punctured;
    control.failures=engine.setup().failures;
    control.armFatigue=step.armFatigue;
    input.frontAngles=rack.advance(control);
    input.steer=rack.angle();

    drive.speed=u; drive.wheelspin=st.spin;
    drive.longitudinalG=st.longitudinalG; drive.lateralG=st.lateralG;
    drive.steeringFlow=rack.draw(dt);
    drive.brakeBias=wheels.setup.brakes.bias*.01;
    drive.buildDrive*=setup.buildDrive; drive.wearFactor*=setup.wearFactor;
    drive.deferSampling=true;
    for (const auto& damage : input.corner) {
        if (damage.missing) { drive.throttle=0; drive.brake=std::max(.48,drive.brake); }
    }
    power=engine.advance(drive);

    input.dt=dt; input.mass=weight; input.u=u; input.v=v; input.yawRate=yaw;
    input.cgHeight=setup.cgHeight;
    input.throttle=power.throttle; input.brake=drive.brake;
    input.drive=power.drive; input.startGrip=power.startGrip;
    input.brakeFactor*=setup.brakeFactor*setup.buildBraking;
    input.brakeWear*=drive.wearFactor;
    input.hydraulicFactor=power.brakeFactor;
    input.chassisGrip*=setup.grip; input.buildGrip*=setup.buildGrip;
    input.aeroLoad={loads.front,loads.rear}; input.floorLoad=tunnel.load;
    input.flex=flex ? &*flex : nullptr;
    input.slidingSkirts1981=setup.floor.active && setup.floor.year==1981;
    input.ambient=drive.ambient; input.fuel=power.fuel;
    const auto prepared=wheels.prepare(input);
    const auto rearDrive=engine.differential(input.drive,u,prepared.patches[2].limit,prepared.patches[3].limit,yaw,.72);
    forces=wheels.solve(input,prepared,rearDrive);
    grounded=true;

    const double drag=.52+forces.brakeDuctDrag+power.coolingDrag+step.drag;
    const double fx=forces.forceX-weight*9.81*forces.grade-drag*u*std::abs(u)
        -105*std::clamp(u,-1.,1.)-std::copysign(loads.drag,u)-tunnel.drag;
    const double fy=forces.forceY-weight*9.81*forces.bank-.90*v*std::abs(v);
    vx+=(fx*c-fy*s)*dt/weight;
    vy+=(fx*s+fy*c)*dt/weight;
    yaw+=(forces.yawMoment-yaw*(115+8*std::abs(u)))*dt/yawInertia;
    const double speed=std::hypot(vx,vy);
    if ((input.brake && !input.throttle && speed<.10 && std::abs(yaw)<.05) || power.holding)
        vx=vy=yaw=0.;
    drive.speed=vx*c+vy*s; drive.groundSpeed=std::hypot(vx,vy);
    if (!drive.suspendStint) wheels.advanceTyres(input,forces,*drive.groundSpeed,engine.state.diffScrub);
    // A physically driven pit lane retains drivetrain traction but accrues
    // neither race mileage nor fuel demand. Tyres still cool in the lane.
    if (input.inPitLane) drive.suspendStint=true;
    drive.longitudinalG=st.longitudinalG; drive.lateralG=st.lateralG;
    drive.wheelspin=st.spin;
    engine.finishStep(drive);
}

} // namespace df
