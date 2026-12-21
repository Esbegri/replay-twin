//! Turns an .aoe2record file (or the .zip the replay service returns) into a compact
//! record of economy and production commands. Used by the CLI and, as WebAssembly, by the web page.
use std::collections::HashMap;
use std::error::Error;
use std::io::{Cursor, Read};

use aoe2rec::actions::ActionData as A;
use aoe2rec::{Operation, Savegame};
use serde::Serialize;

pub type Res<T> = Result<T, Box<dyn Error + Send + Sync>>;

#[derive(Serialize)]
pub struct Game {
    file: String,
    build: u32,
    duration_ms: u32,
    map_size: u32,
    players: Vec<Player>,
    /// Economy and production commands: [time_ms, player, kind, id, amount, x, y]
    events: Vec<(u32, u8, &'static str, u32, u32, f32, f32)>,
    /// Every command, for activity analysis: [time_ms, player, action, units selected]
    #[serde(skip_serializing_if = "Vec::is_empty")]
    commands: Vec<(u32, u8, u8, u16)>,
}

#[derive(Serialize)]
struct Player {
    number: i32,
    profile_id: i32,
    civ: u32,
    resigned: bool,
}

fn u16_at(d: &[u8], i: usize) -> Option<u16> {
    Some(u16::from_le_bytes(d.get(i..i + 2)?.try_into().ok()?))
}
fn u32_at(d: &[u8], i: usize) -> Option<u32> {
    Some(u32::from_le_bytes(d.get(i..i + 4)?.try_into().ok()?))
}
fn f32_at(d: &[u8], i: usize) -> Option<f32> {
    u32_at(d, i).map(f32::from_bits)
}

/// BUILD payload: selected i16, pad 2, x f32, y f32, building u32
fn build(d: &[u8]) -> Option<(u32, f32, f32)> {
    Some((u32_at(d, 12)?, f32_at(d, 4)?, f32_at(d, 8)?))
}

/// WALL payload: selected u32, x1 y1 x2 y2 u16, building u32. Returns the tile count too.
fn wall(d: &[u8]) -> Option<(u32, u32, f32, f32)> {
    let (x1, y1, x2, y2) = (u16_at(d, 4)?, u16_at(d, 6)?, u16_at(d, 8)?, u16_at(d, 10)?);
    let tiles = x1.abs_diff(x2).max(y1.abs_diff(y2)) as u32 + 1;
    Some((u32_at(d, 12)?, tiles, x1 as f32, y1 as f32))
}

/// Action type byte and player, read back from the bytes the parser kept.
macro_rules! head {
    ($a:expr; $($name:ident = $code:literal),* $(,)?) => {
        match $a { $( A::$name { player_id, .. } => Some(($code, *player_id)), )* _ => None }
    };
}

fn code(a: &A) -> Option<(u8, u8)> {
    head!(a; Interact=0, Stop=1, Move=3, Resign=11, Waypoint=16, Stance=18, Guard=19, Follow=20,
        Patrol=21, Formation=23, DeAttackMove=33, Autoscout=38, Research=101, Build=102, Game=103,
        Wall=105, Delete=106, AttackGround=107, Tribute=108, Repair=110, Release=111,
        ToggleGate=114, Flare=115, Order=117, Gatherpoint=120, Sell=122, Buy=123, DropRelic=126,
        TownBell=127, BackToWork=128, DeQueue=129)
}

fn selected(a: &A) -> u16 {
    match a {
        A::Interact { selected, .. } | A::Move { selected, .. } | A::Order { selected, .. } => {
            (*selected).max(0) as u16
        }
        A::DeQueue { selected, .. } => *selected,
        _ => 0,
    }
}

pub fn extract(name: &str, bytes: &[u8], all: bool) -> Res<Game> {
    let game = Savegame::from_slice(bytes).map_err(|e| e.to_string())?;
    let header = game.header().ok_or("no header")?;
    let (mut now, mut events, mut commands, mut resigned) = (0u32, vec![], vec![], vec![]);
    let (mut reached, mut age_clicks) = (HashMap::<u8, u32>::new(), HashMap::new());

    for op in game.operations() {
        match op {
            Operation::Sync { time_increment, .. } => now += time_increment,
            Operation::Chat { text, .. } => {
                if let Some(p) = system_message(&String::from(text)) {
                    let age = reached.get(&p).copied().unwrap_or(1) + 1;
                    let clicked = age_clicks.get(&(p, age)).copied();
                    if clicked.is_some_and(|t: u32| now >= t + MIN_AGE_UP_MS) {
                        reached.insert(p, age);
                        events.push((now, p, "age", age, 1, 0.0, 0.0));
                    }
                }
            }
            Operation::Action { action_data: a, .. } => {
                if all {
                    if let Some((c, p)) = code(a) {
                        commands.push((now, p, c, selected(a)));
                    }
                }
                match a {
                    A::DeQueue { player_id, unit_id, amount, .. } => {
                        events.push((now, *player_id, "queue", *unit_id as u32, *amount as u32, 0.0, 0.0))
                    }
                    A::Research { player_id, technology_type, .. } => {
                        if (101..=103).contains(technology_type) {
                            age_clicks.entry((*player_id, *technology_type as u32 - 99)).or_insert(now);
                        }
                        events.push((now, *player_id, "research", *technology_type as u32, 1, 0.0, 0.0))
                    }
                    A::Build { player_id, data, .. } => {
                        if let Some((id, x, y)) = build(data) {
                            events.push((now, *player_id, "build", id, 1, x, y));
                        }
                    }
                    A::Wall { player_id, data, .. } => {
                        if let Some((id, tiles, x, y)) = wall(data) {
                            events.push((now, *player_id, "wall", id, tiles, x, y));
                        }
                    }
                    A::Buy { player_id, data, .. } => {
                        events.push((now, *player_id, "buy", u16_at(data, 0).unwrap_or(0) as u32, 1, 0.0, 0.0))
                    }
                    A::Sell { player_id, data, .. } => {
                        events.push((now, *player_id, "sell", u16_at(data, 0).unwrap_or(0) as u32, 1, 0.0, 0.0))
                    }
                    A::Resign { player_id, .. } => resigned.push(*player_id as i32),
                    _ => {}
                }
            }
            _ => {}
        }
    }
    let players = game
        .players()
        .iter()
        .filter(|p| p.player_number > 0)
        .map(|p| Player {
            number: p.player_number,
            profile_id: p.profile_id,
            civ: p.civ_id,
            resigned: resigned.contains(&p.player_number),
        })
        .collect();
    Ok(Game {
        file: name.to_string(),
        build: header.build,
        duration_ms: now,
        map_size: header.map_info.size_x,
        players,
        events,
        commands,
    })
}

/// No civilization ages up faster than this after clicking the research.
const MIN_AGE_UP_MS: u32 = 60_000;

/// Age-ups are announced in the language of whoever saved the replay, for example
/// "<player_id,2,0> ha avanzado a la Edad Feudal." So the wording is ignored: an
/// announcement by the game about a player, after that player clicked the next age, is
/// the arrival. Players' own chat carries a name, not a player tag.
fn system_message(msg: &str) -> Option<u8> {
    let v: serde_json::Value = serde_json::from_str(msg).ok()?;
    let player = v["message"].as_str()?.split("<player_id,").nth(1)?.split(',').next()?.parse().ok()?;
    // The stray announcements at the start of a game have an empty messageAGP.
    v["messageAGP"].as_str()?.contains(&format!("<player_id,{player},")).then_some(player)
}

/// Unpack the first file of a zip; anything else is returned as it is.
pub fn unzip(bytes: Vec<u8>) -> Res<Vec<u8>> {
    if !bytes.starts_with(b"PK") {
        return Ok(bytes);
    }
    let mut zip = zip::ZipArchive::new(Cursor::new(bytes))?;
    let mut out = Vec::new();
    zip.by_index(0)?.take(200 << 20).read_to_end(&mut out)?;
    Ok(out)
}

/// WebAssembly entry points: write the file at `twin_alloc(len)`, call `twin_read`,
/// then read a u32 length followed by that many bytes of JSON.
#[cfg(target_arch = "wasm32")]
mod web {
    #[no_mangle]
    pub extern "C" fn twin_alloc(len: usize) -> *mut u8 {
        Box::into_raw(vec![0u8; len].into_boxed_slice()) as *mut u8
    }

