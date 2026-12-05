//! The parse-v1 implementation: redirect, link, template, section, category and
//! file facts. Behavior is pinned by `apps/parser/contracts/parse-v1.json`.
//!
//! Every scan is linear; there are no backtracking expressions, so a hostile
//! document cannot force quadratic work.

use std::collections::HashSet;
use std::env;

/// Structured facts extracted from one wikitext document (parse-v1).
#[derive(Debug, Clone, PartialEq, Eq, Default)]
pub struct ParsedWikitext {
    pub redirect_target: Option<String>,
    pub link_targets: Vec<String>,
    pub template_targets: Vec<String>,
    pub sections: Vec<String>,
    pub categories: Vec<String>,
    pub images: Vec<String>,
    pub external_links: Vec<String>,
}

/// Parse one wikitext document.
pub fn parse(wikitext: &str) -> ParsedWikitext {
    let chars: Vec<char> = wikitext.chars().collect();
    let category = env::var("DJANKI_CATEGORY_NAMESPACE").unwrap_or_else(|_| "Category".into());
    let file = env::var("DJANKI_FILE_NAMESPACE").unwrap_or_else(|_| "File".into());
    ParsedWikitext {
        redirect_target: redirect_target(&chars),
        link_targets: link_targets(&chars),
        template_targets: template_targets(&chars),
        sections: section_headings(&chars),
        categories: namespace_link_targets(&chars, &[&category]),
        images: namespace_link_targets(&chars, &[&file, "image"]),
        external_links: external_links(&chars),
    }
}

/// Return whether `url` is a well-formed absolute http(s) URL.
pub(crate) fn is_absolute_http(url: &str) -> bool {
    let rest = if let Some(rest) = url.strip_prefix("https://") {
        rest
    } else if let Some(rest) = url.strip_prefix("http://") {
        rest
    } else {
        return false;
    };
    let authority_end = rest.find(['/', '?', '#']).unwrap_or(rest.len());
    let authority = &rest[..authority_end];
    if authority.is_empty() {
        return false;
    }
    let open = authority.contains('[');
    let close = authority.contains(']');
    open == close
}

fn external_links(chars: &[char]) -> Vec<String> {
    let mut links: Vec<String> = Vec::new();
    let mut seen: HashSet<String> = HashSet::new();
    let mut index = 0;
    while index < chars.len() {
        if chars[index] != '[' {
            index += 1;
            continue;
        }
        if index + 1 < chars.len() && chars[index + 1] == '[' {
            index += 2;
            continue;
        }
        let is_http = starts_with_at(chars, index + 1, "http://")
            || starts_with_at(chars, index + 1, "https://");
        if !is_http {
            index += 1;
            continue;
        }
        let Some(end) = chars[index + 1..].iter().position(|&c| c == ']') else {
            break;
        };
        let raw: String = chars[index + 1..index + 1 + end].iter().collect();
        let url = raw.split_whitespace().next().unwrap_or("");
        if is_absolute_http(url) {
            let owned = url.to_string();
            if seen.insert(owned.clone()) {
                links.push(owned);
            }
        }
        index = index + 1 + end + 1;
    }
    links
}

fn starts_with_at(chars: &[char], index: usize, pattern: &str) -> bool {
    let pattern: Vec<char> = pattern.chars().collect();
    index + pattern.len() <= chars.len() && chars[index..index + pattern.len()] == pattern[..]
}

fn redirect_target(chars: &[char]) -> Option<String> {
    let mut index = 0;
    while index < chars.len() && chars[index].is_whitespace() {
        index += 1;
    }
    if index >= chars.len() || chars[index] != '#' {
        return None;
    }
    index += 1;
    let english = ['r', 'e', 'd', 'i', 'r', 'e', 'c', 't'];
    let is_english = index + english.len() <= chars.len()
        && english
            .iter()
            .zip(&chars[index..index + english.len()])
            .all(|(expected, actual)| expected.eq_ignore_ascii_case(actual));
    let is_chinese = index + 3 <= chars.len()
        && chars[index] == '重'
        && chars[index + 1] == '定'
        && chars[index + 2] == '向';
    if is_english {
        index += english.len();
    } else if is_chinese {
        index += 3;
    } else {
        return None;
    }
    while index < chars.len() && chars[index].is_whitespace() {
        index += 1;
    }
    if index < chars.len() && chars[index] == ':' {
        index += 1;
        while index < chars.len() && chars[index].is_whitespace() {
            index += 1;
        }
    }
    if !starts_with_at(chars, index, "[[") {
        return None;
    }
    index += 2;
    let start = index;
    while index < chars.len() && chars[index] != '[' && chars[index] != ']' {
        index += 1;
    }
    if index == start || !starts_with_at(chars, index, "]]") {
        return None;
    }
    let target: String = chars[start..index].iter().collect();
    let target = target.trim();
    if target.is_empty() {
        None
    } else {
        Some(target.to_string())
    }
}

