//! The telemetry message: 52 bytes, shared with the steering wheel and the M33.
//!
//! The layout is `pmac_telem_t` of `vtx/mavlink_vtx/comms/pmac_telem.h`, a packed C
//! struct sent as it is in memory on little-endian machines:
//!
//! | Bytes | Field | |
//! |---|---|---|
//! | 0-1 | magic | 0x4D50, "PM" |
//! | 2 | version | 1 |
//! | 3 | nmt | heartbeat state, 0xFF = none |
//! | 4-7 | seq | +1 per message |
//! | 8-11 | valid | bit n set: value n is fresh |
//! | 12-13 | fault id | Sevcon fault of an active emergency, 0 = none |
//! | 14-15 | emergency code | CANopen code of an active emergency, 0 = none |
//! | 16-51 | values | nine 32-bit floats, in the order of [`TelemValue`] |
//!
//! Here the bytes are written one field at a time, so the layout does not depend on
//! how the compiler lays out a struct or on the byte order of the machine.

use core::fmt;
use core::time::Duration;

use crate::decoder::Decoder;
use crate::map::Signal;

/// A value older than this is not marked valid: about 12 missed 40 ms cycles.
pub const VALUE_STALE: Duration = Duration::from_millis(500);
/// A heartbeat older than this is reported as none.
pub const NMT_STALE: Duration = Duration::from_secs(5);
/// UDP port the steering wheel listens on.
pub const UDP_PORT: u16 = 4210;

/// One slot of the message's value array. The order is the order on the wire.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub enum TelemValue {
    /// Motor speed, rpm.
    SpeedRpm,
    /// Torque as a fraction of the rated torque.
    TorquePu,
    /// Battery current, A.
    BatteryA,
    /// DC-link capacitor voltage, V.
    CapV,
    /// Motor temperature, degrees Celsius.
    MotorC,
    /// Heatsink temperature, degrees Celsius.
    HeatsinkC,
    /// q-axis current, A.
    IqA,
    /// d-axis current, A.
    IdA,
    /// Modulation depth, %.
    ModulationPct,
}

impl TelemValue {
    /// How many values the message carries.
    pub const COUNT: usize = 9;

    /// Every value, in the order of the message.
    pub const ALL: [TelemValue; TelemValue::COUNT] = [
        TelemValue::SpeedRpm,
        TelemValue::TorquePu,
        TelemValue::BatteryA,
        TelemValue::CapV,
        TelemValue::MotorC,
        TelemValue::HeatsinkC,
        TelemValue::IqA,
        TelemValue::IdA,
        TelemValue::ModulationPct,
    ];

    /// Position of the value in the message.
    pub const fn index(self) -> usize {
        self as usize
    }

    /// The decoder signal the value is taken from.
    pub const fn signal(self) -> Signal {
        match self {
            TelemValue::SpeedRpm => Signal::Speed,
            TelemValue::TorquePu => Signal::Torque,
            TelemValue::BatteryA => Signal::BatteryCurrent,
            TelemValue::CapV => Signal::CapVoltage,
            TelemValue::MotorC => Signal::MotorTemp,
            TelemValue::HeatsinkC => Signal::HeatsinkTemp,
            TelemValue::IqA => Signal::Iq,
            TelemValue::IdA => Signal::Id,
            TelemValue::ModulationPct => Signal::Modulation,
        }
    }
}

/// One telemetry message.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Telemetry {
    /// Heartbeat state of the controller, or [`Telemetry::NMT_NONE`].
    pub nmt: u8,
    /// Sequence number: +1 per message sent, so the receiver can count gaps.
    pub seq: u32,
    /// Bit n set: `values[n]` was received and is fresh.
    pub valid: u32,
    /// Sevcon fault id of an active emergency, 0 = none.
    pub fault_id: u16,
    /// CANopen error code of an active emergency, 0 = none.
    pub emcy_code: u16,
    /// The values, indexed by [`TelemValue::index`].
    pub values: [f32; TelemValue::COUNT],
}

/// Why bytes were not accepted as a telemetry message.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum TelemError {
    /// Not [`Telemetry::SIZE`] bytes; holds the length received.
    Length(usize),
    /// The first two bytes are not the magic number; holds what they were.
    Magic(u16),
    /// A version this code does not know; holds the version.
    Version(u8),
}

impl fmt::Display for TelemError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match *self {
            TelemError::Length(n) => write!(f, "{n} bytes, a message has {}", Telemetry::SIZE),
            TelemError::Magic(m) => write!(f, "magic 0x{m:04X}, not 0x{:04X}", Telemetry::MAGIC),
            TelemError::Version(v) => write!(f, "version {v}, not {}", Telemetry::VERSION),
        }
    }
}

