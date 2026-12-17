//! Ground vehicle missions (the HMMWV M1151): short drives from a friendly base to places a
//! few kilometres out, with an enemy patrol of light vehicles about. Three kinds, picked by the
//! seed (or [`Scenario::parse`]):
//!
//! * [`Scenario::Supply`]: deliver supplies to an outpost (mission type [`DELIVER`]: stopped
//!   near it while they are unloaded), then pick up a squad at another place ([`PICKUP`]). An
//!   enemy patrol crosses the road between the base and the outpost.
//! * [`Scenario::Rescue`]: pick up a squad pinned down near the enemy ([`PICKUP`]), the enemy
//!   patrol closing in on them, then drop ammunition at an outpost ([`DELIVER`]).
//! * [`Scenario::Ambush`]: an enemy raiding party of pickups with heavy machine guns, trucks and
//!   an armoured personnel carrier is driving at the base: destroy it with the turret's M2
//!   (mission type [`gunship::COLUMN`]), then pick up an observation team that spotted it.
//!
//! The vehicle starts at its base (the generated mission's), comes back there when it is done
//! and ends the mission stopped on it.

use serde::{Deserialize, Serialize};

use crate::gunship::{self, Column};
use crate::world::{WorldObject, flags as F};
use crate::{GameData, MapPoint, Mission, OrdersLine, Target};

/// Mission type: stop near the place while the supplies are unloaded (judged like an
/// insertion, `stealth_sim::objectives`).
pub const DELIVER: i16 = 15;
/// Mission type: stop near the place while the squad gets aboard.
pub const PICKUP: i16 = 16;
/// Map units a kilometre.
const KM: f64 = 64.0;
/// The places driven to: this far from the base at least and at most (map units), the range
/// widened step by step where there are none.
const NEAR: f64 = 4.0 * KM;
const FAR: [f64; 4] = [18.0 * KM, 30.0 * KM, 45.0 * KM, 70.0 * KM];
/// The second place is this far from the first at most (map units), where there is one.
const SECOND_FAR: f64 = 15.0 * KM;
/// The enemy patrol: how far off the road it sets off (map units), and its length.
const PATROL_OFF: f64 = 6.0 * KM;
/// The raiding party sets off this far from the base (map units), driving at it, and stops
/// this short of it.
const RAID_FROM: f64 = 16.0 * KM;
const RAID_SHORT: f64 = 3.0 * KM;

/// What a ground mission is about (see the module).
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum Scenario {
    Supply,
    Rescue,
    Ambush,
}

impl Scenario {
    pub fn parse(s: &str) -> Option<Self> {
        match s.to_ascii_lowercase().as_str() {
            "supply" | "deliver" | "delivery" => Some(Self::Supply),
            "rescue" | "pickup" => Some(Self::Rescue),
            "ambush" | "destroy" | "raid" => Some(Self::Ambush),
            _ => None,
        }
    }
}

fn dist(a: (i32, i32), b: (i32, i32)) -> f64 {
    (((a.0 - b.0) as f64).powi(2) + ((a.1 - b.1) as f64).powi(2)).sqrt()
}

fn pos(o: &WorldObject) -> (i32, i32) {
    (o.x, o.y)
}

/// A place on land the vehicle can drive to: friendly or neutral, standing, named, not an
/// air defence site, a ship or a carrier.
fn our_place(o: &WorldObject) -> bool {
    o.flags & (F::FRIENDLY | F::NEUTRAL) != 0
        && o.flags & (F::DISABLED | F::CARRIER | F::SHIP) == 0
        && o.unit_type == 0
        && o.name != 0
}

/// An enemy place on land (where a patrol comes from).
fn enemy_place(o: &WorldObject) -> bool {
    o.flags & (F::FRIENDLY | F::NEUTRAL | F::DISABLED | F::CARRIER | F::SHIP) == 0 && o.name != 0
}

