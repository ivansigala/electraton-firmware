//! The byte layout of the telemetry message, pinned.
//!
//! The steering wheel (ESP32-C6) and the M33 firmware read these bytes as the packed
//! C struct `pmac_telem_t`. If this test has to change, both of them have to change
//! with it, and the version number of the message too.

use pmac::{TelemValue, Telemetry, UDP_PORT};

#[test]
fn message_is_a_16_byte_header_and_nine_floats() {
    assert_eq!(Telemetry::SIZE, 52);
    assert_eq!(TelemValue::COUNT, 9);
    assert_eq!(Telemetry::MAGIC, 0x4D50);
    assert_eq!(Telemetry::VERSION, 1);
    assert_eq!(Telemetry::NMT_NONE, 0xFF);
    assert_eq!(UDP_PORT, 4210);
}

#[test]
fn every_field_is_at_its_offset_in_little_endian() {
    let message = Telemetry {
        nmt: 0x05,
        seq: 0x0403_0201,
        valid: 0x0000_01FF,
        fault_id: 0x4884,
        emcy_code: 0x4210,
        values: [3336.0, 0.6, -30.0, 52.5, 55.0, 35.0, 160.0, -0.0625, 40.0],
    };

    #[rustfmt::skip]
    let expected: [u8; 52] = [
        0x50, 0x4D,             //  0  magic: "PM"
        0x01,                   //  2  version
        0x05,                   //  3  nmt: Operational
        0x01, 0x02, 0x03, 0x04, //  4  seq
        0xFF, 0x01, 0x00, 0x00, //  8  valid
        0x84, 0x48,             // 12  fault id
        0x10, 0x42,             // 14  emergency code
        0x00, 0x80, 0x50, 0x45, // 16  speed          3336.0 rpm
        0x9A, 0x99, 0x19, 0x3F, // 20  torque         0.6
        0x00, 0x00, 0xF0, 0xC1, // 24  battery        -30.0 A
        0x00, 0x00, 0x52, 0x42, // 28  DC link        52.5 V
        0x00, 0x00, 0x5C, 0x42, // 32  motor          55.0 degC
        0x00, 0x00, 0x0C, 0x42, // 36  heatsink       35.0 degC
        0x00, 0x00, 0x20, 0x43, // 40  Iq             160.0 A
        0x00, 0x00, 0x80, 0xBD, // 44  Id             -0.0625 A
        0x00, 0x00, 0x20, 0x42, // 48  modulation     40.0 %
    ];
    assert_eq!(message.to_bytes(), expected);
    assert_eq!(Telemetry::from_bytes(&expected), Ok(message));
}

#[test]
fn value_slots_keep_their_order() {
    let order = [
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
    assert_eq!(TelemValue::ALL, order);
    for (i, slot) in order.into_iter().enumerate() {
        assert_eq!(slot.index(), i);
    }
}
