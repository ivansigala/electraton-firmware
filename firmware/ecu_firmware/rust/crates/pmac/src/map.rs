//! The controller's TPDO map: which value is in which bytes of which frame.
//!
//! The rows are "CAN Open RD TPDO Configuration.xlsx" in the order of the sheet, as
//! in `pmac.c`. CANopen packs the mapped objects into a PDO in mapping order,
//! byte-aligned and little-endian, so no byte offset is written down: it follows
//! from the order and the width of the rows.

/// One value the controller sends. The order is the order of the TPDO map.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub enum Signal {
    /// Target d-axis current, A.
    IdTarget,
    /// Target q-axis current, A.
    IqTarget,
    /// d-axis current, A.
    Id,
    /// q-axis current, A.
    Iq,
    /// d-axis voltage, V.
    Ud,
    /// q-axis voltage, V.
    Uq,
    /// Modulation depth, %.
    Modulation,
    /// Motor inductance, microhenry.
    Inductance,
    /// Voltage limit circle, A.
    VlimCircle,
    /// Maximum flux current, A.
    MaxFluxCurrent,
    /// Maximum q-axis current, A.
    MaxIq,
    /// Motor temperature, degrees Celsius.
    MotorTemp,
    /// DC-link capacitor voltage, V.
    CapVoltage,
    /// Heatsink temperature, degrees Celsius.
    HeatsinkTemp,
    /// Battery current, A. Positive when the battery supplies current.
    BatteryCurrent,
    /// Torque as a fraction of the rated torque.
    Torque,
    /// Digital inputs: bit n is input n + 1.
    DigitalInputs,
    /// Motor speed, rpm.
    Speed,
}

impl Signal {
    /// How many signals there are.
    pub const COUNT: usize = 18;

    /// Every signal, in the order of the map.
    pub const ALL: [Signal; Signal::COUNT] = [
        Signal::IdTarget,
        Signal::IqTarget,
        Signal::Id,
        Signal::Iq,
        Signal::Ud,
        Signal::Uq,
        Signal::Modulation,
        Signal::Inductance,
        Signal::VlimCircle,
        Signal::MaxFluxCurrent,
        Signal::MaxIq,
        Signal::MotorTemp,
        Signal::CapVoltage,
        Signal::HeatsinkTemp,
        Signal::BatteryCurrent,
        Signal::Torque,
        Signal::DigitalInputs,
        Signal::Speed,
    ];

    /// Position of the signal in [`Signal::ALL`].
    pub const fn index(self) -> usize {
        self as usize
    }
}

/// How a field is stored in the frame. Every type is little-endian.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum FieldType {
    /// Unsigned 8 bits.
    U8,
    /// Signed 8 bits.
    I8,
    /// Unsigned 16 bits.
    U16,
    /// Signed 16 bits.
    I16,
    /// Signed 32 bits.
    I32,
}

impl FieldType {
    /// Bytes the field takes in the frame.
    pub const fn width(self) -> usize {
        match self {
            FieldType::U8 | FieldType::I8 => 1,
            FieldType::U16 | FieldType::I16 => 2,
            FieldType::I32 => 4,
        }
    }

    /// Reads the field from the start of `bytes`, or `None` if they are too few.
    ///
    /// The value is put together byte by byte because the fields are not aligned:
    /// the 32-bit speed of TPDO5 starts at byte 1.
    pub fn read(self, bytes: &[u8]) -> Option<i32> {
        match (self, bytes) {
            (FieldType::U8, &[a, ..]) => Some(i32::from(a)),
            (FieldType::I8, &[a, ..]) => Some(i32::from(i8::from_le_bytes([a]))),
            (FieldType::U16, &[a, b, ..]) => Some(i32::from(u16::from_le_bytes([a, b]))),
            (FieldType::I16, &[a, b, ..]) => Some(i32::from(i16::from_le_bytes([a, b]))),
            (FieldType::I32, &[a, b, c, d, ..]) => Some(i32::from_le_bytes([a, b, c, d])),
            _ => None,
        }
    }
}