/// A deterministic roll from the mission's seed.
fn roll(m: &Mission) -> u32 {
    let mut x = (m.rng.holdrand_entry as u64) << 32 | m.rng.holdrand_exit as u64;
    x ^= 0x243F_6A88_85A3_08D3;
    x = (x ^ (x >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
    x = (x ^ (x >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
    ((x ^ (x >> 31)) >> 32) as u32
}

/// Turns a generated mission into a ground vehicle's (see the module): `choice` the scenario,
/// else the seed's. Done once; a theater without places to drive to keeps the generated
/// mission.
pub fn for_vehicle(m: &mut Mission, data: &GameData, choice: Option<Scenario>) {
    if matches!(m.primary.mission_type, DELIVER | PICKUP)
        || (m.primary.mission_type == gunship::COLUMN && m.column.is_some())
    {
        return;
    }
    let theater = data.theaters.get(m.settings.theater);
    let water = |p: (i32, i32)| theater.is_some_and(|t| t.is_water(p.0, p.1));
    let w = &m.world;
    let base = (m.takeoff.position.x, m.takeoff.position.y);
    let r = roll(m);
    let scenario = choice.unwrap_or(match r % 3 {
        0 => Scenario::Supply,
        1 => Scenario::Rescue,
        _ => Scenario::Ambush,
    });
    let places: Vec<usize> = (3..w.objects.len())
        .filter(|&i| our_place(&w.objects[i]) && !water(pos(&w.objects[i])))
        .filter(|&i| pos(&w.objects[i]) != base)
        .collect();
    let enemies: Vec<(i32, i32)> = (3..w.objects.len())
        .filter(|&i| enemy_place(&w.objects[i]))
        .map(|i| pos(&w.objects[i]))
        .collect();
    // Toward the enemy: the nearest enemy place's way from the base (else north).
    let enemy_way = enemies
        .iter()
        .min_by(|a, b| dist(base, **a).total_cmp(&dist(base, **b)))
        .map(|&e| {
            let (dx, dy) = ((e.0 - base.0) as f64, (e.1 - base.1) as f64);
            let l = dx.hypot(dy).max(1.0);
            (dx / l, dy / l)
        })
        .unwrap_or((0.0, -1.0));
    // The places within reach, the nearest first; the rescue's the most toward the enemy.
    let Some(reach) = FAR.iter().copied().find(|&far| {
        places.iter().filter(|&&i| (NEAR..=far).contains(&dist(base, pos(&w.objects[i])))).count()
            >= 2
    }) else {
        return;
    };
    let mut near: Vec<usize> = places
        .iter()
        .copied()
        .filter(|&i| (NEAR..=reach).contains(&dist(base, pos(&w.objects[i]))))
        .collect();
    let toward = |i: usize| {
        let p = pos(&w.objects[i]);
        let (dx, dy) = ((p.0 - base.0) as f64, (p.1 - base.1) as f64);
        (dx * enemy_way.0 + dy * enemy_way.1) / dx.hypot(dy).max(1.0)
    };
    match scenario {
        Scenario::Rescue => near.sort_by(|&a, &b| toward(b).total_cmp(&toward(a))),
        _ => near.sort_by(|&a, &b| {
            dist(base, pos(&w.objects[a])).total_cmp(&dist(base, pos(&w.objects[b])))
        }),
    }
    let few = near.len().min(3);
    let first = near[(r >> 4) as usize % few];
    let fp = pos(&w.objects[first]);
    // The second place: the nearest other one to the first.
    let second = near
        .iter()
        .copied()
        .filter(|&i| i != first)
        .min_by(|&a, &b| dist(fp, pos(&w.objects[a])).total_cmp(&dist(fp, pos(&w.objects[b]))))
        .filter(|&i| dist(fp, pos(&w.objects[i])) <= SECOND_FAR.max(dist(base, fp)))
        .unwrap_or(near[(first == near[0]) as usize]);
    let sp = pos(&w.objects[second]);
    let name = |i: usize| w.name(w.objects[i].name as i32).to_string();
    let (first_name, second_name) = (name(first), name(second));

    // The enemy's vehicles and road (see the module); off the water where it can be.
    let clear = |p: (i32, i32)| !water(p);
    let at = |from: (i32, i32), ux: f64, uy: f64, s: f64| {
        ((from.0 as f64 + ux * s).round() as i32, (from.1 as f64 + uy * s).round() as i32)
    };
    let unit = |a: (i32, i32), b: (i32, i32)| {
        let (dx, dy) = ((b.0 - a.0) as f64, (b.1 - a.1) as f64);
        let l = dx.hypot(dy).max(1.0);
        (dx / l, dy / l)
    };
    let side = if r & 0x100 != 0 { 1.0 } else { -1.0 };
    let (kinds, route): (Vec<u8>, Vec<(i32, i32)>) = match scenario {
        Scenario::Supply => {
            // Across the road halfway to the outpost.
            let mid = ((base.0 + fp.0) / 2, (base.1 + fp.1) / 2);
            let (ux, uy) = unit(base, fp);
            let (px, py) = (-uy * side, ux * side);
            let route = vec![at(mid, px, py, PATROL_OFF), mid, at(mid, px, py, -PATROL_OFF)];
            (vec![gunship::TECHNICAL, gunship::TECHNICAL, gunship::BTR60], route)
        }
        Scenario::Rescue => {
            // From beyond the squad toward it, past it a little.
            let (ux, uy) = unit(base, fp);
            let from = at(fp, ux, uy, PATROL_OFF);
            let route = vec![from, at(fp, ux, uy, 2.0 * KM), at(fp, ux, uy, -1.0 * KM)];
            (vec![gunship::TECHNICAL, gunship::BTR60, gunship::TECHNICAL, gunship::TECHNICAL], route)
        }
        Scenario::Ambush => {
            // From the enemy's way, bending, at the base.
            let (ux, uy) = enemy_way;
            let from = at(base, ux, uy, RAID_FROM);
            let bend = at(base, ux - uy * side * 0.3, uy + ux * side * 0.3, RAID_FROM * 0.55);
            let route = vec![from, bend, at(base, ux, uy, RAID_SHORT)];
            let kinds = match (r >> 12) % 3 {
                0 => vec![gunship::TECHNICAL, gunship::ARMY_TRUCK, gunship::TECHNICAL, gunship::ARMY_TRUCK, gunship::BTR60],
                1 => vec![gunship::TECHNICAL, gunship::TECHNICAL, gunship::ARMY_TRUCK, gunship::BTR60],
                _ => vec![gunship::BTR60, gunship::TECHNICAL, gunship::ARMY_TRUCK, gunship::TECHNICAL, gunship::TECHNICAL],
            };
            (kinds, route)
        }
    };
    let mut route: Vec<(i32, i32)> = route.into_iter().filter(|&p| clear(p)).collect();
    if route.len() < 2 {
        route = vec![at(fp, enemy_way.0, enemy_way.1, PATROL_OFF), fp];
    }
    let start = route[0];
    let count = kinds.len();

    let class = |o: &WorldObject| w.shape_class.get(o.shape()).copied().unwrap_or(0) & 0xF;
    let place_target = |i: usize, kind: i16, intelligence: String, objective: String, t: &Target| {
        let o = w.objects[i];
        Target {
            mission_type: kind,
            type_name: if kind == DELIVER { "deliver" } else { "pickup" }.into(),
            code: 0,
            has_deadline: false,
            area_target: false,
            rubble_at_deadline: false,
            special_model: None,
            object_index: i as i16,
            place_name: name(i),
            shape: o.shape() as u8,
            shape_name: w.name(o.shape() as i32).into(),
            placed_by_generator: false,
            position: MapPoint { x: o.x, y: o.y },
            role: w.role(o.shape()),
            weapon_class: class(&o),
            dist: 0,
            intelligence,
            objective,
            ..t.clone()
        }
    };
    let deliver_objective =
        |p: &str| format!("Stop within 500 m of {p} for 10 seconds while the cargo is unloaded.");
    let pickup_objective =
        |p: &str| format!("Stop within 500 m of {p} for 10 seconds while the squad gets aboard.");
    let (title, primary, secondary, orders) = match scenario {
        Scenario::Supply => (
            "Supply run",
            place_target(
                first,
                DELIVER,
                format!(
                    "The outpost at {first_name} is short of ammunition and water. An enemy \
                     patrol of armed pickups and a BTR-60 has been seen crossing the road on \
                     the way."
                ),
                deliver_objective(&first_name),
                &m.primary,
            ),
            place_target(
                second,
                PICKUP,
                format!("A squad at {second_name} is due back at base."),
                pickup_objective(&second_name),
                &m.secondary,
            ),
            [
                ("Deliver supplies to".to_string(), first_name.clone()),
                ("Pick up the squad at".to_string(), second_name.clone()),
            ],
        ),
        Scenario::Rescue => (
            "Pickup under fire",
            place_target(
                first,
                PICKUP,
                format!(
                    "A squad is pinned down near {first_name}, close to the enemy. An enemy \
                     patrol of {count} vehicles is closing in on them: get there first, or \
                     clear the way with the M2."
                ),
                pickup_objective(&first_name),
                &m.primary,
            ),
            place_target(
                second,
                DELIVER,
                format!("The outpost at {second_name} needs ammunition."),
                deliver_objective(&second_name),
                &m.secondary,
            ),
            [
                ("Pick up the squad at".to_string(), first_name.clone()),
                ("Deliver ammunition to".to_string(), second_name.clone()),
            ],
        ),
        Scenario::Ambush => {
            let primary = Target {
                mission_type: gunship::COLUMN,
                type_name: "column".into(),
                code: 0,
                has_deadline: false,
                area_target: false,
                rubble_at_deadline: false,
                special_model: None,
                object_index: -1,
                place_name: "the base".into(),
                placed_by_generator: false,
                position: MapPoint { x: start.0, y: start.1 },
                dist: 0,
                intelligence: format!(
                    "An enemy raiding party of {count} vehicles (armed pickups, trucks and a \
                     BTR-60) has slipped through the lines and is driving at the base. Catch it \
                     on the way and destroy it with the M2."
                ),
                objective: "Destroy most of the raiding party's vehicles.".into(),
                ..m.primary.clone()
            };
            (
                "Raiders",
                primary,
                place_target(
                    second,
                    PICKUP,
                    format!("The observation team that spotted the raiders is at {second_name}."),
                    pickup_objective(&second_name),
                    &m.secondary,
                ),
                [
                    ("Destroy the raiding party".to_string(), "on its way to the base".to_string()),
                    ("Pick up the team at".to_string(), second_name.clone()),
                ],
            )
        }
    };
    m.primary = primary;
    m.secondary = secondary;
    m.column = Some(Column { kinds, route });
    m.quiet = true;
    m.escorts = 0;
    // Route: halfway, the primary, the secondary, home.
    let pp = (m.primary.position.x, m.primary.position.y);
    let point = |p: (i32, i32)| MapPoint { x: p.0, y: p.1 };
    let lp = (m.landing.position.x, m.landing.position.y);
    m.waypoints = [point(((base.0 + pp.0) / 2, (base.1 + pp.1) / 2)), point(pp), point(sp), point(lp)];
    m.route_length = ((dist(base, pp) + dist(pp, sp) + dist(sp, lp)) / KM) as i16;
    m.time.has_deadline = false;
    m.time.deadline_ticks = i16::MAX;
    // The turret's M2 is the vehicle's own: nothing in the bays.
    m.loadout.usable_bays = 0;

    let b = &mut m.briefing;
    b.title = title.into();
    b.primary_summary.clone_from(&m.primary.intelligence);
    b.primary_objective.clone_from(&m.primary.objective);
    b.secondary_summary.clone_from(&m.secondary.intelligence);
    b.secondary_objective.clone_from(&m.secondary.objective);
    b.armament = vec!["M2 .50 cal, 800 rounds".into()];
    let l = &data.briefings.labels;
    let mut lines = vec![
        b.header.clone(),
        b.title.clone(),
        b.pilot_line.clone(),
        b.base_date_line.clone(),
        l.primary.clone(),
        b.primary_summary.clone(),
        l.objective.clone(),
        b.primary_objective.clone(),
        l.secondary.clone(),
        b.secondary_summary.clone(),
        l.objective.clone(),
        b.secondary_objective.clone(),
        l.flight_plan.clone(),
        b.depart_line.clone(),
        b.land_line.clone(),
        l.roe.clone(),
        b.roe_text.clone(),
        l.armament.clone(),
    ];
    lines.extend(b.armament.iter().cloned());
    lines.retain(|l| !l.is_empty());
    b.lines = lines;
    let o = &mut m.orders;
    o.lines = vec![
        OrdersLine { text: orders[0].0.clone(), color: 0x11 },
        OrdersLine { text: orders[0].1.clone(), color: 0x11 },
        OrdersLine { text: orders[1].0.clone(), color: 0x29 },
        OrdersLine { text: orders[1].1.clone(), color: 0x29 },
    ];
    o.primary = format!("{} {}", orders[0].0, orders[0].1).to_uppercase();
    o.secondary = format!("{} {}", orders[1].0, orders[1].1).to_uppercase();
}