pub(crate) fn link_targets(chars: &[char]) -> Vec<String> {
    let mut targets = Vec::new();
    let mut index = 0;
    let mut budget = chars.len().saturating_mul(4).saturating_add(1024);
    while index + 1 < chars.len() {
        if !(chars[index] == '[' && chars[index + 1] == '[') {
            index += 1;
            continue;
        }
        let Some(end) = find_close(chars, index + 2, &mut budget) else {
            break;
        };
        let inner = &chars[index + 2..end];
        let pipe = inner.iter().position(|&c| c == '|');
        let (target_part, caption_part) = match pipe {
            Some(position) => (&inner[..position], Some(&inner[position + 1..])),
            None => (inner, None),
        };
        let valid_target = !target_part.is_empty()
            && !target_part
                .iter()
                .any(|&c| c == '[' || c == ']' || c == '|');
        let valid_caption = caption_part
            .map(|caption| !caption.iter().any(|&c| c == '[' || c == ']'))
            .unwrap_or(true);
        if valid_target && valid_caption {
            let target: String = target_part.iter().collect();
            let target = target.trim();
            if !target.is_empty() {
                targets.push(target.to_string());
            }
            index = end + 2;
        } else {
            index += 1;
        }
    }
    targets
}

fn find_close(chars: &[char], start: usize, budget: &mut usize) -> Option<usize> {
    let mut index = start;
    while index + 1 < chars.len() {
        if *budget == 0 {
            return None;
        }
        *budget -= 1;
        if chars[index] == ']' && chars[index + 1] == ']' {
            return Some(index);
        }
        index += 1;
    }
    None
}

pub(crate) fn template_targets(chars: &[char]) -> Vec<String> {
    let mut targets = Vec::new();
    let mut index = 0;
    let mut budget = chars.len().saturating_mul(4).saturating_add(1024);
    while index + 1 < chars.len() {
        if starts_with_at(chars, index, "{{{") {
            index += 3;
            continue;
        }
        if !starts_with_at(chars, index, "{{") {
            index += 1;
            continue;
        }
        if let Some(end) = find_template_end(chars, index, &mut budget) {
            let body: String = chars[index + 2..end - 2].iter().collect();
            let target = body.split('|').next().unwrap_or("").trim();
            if !target.is_empty() {
                targets.push(target.to_string());
            }
        }
        index += 2;
    }
    targets
}

fn find_template_end(chars: &[char], start: usize, budget: &mut usize) -> Option<usize> {
    // 0 = template, 1 = parameter.
    let mut stack = vec![0u8];
    let mut index = start + 2;
    while index < chars.len() {
        if *budget == 0 {
            return None;
        }
        *budget -= 1;
        if starts_with_at(chars, index, "{{{") {
            stack.push(1);
            index += 3;
        } else if starts_with_at(chars, index, "{{") {
            stack.push(0);
            index += 2;
        } else if starts_with_at(chars, index, "}}}") {
            match stack.last() {
                Some(1) => {
                    stack.pop();
                    index += 3;
                }
                Some(0) => {
                    stack.pop();
                    index += 2;
                }
                _ => index += 1,
            }
        } else if starts_with_at(chars, index, "}}") {
            if stack.last() == Some(&0) {
                stack.pop();
                index += 2;
            } else {
                index += 1;
            }
        } else {
            index += 1;
        }
        if stack.is_empty() {
            return Some(index);
        }
    }
    None
}

