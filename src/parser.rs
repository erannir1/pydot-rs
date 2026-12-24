use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use pyo3::types::PyList;

type Attr = (String, Option<String>);
type Attrs = Vec<Attr>;

#[derive(Clone, Debug, PartialEq, Eq)]
enum Token {
    Id(String),
    Quoted(String),
    Html(String),
    Arrow,
    Char(u8),
}

enum Endpoint {
    Node(String),
    Subgraph(Body),
}

enum Statement {
    Attr(Attr),
    Node(String, Attrs),
    Edge(Vec<Endpoint>, Attrs),
    Subgraph(Body),
}

struct Body {
    name: String,
    keyword: bool,
    statements: Vec<Statement>,
}

struct Graph {
    body: Body,
    directed: bool,
    strict: bool,
}

struct Lexer<'a> {
    text: &'a str,
    bytes: &'a [u8],
    pos: usize,
}

impl<'a> Lexer<'a> {
    fn new(text: &'a str) -> Self {
        Self {
            text,
            bytes: text.as_bytes(),
            pos: 0,
        }
    }

    fn rest(&self) -> &'a str {
        &self.text[self.pos..]
    }

    fn token(&mut self) -> Result<Option<Token>, ()> {
        loop {
            let Some(&first) = self.bytes.get(self.pos) else {
                return Ok(None);
            };
            if first.is_ascii_whitespace() {
                self.pos += 1;
            } else if first == b'#' || self.rest().starts_with("//") {
                self.pos += self.rest().find('\n').unwrap_or(self.rest().len());
            } else if self.rest().starts_with("/*") {
                self.pos += self.rest()[2..].find("*/").ok_or(())? + 4;
            } else {
                break;
            }
        }
        let start = self.pos;
        let byte = self.bytes[self.pos];
        let token = match byte {
            b'"' => {
                self.pos += 1;
                loop {
                    match *self.bytes.get(self.pos).ok_or(())? {
                        b'"' => {
                            self.pos += 1;
                            break;
                        }
                        b'\\' => self.pos += 2,
                        _ => self.pos += 1,
                    }
                }
                let quoted = self.text[start..self.pos]
                    .replace("\\\r\n", "")
                    .replace("\\\n", "");
                Token::Quoted(quoted)
            }
            b'<' => {
                self.pos += 1;
                let mut depth = 1usize;
                while depth > 0 {
                    match *self.bytes.get(self.pos).ok_or(())? {
                        b'<' => depth += 1,
                        b'>' => depth -= 1,
                        _ => {}
                    }
                    self.pos += 1;
                }
                Token::Html(self.text[start..self.pos].to_owned())
            }
            b'-' if self.rest().starts_with("->") || self.rest().starts_with("--") => {
                self.pos += 2;
                Token::Arrow
            }
            b'{' | b'}' | b'[' | b']' | b'=' | b':' | b';' | b',' | b'+' | b'-' => {
                self.pos += 1;
                Token::Char(byte)
            }
            _ => {
                let size: usize = self
                    .rest()
                    .chars()
                    .take_while(|ch| ch.is_alphanumeric() || matches!(ch, '_' | '.'))
                    .map(char::len_utf8)
                    .sum();
                if size == 0 {
                    return Err(());
                }
                self.pos += size;
                Token::Id(self.text[start..self.pos].to_owned())
            }
        };
        Ok(Some(token))
    }

    fn tokenize(mut self) -> (Vec<Token>, bool) {
        let mut tokens = Vec::new();
        loop {
            match self.token() {
                Ok(Some(token)) => tokens.push(token),
                Ok(None) => return (tokens, true),
                Err(()) => return (tokens, false),
            }
        }
    }
}

struct Parser {
    tokens: Vec<Token>,
    pos: usize,
}

impl Parser {
    fn take(&mut self, token: &Token) -> bool {
        if self.tokens.get(self.pos) == Some(token) {
            self.pos += 1;
            true
        } else {
            false
        }
    }

    fn byte(&mut self, byte: u8) -> bool {
        self.take(&Token::Char(byte))
    }

