//! Differential test: the same log through the C decoder and through this crate.
//!
//! `testdata/sim_drive.expected` is the output of `tests/reference/pmac_ref.c`, which
//! runs `testdata/sim_drive.log` through `speaker/pmac.c` and builds the telemetry
//! message as `wheel_link/can2wheel.c` does. This test replays the log through the
//! Rust crate in the same way and must print the same text: how every line is read,
//! the whole decoder state after every frame (raw values, and engineering values bit
//! for bit), and the 52 bytes of every message.
//!
//! `scripts/make_expected.sh` rebuilds the expected file from the C code.

use std::fmt::Write;
use std::time::Duration;

use pmac::{candump, Decoder, FrameKind, Signal, Telemetry};

const LOG: &str = include_str!("../../../testdata/sim_drive.log");
const EXPECTED: &str = include_str!("../../../testdata/sim_drive.expected");

/// The same schedule as `pmac_ref.c`: a message every 50 ms, the first one 7 ms
/// after the first frame, and for 5.5 s after the last frame.
const TICK_OFFSET: Duration = Duration::from_millis(7);
const TICK_PERIOD: Duration = Duration::from_millis(50);
const TAIL: Duration = Duration::from_millis(5500);

fn join<T: ToString>(items: impl IntoIterator<Item = T>) -> String {
    items.into_iter().map(|item| item.to_string()).collect::<Vec<_>>().join(",")
}

fn state_line(decoder: &Decoder) -> String {
    let (code, register, fault_id) =
        decoder.emergency().map_or((0, 0, 0), |e| (e.code, e.register, e.fault_id));
    let nmt = decoder.heartbeat().map_or(-1, |hb| i32::from(hb.state));
    let signals = join(Signal::ALL.map(|signal| match decoder.sample(signal) {
        Some(s) => format!("{}:{:016x}", s.raw, s.value.to_bits()),
        None => "-".to_string(),
    }));
    format!(
        " sync={} tpdo={} lenerr={} emcy={}:{code:04x}:{register:02x}:{fault_id:04x} nmt={nmt} sig={signals}",
        decoder.sync_count(),
        join(decoder.tpdo_count()),
        join(decoder.length_errors()),
        decoder.emergency_count(),
    )
}

fn message_line(decoder: &Decoder, now: Duration, seq: u32) -> String {
    let mut line = format!("M {seq} ");
    for byte in Telemetry::from_decoder(decoder, now, seq).to_bytes() {
        write!(line, "{byte:02x}").unwrap();
    }
    line
}

fn replay(log: &str) -> Vec<String> {
    let mut decoder = Decoder::new(1);
    let mut out = Vec::new();
    let mut next_tick: Option<Duration> = None;
    let mut last = Duration::ZERO;
    let mut seq = 0;

    for (index, line) in log.lines().enumerate() {
        let number = index + 1;
        let frame = match candump::parse_line(line) {
            Ok(Some(frame)) => frame,
            Ok(None) => {
                out.push(format!("{number} SKIP"));
                continue;
            }
            Err(_) => {
                out.push(format!("{number} BAD"));
                continue;
            }
        };

        // The messages due before this frame, built from the state before it.
        let tick = next_tick.get_or_insert(frame.at + TICK_OFFSET);
        while *tick <= frame.at {
            out.push(message_line(&decoder, *tick, seq));
            seq += 1;
            *tick += TICK_PERIOD;
        }

        let kind = match decoder.feed(frame.at, frame.id, frame.data()) {
            FrameKind::Other => "OTHER".to_string(),
            FrameKind::Sync => "SYNC".to_string(),
            FrameKind::Tpdo(k) => format!("TPDO {k}"),
            FrameKind::Emergency => "EMCY".to_string(),
            FrameKind::Heartbeat => "HEARTBEAT".to_string(),
            FrameKind::Nmt => "NMT".to_string(),
        };
        out.push(format!("{number} {kind}{}", state_line(&decoder)));
        last = frame.at;
    }

    if let Some(mut tick) = next_tick {
        while tick <= last + TAIL {
            out.push(message_line(&decoder, tick, seq));
            seq += 1;
            tick += TICK_PERIOD;
        }
    }
    out
}

#[test]
fn rust_decoder_matches_the_c_decoder_on_the_drive_log() {
    let ours = replay(LOG);
    let theirs: Vec<&str> = EXPECTED.lines().collect();

    for (i, (rust, c)) in ours.iter().zip(&theirs).enumerate() {
        assert_eq!(rust, c, "first difference at line {} of the expected file", i + 1);
    }
    assert_eq!(ours.len(), theirs.len(), "the two outputs have different lengths");
}

/// Guards the test itself: the log must exercise what it is there to exercise.
#[test]
fn drive_log_covers_the_cases_it_is_meant_to() {
    let lines = replay(LOG);
    let count = |what: &str| lines.iter().filter(|l| l.contains(what)).count();

    for kind in [" SYNC ", " TPDO 0 ", " TPDO 1 ", " TPDO 2 ", " TPDO 3 ", " TPDO 4 ", " EMCY "] {
        assert!(count(kind) > 0, "no{kind}frame in the log");
    }
    for kind in [" HEARTBEAT ", " NMT ", " OTHER ", " SKIP", " BAD"] {
        assert!(count(kind) > 0, "no{kind}line in the log");
    }
    // Every TPDO arrives at least once with a wrong length.
    let last_frame = lines.iter().rev().find(|l| l.contains(" lenerr=")).unwrap();
    assert!(!last_frame.contains("lenerr=0") && !last_frame.contains(",0 emcy="), "{last_frame}");

    // Messages with every value fresh, with none, with and without a heartbeat and a fault.
    let messages: Vec<Telemetry> = lines
        .iter()
        .filter_map(|l| l.strip_prefix("M "))
        .map(|l| {
            let hex = l.split(' ').nth(1).unwrap();
            let bytes: Vec<u8> = (0..hex.len() / 2)
                .map(|i| u8::from_str_radix(&hex[2 * i..2 * i + 2], 16).unwrap())
                .collect();
            Telemetry::from_bytes(&bytes).unwrap()
        })
        .collect();
    assert!(messages.iter().any(|m| m.valid == 0x1FF));
    assert!(messages.iter().any(|m| m.valid == 0 && m.values.iter().any(|v| *v != 0.0)));
    assert!(messages.iter().any(|m| m.valid == 0x001));
    assert!(messages.iter().any(|m| m.nmt == Telemetry::NMT_NONE && m.seq > 0));
    assert!(messages.iter().any(|m| m.nmt == 0x05));
    assert!(messages.iter().any(|m| m.fault_id == 0x4884 && m.emcy_code == 0x4210));
    assert!(messages.iter().any(|m| m.fault_id == 0 && m.emcy_code == 0x3210));
    assert!(messages.windows(2).all(|pair| pair[1].seq == pair[0].seq + 1));
}
