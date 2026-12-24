use pyo3::prelude::*;
use std::borrow::Cow;

const KEYWORDS: [&str; 6] = ["graph", "subgraph", "digraph", "node", "edge", "strict"];

#[pyfunction]
pub fn make_quoted(value: &str) -> String {
    let mut out = String::with_capacity(value.len() + 2);
    out.push('"');
    for ch in value.chars() {
        match ch {
            '"' => out.push_str("\\\""),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            _ => out.push(ch),
        }
    }
    out.push('"');
    out
}

fn keyword(value: &str) -> bool {
    KEYWORDS.iter().any(|word| value.eq_ignore_ascii_case(word))
}

#[pyfunction]
pub fn any_needs_quotes(value: &str) -> Option<bool> {
    let begins_with_digit = value.chars().next().is_some_and(char::is_numeric);
    if !value.is_empty() && value.chars().all(char::is_numeric) {
        return Some(false);
    }
    if !value.is_empty() && value.chars().all(char::is_alphanumeric) {
        return Some(begins_with_digit);
    }
    let literal = value.len() >= 2
        && ((value.starts_with('"') && value.ends_with('"'))
            || (value.starts_with('<') && value.ends_with('>')));
    if literal {
        return Some(false);
    }
    if !value.is_ascii() || value.as_bytes().contains(&0) {
        return Some(true);
    }
    if value.split('.').count() <= 2
        && value
            .bytes()
            .all(|byte| byte == b'.' || byte.is_ascii_digit())
        && value.bytes().any(|byte| byte.is_ascii_digit())
    {
        return Some(false);
    }
    None
}

#[pyfunction]
pub fn id_needs_quotes(value: &str) -> bool {
    if keyword(value) {
        return false;
    }
    if let Some(result) = any_needs_quotes(value) {
        return result;
    }
    let mut bytes = value.as_bytes().iter().copied();
    if bytes
        .next()
        .is_some_and(|byte| byte.is_ascii_alphabetic() || byte == b'_')
    {
        let tail = &value.as_bytes()[1..];
        if tail
            .iter()
            .all(|byte| byte.is_ascii_alphanumeric() || *byte == b'_')
        {
            return false;
        }
        if tail
            .last()
            .is_some_and(|byte| byte.is_ascii_alphanumeric() || matches!(byte, b'_' | b'"'))
            && tail
                .iter()
                .all(|byte| byte.is_ascii_alphanumeric() || matches!(byte, b'_' | b':' | b'"'))
        {
            return false;
        }
    }
    if let Some((base, port)) = value.split_once(':') {
        if !port.contains(':') {
            return id_needs_quotes(base) || id_needs_quotes(port);
        }
    }
    true
}

#[pyfunction]
pub fn quote_id(value: String, unquoted_keywords: Vec<String>) -> String {
    if unquoted_keywords
        .iter()
        .any(|word| word.eq_ignore_ascii_case(&value))
    {
        return value;
    }
    match quoted_id(&value) {
        Cow::Borrowed(_) => value,
        Cow::Owned(quoted) => quoted,
    }
}

pub(crate) fn quoted_id(value: &str) -> Cow<'_, str> {
    if !value.is_empty() && (keyword(value) || id_needs_quotes(value)) {
        Cow::Owned(make_quoted(value))
    } else {
        Cow::Borrowed(value)
    }
}

pub(crate) fn quoted_name(value: &str) -> Cow<'_, str> {
    if value.contains(':') && any_needs_quotes(value) != Some(false) {
        Cow::Owned(make_quoted(value))
    } else {
        quoted_id(value)
    }
}

pub(crate) fn port_separator(value: &str) -> Option<usize> {
    if !value.starts_with(['"', '<']) {
        return value.find(':').filter(|&index| index > 0);
    }
    let mut quoted = false;
    let mut escaped = false;
    let mut html_depth = 0usize;
    for (index, byte) in value.bytes().enumerate() {
        match byte {
            _ if escaped => escaped = false,
            b'\\' if quoted => escaped = true,
            b'"' => quoted = !quoted,
            b'<' if !quoted => html_depth += 1,
            b'>' if !quoted => html_depth = html_depth.saturating_sub(1),
            b':' if !quoted && html_depth == 0 => return Some(index),
            _ => {}
        }
    }
    None
}

#[pyfunction]
pub fn split_node_name(value: &str) -> (&str, Option<&str>) {
    match port_separator(value) {
        Some(index) if index + 1 < value.len() => (&value[..index], Some(&value[index..])),
        _ => (value, None),
    }
}

#[pyfunction]
pub fn quote_attr(value: String) -> String {
    if !keyword(&value) && any_needs_quotes(&value) == Some(false) {
        value
    } else {
        make_quoted(&value)
    }
}
