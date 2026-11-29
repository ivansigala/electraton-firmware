//! Reader for one line of a `candump -L` log, the format the car's logger writes:
//!
//! ```text
//! (1767225600.040200) can0 391#0000A00F0000A00F
//! ```
//!
//! Only this format is read. `pmac.c` also reads the other output formats of
//! candump; the logs of the car are all `-L`.

use core::fmt;
use core::time::Duration;

/// One data frame with a standard identifier, read from a log line.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct LogFrame {
    /// The timestamp of the line, as time since the Unix epoch.
    pub at: Duration,
    /// The 11-bit CAN identifier.
    pub id: u16,
    len: usize,
    bytes: [u8; 8],
}

impl LogFrame {
    /// The data bytes of the frame, 0 to 8 of them.
    pub fn data(&self) -> &[u8] {
        &self.bytes[..self.len]
    }
}

/// Why a line could not be read.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum ParseError {
    /// No `(seconds.fraction)` at the start of the line.
    Timestamp,
    /// The interface name or the frame is missing.
    Missing,
    /// The identifier is not 1 to 8 hexadecimal digits followed by `#`.
    Id,
    /// The data is not 0 to 8 bytes written as pairs of hexadecimal digits.
    Data,
}

impl fmt::Display for ParseError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(match self {
            ParseError::Timestamp => "no (seconds.fraction) timestamp",
            ParseError::Missing => "interface or frame missing",
            ParseError::Id => "identifier is not hexadecimal digits followed by '#'",
            ParseError::Data => "data is not 0 to 8 bytes in hexadecimal",
        })
    }
}

impl core::error::Error for ParseError {}

/// Reads one line of a log.
///
/// `Ok(None)` is a line to pass over without complaint: a blank line, a comment
/// starting with `#`, a frame with an extended identifier, a remote request or a
/// CAN FD frame. `Err` is a line that is malformed or cut short.
pub fn parse_line(line: &str) -> Result<Option<LogFrame>, ParseError> {
    let line = line.trim_start_matches([' ', '\t']);
    if line.is_empty() || line.starts_with(['#', '\r', '\n']) {
        return Ok(None);
    }

    let (stamp, rest) = line
        .strip_prefix('(')
        .and_then(|after| after.split_once(')'))
        .ok_or(ParseError::Timestamp)?;
    let at = parse_timestamp(stamp).ok_or(ParseError::Timestamp)?;

    let mut tokens = rest.split_ascii_whitespace();
    let _interface = tokens.next().ok_or(ParseError::Missing)?;
    let frame = tokens.next().ok_or(ParseError::Missing)?;

    let (id, data) = frame.split_once('#').ok_or(ParseError::Id)?;
    if id.is_empty() || id.len() > 8 || !id.bytes().all(|b| b.is_ascii_hexdigit()) {
        return Err(ParseError::Id);
    }
    if id.len() > 3 {
        return Ok(None); // extended identifier
    }
    if data.starts_with(['#', 'R', 'r']) {
        return Ok(None); // CAN FD frame or remote request
    }
    let id = u16::from_str_radix(id, 16).map_err(|_| ParseError::Id)?;

    let digits = data.as_bytes();
    if digits.len() % 2 != 0 || digits.len() > 16 {
        return Err(ParseError::Data);
    }
    let mut bytes = [0; 8];
    for (byte, &[high, low]) in bytes.iter_mut().zip(digits.as_chunks::<2>().0) {
        let high = hex_digit(high).ok_or(ParseError::Data)?;
        let low = hex_digit(low).ok_or(ParseError::Data)?;
        *byte = high << 4 | low;
    }
    Ok(Some(LogFrame { at, id, len: digits.len() / 2, bytes }))
}

/// `seconds` or `seconds.fraction`, digits only, at most nine in the fraction.
fn parse_timestamp(text: &str) -> Option<Duration> {
    let (seconds, fraction) = text.split_once('.').unwrap_or((text, ""));
    let all_digits = |s: &str| s.bytes().all(|b| b.is_ascii_digit());
    if seconds.is_empty() || !all_digits(seconds) || fraction.len() > 9 || !all_digits(fraction) {
        return None;
    }
    let seconds: u64 = seconds.parse().ok()?;
    let mut nanos: u32 = 0;
    for i in 0..9 {
        let digit = fraction.as_bytes().get(i).map_or(0, |b| u32::from(b - b'0'));
        nanos = nanos * 10 + digit;
    }
    Some(Duration::new(seconds, nanos))
}

fn hex_digit(c: u8) -> Option<u8> {
    char::from(c).to_digit(16).and_then(|d| u8::try_from(d).ok())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn frame(line: &str) -> LogFrame {
        parse_line(line).expect("line parses").expect("line is a frame")
    }

    #[test]
    fn reads_a_log_line() {
        let f = frame("(1767225600.040200) can0 391#0000A00F0000a00f");
        assert_eq!(f.at, Duration::new(1_767_225_600, 40_200_000));
        assert_eq!(f.id, 0x391);
        assert_eq!(f.data(), [0x00, 0x00, 0xA0, 0x0F, 0x00, 0x00, 0xA0, 0x0F]);
    }

    #[test]
    fn reads_frames_with_no_data_and_line_endings() {
        let f = frame("  (12.5) vcan0 080#\r\n");
        assert_eq!((f.at, f.id, f.data().len()), (Duration::from_millis(12_500), 0x080, 0));
        assert_eq!(frame("(3) can0 7#01").id, 7);
    }

    #[test]
    fn keeps_every_digit_of_the_timestamp() {
        assert_eq!(frame("(0.000001) can0 1#").at, Duration::from_micros(1));
        assert_eq!(frame("(1.123456789) can0 1#").at, Duration::new(1, 123_456_789));
        assert_eq!(frame("(1.) can0 1#").at, Duration::from_secs(1));
    }

    #[test]
    fn passes_over_lines_that_are_not_standard_data_frames() {
        for line in [
            "",
            "   ",
            "\n",
            "# a comment",
            "(1.0) can0 18FF50E5#0102030405060708",
            "(1.0) can0 391#R",
            "(1.0) can0 391#R8",
            "(1.0) can0 391##1AABBCCDD",
        ] {
            assert_eq!(parse_line(line), Ok(None), "{line:?}");
        }
    }

    #[test]
    fn refuses_malformed_lines() {
        for (line, error) in [
            ("can0 391#00", ParseError::Timestamp),
            ("(1.0 can0 391#00", ParseError::Timestamp),
            ("(x) can0 391#00", ParseError::Timestamp),
            ("(-1.0) can0 391#00", ParseError::Timestamp),
            ("(1.0123456789) can0 391#00", ParseError::Timestamp),
            ("(1.0)", ParseError::Missing),
            ("(1.0) can0", ParseError::Missing),
            ("(1.0) can0 391", ParseError::Id),
            ("(1.0) can0 #00", ParseError::Id),
            ("(1.0) can0 XYZ#00", ParseError::Id),
            ("(1.0) can0 123456789#00", ParseError::Id),
            ("(1.0) can0 391#001", ParseError::Data),
            ("(1.0) can0 391#00GG", ParseError::Data),
            ("(1.0) can0 391#00112233445566778899", ParseError::Data),
        ] {
            assert_eq!(parse_line(line), Err(error), "{line:?}");
        }
    }
}