    fn keyword(&mut self, expected: &str) -> bool {
        if matches!(self.tokens.get(self.pos), Some(Token::Id(value)) if value.eq_ignore_ascii_case(expected))
        {
            self.pos += 1;
            true
        } else {
            false
        }
    }

    fn expect(&mut self, byte: u8) -> Result<(), ()> {
        self.byte(byte).then_some(()).ok_or(())
    }

    fn id(&mut self) -> Result<String, ()> {
        let token = self.tokens.get(self.pos).ok_or(())?;
        match token {
            Token::Id(value) | Token::Html(value) => {
                self.pos += 1;
                Ok(value.clone())
            }
            Token::Quoted(value) => {
                self.pos += 1;
                if self.tokens.get(self.pos) != Some(&Token::Char(b'+')) {
                    return Ok(value.clone());
                }
                let mut joined = value[..value.len() - 1].to_owned();
                while self.byte(b'+') {
                    let Some(Token::Quoted(part)) = self.tokens.get(self.pos) else {
                        return Err(());
                    };
                    joined.push_str(&part[1..part.len() - 1]);
                    self.pos += 1;
                }
                joined.push('"');
                Ok(joined)
            }
            _ => Err(()),
        }
    }

    fn value(&mut self) -> Result<String, ()> {
        let negative = self.byte(b'-');
        let value = self.id()?;
        if negative {
            if !value
                .bytes()
                .all(|byte| byte.is_ascii_digit() || byte == b'.')
            {
                return Err(());
            }
            return Ok(format!("-{value}"));
        }
        Ok(value)
    }

    fn attrs(&mut self) -> Result<Attrs, ()> {
        let mut attrs = Vec::new();
        while self.byte(b'[') {
            while !self.byte(b']') {
                let key = self.id()?;
                let value = if self.byte(b'=') {
                    Some(self.value()?)
                } else {
                    None
                };
                attrs.push((key, value));
                self.byte(b',');
            }
        }
        Ok(attrs)
    }

    fn body(&mut self, name: String, keyword: bool, depth: usize) -> Result<Body, ()> {
        if depth > 128 {
            return Err(());
        }
        self.expect(b'{')?;
        let mut statements = Vec::new();
        while !self.byte(b'}') {
            statements.push(self.statement(depth)?);
            self.byte(b';');
        }
        Ok(Body {
            name,
            keyword,
            statements,
        })
    }

    fn endpoint(&mut self, depth: usize) -> Result<Endpoint, ()> {
        let start = self.pos;
        if self.keyword("subgraph") {
            let name = self.id().unwrap_or_default();
            if matches!(self.tokens.get(self.pos), Some(Token::Char(b'{'))) {
                return self.body(name, true, depth + 1).map(Endpoint::Subgraph);
            }
            self.pos = start;
        }
        if matches!(self.tokens.get(self.pos), Some(Token::Char(b'{'))) {
            return self
                .body(String::new(), false, depth + 1)
                .map(Endpoint::Subgraph);
        }
        let mut id = self.id()?;
        for _ in 0..2 {
            if !self.byte(b':') {
                break;
            }
            id.push(':');
            id.push_str(&self.id()?);
        }
        Ok(Endpoint::Node(id))
    }

    fn statement(&mut self, depth: usize) -> Result<Statement, ()> {
        let point = self.endpoint(depth)?;
        if self.take(&Token::Arrow) {
            let mut points = vec![point, self.endpoint(depth)?];
            while self.take(&Token::Arrow) {
                points.push(self.endpoint(depth)?);
            }
            return Ok(Statement::Edge(points, self.attrs()?));
        }
        match point {
            Endpoint::Node(name) if self.byte(b'=') => {
                Ok(Statement::Attr((name, Some(self.value()?))))
            }
            Endpoint::Node(mut name) => {
                let has_attrs = self.tokens.get(self.pos) == Some(&Token::Char(b'['));
                if has_attrs
                    && matches!(
                        name.to_ascii_lowercase().as_str(),
                        "graph" | "edge" | "node"
                    )
                {
                    name.make_ascii_lowercase();
                }
                Ok(Statement::Node(name, self.attrs()?))
            }
            Endpoint::Subgraph(body) => Ok(Statement::Subgraph(body)),
        }
    }

