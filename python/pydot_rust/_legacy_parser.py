# SPDX-FileCopyrightText: 2025 pydot contributors
# SPDX-License-Identifier: MIT

"""Optional bindings for legacy pyparsing-shaped result objects."""

from pyparsing import ParseException, ParseResults, Token, lineno

from . import _native
from .dot_parser import parse_dot_data


class P_AttrList:
    def __init__(self, tokens):
        self.attrs = {}
        remaining = list(tokens)
        index = 0
        while index < len(remaining):
            key = remaining[index]
            if index + 2 < len(remaining) and remaining[index + 1] == "=":
                self.attrs[key] = remaining[index + 2]
                index += 3
            else:
                self.attrs[key] = None
                index += 1

    def __repr__(self):
        return f"{type(self).__name__}({self.attrs!r})"


class DefaultStatement(P_AttrList):
    def __init__(self, default_type, attrs):
        self.default_type = default_type
        self.attrs = attrs

    def __repr__(self):
        return f"{type(self).__name__}({self.default_type}, {self.attrs!r})"


class HTML(Token):
    def parseImpl(self, instring, loc, do_actions=True):
        if instring[loc:loc + 1] != "<":
            raise ParseException(instring, loc, "expected <", self)
        result = _native.html_fragment(instring, loc)
        if result is None:
            raise ParseException(
                instring, len(instring), f"HTML: expected '>' to match '<' on line {lineno(loc, instring)}", self
            )
        return result


class _Fragment:
    def __init__(self, kind, results_name=None):
        self.kind = kind
        self.results_name = results_name

    def __call__(self, results_name):
        return type(self)(self.kind, results_name)

    set_results_name = __call__

    def parse_string(self, text, parse_all=False):
        if self.kind == "parser":
            parsed = parse_dot_data(text)
        elif self.kind == "edge":
            graphs = parse_dot_data(f"graph {{ {text} }}")
            parsed = graphs[0].get_edges() if graphs else None
        else:
            fragment = _native.attr_fragment(text, self.kind == "defaults", parse_all)
            if fragment is None:
                parsed = None
            else:
                name, attributes = fragment
                if name:
                    parsed = [DefaultStatement(name, dict(attributes))]
                else:
                    result = P_AttrList(())
                    result.attrs.update(attributes)
                    parsed = [result]
        if not parsed:
            raise ParseException(text, 0, f"Expected {self.kind}")
        results = ParseResults(parsed)
        if self.results_name:
            results[self.results_name] = results if self.kind == "attributes" else results[0]
        return results

    parseString = parse_string


class GraphParser:
    parser = _Fragment("parser")
    edge_stmt = _Fragment("edge")
    attr_list = _Fragment("attributes")
    default_stmt = _Fragment("defaults")


graphparser = GraphParser.parser
