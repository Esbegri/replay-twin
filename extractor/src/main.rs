//! Reads replays in parallel and writes one JSON line per game to stdout.
use std::fs;
use std::io::Write;
use std::path::{Path, PathBuf};
use std::process::ExitCode;

use rayon::prelude::*;
use twin_extract::{extract, unzip};

fn main() -> ExitCode {
    let mut all = false;
    let mut files: Vec<PathBuf> = vec![];
    for arg in std::env::args().skip(1) {
        if arg == "--commands" {
            all = true;
        } else if Path::new(&arg).is_dir() {
            files.extend(fs::read_dir(&arg).into_iter().flatten().flatten().map(|e| e.path()).filter(|p| {
                p.extension().is_some_and(|x| x == "zip" || x == "aoe2record")
            }));
        } else {
            files.push(arg.into());
        }
    }
    if files.is_empty() {
        eprintln!("usage: twin-extract [--commands] <replay or folder>...");
        return ExitCode::from(2);
    }
    files.sort();
    let failed = files
        .par_iter()
        .filter(|path| {
            let name = path.file_stem().unwrap_or_default().to_string_lossy().to_string();
            let line = fs::read(path).map_err(Into::into).and_then(unzip).and_then(|b| extract(&name, &b, all)).and_then(|g| Ok(serde_json::to_string(&g)?));
            match line {
                Ok(l) => {
                    let _ = writeln!(std::io::stdout().lock(), "{l}");
                    false
                }
                Err(e) => {
                    eprintln!("skipped {name}: {}", e.to_string().lines().next().unwrap_or(""));
                    true
                }
            }
        })
        .count();
    eprintln!("{} read, {} skipped", files.len() - failed, failed);
    if failed == files.len() { ExitCode::FAILURE } else { ExitCode::SUCCESS }
}