fn section_headings(chars: &[char]) -> Vec<String> {
    let mut headings = Vec::new();
    let mut start = 0;
    let mut index = 0;
    while index <= chars.len() {
        if index == chars.len() || chars[index] == '\n' {
            let line: String = chars[start..index].iter().collect();
            if let Some((_, text)) = parse_heading(&line) {
                headings.push(text);
            }
            start = index + 1;
        }
        index += 1;
    }
    headings
}

/// Return `(level, text)` when `line` is a heading.
pub fn parse_heading(line: &str) -> Option<(usize, String)> {
    let stripped = line.trim();
    let chars: Vec<char> = stripped.chars().collect();
    if chars.len() < 3 || chars[0] != '=' {
        return None;
    }
    let mut level = 0;
    while level < chars.len() && chars[level] == '=' {
        level += 1;
    }
    if level > 6 || level == chars.len() {
        return None;
    }
    let end = chars.len();
    let mut closing = 0;
    while end - closing > level && chars[end - closing - 1] == '=' {
        closing += 1;
    }
    if closing != level {
        return None;
    }
    let text: String = chars[level..end - closing].iter().collect();
    let text = text.trim().to_string();
    if text.is_empty() {
        None
    } else {
        Some((level, text))
    }
}

pub(crate) fn namespace_link_targets(chars: &[char], names: &[&str]) -> Vec<String> {
    let mut budget = chars.len().saturating_mul(4).saturating_add(1024);
    let names: Vec<String> = names
        .iter()
        .map(|name| name.replace('_', " ").to_lowercase())
        .collect();
    let mut targets = Vec::new();
    let mut index = 0;
    while index + 1 < chars.len() {
        if !(chars[index] == '[' && chars[index + 1] == '[') {
            index += 1;
            continue;
        }
        let Some(end) = find_close(chars, index + 2, &mut budget) else {
            break;
        };
        let inner = &chars[index + 2..end];
        let pipe = inner.iter().position(|&c| c == '|').unwrap_or(inner.len());
        let target: String = inner[..pipe].iter().collect();
        let target = target.trim();
        if let Some(position) = target.find(':') {
            let (prefix, remainder) = target.split_at(position);
            let prefix = prefix.trim().replace('_', " ").to_lowercase();
            let value = remainder[1..].trim();
            if names.contains(&prefix) && !value.is_empty() {
                targets.push(value.to_string());
            }
        }
        index = end + 2;
    }
    targets
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn redirects_are_case_insensitive_and_first_line_only() {
        assert_eq!(
            parse("#REDIRECT [[Foo]]").redirect_target.as_deref(),
            Some("Foo")
        );
        assert_eq!(
            parse("#重定向 [[中文]]").redirect_target.as_deref(),
            Some("中文")
        );
        assert_eq!(parse("Intro\n#REDIRECT [[Foo]]").redirect_target, None);
    }

    #[test]
    fn links_strip_captions_and_keep_order() {
        let parsed = parse("See [[Foo]] and [[Bar|the bar]] then [[ Baz ]]");
        assert_eq!(parsed.link_targets, vec!["Foo", "Bar", "Baz"]);
    }

    #[test]
    fn nested_templates_are_indexed_but_parameters_are_not() {
        let parsed =
            parse("{{Wrapper|{{Greeting|{{{name|World}}}}}}} and {{{fallback|{{Default}}}}}");
        assert_eq!(
            parsed.template_targets,
            vec!["Wrapper", "Greeting", "Default"]
        );
    }

    #[test]
    fn sections_and_namespace_links() {
        let parsed = parse(
            "== History ==\nText\n=== Deep ===\n[[Category:Science]] [[File:Photo.jpg|thumb]] [[Image:Other.png]]",
        );
        assert_eq!(parsed.sections, vec!["History", "Deep"]);
        assert_eq!(parsed.categories, vec!["Science"]);
        assert_eq!(parsed.images, vec!["Photo.jpg", "Other.png"]);
    }

    #[test]
    fn malformed_documents_do_not_hang() {
        let hostile = format!("[[Category:{}", "x".repeat(100_000));
        assert!(parse(&hostile).categories.is_empty());
    }
}