impl core::error::Error for TelemError {}

impl Telemetry {
    /// Bytes of one message: a 16-byte header and nine floats.
    pub const SIZE: usize = 16 + 4 * TelemValue::COUNT;
    /// First two bytes of every message: "PM" read as a little-endian number.
    pub const MAGIC: u16 = 0x4D50;
    /// Version of the layout.
    pub const VERSION: u8 = 1;
    /// `nmt` when no heartbeat was seen, or the last one is too old.
    pub const NMT_NONE: u8 = 0xFF;

    /// Builds the message from what the decoder holds at time `now`.
    ///
    /// A value is always sent, 0 if it was never received, and its valid bit is
    /// set only if it arrived less than [`VALUE_STALE`] ago. The heartbeat state
    /// is sent only if it arrived less than [`NMT_STALE`] ago.
    pub fn from_decoder(decoder: &Decoder, now: Duration, seq: u32) -> Self {
        let nmt = match decoder.heartbeat() {
            Some(hb) if now.saturating_sub(hb.at) < NMT_STALE => hb.state,
            _ => Telemetry::NMT_NONE,
        };
        let (fault_id, emcy_code) = match decoder.active_fault() {
            Some(fault) => (fault.fault_id, fault.code),
            None => (0, 0),
        };

        let mut valid = 0;
        let mut values = [0.0; TelemValue::COUNT];
        for slot in TelemValue::ALL {
            if let Some(sample) = decoder.sample(slot.signal()) {
                // The wire format is a 32-bit float; the nearest one is sent.
                values[slot.index()] = sample.value as f32;
                if now.saturating_sub(sample.at) < VALUE_STALE {
                    valid |= 1 << slot.index();
                }
            }
        }
        Telemetry { nmt, seq, valid, fault_id, emcy_code, values }
    }

    /// The value in a slot, or `None` if its valid bit is not set.
    pub fn get(&self, slot: TelemValue) -> Option<f32> {
        (self.valid & (1 << slot.index()) != 0).then(|| self.values[slot.index()])
    }

    /// The message as it goes on the wire.
    pub fn to_bytes(&self) -> [u8; Telemetry::SIZE] {
        let mut out = [0; Telemetry::SIZE];
        out[0..2].copy_from_slice(&Telemetry::MAGIC.to_le_bytes());
        out[2] = Telemetry::VERSION;
        out[3] = self.nmt;
        out[4..8].copy_from_slice(&self.seq.to_le_bytes());
        out[8..12].copy_from_slice(&self.valid.to_le_bytes());
        out[12..14].copy_from_slice(&self.fault_id.to_le_bytes());
        out[14..16].copy_from_slice(&self.emcy_code.to_le_bytes());
        for (chunk, value) in out[16..].as_chunks_mut::<4>().0.iter_mut().zip(self.values) {
            *chunk = value.to_le_bytes();
        }
        out
    }

