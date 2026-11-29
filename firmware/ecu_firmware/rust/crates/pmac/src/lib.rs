//! Decoder for the PMAC motor controller and the telemetry message.
//!
//! No I/O in this crate: frames in, values out, so everything here is tested on a PC.
//! Port of `speaker/pmac.c` and `vtx/mavlink_vtx/comms/pmac_telem.h`. See `PLAN.md`,
//! milestone 1.