    fn graph(&mut self) -> Result<Graph, ()> {
        let strict = self.keyword("strict");
        let directed = self.keyword("digraph");
        if !directed && !self.keyword("graph") {
            return Err(());
        }
        let name = self.id().unwrap_or_default();
        let body = self.body(name, true, 0)?;
        self.byte(b';');
        Ok(Graph {
            body,
            directed,
            strict,
        })
    }
}

type Plan = (String, bool, bool, Py<PyList>);

impl Body {
    fn plan(self, py: Python<'_>) -> PyResult<(String, bool, Py<PyList>)> {
        let statements = PyList::empty(py);
        for statement in self.statements {
            match statement {
                Statement::Attr((key, value)) => statements.append(("attr", key, value))?,
                Statement::Node(name, attrs) => statements.append(("node", name, attrs))?,
                Statement::Edge(points, attrs) => {
                    let endpoints = PyList::empty(py);
                    for point in points {
                        match point {
                            Endpoint::Node(name) => endpoints.append(name)?,
                            Endpoint::Subgraph(body) => endpoints.append(body.plan(py)?)?,
                        }
                    }
                    statements.append(("edge", endpoints, attrs))?;
                }
                Statement::Subgraph(body) => statements.append(("subgraph", body.plan(py)?))?,
            }
        }
        Ok((self.name, self.keyword, statements.unbind()))
    }
}

#[pyfunction]
#[pyo3(signature = (source, *, strict_input=false, max_bytes=None))]
pub fn parse(
    py: Python<'_>,
    source: &str,
    strict_input: bool,
    max_bytes: Option<usize>,
) -> PyResult<Option<Vec<Plan>>> {
    if max_bytes.is_some_and(|limit| source.len() > limit) {
        return Err(PyValueError::new_err("DOT input exceeds max_bytes."));
    }

    let graphs = py.detach(|| {
        let (tokens, complete) = Lexer::new(source).tokenize();
        if strict_input && !complete {
            return None;
        }
        let mut parser = Parser { tokens, pos: 0 };
        let mut graphs = Vec::new();
        while parser.pos < parser.tokens.len() {
            match parser.graph() {
                Ok(graph) => graphs.push(graph),
                Err(()) if strict_input => return None,
                Err(()) => break,
            }
        }
        (!graphs.is_empty()).then_some(graphs)
    });
    let Some(graphs) = graphs else {
        return Ok(None);
    };
    graphs
        .into_iter()
        .map(|graph| {
            let (name, _, statements) = graph.body.plan(py)?;
            Ok((name, graph.directed, graph.strict, statements))
        })
        .collect::<PyResult<Vec<_>>>()
        .map(Some)
}

#[pyfunction]
pub fn html_fragment(source: &str, start: usize) -> Option<(usize, String)> {
    let (byte_pos, ch) = source.char_indices().nth(start)?;
    if ch != '<' {
        return None;
    }
    let mut lexer = Lexer::new(source);
    lexer.pos = byte_pos;
    let Token::Html(value) = lexer.token().ok()?? else {
        return None;
    };
    Some((start + value.chars().count(), value))
}

#[pyfunction]
pub fn attr_fragment(source: &str, default: bool, parse_all: bool) -> Option<(String, Attrs)> {
    let (tokens, complete) = Lexer::new(source).tokenize();
    if parse_all && !complete {
        return None;
    }
    let mut parser = Parser { tokens, pos: 0 };
    let name = if default {
        ["graph", "node", "edge"]
            .into_iter()
            .find(|key| parser.keyword(key))?
            .to_owned()
    } else {
        String::new()
    };
    if parser.tokens.get(parser.pos) != Some(&Token::Char(b'[')) {
        return None;
    }
    let attributes = parser.attrs().ok()?;
    parser.byte(b';');
    if parse_all && parser.pos != parser.tokens.len() {
        return None;
    }
    Some((name, attributes))
}