    /// Reads a message back, as a receiver does.
    pub fn from_bytes(bytes: &[u8]) -> Result<Self, TelemError> {
        let bytes: &[u8; Telemetry::SIZE] =
            bytes.try_into().map_err(|_| TelemError::Length(bytes.len()))?;
        let u16_at = |i: usize| u16::from_le_bytes([bytes[i], bytes[i + 1]]);
        let u32_at =
            |i: usize| u32::from_le_bytes([bytes[i], bytes[i + 1], bytes[i + 2], bytes[i + 3]]);

        if u16_at(0) != Telemetry::MAGIC {
            return Err(TelemError::Magic(u16_at(0)));
        }
        if bytes[2] != Telemetry::VERSION {
            return Err(TelemError::Version(bytes[2]));
        }
        let mut values = [0.0; TelemValue::COUNT];
        for (i, value) in values.iter_mut().enumerate() {
            *value = f32::from_bits(u32_at(16 + 4 * i));
        }
        Ok(Telemetry {
            nmt: bytes[3],
            seq: u32_at(4),
            valid: u32_at(8),
            fault_id: u16_at(12),
            emcy_code: u16_at(14),
            values,
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const T0: Duration = Duration::from_secs(100);

    fn ms(n: u64) -> Duration {
        Duration::from_millis(n)
    }

    #[test]
    fn empty_decoder_sends_nothing_valid() {
        let m = Telemetry::from_decoder(&Decoder::new(1), T0, 7);
        assert_eq!(m.nmt, Telemetry::NMT_NONE);
        assert_eq!((m.seq, m.valid, m.fault_id, m.emcy_code), (7, 0, 0, 0));
        assert_eq!(m.values, [0.0; 9]);
        assert_eq!(m.get(TelemValue::SpeedRpm), None);
    }

    #[test]
    fn values_come_from_their_signals() {
        let mut d = Decoder::new(1);
        d.feed(T0, 0x391, &[0x00, 0x00, 0x00, 0x00, 0x20, 0x00, 0x40, 0x00]); // Id 2 A, Iq 4 A
        d.feed(T0, 0x330, &[0, 0, 0, 0, 0xFF, 0x00, 0, 0]); // modulation 100 %
        d.feed(T0, 0x411, &[0, 0, 0, 0, 0, 0, 60, 0]); // motor 60 degC
        d.feed(T0, 0x271, &[0x40, 0x03, 35, 0x90, 0x01, 0xF4, 0x01]); // 52 V, 35 degC, 25 A, 0.5
        d.feed(T0, 0x454, &[0x01, 0x08, 0x0D, 0x00, 0x00]); // 3336 rpm

        let m = Telemetry::from_decoder(&d, T0, 0);
        assert_eq!(m.valid, 0x1FF);
        assert_eq!(m.values, [3336.0, 0.5, 25.0, 52.0, 60.0, 35.0, 4.0, 2.0, 100.0]);
        assert_eq!(m.get(TelemValue::CapV), Some(52.0));
    }

    #[test]
    fn value_goes_stale_after_half_a_second_but_is_still_sent() {
        let mut d = Decoder::new(1);
        d.feed(T0, 0x454, &[0x00, 0xE8, 0x03, 0x00, 0x00]);

        let fresh = Telemetry::from_decoder(&d, T0 + ms(499), 0);
        assert_eq!(fresh.get(TelemValue::SpeedRpm), Some(1000.0));

        let stale = Telemetry::from_decoder(&d, T0 + ms(500), 0);
        assert_eq!(stale.valid, 0);
        assert_eq!(stale.values[TelemValue::SpeedRpm.index()], 1000.0);
    }

    #[test]
    fn heartbeat_goes_stale_after_five_seconds() {
        let mut d = Decoder::new(1);
        d.feed(T0, 0x701, &[0x05]);
        assert_eq!(Telemetry::from_decoder(&d, T0 + ms(4999), 0).nmt, 0x05);
        assert_eq!(Telemetry::from_decoder(&d, T0 + ms(5000), 0).nmt, Telemetry::NMT_NONE);
    }

    #[test]
    fn fault_is_reported_until_it_is_cleared() {
        let mut d = Decoder::new(1);
        d.feed(T0, 0x081, &[0x10, 0x42, 0x01, 0x84, 0x48, 0, 0, 0]);
        let m = Telemetry::from_decoder(&d, T0 + ms(60_000), 0);
        assert_eq!((m.fault_id, m.emcy_code), (0x4884, 0x4210));

        d.feed(T0, 0x081, &[0; 8]);
        let m = Telemetry::from_decoder(&d, T0, 0);
        assert_eq!((m.fault_id, m.emcy_code), (0, 0));
    }

    #[test]
    fn bytes_read_back_to_the_same_message() {
        let m = Telemetry {
            nmt: 0x7F,
            seq: 0xDEAD_BEEF,
            valid: 0x155,
            fault_id: 0x4884,
            emcy_code: 0x4210,
            values: [-1.5, 0.25, f32::MAX, f32::MIN_POSITIVE, 0.0, -0.0, 1e-3, 3336.0, 100.0],
        };
        assert_eq!(Telemetry::from_bytes(&m.to_bytes()), Ok(m));
    }

    #[test]
    fn refuses_bytes_that_are_not_a_message() {
        let good = Telemetry::from_decoder(&Decoder::new(1), T0, 0).to_bytes();
        assert_eq!(Telemetry::from_bytes(&good[..51]), Err(TelemError::Length(51)));
        assert_eq!(Telemetry::from_bytes(&[0; 60]), Err(TelemError::Length(60)));

        let mut bad = good;
        bad[0] = 0x51;
        assert_eq!(Telemetry::from_bytes(&bad), Err(TelemError::Magic(0x4D51)));

        let mut bad = good;
        bad[2] = 2;
        let err = Telemetry::from_bytes(&bad).unwrap_err();
        assert_eq!(err, TelemError::Version(2));
        assert_eq!(err.to_string(), "version 2, not 1");
    }
}
