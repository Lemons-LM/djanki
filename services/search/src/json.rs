//! A minimal, dependency-free JSON reader and string escaper.
//!
//! The service only needs to read `{"wikitext": "..."}` requests and the checked-in
//! conformance fixtures, and to write the parse-v1 response. Objects keep insertion
//! order; lookups are linear, which is fine for these small documents.

use std::fmt;

/// One JSON value.
#[derive(Debug, Clone, PartialEq)]
pub enum Json {
    Null,
    Bool(bool),
    Number(f64),
    String(String),
    Array(Vec<Json>),
    Object(Vec<(String, Json)>),
}

impl Json {
    /// Return an object member by name.
    pub fn get(&self, key: &str) -> Option<&Json> {
        match self {
            Json::Object(entries) => entries
                .iter()
                .find(|(name, _)| name == key)
                .map(|(_, value)| value),
            _ => None,
        }
    }

    /// Return the string value, if this is a string.
    pub fn as_str(&self) -> Option<&str> {
        match self {
            Json::String(value) => Some(value),
            _ => None,
        }
    }

    /// Return the array elements, if this is an array.
    pub fn as_array(&self) -> Option<&[Json]> {
        match self {
            Json::Array(values) => Some(values),
            _ => None,
        }
    }

    /// Return the boolean value, if this is a boolean.
    pub fn as_bool(&self) -> Option<bool> {
        match self {
            Json::Bool(value) => Some(*value),
            _ => None,
        }
    }
}

/// A JSON parse error with a character offset.
#[derive(Debug, Clone, PartialEq)]
pub struct Error {
    pub message: String,
    pub offset: usize,
}

impl fmt::Display for Error {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{} at offset {}", self.message, self.offset)
    }
}

impl std::error::Error for Error {}

/// Parse one JSON document.
pub fn parse(input: &str) -> Result<Json, Error> {
    let chars: Vec<char> = input.chars().collect();
    let mut reader = Reader {
        chars,
        index: 0,
        depth: 0,
    };
    reader.skip_whitespace();
    let value = reader.value()?;
    reader.skip_whitespace();
    if reader.index != reader.chars.len() {
        return Err(reader.error("unexpected trailing characters"));
    }
    Ok(value)
}

struct Reader {
    chars: Vec<char>,
    index: usize,
    depth: usize,
}

/// Documents deeper than this are rejected before recursing further.
const MAX_DEPTH: usize = 64;

impl Reader {
    fn error(&self, message: &str) -> Error {
        Error {
            message: message.to_string(),
            offset: self.index,
        }
    }

    fn peek(&self) -> Option<char> {
        self.chars.get(self.index).copied()
    }

    fn skip_whitespace(&mut self) {
        while matches!(self.peek(), Some(' ' | '\t' | '\n' | '\r')) {
            self.index += 1;
        }
    }

    fn expect(&mut self, expected: char) -> Result<(), Error> {
        if self.peek() == Some(expected) {
            self.index += 1;
            Ok(())
        } else {
            Err(self.error(&format!("expected {expected:?}")))
        }
    }

    fn value(&mut self) -> Result<Json, Error> {
        match self.peek() {
            Some('"') => self.string().map(Json::String),
            Some('{') => {
                self.depth += 1;
                if self.depth > MAX_DEPTH {
                    self.depth -= 1;
                    return Err(self.error("document is nested too deeply"));
                }
                let result = self.object();
                self.depth -= 1;
                result
            }
            Some('[') => {
                self.depth += 1;
                if self.depth > MAX_DEPTH {
                    self.depth -= 1;
                    return Err(self.error("document is nested too deeply"));
                }
                let result = self.array();
                self.depth -= 1;
                result
            }
            Some('t') => self.literal("true", Json::Bool(true)),
            Some('f') => self.literal("false", Json::Bool(false)),
            Some('n') => self.literal("null", Json::Null),
            Some(c) if c == '-' || c.is_ascii_digit() => self.number(),
            _ => Err(self.error("expected a JSON value")),
        }
    }

    fn literal(&mut self, word: &str, value: Json) -> Result<Json, Error> {
        let word_chars: Vec<char> = word.chars().collect();
        if self.index + word_chars.len() <= self.chars.len()
            && self.chars[self.index..self.index + word_chars.len()] == word_chars[..]
        {
            self.index += word_chars.len();
            Ok(value)
        } else {
            Err(self.error("invalid literal"))
        }
    }

    fn object(&mut self) -> Result<Json, Error> {
        self.expect('{')?;
        let mut entries = Vec::new();
        self.skip_whitespace();
        if self.peek() == Some('}') {
            self.index += 1;
            return Ok(Json::Object(entries));
        }
        loop {
            self.skip_whitespace();
            let key = self.string()?;
            self.skip_whitespace();
            self.expect(':')?;
            self.skip_whitespace();
            let value = self.value()?;
            entries.push((key, value));
            self.skip_whitespace();
            match self.peek() {
                Some(',') => {
                    self.index += 1;
                }
                Some('}') => {
                    self.index += 1;
                    return Ok(Json::Object(entries));
                }
                _ => return Err(self.error("expected ',' or '}'")),
            }
        }
    }

    fn array(&mut self) -> Result<Json, Error> {
        self.expect('[')?;
        let mut values = Vec::new();
        self.skip_whitespace();
        if self.peek() == Some(']') {
            self.index += 1;
            return Ok(Json::Array(values));
        }
        loop {
            self.skip_whitespace();
            values.push(self.value()?);
            self.skip_whitespace();
            match self.peek() {
                Some(',') => {
                    self.index += 1;
                }
                Some(']') => {
                    self.index += 1;
                    return Ok(Json::Array(values));
                }
                _ => return Err(self.error("expected ',' or ']'")),
            }
        }
    }

