import json
import os
import sys
from collections import Counter
from html import escape
from pathlib import Path
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET


RADIUS = 80
LANGUAGE_COLORS = ("#178b95", "#8b67cb", "#397bbf", "#d96d54", "#d6a136", "#548b60", "#828b98")


def github(path):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "profile-stats-chart"}
    if token := os.getenv("GH_TOKEN"):
        headers["Authorization"] = f"Bearer {token}"
    request = Request(f"https://api.github.com/{path}", headers=headers)
    with urlopen(request, timeout=15) as response:
        return json.load(response)


def public_repositories(owner):
    page = 1
    while True:
        repos = github(f"users/{owner}/repos?type=owner&per_page=100&page={page}")
        yield from (repo for repo in repos if repo["visibility"] == "public")
        if len(repos) < 100:
            return
        page += 1


def language_bytes(repositories):
    counts = Counter()
    for repo in repositories:
        if not repo["fork"]:
            counts.update(github(f'repos/{repo["full_name"]}/languages'))
    return +counts


def vertices(distances):
    top, right, bottom, left = distances
    return ((180, 134 - top), (180 + right, 134), (180, 134 + bottom), (180 - left, 134))


def points(coords):
    return " ".join(f"{x:.2f},{y:.2f}" for x, y in coords)


def render_reach(followers, stars, repositories, forks):
    values = (followers, stars, repositories, forks)
    scale = max(4, ((max(values) + 3) // 4) * 4)
    data = vertices([RADIUS * value / scale for value in values])
    grid = "\n".join(
        f'    <polygon points="{points(vertices([RADIUS * step / 4] * 4))}"/>'
        for step in range(1, 5)
    )
    markers = "\n".join(f'    <circle cx="{x:.2f}" cy="{y:.2f}" r="3.5"/>' for x, y in data)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="360" height="268" viewBox="0 0 360 268" role="img" aria-labelledby="reach-title reach-description">
  <title id="reach-title">GitHub public reach</title>
  <desc id="reach-description">{followers} followers, {stars} stars, {repositories} public repositories, and {forks} forks. All axes share a scale of 0 to {scale}.</desc>
  <style>
    .label {{ fill: #687589; font-size: 14px; font-weight: 600; }}
    .value {{ fill: #7060b0; font-size: 21px; font-weight: 700; }}
    .scale {{ fill: #687589; font-size: 11px; }}
    @media (prefers-color-scheme: dark) {{
      .label, .scale {{ fill: #cdd9e5; }}
      .value {{ fill: #c3a9f5; }}
    }}
  </style>
  <defs>
    <linearGradient id="reach" x1="100" y1="134" x2="260" y2="134" gradientUnits="userSpaceOnUse">
      <stop stop-color="#087d88"/>
      <stop offset="1" stop-color="#7655c5"/>
    </linearGradient>
  </defs>
  <g fill="none" stroke="#7888a0" stroke-opacity=".38">
    <path d="M180 54v160M100 134h160"/>
{grid}
  </g>
  <polygon points="{points(data)}" fill="url(#reach)" fill-opacity=".19" stroke="url(#reach)" stroke-width="2" stroke-linejoin="round"/>
  <g fill="url(#reach)">
{markers}
  </g>
  <g font-family="system-ui, sans-serif">
    <g text-anchor="middle">
      <text class="label" x="180" y="17">Followers</text>
      <text class="value" x="180" y="40">{followers}</text>
      <text class="label" x="180" y="235">Public repos</text>
      <text class="value" x="180" y="258">{repositories}</text>
    </g>
    <g text-anchor="end">
      <text class="label" x="87" y="129">Forks</text>
      <text class="value" x="87" y="152">{forks}</text>
      <text class="scale" x="342" y="258">Scale: 0–{scale}</text>
    </g>
    <text class="label" x="273" y="129">Stars</text>
    <text class="value" x="273" y="152">{stars}</text>
  </g>
</svg>'''


def render_languages(counts):
    languages = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    total = sum(counts.values())
    if len(languages) > 6:
        languages = languages[:6] + [("Other", total - sum(size for _, size in languages[:6]))]

    defs = ET.parse(Path(__file__).with_name("language-icons.xml")).getroot()
    icons = {icon.attrib.pop("data-language"): icon for icon in defs.findall("symbol")}
    used_icons = {}

    segments, rows, details = [], [], []
    consumed = 0
    for index, (language, size) in enumerate(languages):
        color = LANGUAGE_COLORS[index]
        start = round(336 * consumed / total, 3)
        consumed += size
        end = round(336 * consumed / total, 3)
        ratio = 100 * size / total
        percent = f"{ratio:.1f}%" if ratio >= 0.05 else "&lt;0.1%"
        label = escape(language)
        icon = icons.get(language, icons[""])
        icon_id = icon.attrib["id"]
        used_icons[icon_id] = icon
        y = 43 + 26 * index
        segments.append(f'    <rect x="{12 + start:.3f}" y="5" width="{end - start:.3f}" height="12" fill="{color}"/>')
        rows.append(
            f'    <circle cx="17" cy="{y - 5}" r="4" fill="{color}"/>\n'
            f'    <use href="#{icon_id}" x="28" y="{y - 15}" width="20" height="20"/>\n'
            f'    <text x="56" y="{y}">{label}</text>\n'
            f'    <text x="348" y="{y}" text-anchor="end">{percent}</text>'
        )
        details.append(f"{label}: {percent}")

    description = "; ".join(details) or "No language data"
    height = 30 + 26 * max(1, len(languages))
    defs[:] = [defs.find("metadata"), *used_icons.values()]
    sprite = ET.tostring(defs, encoding="unicode")
    bar = "\n".join(segments)
    legend = "\n".join(rows) or '    <text x="180" y="43" text-anchor="middle">No language data</text>'
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="360" height="{height}" viewBox="0 0 360 {height}" role="img" aria-labelledby="language-title language-description">
  <title id="language-title">GitHub language breakdown</title>
  <desc id="language-description">{description}</desc>
  <style>
    text {{ fill: #576477; font-size: 14px; font-weight: 600; }}
    @media (prefers-color-scheme: dark) {{ text {{ fill: #cdd9e5; }} }}
  </style>
  {sprite}
  <clipPath id="language-bar"><rect x="12" y="5" width="336" height="12" rx="6"/></clipPath>
  <rect x="12" y="5" width="336" height="12" rx="6" fill="#7888a0" opacity=".25"/>
  <g clip-path="url(#language-bar)">
{bar}
  </g>
  <g font-family="system-ui, sans-serif">
{legend}
  </g>
</svg>'''


def write_charts(owner, output):
    repos = list(public_repositories(owner))
    reach = render_reach(
        github(f"users/{owner}")["followers"],
        sum(repo["stargazers_count"] for repo in repos),
        len(repos),
        sum(repo["forks_count"] for repo in repos),
    )
    languages = render_languages(language_bytes(repos))
    (output / "github-reach.svg").write_text(reach + "\n", encoding="utf-8")
    (output / "github-languages.svg").write_text(languages + "\n", encoding="utf-8")

if __name__ == "__main__":
    owner, output = sys.argv[1:]
    write_charts(owner, Path(output))
