//! DAV helper: listens to one app (or everything), turns the sound into 9 bars, and hands them to the widget.
//! puzzle-dav start   starts the helper of this user if it is not running, and prints "PORT KEY"
//! GET /next?key=KEY&app=NAME&seq=N waits until there is a new picture, so nothing runs while it is quiet.
//! GET /apps?key=KEY lists the apps that have a sound stream. Only reachable from this computer, and only with the key,
//! which other users and websites do not have. SPDX-License-Identifier: Apache-2.0
use std::f32::consts::PI;
use std::io::{BufRead, BufReader, Read, Write};
use std::net::{TcpListener, TcpStream};
use std::os::unix::fs::OpenOptionsExt;
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::sync::{mpsc, Arc, Condvar, Mutex};
use std::time::{Duration, Instant};

const RATE: usize = 24000;
const FPS: usize = 30;
const N: usize = 2048;
const BARS: usize = 9;

#[derive(Clone, PartialEq)]
struct Stream { id: String, app: String, playing: bool }

struct State { bars: [u8; BARS], seq: u64, want: String, streams: Vec<Stream>, seen: Instant, run: u64 }
type Shared = Arc<(Mutex<State>, Condvar)>;

fn streams() -> Vec<Stream> {
    let out = Command::new("pactl").env("LC_ALL", "C").args(["list", "sink-inputs"]).output();
    let text = out.map(|o| String::from_utf8_lossy(&o.stdout).into_owned()).unwrap_or_default();
    let mut v: Vec<Stream> = vec![];
    for l in text.lines() {
        let t = l.trim();
        if let Some(id) = l.strip_prefix("Sink Input #") { v.push(Stream { id: id.into(), app: String::new(), playing: true }); continue }
        let Some(s) = v.last_mut() else { continue };
        if t == "Corked: yes" { s.playing = false }
        if let Some(n) = t.strip_prefix("application.name = ") {
            let n = n.trim_matches('"');
            // "PipeWire ALSA [plouk]" -> "plouk"
            s.app = match (n.rfind('['), n.rfind(']')) { (Some(a), Some(b)) if a < b => n[a + 1..b].into(), _ => n.into() };
        }
    }
    v.retain(|s| !s.app.is_empty());
    v
}

/// What to listen to: "" = nothing, "@all" = everything, otherwise the number of a stream.
fn choose(want: &str, s: &[Stream]) -> String {
    let on = || s.iter().rev().filter(|x| x.playing);
    if want == "everything" { return if on().next().is_some() { "@all".into() } else { String::new() } }
    if want != "auto" { return on().find(|x| x.app == want).map(|x| x.id.clone()).unwrap_or_default() }
    let score = |x: &&Stream| {
        let a = x.app.to_lowercase(); let has = |l: &[&str]| l.iter().any(|n| a.contains(n));
        if has(&["discord", "vesktop", "zoom", "teams", "plasma", "speech", "notif"]) { 0 }
        else if has(&["plouk", "spotify", "music", "strawberry", "elisa", "rhythmbox", "tidal", "deezer", "vlc", "mpv", "audacious"]) { 3 }
        else if has(&["brave", "chrom", "firefox", "vivaldi", "opera", "edge"]) { 2 } else { 1 }
    };
    let mut best: Option<(&Stream, i32)> = None;
    for x in on() { let n = score(&x); if n > 0 && best.map_or(true, |b| n > b.1) { best = Some((x, n)) } }
    best.map(|b| b.0.id.clone()).unwrap_or_default()
}

fn fft(re: &mut [f32], im: &mut [f32], tw: &[(f32, f32)]) {
    let n = re.len(); let mut j = 0;
    for i in 1..n { let mut b = n >> 1; while j & b != 0 { j ^= b; b >>= 1 } j |= b; if i < j { re.swap(i, j); im.swap(i, j) } }
    let mut len = 2;
    while len <= n {
        let (h, st) = (len / 2, n / len);
        for s in (0..n).step_by(len) { for k in 0..h {
            let (c, d) = tw[k * st]; let (a, b) = (s + k, s + k + h);
            let (x, y) = (re[b] * c - im[b] * d, re[b] * d + im[b] * c);
            re[b] = re[a] - x; im[b] = im[a] - y; re[a] += x; im[a] += y;
        } }
        len *= 2;
    }
}

fn publish(sh: &Shared, run: u64, bars: [u8; BARS]) -> bool {
    let mut s = sh.0.lock().unwrap();
    if s.run != run { return false }
    if s.bars != bars { s.bars = bars; s.seq += 1; sh.1.notify_all() }
    true
}

