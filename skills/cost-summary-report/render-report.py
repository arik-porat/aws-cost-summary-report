#!/usr/bin/env python3
"""
Render the AWS cost report HTML from a JSON data file and Jinja2-style template.
Uses only Python stdlib (no pip dependencies) with a minimal template engine.

Usage:
    python3 render-report.py <data.json> [--template <template.html>] [--output <output.html>]
"""

import json
import re
import sys
import os
from pathlib import Path


def format_currency(value):
    """Format a number as USD currency."""
    if value is None:
        return "$0"
    v = float(value)
    if abs(v) >= 1_000_000:
        return f"${v / 1_000_000:,.1f}M"
    elif abs(v) >= 1_000:
        return f"${v:,.0f}"
    elif abs(v) >= 1:
        return f"${v:,.2f}"
    else:
        return f"${v:.2f}"


def render_template(template_str, data):
    """
    Minimal Jinja2-compatible template renderer using only stdlib.
    Supports: {{var}}, {% for x in list %}...{% endfor %}, {% if cond %}...{% endif %}
    """
    output = _render_block(template_str, data)
    return output


def _resolve(expr, context):
    """Resolve a dotted expression like 'item.name' against context dict."""
    expr = expr.strip()
    parts = expr.split(".")
    val = context
    for part in parts:
        if isinstance(val, dict):
            val = val.get(part, "")
        else:
            val = getattr(val, part, "")
    return val


def _render_block(template, context):
    """Recursively render a template block."""
    result = []
    i = 0
    length = len(template)

    while i < length:
        # Look for next tag
        next_var = template.find("{{", i)
        next_block = template.find("{%", i)

        # Determine which comes first
        if next_var == -1 and next_block == -1:
            result.append(template[i:])
            break

        if next_block == -1 or (next_var != -1 and next_var < next_block):
            # Variable interpolation {{expr}}
            result.append(template[i:next_var])
            end = template.find("}}", next_var)
            if end == -1:
                result.append(template[next_var:])
                break
            expr = template[next_var + 2 : end].strip()
            val = _resolve(expr, context)
            result.append(str(val) if val is not None else "")
            i = end + 2

        else:
            # Block tag {% ... %}
            result.append(template[i:next_block])
            end = template.find("%}", next_block)
            if end == -1:
                result.append(template[next_block:])
                break
            tag_content = template[next_block + 2 : end].strip()
            i = end + 2

            if tag_content.startswith("for "):
                # Parse: for VAR in EXPR
                m = re.match(r"for\s+(\w+)\s+in\s+(.+)", tag_content)
                if not m:
                    continue
                loop_var = m.group(1)
                list_expr = m.group(2).strip()

                # Find matching endfor
                body, i = _find_end_block(template, i, "for", "endfor")
                items = _resolve(list_expr, context)
                if not items:
                    items = []
                for item in items:
                    loop_ctx = dict(context)
                    loop_ctx[loop_var] = item
                    result.append(_render_block(body, loop_ctx))

            elif tag_content.startswith("if "):
                cond_expr = tag_content[3:].strip()
                body, i = _find_end_block(template, i, "if", "endif")
                val = _resolve(cond_expr, context)
                if val:
                    result.append(_render_block(body, context))

            # else: unknown tag, skip

    return "".join(result)


def _find_end_block(template, start, block_type, end_tag):
    """Find the matching end tag, handling nesting."""
    depth = 1
    i = start
    while i < len(template):
        next_tag = template.find("{%", i)
        if next_tag == -1:
            return template[start:], len(template)
        end = template.find("%}", next_tag)
        if end == -1:
            return template[start:], len(template)
        tag = template[next_tag + 2 : end].strip()
        if tag.startswith(block_type + " "):
            depth += 1
        elif tag == end_tag:
            depth -= 1
            if depth == 0:
                return template[start:next_tag], end + 2
        i = end + 2
    return template[start:], len(template)


def main():
    if len(sys.argv) < 2:
        print("Usage: python3 render-report.py <data.json> [--template <path>] [--output <path>]")
        sys.exit(1)

    data_path = sys.argv[1]

    # Parse optional args
    template_path = None
    output_path = None
    args = sys.argv[2:]
    i = 0
    while i < len(args):
        if args[i] == "--template" and i + 1 < len(args):
            template_path = args[i + 1]
            i += 2
        elif args[i] == "--output" and i + 1 < len(args):
            output_path = args[i + 1]
            i += 2
        else:
            i += 1

    # Default template path: same directory as this script
    if template_path is None:
        script_dir = Path(__file__).parent
        template_path = script_dir / "report-template.html"

    # Load data
    with open(data_path, "r") as f:
        data = json.load(f)

    # Load template
    with open(template_path, "r") as f:
        template_str = f.read()

    # Render
    html = render_template(template_str, data)

    # Output
    if output_path is None:
        account_id = data.get("account_id", "unknown")
        output_path = f"account-{account_id}-cost-report.html"

    with open(output_path, "w") as f:
        f.write(html)

    print(f"Report written to: {output_path}")
    return output_path


if __name__ == "__main__":
    main()
