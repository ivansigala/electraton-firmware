//! Decoder for the PMAC motor controller and the telemetry message.
//!
//! No I/O in this crate: frames in, values and message bytes out, so everything here
//! is tested on a PC. It is a port of `speaker/pmac.c` (the decoder) and of
//! `vtx/mavlink_vtx/comms/pmac_telem.h` with `build()` of `wheel_link/can2wheel.c`
//! (the message). See `PLAN.md`, milestone 1.
//!
//! The crate does not use the standard library or the heap, and has no `unsafe`
//! code: nothing in it can block or allocate, which is what the real-time loop of
//! the bridge needs.
//!
//! ```
//! use core::time::Duration;
//! use pmac::{Decoder, FrameKind, Signal, Telemetry};
//!
//! let mut decoder = Decoder::new(1);
//! let now = Duration::from_millis(40);
//!
//! // TPDO5 (0x454): digital inputs, then the motor speed as a 32-bit integer.
//! let kind = decoder.feed(now, 0x454, &[0x01, 0xE8, 0x03, 0x00, 0x00]);
//! assert_eq!(kind, FrameKind::Tpdo(4));
//! assert_eq!(decoder.value(Signal::Speed), Some(1000.0));
//!
//! // The 52 bytes that go to the steering wheel.
//! let bytes = Telemetry::from_decoder(&decoder, now, 0).to_bytes();
//! assert_eq!(bytes.len(), 52);
//! ```

#![cfg_attr(not(test), no_std)]
#![forbid(unsafe_code)]
#![warn(missing_docs)]

pub mod candump;
mod decoder;
mod map;
mod telemetry;

pub use decoder::{Decoder, Emergency, FrameKind, Heartbeat, Sample};
pub use map::{Field, FieldType, Signal, Tpdo, TPDOS};
pub use telemetry::{TelemError, TelemValue, Telemetry, NMT_STALE, UDP_PORT, VALUE_STALE};
