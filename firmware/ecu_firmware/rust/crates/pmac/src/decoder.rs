//! The decoder: CAN frames in, the controller's latest values out.

use core::time::Duration;

use crate::map::{Signal, TPDOS};

/// CANopen: network management commands.
const COB_NMT: u16 = 0x000;
/// CANopen: the SYNC object. The emergency object of node n is 0x080 + n.
const COB_SYNC: u16 = 0x080;
/// CANopen: the heartbeat of node n is 0x700 + n.
const COB_HEARTBEAT: u16 = 0x700;

/// What a frame turned out to be.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum FrameKind {
    /// None of the frames below.
    Other,
    /// The SYNC object.
    Sync,
    /// A TPDO; the number is its position in [`TPDOS`].
    Tpdo(usize),
    /// An emergency object of the controller.
    Emergency,
    /// A heartbeat of the controller.
    Heartbeat,
    /// A network management command.
    Nmt,
}

/// The last value received for a signal.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Sample {
    /// The value as it was in the frame.
    pub raw: i32,
    /// The value in engineering units: raw × the field's scale.
    pub value: f64,
    /// When it arrived.
    pub at: Duration,
}

/// The last emergency object received.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Emergency {
    /// CANopen emergency error code. 0x0000 means the fault was cleared.
    pub code: u16,
    /// Error register (object 1001h).
    pub register: u8,
    /// Sevcon fault identifier, 0 if the frame was too short to carry one.
    pub fault_id: u16,
    /// When it arrived.
    pub at: Duration,
}

/// The last heartbeat received.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Heartbeat {
    /// NMT state: 0x00 boot-up, 0x04 Stopped, 0x05 Operational, 0x7F Pre-operational.
    pub state: u8,
    /// When it arrived.
    pub at: Duration,
}

/// State of the decoder for one controller.
///
/// Times are a [`Duration`] since any fixed moment the caller chooses, as long as
/// it is the same clock for every call.
#[derive(Clone, Debug, PartialEq)]
pub struct Decoder {
    node: u8,
    samples: [Option<Sample>; Signal::COUNT],
    tpdo_count: [u64; TPDOS.len()],
    length_errors: [u64; TPDOS.len()],
    sync_count: u64,
    heartbeat: Option<Heartbeat>,
    emergency: Option<Emergency>,
    emergency_count: u64,
}

impl Decoder {
    /// A decoder for the controller with CANopen node id `node` (1 to 127).
    pub const fn new(node: u8) -> Self {
        Decoder {
            node,
            samples: [None; Signal::COUNT],
            tpdo_count: [0; TPDOS.len()],
            length_errors: [0; TPDOS.len()],
            sync_count: 0,
            heartbeat: None,
            emergency: None,
            emergency_count: 0,
        }
    }

    /// Takes one data frame with a standard (11-bit) identifier, received at `at`.
    ///
    /// The caller leaves out remote, error and extended-id frames. A TPDO shorter
    /// than its map updates the fields that fit and keeps the previous value of
    /// the others; a TPDO of any other length than the map's is counted in
    /// [`Decoder::length_errors`].
    pub fn feed(&mut self, at: Duration, id: u16, data: &[u8]) -> FrameKind {
        if id == COB_SYNC && data.is_empty() {
            self.sync_count += 1;
            return FrameKind::Sync;
        }

        if let Some(k) = TPDOS.iter().position(|tpdo| tpdo.cob_id == id) {
            let tpdo = &TPDOS[k];
            if data.len() != tpdo.len() {
                self.length_errors[k] += 1;
            }
            let mut offset = 0;
            for field in tpdo.fields {
                let width = field.ty.width();
                let bytes = data.get(offset..offset + width);
                if let Some(raw) = bytes.and_then(|b| field.ty.read(b)) {
                    let value = f64::from(raw) * field.scale;
                    self.samples[field.signal.index()] = Some(Sample { raw, value, at });
                }
                offset += width;
            }
            self.tpdo_count[k] += 1;
            return FrameKind::Tpdo(k);
        }

        let node = u16::from(self.node);
        match *data {
            // Bytes 0-1 error code, byte 2 error register, bytes 3-7 manufacturer
            // specific. Sevcon puts its own fault identifier in bytes 3-4.
            [c0, c1, register, ref rest @ ..] if id == COB_SYNC + node => {
                let fault_id = match *rest {
                    [f0, f1, ..] => u16::from_le_bytes([f0, f1]),
                    _ => 0,
                };
                self.emergency_count += 1;
                self.emergency =
                    Some(Emergency { code: u16::from_le_bytes([c0, c1]), register, fault_id, at });
                FrameKind::Emergency
            }
            // Bit 7 of the state byte is the toggle bit of node guarding.
            [state, ..] if id == COB_HEARTBEAT + node => {
                self.heartbeat = Some(Heartbeat { state: state & 0x7F, at });
                FrameKind::Heartbeat
            }
            [_, _] if id == COB_NMT => FrameKind::Nmt,
            _ => FrameKind::Other,
        }
    }

