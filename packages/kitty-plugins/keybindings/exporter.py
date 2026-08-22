"""
Cheatsheet and documentation exporter for Kitty keybindings.
Supports Markdown, standalone interactive HTML, JSON, and plain text formats.
"""

import json
from pathlib import Path
from typing import Dict, List, Optional

from .conflicts import Conflict, ConflictDetector
from .parser import Binding


def _format_kbd_html(key: str) -> str:
    """Formats key combo as HTML <kbd> elements."""
    chords = key.split(">")
    formatted_chords = []
    for chord in chords:
        parts = chord.split("+")
        kbd_parts = "".join(f"<kbd>{p.strip()}</kbd>" for p in parts)
        formatted_chords.append(kbd_parts)
    return " <span class='chord-sep'>then</span> ".join(formatted_chords)


def _format_kbd_md(key: str) -> str:
    """Formats key combo as Markdown kbd tags."""
    chords = key.split(">")
    formatted_chords = []
    for chord in chords:
        parts = chord.split("+")
        kbd_parts = "+".join(f"`{p.strip()}`" for p in parts)
        formatted_chords.append(kbd_parts)
    return " then ".join(formatted_chords)


def export_markdown(
    bindings: List[Binding], conflicts: Optional[List[Conflict]] = None, title: str = "Kitty Keybindings Cheatsheet"
) -> str:
    """Generates a comprehensive Markdown cheatsheet."""
    if conflicts is None:
        conflicts = ConflictDetector(bindings).analyze()

    lines = []
    lines.append(f"# 🐱 {title}\n")
    lines.append(f"> Auto-generated reference for Kitty terminal keybindings.\n")
    lines.append(f"- **Total Keybindings:** {len(bindings)}")
    lines.append(f"- **Custom / Overridden:** {sum(1 for b in bindings if b.is_custom)}")
    lines.append(f"- **Default:** {sum(1 for b in bindings if b.is_default)}")
    lines.append(f"- **Active Conflicts:** {len(conflicts)}\n")

    if conflicts:
        lines.append("## ⚠️ Detected Conflicts / Warnings\n")
        lines.append("| Severity | Key | Issue | Suggestion |")
        lines.append("|:---:|:---|:---|:---|")
        for c in conflicts:
            sev_icon = "🔴" if c.severity.value == "error" else "🟡"
            lines.append(f"| {sev_icon} `{c.severity.value.upper()}` | `{c.key}` | {c.message} | {c.suggestion} |")
        lines.append("\n---\n")

    # Group by category
    categories: Dict[str, List[Binding]] = {}
    for b in bindings:
        categories.setdefault(b.category, []).append(b)

    for cat_name, cat_bindings in sorted(categories.items()):
        lines.append(f"## {cat_name}\n")
        lines.append("| Key Combination | Action | Type | Description |")
        lines.append("|:---|:---|:---:|:---|")
        for b in cat_bindings:
            key_md = _format_kbd_md(b.key)
            if b.mode:
                key_md = f"**[{b.mode}]** {key_md}"
            
            b_type = "⚡ Custom" if b.is_custom else "⚙ Default"
            if b.is_disabled:
                b_type = "🚫 Disabled"
            
            action_code = f"`{b.action}`"
            desc = b.description or "-"
            lines.append(f"| {key_md} | {action_code} | {b_type} | {desc} |")
        lines.append("\n")

    return "\n".join(lines)