    fn string(&mut self) -> Result<String, Error> {
        self.expect('"')?;
        let mut output = String::new();
        loop {
            let Some(c) = self.peek() else {
                return Err(self.error("unterminated string"));
            };
            self.index += 1;
            match c {
                '"' => return Ok(output),
                '\\' => {
                    let Some(escaped) = self.peek() else {
                        return Err(self.error("unterminated escape"));
                    };
                    self.index += 1;
                    match escaped {
                        '"' => output.push('"'),
                        '\\' => output.push('\\'),
                        '/' => output.push('/'),
                        'b' => output.push('\u{0008}'),
                        'f' => output.push('\u{000c}'),
                        'n' => output.push('\n'),
                        'r' => output.push('\r'),
                        't' => output.push('\t'),
                        'u' => output.push(self.unicode_escape()?),
                        _ => return Err(self.error("invalid escape")),
                    }
                }
                c if (c as u32) < 0x20 => return Err(self.error("control character in string")),
                c => output.push(c),
            }
        }
    }

    fn unicode_escape(&mut self) -> Result<char, Error> {
        let first = self.hex4()?;
        if (0xD800..=0xDBFF).contains(&first) {
            if self.peek() != Some('\\') {
                return Err(self.error("expected low surrogate"));
            }
            self.index += 1;
            if self.peek() != Some('u') {
                return Err(self.error("expected low surrogate"));
            }
            self.index += 1;
            let second = self.hex4()?;
            if !(0xDC00..=0xDFFF).contains(&second) {
                return Err(self.error("invalid low surrogate"));
            }
            let code = 0x10000 + ((first - 0xD800) << 10) + (second - 0xDC00);
            char::from_u32(code).ok_or_else(|| self.error("invalid code point"))
        } else {
            char::from_u32(first).ok_or_else(|| self.error("invalid code point"))
        }
    }

    fn hex4(&mut self) -> Result<u32, Error> {
        let mut value = 0u32;
        for _ in 0..4 {
            let Some(c) = self.peek() else {
                return Err(self.error("short unicode escape"));
            };
            let Some(digit) = c.to_digit(16) else {
                return Err(self.error("invalid unicode escape"));
            };
            value = value * 16 + digit;
            self.index += 1;
        }
        Ok(value)
    }

    fn number(&mut self) -> Result<Json, Error> {
        let start = self.index;
        if self.peek() == Some('-') {
            self.index += 1;
        }
        while matches!(self.peek(), Some(c) if c.is_ascii_digit()) {
            self.index += 1;
        }
        if self.peek() == Some('.') {
            self.index += 1;
            while matches!(self.peek(), Some(c) if c.is_ascii_digit()) {
                self.index += 1;
            }
        }
        if matches!(self.peek(), Some('e' | 'E')) {
            self.index += 1;
            if matches!(self.peek(), Some('+' | '-')) {
                self.index += 1;
            }
            while matches!(self.peek(), Some(c) if c.is_ascii_digit()) {
                self.index += 1;
            }
        }
        let text: String = self.chars[start..self.index].iter().collect();
        text.parse::<f64>()
            .map(Json::Number)
            .map_err(|_| self.error("invalid number"))
    }
}

/// Escape one string for inclusion in a JSON document.
pub fn escape(input: &str) -> String {
    let mut output = String::with_capacity(input.len() + 2);
    for c in input.chars() {
        match c {
            '"' => output.push_str("\\\""),
            '\\' => output.push_str("\\\\"),
            '\n' => output.push_str("\\n"),
            '\r' => output.push_str("\\r"),
            '\t' => output.push_str("\\t"),
            c if (c as u32) < 0x20 => output.push_str(&format!("\\u{:04x}", c as u32)),
            c => output.push(c),
        }
    }
    output
}

/// Serialize a value to compact JSON, preserving object insertion order.
pub fn compact(value: &Json) -> String {
    match value {
        Json::Null => "null".to_string(),
        Json::Bool(value) => value.to_string(),
        Json::Number(value) => {
            if value.fract() == 0.0 && value.abs() < 9_007_199_254_740_992.0 {
                format!("{}", *value as i64)
            } else {
                value.to_string()
            }
        }
        Json::String(value) => format!("\"{}\"", escape(value)),
        Json::Array(values) => {
            let items: Vec<String> = values.iter().map(compact).collect();
            format!("[{}]", items.join(","))
        }
        Json::Object(entries) => {
            let items: Vec<String> = entries
                .iter()
                .map(|(key, value)| format!("\"{}\":{}", escape(key), compact(value)))
                .collect();
            format!("{{{}}}", items.join(","))
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn reads_the_request_shape() {
        let value = parse(r##"{"wikitext": "#REDIRECT [[Foo]]", "n": 1, "ok": true}"##).unwrap();
        assert_eq!(
            value.get("wikitext").unwrap().as_str(),
            Some("#REDIRECT [[Foo]]")
        );
        assert_eq!(value.get("ok").unwrap().as_bool(), Some(true));
    }

    #[test]
    fn reads_unicode_and_escapes() {
        let value = parse(r#"{"text": "中文\n\"quoted\""}"#).unwrap();
        assert_eq!(
            value.get("text").unwrap().as_str(),
            Some("中文\n\"quoted\"")
        );
    }

    #[test]
    fn rejects_deep_nesting() {
        let hostile = "[".repeat(1_000);
        assert!(parse(&hostile).is_err());
    }

    #[test]
    fn rejects_trailing_garbage() {
        assert!(parse("{} x").is_err());
    }

    #[test]
    fn escapes_control_characters() {
        assert_eq!(escape("a\"b\\c\n"), "a\\\"b\\\\c\\n");
    }
}