    /// The node id this decoder listens to.
    pub const fn node(&self) -> u8 {
        self.node
    }

    /// The last sample of a signal, or `None` if it was never received.
    pub const fn sample(&self, signal: Signal) -> Option<Sample> {
        self.samples[signal.index()]
    }

    /// The last value of a signal in engineering units, however old it is.
    pub fn value(&self, signal: Signal) -> Option<f64> {
        self.sample(signal).map(|s| s.value)
    }

    /// The last value of a signal, if it arrived less than `max_age` before `now`.
    pub fn fresh_value(&self, signal: Signal, now: Duration, max_age: Duration) -> Option<f64> {
        self.sample(signal).filter(|s| now.saturating_sub(s.at) < max_age).map(|s| s.value)
    }

    /// The last heartbeat, or `None` if none was received.
    pub const fn heartbeat(&self) -> Option<Heartbeat> {
        self.heartbeat
    }

    /// The last emergency object, or `None` if none was received.
    pub const fn emergency(&self) -> Option<Emergency> {
        self.emergency
    }

    /// The fault that is active now: the last emergency object, unless its code
    /// is 0x0000, which the controller sends when the fault is cleared.
    pub fn active_fault(&self) -> Option<Emergency> {
        self.emergency.filter(|e| e.code != 0)
    }

    /// How many emergency objects were received.
    pub const fn emergency_count(&self) -> u64 {
        self.emergency_count
    }

    /// How many SYNC objects were received.
    pub const fn sync_count(&self) -> u64 {
        self.sync_count
    }

    /// Frames received per TPDO, in the order of [`TPDOS`].
    pub const fn tpdo_count(&self) -> &[u64; TPDOS.len()] {
        &self.tpdo_count
    }