def export_html(
    bindings: List[Binding], conflicts: Optional[List[Conflict]] = None, title: str = "Kitty Keybindings Reference"
) -> str:
    """Generates an interactive, responsive standalone HTML cheatsheet with live search and filtering."""
    if conflicts is None:
        conflicts = ConflictDetector(bindings).analyze()

    categories: Dict[str, List[Binding]] = {}
    for b in bindings:
        categories.setdefault(b.category, []).append(b)

    # Convert bindings to JSON for client-side search
    bindings_data = [
        {
            "key": b.key,
            "display_key": b.display_key,
            "mode": b.mode or "",
            "action": b.action,
            "category": b.category,
            "description": b.description,
            "is_custom": b.is_custom,
            "is_disabled": b.is_disabled,
            "file": b.file_path or "kitty defaults",
            "line": b.line_number,
        }
        for b in bindings
    ]

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{title}</title>
<style>
  :root {{
    --bg-primary: #0f141c;
    --bg-secondary: #18202c;
    --bg-card: #1f2937;
    --text-primary: #f3f4f6;
    --text-secondary: #9ca3af;
    --accent: #38bdf8;
    --accent-hover: #0ea5e9;
    --border: #374151;
    --badge-custom: #fbbf24;
    --badge-default: #6b7280;
    --badge-conflict: #ef4444;
    --kbd-bg: #111827;
    --kbd-border: #4b5563;
  }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    background-color: var(--bg-primary);
    color: var(--text-primary);
    line-height: 1.5;
    padding: 2rem 1rem;
  }}
  .container {{ max-width: 1200px; margin: 0 auto; }}
  header {{ margin-bottom: 2rem; }}
  h1 {{ font-size: 2.25rem; font-weight: 700; color: #fff; margin-bottom: 0.5rem; display: flex; align-items: center; gap: 0.75rem; }}
  .subtitle {{ color: var(--text-secondary); margin-bottom: 1.5rem; }}
  .stats-bar {{ display: flex; flex-wrap: wrap; gap: 1rem; margin-bottom: 2rem; }}
  .stat-card {{
    background: var(--bg-secondary);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 1rem 1.5rem;
    flex: 1;
    min-width: 180px;
  }}
  .stat-num {{ font-size: 1.75rem; font-weight: 700; color: var(--accent); }}
  .stat-label {{ color: var(--text-secondary); font-size: 0.875rem; }}
  .search-controls {{
    display: flex;
    flex-wrap: wrap;
    gap: 1rem;
    margin-bottom: 1.5rem;
    background: var(--bg-secondary);
    padding: 1rem;
    border-radius: 8px;
    border: 1px solid var(--border);
  }}
  .search-input {{
    flex: 2;
    min-width: 250px;
    padding: 0.65rem 1rem;
    background: var(--bg-card);
    border: 1px solid var(--border);
    border-radius: 6px;
    color: #fff;
    font-size: 1rem;
  }}
  .search-input:focus {{ outline: none; border-color: var(--accent); }}
  .filter-select {{
    flex: 1;
    min-width: 180px;
    padding: 0.65rem 1rem;
    background: var(--bg-card);
    border: 1px solid var(--border);
    border-radius: 6px;
    color: #fff;
    font-size: 1rem;
  }}
  .table-container {{
    background: var(--bg-secondary);
    border: 1px solid var(--border);
    border-radius: 8px;
    overflow-x: auto;
  }}
  table {{ width: 100%; border-collapse: collapse; text-align: left; }}
  th {{
    background: #151d28;
    padding: 0.85rem 1rem;
    font-weight: 600;
    font-size: 0.85rem;
    color: var(--text-secondary);
    text-transform: uppercase;
    letter-spacing: 0.05em;
    border-bottom: 1px solid var(--border);
  }}
  td {{ padding: 0.85rem 1rem; border-bottom: 1px solid var(--border); }}
  tr:last-child td {{ border-bottom: none; }}
  tr:hover {{ background-color: rgba(255, 255, 255, 0.02); }}
  kbd {{
    background-color: var(--kbd-bg);
    border: 1px solid var(--kbd-border);
    border-radius: 4px;
    box-shadow: 0 1px 1px rgba(0,0,0,0.4);
    color: #e5e7eb;
    display: inline-block;
    font-family: monospace;
    font-size: 0.85rem;
    font-weight: 600;
    padding: 0.15rem 0.45rem;
    margin: 0 0.15rem;
  }}
  .chord-sep {{ color: var(--text-secondary); font-size: 0.75rem; margin: 0 0.2rem; }}
  .badge {{
    display: inline-block;
    padding: 0.2rem 0.5rem;
    border-radius: 9999px;
    font-size: 0.75rem;
    font-weight: 600;
  }}
  .badge-custom {{ background: rgba(251, 191, 36, 0.15); color: var(--badge-custom); border: 1px solid var(--badge-custom); }}
  .badge-default {{ background: rgba(107, 114, 128, 0.2); color: #d1d5db; }}
  .badge-disabled {{ background: rgba(239, 68, 68, 0.15); color: #ef4444; }}
  code {{ font-family: monospace; color: #a5f3fc; background: #111827; padding: 0.15rem 0.4rem; border-radius: 4px; font-size: 0.9rem; }}
  .mode-badge {{ background: #4f46e5; color: #fff; font-size: 0.75rem; padding: 0.1rem 0.4rem; border-radius: 4px; margin-right: 0.4rem; }}
</style>
</head>
<body>
<div class="container">
  <header>
    <h1>🐱 {title}</h1>
    <p class="subtitle">Complete interactive keybinding reference for Kitty terminal emulator</p>
    <div class="stats-bar">
      <div class="stat-card"><div class="stat-num">{len(bindings)}</div><div class="stat-label">Total Keybindings</div></div>
      <div class="stat-card"><div class="stat-num">{sum(1 for b in bindings if b.is_custom)}</div><div class="stat-label">Custom Overrides</div></div>
      <div class="stat-card"><div class="stat-num">{sum(1 for b in bindings if b.is_default)}</div><div class="stat-label">Default Bindings</div></div>
      <div class="stat-card"><div class="stat-num">{len(conflicts)}</div><div class="stat-label">Conflicts / Warnings</div></div>
    </div>
  </header>

  <div class="search-controls">
    <input type="text" id="searchInput" class="search-input" placeholder="Search by key, action, or description (e.g. 'ctrl+shift', 'tab', 'split')...">
    <select id="categoryFilter" class="filter-select">
      <option value="ALL">All Categories</option>
      {"".join(f'<option value="{c}">{c}</option>' for c in sorted(categories.keys()))}
    </select>
    <select id="typeFilter" class="filter-select">
      <option value="ALL">All Types</option>
      <option value="CUSTOM">Custom Only</option>
      <option value="DEFAULT">Default Only</option>
    </select>
  </div>

  <div class="table-container">
    <table>
      <thead>
        <tr>
          <th style="width: 280px;">Key Combination</th>
          <th>Action Command</th>
          <th>Category</th>
          <th>Description</th>
          <th style="text-align: center; width: 100px;">Type</th>
        </tr>
      </thead>
      <tbody id="bindingsTableBody">
      </tbody>
    </table>
  </div>
</div>

<script>
  const data = {json.dumps(bindings_data)};
  
  function formatKeyHtml(key, mode) {{
    const chords = key.split('>');
    const chordHtml = chords.map(c => {{
      const parts = c.split('+').filter(p => p.length > 0);
      return parts.map(p => `<kbd>${{p.trim()}}</kbd>`).join('+');
    }}).join(' <span class="chord-sep">then</span> ');
    
    if (mode) {{
      return `<span class="mode-badge">[${{mode}}]</span> ${{chordHtml}}`;
    }}
    return chordHtml;
  }}

  function renderTable(items) {{
    const tbody = document.getElementById('bindingsTableBody');
    if (items.length === 0) {{
      tbody.innerHTML = '<tr><td colspan="5" style="text-align: center; padding: 2rem; color: #9ca3af;">No matching keybindings found.</td></tr>';
      return;
    }}
    
    tbody.innerHTML = items.map(b => {{
      let badgeHtml = '';
      if (b.is_disabled) {{
        badgeHtml = '<span class="badge badge-disabled">Disabled</span>';
      }} else if (b.is_custom) {{
        badgeHtml = '<span class="badge badge-custom">Custom</span>';
      }} else {{
        badgeHtml = '<span class="badge badge-default">Default</span>';
      }}
      
      return `
        <tr>
          <td>${{formatKeyHtml(b.key, b.mode)}}</td>
          <td><code>${{b.action}}</code></td>
          <td><span style="color: #cbd5e1; font-size: 0.9rem;">${{b.category}}</span></td>
          <td>${{b.description || '<span style="color:#6b7280">-</span>'}}</td>
          <td style="text-align: center;">${{badgeHtml}}</td>
        </tr>
      `;
    }}).join('');
  }}

  function filterBindings() {{
    const query = document.getElementById('searchInput').value.toLowerCase().trim();
    const cat = document.getElementById('categoryFilter').value;
    const type = document.getElementById('typeFilter').value;

    const filtered = data.filter(b => {{
      const matchesQuery = !query || 
        b.key.toLowerCase().includes(query) ||
        b.action.toLowerCase().includes(query) ||
        b.description.toLowerCase().includes(query) ||
        b.category.toLowerCase().includes(query);
      
      const matchesCat = cat === 'ALL' || b.category === cat;
      const matchesType = type === 'ALL' || 
        (type === 'CUSTOM' && b.is_custom) ||
        (type === 'DEFAULT' && b.is_default);

      return matchesQuery && matchesCat && matchesType;
    }});

    renderTable(filtered);
  }}

  document.getElementById('searchInput').addEventListener('input', filterBindings);
  document.getElementById('categoryFilter').addEventListener('change', filterBindings);
  document.getElementById('typeFilter').addEventListener('change', filterBindings);

  renderTable(data);
</script>
</body>
</html>
"""
    return html


def export_json(
    bindings: List[Binding], conflicts: Optional[List[Conflict]] = None
) -> str:
    """Exports keybindings and conflicts as JSON formatted string."""
    if conflicts is None:
        conflicts = ConflictDetector(bindings).analyze()

    payload = {
        "metadata": {
            "total_count": len(bindings),
            "custom_count": sum(1 for b in bindings if b.is_custom),
            "default_count": sum(1 for b in bindings if b.is_default),
            "conflict_count": len(conflicts),
        },
        "conflicts": [
            {
                "key": c.key,
                "type": c.conflict_type.value,
                "severity": c.severity.value,
                "message": c.message,
                "suggestion": c.suggestion,
            }
            for c in conflicts
        ],
        "bindings": [
            {
                "key": b.key,
                "display_key": b.display_key,
                "action": b.action,
                "category": b.category,
                "description": b.description,
                "mode": b.mode,
                "is_default": b.is_default,
                "is_custom": b.is_custom,
                "is_disabled": b.is_disabled,
                "file_path": b.file_path,
                "line_number": b.line_number,
            }
            for b in bindings
        ],
    }
    return json.dumps(payload, indent=2)


def export_text_table(bindings: List[Binding]) -> str:
    """Formats bindings as an aligned terminal text table."""
    lines = []
    header = f"{'KEY COMBINATION':<26} {'ACTION':<34} {'TYPE':<10} {'CATEGORY'}"
    sep = "=" * len(header)
    lines.append(header)
    lines.append(sep)

    for b in bindings:
        b_type = "Disabled" if b.is_disabled else ("Custom" if b.is_custom else "Default")
        k_str = b.display_key[:24]
        act_str = b.action[:32]
        lines.append(f"{k_str:<26} {act_str:<34} {b_type:<10} {b.category}")

    return "\n".join(lines)