fn listen(sh: Shared, run: u64, mut out: impl Read) {
    let hop = RATE / FPS; let mut raw = vec![0u8; hop * 2]; let mut buf = vec![0f32; N];
    let win: Vec<f32> = (0..N).map(|i| 0.5 - 0.5 * (2.0 * PI * i as f32 / N as f32).cos()).collect();
    let tw: Vec<(f32, f32)> = (0..N / 2).map(|i| { let a = -2.0 * PI * i as f32 / N as f32; (a.cos(), a.sin()) }).collect();
    let edge: Vec<usize> = (0..=BARS).map(|i| ((50.0 * (10000f32 / 50.0).powf(i as f32 / BARS as f32)) * N as f32 / RATE as f32).round() as usize).collect();
    let (mut now, mut top) = ([0f32; BARS], 0.02f32);
    while out.read_exact(&mut raw).is_ok() {
        buf.copy_within(hop.., 0);
        for (i, b) in raw.chunks_exact(2).enumerate() { buf[N - hop + i] = i16::from_le_bytes([b[0], b[1]]) as f32 / 32768.0 }
        let mut lev = [0f32; BARS];
        if buf.iter().any(|x| x.abs() > 0.0005) {
            let mut re: Vec<f32> = buf.iter().zip(&win).map(|(a, b)| a * b).collect(); let mut im = vec![0f32; N];
            fft(&mut re, &mut im, &tw);
            for b in 0..BARS {
                let (lo, hi) = (edge[b], edge[b + 1].max(edge[b] + 1));
                let m = (lo..hi).map(|k| re[k].hypot(im[k])).fold(0.0, f32::max) / (N as f32 / 4.0);
                lev[b] = m * (1.0 + b as f32 * 0.55); // high notes are quieter in music, lift them
            }
        }
        let max = lev.iter().cloned().fold(0.0, f32::max);
        top = if max > top { top + (max - top) * 0.4 } else { (top * 0.997).max(0.02) };
        for b in 0..BARS { let v = (lev[b] / top).min(1.0).powf(0.7); now[b] = if v > now[b] { now[b] + (v - now[b]) * 0.7 } else { (now[b] * 0.86).max(v) } }
        if !publish(&sh, run, now.map(|v| (v * 100.0) as u8)) { return }
    }
}

fn manage(sh: Shared, rx: mpsc::Receiver<()>) {
    let mut cur = String::new(); let mut child: Option<Child> = None;
    loop {
        let s = streams();
        let want = { let mut st = sh.0.lock().unwrap(); st.streams = s.clone(); st.want.clone() };
        let next = choose(&want, &s);
        let dead = child.as_mut().map_or(false, |c| c.try_wait().map_or(true, |x| x.is_some()));
        if next != cur || (dead && !next.is_empty()) {
            if let Some(mut c) = child.take() { let _ = c.kill(); let _ = c.wait(); }
            let run = { let mut st = sh.0.lock().unwrap(); st.run += 1; st.run };
            cur = next;
            if cur.is_empty() { publish(&sh, run, [0; BARS]); }
            else {
                let mut c = Command::new("parec");
                c.args(["--raw", "--format=s16le", "--channels=1", "--latency-msec=30", "--client-name=DAV", "--stream-name=DAV"]).arg(format!("--rate={RATE}"));
                if cur == "@all" { c.arg("--device=@DEFAULT_MONITOR@"); } else { c.arg(format!("--monitor-stream={cur}")); }
                if let Ok(mut c) = c.stdin(Stdio::null()).stdout(Stdio::piped()).stderr(Stdio::null()).spawn() {
                    let (o, h) = (c.stdout.take().unwrap(), sh.clone()); std::thread::spawn(move || listen(h, run, o)); child = Some(c);
                }
            }
        }
        if rx.recv().is_err() { return }
        std::thread::sleep(Duration::from_millis(150)); while rx.try_recv().is_ok() {}
    }
}

fn url(s: &str) -> String {
    let b = s.as_bytes(); let (mut o, mut i) = (vec![], 0);
    while i < b.len() { match (b[i], b.get(i + 1..i + 3).and_then(|h| std::str::from_utf8(h).ok()).and_then(|h| u8::from_str_radix(h, 16).ok())) { (b'%', Some(c)) => { o.push(c); i += 3 } (c, _) => { o.push(c); i += 1 } } }
    String::from_utf8_lossy(&o).into_owned()
}

fn serve(sh: Shared, tx: mpsc::Sender<()>, c: TcpStream, host: Arc<String>, key: Arc<String>) -> Option<()> {
    let _ = c.set_nodelay(true); let mut w = c.try_clone().ok()?; let mut r = BufReader::new(c);
    loop {
        let mut first = String::new(); if r.read_line(&mut first).ok()? == 0 { return None }
        let mut local = false;
        loop { let mut l = String::new(); if r.read_line(&mut l).ok()? == 0 { return None } let l = l.trim().to_lowercase(); if l.is_empty() { break } if l == *host { local = true } }
        if !local { return None } // a website that pretends to be this address gets nothing
        let path = first.split(' ').nth(1)?; let (path, q) = path.split_once('?').unwrap_or((path, ""));
        let get = |k: &str| q.split('&').find_map(|p| p.strip_prefix(k)?.strip_prefix('=')).map(url).unwrap_or_default();
        if get("key") != *key { return None }
        let mut s = sh.0.lock().unwrap(); s.seen = Instant::now();
        let body = if path == "/apps" {
            let mut a: Vec<String> = s.streams.iter().map(|x| x.app.clone()).collect(); a.sort(); a.dedup(); a.join("\n")
        } else {
            let (app, seq) = (get("app"), get("seq").parse::<u64>().unwrap_or(0));
            if !app.is_empty() && s.want != app { s.want = app; let _ = tx.send(()); }
            let end = Instant::now() + Duration::from_secs(20);
            while s.seq == seq && Instant::now() < end { s = sh.1.wait_timeout(s, end - Instant::now()).unwrap().0 }
            s.seen = Instant::now();
            format!("{};{}", s.seq, s.bars.map(|b| b.to_string()).join(","))
        };
        drop(s);
        write!(w, "HTTP/1.1 200 OK\r\nContent-Type: text/plain; charset=utf-8\r\nContent-Length: {}\r\n\r\n{}", body.len(), body).ok()?;
    }
}