/// One mapped object of a TPDO.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Field {
    /// The signal it carries.
    pub signal: Signal,
    /// Index and sub-index in the object dictionary, as the sheet writes them.
    pub object: &'static str,
    /// Storage type.
    pub ty: FieldType,
    /// Engineering value = raw value × scale.
    pub scale: f64,
    /// Unit of the engineering value.
    pub unit: &'static str,
    /// Name with the unit, as the CSV columns of the C tools call it.
    pub name: &'static str,
}

/// One TPDO: a CAN id and the fields of its payload, in order.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Tpdo {
    /// CAN identifier (11 bits).
    pub cob_id: u16,
    /// What the frame carries.
    pub name: &'static str,
    /// The mapped objects, in the order they are packed.
    pub fields: &'static [Field],
}

impl Tpdo {
    /// Payload length the map implies: the sum of the field widths.
    pub const fn len(&self) -> usize {
        let mut total = 0;
        let mut i = 0;
        while i < self.fields.len() {
            total += self.fields[i].ty.width();
            i += 1;
        }
        total
    }

    /// A TPDO always has fields; this exists because [`Tpdo::len`] does.
    pub const fn is_empty(&self) -> bool {
        self.fields.is_empty()
    }
}

const fn field(
    signal: Signal,
    object: &'static str,
    ty: FieldType,
    scale: f64,
    unit: &'static str,
    name: &'static str,
) -> Field {
    Field { signal, object, ty, scale, unit, name }
}

/// Sheet: 0.0625.
const SIXTEENTH: f64 = 1.0 / 16.0;
/// Sheet: 0.39215686274509803, a full-scale byte to 100 %.
const MODULATION: f64 = 100.0 / 255.0;
/// Sheet: 2^-24 H per bit; kept in microhenry.
const MICROHENRY: f64 = (1.0 / 16777216.0) * 1e6;

use FieldType::{I16, I32, I8, U16, U8};

/// TPDO1, 0x391: currents.
const TPDO1: [Field; 4] = [
    field(Signal::IdTarget, "4600h/5", I16, SIXTEENTH, "A", "id_target_A"),
    field(Signal::IqTarget, "4600h/6", I16, SIXTEENTH, "A", "iq_target_A"),
    field(Signal::Id, "4600h/7", I16, SIXTEENTH, "A", "id_A"),
    field(Signal::Iq, "4600h/8", I16, SIXTEENTH, "A", "iq_A"),
];

/// TPDO2, 0x330: voltages.
const TPDO2: [Field; 4] = [
    field(Signal::Ud, "4600h/9", I16, SIXTEENTH, "V", "ud_V"),
    field(Signal::Uq, "4600h/10", I16, SIXTEENTH, "V", "uq_V"),
    field(Signal::Modulation, "4600h/11", I16, MODULATION, "%", "modulation_pct"),
    // The sheet says Integer16 with limits 0..65535. The limits are an unsigned range
    // and an inductance cannot be negative, so it is read as unsigned.
    field(Signal::Inductance, "4602h/29", U16, MICROHENRY, "uH", "inductance_uH"),
];

/// TPDO3, 0x411: field weakening.
const TPDO3: [Field; 4] = [
    // Unsigned for the same reason as the inductance. At standstill there is no
    // back-EMF and the voltage limit circle sits at a large clamp value.
    field(Signal::VlimCircle, "4602h/31", U16, 1.0, "A", "vlim_circle_A"),
    field(Signal::MaxFluxCurrent, "4602h/32", U16, 1.0, "A", "max_flux_A"),
    field(Signal::MaxIq, "4602h/33", U16, 1.0, "A", "max_iq_A"),
    // The sheet gives 4600h/3 here and for the capacitor voltage in TPDO4: one of
    // the two cells is a typo. The byte position is not affected.
    field(Signal::MotorTemp, "4600h/3?", I16, 1.0, "degC", "motor_temp_C"),
];

