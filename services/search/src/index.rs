//! The search-v1 in-memory index: case-insensitive substring matching over title,
//! main text and canonical properties, with plain-text snippets.

use std::collections::BTreeMap;

/// One indexed document.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Document {
    pub page_id: u64,
    pub revision_id: u64,
    pub title: String,
    pub text: String,
    /// Canonical JSON text of the page properties; matched as plain text.
    pub properties: String,
}

/// One query result.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Hit {
    pub page_id: u64,
    pub revision_id: u64,
    pub title: String,
    pub snippet: String,
}

/// The in-memory index. Documents are keyed by page id.
#[derive(Debug, Default)]
pub struct Index {
    documents: BTreeMap<u64, Document>,
    next_id: u64,
}

impl Index {
    /// Create an empty index.
    pub fn new() -> Self {
        Self {
            documents: BTreeMap::new(),
            next_id: 1,
        }
    }

    /// Remove every document and reset the anonymous id sequence.
    pub fn reset(&mut self) {
        self.documents.clear();
        self.next_id = 1;
    }

    /// Insert or replace a document.
    pub fn upsert(&mut self, document: Document) {
        self.documents.insert(document.page_id, document);
    }

    /// Insert a document without a page id and return the assigned id.
    ///
    /// This is the path the search-v1 conformance suite uses; production
    /// indexing always supplies a real page id.
    pub fn index_anonymous(&mut self, title: String, text: String, properties: String) -> u64 {
        let page_id = self.next_id;
        self.next_id += 1;
        self.upsert(Document {
            page_id,
            revision_id: page_id * 100,
            title,
            text,
            properties,
        });
        page_id
    }

    /// Remove one document, returning whether it existed.
    pub fn remove(&mut self, page_id: u64) -> bool {
        self.documents.remove(&page_id).is_some()
    }

    /// Number of indexed documents.
    pub fn len(&self) -> usize {
        self.documents.len()
    }

    /// Whether the index is empty.
    pub fn is_empty(&self) -> bool {
        self.documents.is_empty()
    }

    /// Return matching hits in page-id order, honouring limit and offset.
    pub fn search(&self, query: &str, limit: usize, offset: usize) -> Vec<Hit> {
        let needle = query.to_lowercase();
        if needle.is_empty() {
            return Vec::new();
        }
        let mut hits: Vec<(u8, Hit)> = self
            .documents
            .values()
            .filter(|document| haystack(document).to_lowercase().contains(&needle))
            .map(|document| {
                let score = if document.title.to_lowercase().contains(&needle) {
                    0
                } else {
                    1
                };
                (
                    score,
                    Hit {
                        page_id: document.page_id,
                        revision_id: document.revision_id,
                        title: document.title.clone(),
                        snippet: snippet(document, query),
                    },
                )
            })
            .collect();
        hits.sort_by_key(|(score, hit)| (*score, hit.page_id));
        hits.into_iter()
            .map(|(_, hit)| hit)
            .skip(offset)
            .take(limit)
            .collect()
    }
}

fn haystack(document: &Document) -> String {
    format!(
        "{}\n{}\n{}",
        document.title, document.text, document.properties
    )
}

fn snippet(document: &Document, query: &str) -> String {
    const RADIUS: usize = 70;
    let candidates = [document.text.as_str(), document.title.as_str()];
    for candidate in candidates {
        if let Some(text) = excerpt(candidate, query, RADIUS) {
            return text;
        }
    }
    let combined = haystack(document);
    excerpt(&combined, query, RADIUS).unwrap_or_else(|| combined.chars().take(RADIUS * 2).collect())
}

fn excerpt(text: &str, query: &str, radius: usize) -> Option<String> {
    if text.is_empty() || query.is_empty() {
        return None;
    }
    let lower = text.to_lowercase();
    let position = lower.find(&query.to_lowercase())?;
    let start = floor_boundary(text, position.saturating_sub(radius));
    let end = ceiling_boundary(text, (position + query.len() + radius).min(text.len()));
    let prefix = if start > 0 { "…" } else { "" };
    let suffix = if end < text.len() { "…" } else { "" };
    Some(format!("{prefix}{}{suffix}", &text[start..end]))
}

fn floor_boundary(text: &str, mut index: usize) -> usize {
    while index > 0 && !text.is_char_boundary(index) {
        index -= 1;
    }
    index
}

fn ceiling_boundary(text: &str, mut index: usize) -> usize {
    while index < text.len() && !text.is_char_boundary(index) {
        index += 1;
    }
    index
}

/// Serialize a document as a JSON object.
pub fn document_json(document: &Document) -> String {
    format!(
        "{{\"page_id\":{},\"revision_id\":{},\"title\":\"{}\",\"text\":\"{}\",\"properties\":\"{}\"}}",
        document.page_id,
        document.revision_id,
        crate::json::escape(&document.title),
        crate::json::escape(&document.text),
        crate::json::escape(&document.properties)
    )
}

/// Build a document from a persisted JSON object.
pub fn document_from_json(value: &crate::json::Json) -> Option<Document> {
    let page_id = match value.get("page_id")? {
        crate::json::Json::Number(number) => *number as u64,
        _ => return None,
    };
    let revision_id = match value.get("revision_id")? {
        crate::json::Json::Number(number) => *number as u64,
        _ => page_id,
    };
    Some(Document {
        page_id,
        revision_id,
        title: value.get("title")?.as_str()?.to_string(),
        text: value.get("text")?.as_str()?.to_string(),
        properties: value.get("properties")?.as_str()?.to_string(),
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    fn document(page_id: u64, title: &str, text: &str) -> Document {
        Document {
            page_id,
            revision_id: page_id * 10,
            title: title.into(),
            text: text.into(),
            properties: "{}".into(),
        }
    }

    #[test]
    fn matches_case_insensitively_and_pages() {
        let mut index = Index::new();
        index.upsert(document(1, "Coast", "A lighthouse stands by the coast."));
        index.upsert(document(2, "Mountain", "A granite peak rises inland."));

        let hits = index.search("LIGHTHOUSE", 20, 0);
        assert_eq!(hits.len(), 1);
        assert_eq!(hits[0].page_id, 1);
        assert!(hits[0].snippet.to_lowercase().contains("lighthouse"));
        assert_eq!(index.search("a", 1, 1).len(), 1);
    }

    #[test]
    fn title_matches_rank_before_body_matches() {
        let mut index = Index::new();
        index.upsert(document(1, "Coast", "A lighthouse by the sea"));
        index.upsert(document(2, "Lighthouse keeper", "A title page"));
        let hits = index.search("lighthouse", 10, 0);
        assert_eq!(hits[0].page_id, 2);
        assert_eq!(hits[1].page_id, 1);
    }

    #[test]
    fn empty_query_matches_nothing() {
        let mut index = Index::new();
        index.upsert(document(1, "Coast", "Text"));
        assert!(index.search("", 20, 0).is_empty());
    }
}