/// Is the helper that wrote this line still there?
fn answers(line: &str) -> bool {
    let Some((port, key)) = line.trim().split_once(' ') else { return false };
    let Ok(port) = port.parse::<u16>() else { return false };
    let Ok(mut c) = TcpStream::connect_timeout(&([127, 0, 0, 1], port).into(), Duration::from_secs(1)) else { return false };
    let _ = c.set_read_timeout(Some(Duration::from_secs(1)));
    let mut b = [0u8; 12];
    write!(c, "GET /apps?key={key} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n\r\n").is_ok() && c.read_exact(&mut b).is_ok() && &b == b"HTTP/1.1 200"
}

fn main() {
    let dir = std::env::var_os("XDG_RUNTIME_DIR").map(PathBuf::from).unwrap_or_else(|| { eprintln!("puzzle-dav: no XDG_RUNTIME_DIR"); std::process::exit(1) });
    let file = dir.join("puzzle-dav");
    match std::env::args().nth(1).as_deref() {
        Some("start") => {
            let mut line = std::fs::read_to_string(&file).unwrap_or_default();
            if !answers(&line) {
                line.clear();
                let c = Command::new("/proc/self/exe").arg("serve").stdin(Stdio::null()).stdout(Stdio::piped()).stderr(Stdio::null()).spawn();
                if let Ok(mut c) = c { let _ = BufReader::new(c.stdout.take().unwrap()).read_line(&mut line); }
            }
            print!("{line}");
            std::process::exit(line.is_empty() as i32)
        }
        Some("serve") => {}
        _ => { eprintln!("usage: puzzle-dav start"); std::process::exit(2) }
    }
    let Ok(l) = TcpListener::bind(("127.0.0.1", 0)) else { return };
    let port = l.local_addr().unwrap().port();
    let mut raw = [0u8; 16];
    if std::fs::File::open("/dev/urandom").and_then(|mut f| f.read_exact(&mut raw)).is_err() { return }
    let key: String = raw.iter().map(|b| format!("{b:02x}")).collect();
    let line = format!("{port} {key}\n"); let new = dir.join(format!("puzzle-dav.{port}"));
    let _ = std::fs::OpenOptions::new().write(true).create(true).truncate(true).mode(0o600).open(&new)
        .and_then(|mut f| f.write_all(line.as_bytes())).and_then(|_| std::fs::rename(&new, &file));
    print!("{line}"); let _ = std::io::stdout().flush();
    let (host, key) = (Arc::new(format!("host: 127.0.0.1:{port}")), Arc::new(key));
    let sh: Shared = Arc::new((Mutex::new(State { bars: [0; BARS], seq: 1, want: "auto".into(), streams: vec![], seen: Instant::now(), run: 0 }), Condvar::new()));
    let (tx, rx) = mpsc::channel();
    { let sh = sh.clone(); std::thread::spawn(move || manage(sh, rx)); }
    { let tx = tx.clone(); std::thread::spawn(move || loop { // tells us when an app starts or stops playing
        if let Ok(mut c) = Command::new("pactl").env("LC_ALL", "C").arg("subscribe").stdin(Stdio::null()).stdout(Stdio::piped()).stderr(Stdio::null()).spawn() {
            for l in BufReader::new(c.stdout.take().unwrap()).lines().map_while(Result::ok) { if l.contains("sink-input") || l.contains("on server") { let _ = tx.send(()); } }
            let _ = c.kill(); let _ = c.wait();
        }
        std::thread::sleep(Duration::from_secs(3)); let _ = tx.send(());
    }); }
    { let (sh, tx) = (sh.clone(), tx.clone()); std::thread::spawn(move || loop { // widget gone (it asks every 20 s): stop
        std::thread::sleep(Duration::from_secs(3));
        let mut s = sh.0.lock().unwrap(); if s.seen.elapsed() < Duration::from_secs(25) { continue }
        s.want = "\n".into(); drop(s); let _ = tx.send(()); // no app has this name: ends parec too
        std::thread::sleep(Duration::from_secs(1)); std::process::exit(0)
    }); }
    for c in l.incoming().flatten() { let (sh, tx, h, k) = (sh.clone(), tx.clone(), host.clone(), key.clone()); std::thread::spawn(move || serve(sh, tx, c, h, k)); }
}
