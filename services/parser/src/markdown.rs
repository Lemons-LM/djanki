//! Native Markdown rendering (markdown-v1): CommonMark with raw HTML escaped,
//! wiki links, and CJK-safe emphasis. Behavior is pinned by
//! `apps/parser/contracts/markdown-v1.json`.

use std::collections::{BTreeMap, HashSet};

use pulldown_cmark::{Event, Options, Parser, Tag, TagEnd};

use crate::parser::{is_absolute_http, link_targets, template_targets};
use crate::render::{escape_html, render_wiki_link};

const PLACEHOLDER: &str = "DJANKIMARKDOWNPLACEHOLDER{}END";

/// Structured facts extracted from one Markdown document (markdown-parser/1).
#[derive(Debug, Clone, PartialEq, Eq, Default)]
pub struct ParsedMarkdown {
    pub link_targets: Vec<String>,
    pub template_targets: Vec<String>,
    pub external_links: Vec<String>,
}

/// Extract wiki links, transclusions and absolute external links from Markdown.
pub fn parse_markdown(text: &str) -> ParsedMarkdown {
    let chars: Vec<char> = text.chars().collect();
    let mut external_links: Vec<String> = Vec::new();
    let mut seen: HashSet<String> = HashSet::new();
    for event in Parser::new_ext(text, Options::empty()) {
        if let Event::Start(Tag::Link { dest_url, .. }) = event {
            let url = dest_url.as_ref();
            if is_absolute_http(url) {
                let owned = url.to_string();
                if seen.insert(owned.clone()) {
                    external_links.push(owned);
                }
            }
        }
    }
    ParsedMarkdown {
        link_targets: dedupe(link_targets(&chars)),
        template_targets: dedupe(template_targets(&chars)),
        external_links,
    }
}

fn dedupe(values: Vec<String>) -> Vec<String> {
    let mut seen: HashSet<String> = HashSet::new();
    let mut result: Vec<String> = Vec::new();
    for value in values {
        if seen.insert(value.clone()) {
            result.push(value);
        }
    }
    result
}

/// Render one Markdown document to escaped HTML.
pub fn render_markdown(text: &str, link_prefix: &str, images: &BTreeMap<String, String>) -> String {
    let mut replacements: Vec<String> = Vec::new();
    let prepared = preprocess(text, link_prefix, images, &mut replacements);
    let mut output = render_events(&prepared);
    for (index, replacement) in replacements.iter().enumerate() {
        output = output.replace(&PLACEHOLDER.replace("{}", &index.to_string()), replacement);
    }
    output
}

fn preprocess(
    text: &str,
    link_prefix: &str,
    images: &BTreeMap<String, String>,
    replacements: &mut Vec<String>,
) -> String {
    let with_links = extract_wiki_links(text, link_prefix, images, replacements);
    extract_cjk_emphasis(&with_links, replacements)
}

fn push_placeholder(replacements: &mut Vec<String>, value: String) -> String {
    let index = replacements.len();
    replacements.push(value);
    PLACEHOLDER.replace("{}", &index.to_string())
}

fn extract_wiki_links(
    text: &str,
    link_prefix: &str,
    images: &BTreeMap<String, String>,
    replacements: &mut Vec<String>,
) -> String {
    let chars: Vec<char> = text.chars().collect();
    let mut output = String::new();
    let mut index = 0;
    while index < chars.len() {
        if chars[index] == '[' && index + 1 < chars.len() && chars[index + 1] == '[' {
            if let Some(end) = find_sequence(&chars, index + 2, "]]") {
                let inner = &chars[index + 2..end];
                let pipe = inner.iter().position(|&c| c == '|');
                let (target_part, caption) = match pipe {
                    Some(position) => (&inner[..position], Some(&inner[position + 1..])),
                    None => (inner, None),
                };
                let valid = !target_part.is_empty()
                    && !target_part
                        .iter()
                        .any(|&c| c == '[' || c == ']' || c == '|')
                    && caption
                        .map(|caption| !caption.iter().any(|&c| c == '[' || c == ']'))
                        .unwrap_or(true);
                if valid {
                    let raw_target: String = target_part.iter().collect();
                    let caption_text = caption.map(|caption| caption.iter().collect::<String>());
                    let html =
                        render_wiki_link(&raw_target, caption_text.as_deref(), link_prefix, images);
                    output.push_str(&push_placeholder(replacements, html));
                    index = end + 2;
                    continue;
                }
            }
        }
        output.push(chars[index]);
        index += 1;
    }
    output
}