/// TPDO4, 0x271: DC link and torque. Seven bytes.
const TPDO4: [Field; 4] = [
    field(Signal::CapVoltage, "4600h/3", U16, SIXTEENTH, "V", "cap_V"),
    field(Signal::HeatsinkTemp, "4600h/4", I8, 1.0, "degC", "heatsink_C"),
    field(Signal::BatteryCurrent, "4600h/2", I16, SIXTEENTH, "A", "batt_A"),
    // Thousandths of the rated torque in 2916h/1.
    field(Signal::Torque, "2020h/6", I16, 0.001, "pu", "torque_pu"),
];

/// TPDO5, 0x454: inputs and speed. Five bytes.
const TPDO5: [Field; 2] = [
    field(Signal::DigitalInputs, "6800h/1", U8, 1.0, "", "din"),
    field(Signal::Speed, "606Ch/0", I32, 1.0, "rpm", "speed_rpm"),
];

/// The five TPDOs of the controller, in the order of the sheet.
pub static TPDOS: [Tpdo; 5] = [
    Tpdo { cob_id: 0x391, name: "TPDO1 currents", fields: &TPDO1 },
    Tpdo { cob_id: 0x330, name: "TPDO2 voltages", fields: &TPDO2 },
    Tpdo { cob_id: 0x411, name: "TPDO3 field weakening", fields: &TPDO3 },
    Tpdo { cob_id: 0x271, name: "TPDO4 DC link/torque", fields: &TPDO4 },
    Tpdo { cob_id: 0x454, name: "TPDO5 inputs/speed", fields: &TPDO5 },
];

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn payload_lengths_match_the_real_controller() {
        // Checked against captures of the controller, as pmac.c notes.
        let lengths: Vec<usize> = TPDOS.iter().map(Tpdo::len).collect();
        assert_eq!(lengths, [8, 8, 8, 7, 5]);
    }

    #[test]
    fn every_signal_is_mapped_once_in_order() {
        let mapped: Vec<Signal> = TPDOS.iter().flat_map(|t| t.fields).map(|f| f.signal).collect();
        assert_eq!(mapped, Signal::ALL);
        for (i, signal) in Signal::ALL.iter().enumerate() {
            assert_eq!(signal.index(), i);
        }
    }

    #[test]
    fn cob_ids_are_distinct_standard_ids() {
        for (i, a) in TPDOS.iter().enumerate() {
            assert!(a.cob_id <= 0x7FF);
            assert!(!a.is_empty());
            assert!(TPDOS[i + 1..].iter().all(|b| b.cob_id != a.cob_id));
        }
    }

    #[test]
    fn reads_each_type_little_endian() {
        assert_eq!(U8.read(&[0xFF]), Some(255));
        assert_eq!(I8.read(&[0xFF]), Some(-1));
        assert_eq!(I8.read(&[0x80]), Some(-128));
        assert_eq!(U16.read(&[0x34, 0x12]), Some(0x1234));
        assert_eq!(U16.read(&[0xFF, 0xFF]), Some(65535));
        assert_eq!(I16.read(&[0xFF, 0xFF]), Some(-1));
        assert_eq!(I16.read(&[0x00, 0x80]), Some(-32768));
        assert_eq!(I32.read(&[0x78, 0x56, 0x34, 0x12]), Some(0x1234_5678));
        assert_eq!(I32.read(&[0x00, 0x00, 0x00, 0x80]), Some(i32::MIN));
    }

    #[test]
    fn reads_only_its_own_bytes_and_refuses_too_few() {
        assert_eq!(U8.read(&[0x01, 0xEE]), Some(1));
        assert_eq!(I16.read(&[0x02, 0x00, 0xEE]), Some(2));
        assert_eq!(U8.read(&[]), None);
        assert_eq!(I16.read(&[0x01]), None);
        assert_eq!(I32.read(&[0x01, 0x02, 0x03]), None);
    }
}