    /// Frames per TPDO whose length was not the one its map implies.
    pub const fn length_errors(&self) -> &[u64; TPDOS.len()] {
        &self.length_errors
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const T0: Duration = Duration::from_millis(1000);

    fn fed(id: u16, data: &[u8]) -> Decoder {
        let mut decoder = Decoder::new(1);
        decoder.feed(T0, id, data);
        decoder
    }

    #[test]
    fn currents_scale_by_a_sixteenth() {
        // Id* = 16, Iq* = -16, Id = 1, Iq = 32767 raw.
        let d = fed(0x391, &[0x10, 0x00, 0xF0, 0xFF, 0x01, 0x00, 0xFF, 0x7F]);
        assert_eq!(d.value(Signal::IdTarget), Some(1.0));
        assert_eq!(d.value(Signal::IqTarget), Some(-1.0));
        assert_eq!(d.value(Signal::Id), Some(0.0625));
        assert_eq!(d.value(Signal::Iq), Some(2047.9375));
        assert_eq!(d.sample(Signal::Iq), Some(Sample { raw: 32767, value: 2047.9375, at: T0 }));
    }

    #[test]
    fn modulation_reaches_100_percent_and_inductance_is_unsigned() {
        let d = fed(0x330, &[0x00, 0x00, 0x00, 0x00, 0xFF, 0x00, 0xFF, 0xFF]);
        assert_eq!(d.value(Signal::Modulation), Some(100.0));
        // 65535 × 2^-24 H, in microhenry. As a signed field it would be -0.06.
        let inductance = d.value(Signal::Inductance).unwrap();
        assert!((inductance - 3906.19).abs() < 0.01, "{inductance}");
    }

    #[test]
    fn field_weakening_values_are_unsigned_and_temperature_signed() {
        let d = fed(0x411, &[0xFF, 0xFF, 0x00, 0x00, 0x00, 0x80, 0xD8, 0xFF]);
        assert_eq!(d.value(Signal::VlimCircle), Some(65535.0));
        assert_eq!(d.value(Signal::MaxFluxCurrent), Some(0.0));
        assert_eq!(d.value(Signal::MaxIq), Some(32768.0));
        assert_eq!(d.value(Signal::MotorTemp), Some(-40.0));
    }

    #[test]
    fn dc_link_frame_has_seven_bytes_and_a_signed_byte() {
        // 52 V, heatsink -5 degC, -30 A (regeneration), torque -0.3.
        let d = fed(0x271, &[0x40, 0x03, 0xFB, 0x20, 0xFE, 0xD4, 0xFE]);
        assert_eq!(d.value(Signal::CapVoltage), Some(52.0));
        assert_eq!(d.value(Signal::HeatsinkTemp), Some(-5.0));
        assert_eq!(d.value(Signal::BatteryCurrent), Some(-30.0));
        assert_eq!(d.value(Signal::Torque), Some(-0.3));
        assert_eq!(d.length_errors(), &[0; 5]);
    }

    #[test]
    fn speed_is_32_bits_starting_at_byte_one() {
        let d = fed(0x454, &[0x81, 0x18, 0xFC, 0xFF, 0xFF]);
        assert_eq!(d.sample(Signal::DigitalInputs).unwrap().raw, 0x81);
        assert_eq!(d.value(Signal::Speed), Some(-1000.0));
    }

    #[test]
    fn short_frame_keeps_the_fields_that_do_not_fit() {
        let mut d = fed(0x454, &[0x01, 0xE8, 0x03, 0x00, 0x00]);
        let later = T0 + Duration::from_millis(40);

        // Four bytes: the input byte fits, the 32-bit speed does not.
        assert_eq!(d.feed(later, 0x454, &[0x02, 0xFF, 0xFF, 0xFF]), FrameKind::Tpdo(4));
        assert_eq!(d.sample(Signal::DigitalInputs), Some(Sample { raw: 2, value: 2.0, at: later }));
        assert_eq!(d.sample(Signal::Speed), Some(Sample { raw: 1000, value: 1000.0, at: T0 }));
        assert_eq!(d.tpdo_count(), &[0, 0, 0, 0, 2]);
        assert_eq!(d.length_errors(), &[0, 0, 0, 0, 1]);
    }

    #[test]
    fn empty_and_long_tpdos_are_length_errors() {
        let mut d = Decoder::new(1);
        assert_eq!(d.feed(T0, 0x391, &[]), FrameKind::Tpdo(0));
        assert_eq!(d.sample(Signal::IdTarget), None);

        // Eight bytes where the map has five: both fields decode.
        assert_eq!(d.feed(T0, 0x454, &[1, 2, 0, 0, 0, 9, 9, 9]), FrameKind::Tpdo(4));
        assert_eq!(d.value(Signal::Speed), Some(2.0));
        assert_eq!(d.length_errors(), &[1, 0, 0, 0, 1]);
    }

    #[test]
    fn sync_has_no_data() {
        let mut d = Decoder::new(1);
        assert_eq!(d.feed(T0, 0x080, &[]), FrameKind::Sync);
        assert_eq!(d.feed(T0, 0x080, &[0]), FrameKind::Other);
        assert_eq!(d.sync_count(), 1);
    }

    #[test]
    fn heartbeat_of_this_node_only_without_the_toggle_bit() {
        let mut d = Decoder::new(1);
        assert_eq!(d.heartbeat(), None);
        assert_eq!(d.feed(T0, 0x702, &[0x05]), FrameKind::Other);
        assert_eq!(d.feed(T0, 0x701, &[]), FrameKind::Other);
        assert_eq!(d.heartbeat(), None);
        assert_eq!(d.feed(T0, 0x701, &[0x85]), FrameKind::Heartbeat);
        assert_eq!(d.heartbeat(), Some(Heartbeat { state: 0x05, at: T0 }));
    }

    #[test]
    fn node_id_selects_heartbeat_and_emergency_ids() {
        let mut d = Decoder::new(5);
        assert_eq!(d.node(), 5);
        assert_eq!(d.feed(T0, 0x701, &[0x05]), FrameKind::Other);
        assert_eq!(d.feed(T0, 0x705, &[0x7F]), FrameKind::Heartbeat);
        assert_eq!(d.feed(T0, 0x081, &[0x10, 0x42, 0x01]), FrameKind::Other);
        assert_eq!(d.feed(T0, 0x085, &[0x10, 0x42, 0x01]), FrameKind::Emergency);
    }

    #[test]
    fn emergency_carries_the_sevcon_fault_id() {
        let mut d = fed(0x081, &[0x10, 0x42, 0x01, 0x84, 0x48, 0, 0, 0]);
        let fault = Emergency { code: 0x4210, register: 0x01, fault_id: 0x4884, at: T0 };
        assert_eq!(d.emergency(), Some(fault));
        assert_eq!(d.active_fault(), Some(fault));

        // Code 0000: the fault was cleared.
        assert_eq!(d.feed(T0, 0x081, &[0; 8]), FrameKind::Emergency);
        assert_eq!(d.active_fault(), None);
        assert_eq!(d.emergency().map(|e| e.code), Some(0));
        assert_eq!(d.emergency_count(), 2);
    }

    #[test]
    fn short_emergency_has_no_fault_id_and_too_short_is_ignored() {
        let mut d = fed(0x081, &[0x10, 0x32, 0x04]);
        assert_eq!(d.emergency().map(|e| (e.code, e.fault_id)), Some((0x3210, 0)));
        // Four bytes: half a fault id is no fault id.
        d.feed(T0, 0x081, &[0x10, 0x42, 0x09, 0x84]);
        assert_eq!(d.emergency().map(|e| (e.code, e.fault_id)), Some((0x4210, 0)));
        assert_eq!(d.feed(T0, 0x081, &[0x10, 0x42]), FrameKind::Other);
        assert_eq!(d.emergency_count(), 2);
    }

    #[test]
    fn nmt_command_has_two_bytes() {
        let mut d = Decoder::new(1);
        assert_eq!(d.feed(T0, 0x000, &[0x01, 0x01]), FrameKind::Nmt);
        assert_eq!(d.feed(T0, 0x000, &[0x01]), FrameKind::Other);
        assert_eq!(d.feed(T0, 0x123, &[0xDE, 0xAD]), FrameKind::Other);
    }

    #[test]
    fn fresh_value_respects_the_age_limit() {
        let d = fed(0x454, &[0x00, 0xE8, 0x03, 0x00, 0x00]);
        let limit = Duration::from_millis(500);
        assert_eq!(
            d.fresh_value(Signal::Speed, T0 + Duration::from_millis(499), limit),
            Some(1000.0)
        );
        assert_eq!(d.fresh_value(Signal::Speed, T0 + Duration::from_millis(500), limit), None);
        // A clock that reads earlier than the sample does not make it stale.
        assert_eq!(d.fresh_value(Signal::Speed, Duration::ZERO, limit), Some(1000.0));
        assert_eq!(d.fresh_value(Signal::Torque, T0, limit), None);
    }
}