fn extract_cjk_emphasis(text: &str, replacements: &mut Vec<String>) -> String {
    let chars: Vec<char> = text.chars().collect();
    let mut output = String::new();
    let mut index = 0;
    while index < chars.len() {
        let strong = index + 1 < chars.len() && chars[index] == '*' && chars[index + 1] == '*';
        let emphasis = chars[index] == '*' && !strong;
        if strong || emphasis {
            let marker_len = if strong { 2 } else { 1 };
            let closing = if strong { "**" } else { "*" };
            if let Some(end) = find_sequence(&chars, index + marker_len, closing) {
                let inner: String = chars[index + marker_len..end].iter().collect();
                if contains_cjk(&inner) {
                    let tag = if strong { "strong" } else { "em" };
                    let html = format!("<{tag}>{}</{tag}>", escape_html(&inner));
                    output.push_str(&push_placeholder(replacements, html));
                    index = end + marker_len;
                    continue;
                }
            }
        }
        output.push(chars[index]);
        index += 1;
    }
    output
}

fn contains_cjk(text: &str) -> bool {
    text.chars().any(|c| {
        matches!(c as u32,
            0x3000..=0x303F | 0x3400..=0x4DBF | 0x4E00..=0x9FFF | 0xFF00..=0xFFEF)
    })
}

fn find_sequence(chars: &[char], start: usize, pattern: &str) -> Option<usize> {
    let pattern: Vec<char> = pattern.chars().collect();
    let mut index = start;
    while index + pattern.len() <= chars.len() {
        if chars[index..index + pattern.len()] == pattern[..] {
            return Some(index);
        }
        index += 1;
    }
    None
}

fn render_events(prepared: &str) -> String {
    let mut output = String::new();
    for event in Parser::new_ext(prepared, Options::empty()) {
        match event {
            Event::Start(tag) => match tag {
                Tag::Paragraph => output.push_str("<p>"),
                Tag::Heading { level, .. } => output.push_str(&format!("<{level}>")),
                Tag::BlockQuote(_) => output.push_str("<blockquote>\n"),
                Tag::HtmlBlock => output.push_str("<p>"),
                Tag::CodeBlock(_) => output.push_str("<pre><code>"),
                Tag::List(Some(_)) => output.push_str("<ol>\n"),
                Tag::List(None) => output.push_str("<ul>\n"),
                Tag::Item => output.push_str("<li>"),
                Tag::Emphasis => output.push_str("<em>"),
                Tag::Strong => output.push_str("<strong>"),
                Tag::Link { dest_url, .. } => {
                    output.push_str(&format!("<a href=\"{}\">", escape_html(&dest_url)))
                }
                Tag::Image { dest_url, .. } => {
                    output.push_str(&format!("<img src=\"{}\" alt=\"", escape_html(&dest_url)))
                }
                _ => {}
            },
            Event::End(tag) => match tag {
                TagEnd::Paragraph => output.push_str("</p>\n"),
                TagEnd::Heading(level) => output.push_str(&format!("</{level}>\n")),
                TagEnd::BlockQuote(_) => output.push_str("</blockquote>\n"),
                TagEnd::HtmlBlock => output.push_str("</p>\n"),
                TagEnd::CodeBlock => output.push_str("</code></pre>\n"),
                TagEnd::List(true) => output.push_str("</ol>\n"),
                TagEnd::List(false) => output.push_str("</ul>\n"),
                TagEnd::Item => output.push_str("</li>\n"),
                TagEnd::Emphasis => output.push_str("</em>"),
                TagEnd::Strong => output.push_str("</strong>"),
                TagEnd::Link => output.push_str("</a>"),
                TagEnd::Image => output.push_str("\">"),
                _ => {}
            },
            Event::Text(text) => output.push_str(&escape_html(&text)),
            Event::Code(code) => output.push_str(&format!("<code>{}</code>", escape_html(&code))),
            Event::Html(html) | Event::InlineHtml(html) => output.push_str(&escape_html(&html)),
            Event::SoftBreak => output.push('\n'),
            Event::HardBreak => output.push_str("<br>\n"),
            Event::Rule => output.push_str("<hr>\n"),
            _ => {}
        }
    }
    output
}

#[cfg(test)]
mod tests {
    use super::*;

    fn images() -> BTreeMap<String, String> {
        BTreeMap::new()
    }

    #[test]
    fn renders_cjk_emphasis_without_spaces() {
        assert_eq!(
            render_markdown("这是**粗体**文字", "/wiki/", &images()),
            "<p>这是<strong>粗体</strong>文字</p>\n"
        );
        assert_eq!(
            render_markdown("**中文**，后面", "/wiki/", &images()),
            "<p><strong>中文</strong>，后面</p>\n"
        );
    }

    #[test]
    fn escapes_raw_html_and_renders_blocks() {
        assert_eq!(
            render_markdown("<script>x</script>", "/wiki/", &images()),
            "<p>&lt;script&gt;x&lt;/script&gt;</p>\n"
        );
        assert_eq!(
            render_markdown("# Title\n\n- a\n- b", "/wiki/", &images()),
            "<h1>Title</h1>\n<ul>\n<li>a</li>\n<li>b</li>\n</ul>\n"
        );
    }

    #[test]
    fn renders_wiki_links() {
        assert_eq!(
            render_markdown("[[Foo|bar]]", "/wiki/", &images()),
            "<p><a href=\"/wiki/Foo\">bar</a></p>\n"
        );
    }
}