    /// # Safety
    /// `ptr` must come from `twin_alloc(len)` and is consumed by this call.
    #[no_mangle]
    pub unsafe extern "C" fn twin_read(ptr: *mut u8, len: usize) -> *const u8 {
        let bytes = Box::from_raw(std::ptr::slice_from_raw_parts_mut(ptr, len)).into_vec();
        let json = super::unzip(bytes)
            .and_then(|b| super::extract("replay", &b, false))
            .and_then(|g| Ok(serde_json::to_string(&g)?))
            .unwrap_or_else(|e| serde_json::json!({ "error": e.to_string() }).to_string());
        let mut out = (json.len() as u32).to_le_bytes().to_vec();
        out.extend_from_slice(json.as_bytes());
        Box::leak(out.into_boxed_slice()).as_ptr()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn reads_announcements_in_any_language() {
        let m = |text: &str, agp: &str| system_message(&serde_json::json!({"message": text, "messageAGP": agp}).to_string());
        assert_eq!(m("<player_id,2,0> advanced to the Feudal Age.", "@#2<player_id,2,0> advanced"), Some(2));
        assert_eq!(m("<player_id,1,0>升级至封建时代。", "@#1<player_id,1,0>升级至封建时代。"), Some(1));
        assert_eq!(m("Игрок <player_id,1,0> перешел", "@#1Игрок <player_id,1,0> перешел"), Some(1));
        assert_eq!(m("<player_id,1,0> advanced to the Castle Age.", ""), None);
        assert_eq!(m("gg", "@#12 someone: gg"), None);
    }

    #[test]
    fn reads_building_payload() {
        let mut d = vec![0u8; 26];
        d[4..8].copy_from_slice(&10.5f32.to_le_bytes());
        d[8..12].copy_from_slice(&20.0f32.to_le_bytes());
        d[12..16].copy_from_slice(&70u32.to_le_bytes());
        assert_eq!(build(&d), Some((70, 10.5, 20.0)));
        assert_eq!(build(&d[..10]), None);
    }
}
