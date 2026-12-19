import os
import glob
import re
import gzip
from collections import Counter, defaultdict

def is_vendor(path):
    p = path.replace("\\", "/").lower()
    return "pdfjs" in p or "vendor" in p or ".min." in p

def get_phase0_baseline():
    css_files = [f for f in glob.glob("static/**/*.css", recursive=True) if not is_vendor(f)]
    js_files = [f for f in glob.glob("static/**/*.js", recursive=True) if not is_vendor(f)]
    tmpl_files = glob.glob("templates/**/*.html", recursive=True)
    
    total_css_raw = 0
    total_css_gzip = 0
    for f in glob.glob("static/**/*.css", recursive=True):
        try:
            b = open(f, 'rb').read()
            total_css_raw += len(b)
            total_css_gzip += len(gzip.compress(b))
        except Exception:
            pass

    total_js_raw = 0
    total_js_gzip = 0
    for f in glob.glob("static/**/*.js", recursive=True):
        try:
            b = open(f, 'rb').read()
            total_js_raw += len(b)
            total_js_gzip += len(gzip.compress(b))
        except Exception:
            pass

    # Rules & Media queries
    css_rules_count = 0
    media_queries = set()
    breakpoints = set()
    custom_props = set()
    hex_colors = Counter()
    font_families = Counter()
    font_sizes = Counter()
    border_radii = Counter()

    hex_re = re.compile(r'#(?:[0-9a-fA-F]{3,4}){1,2}\b')
    ff_re = re.compile(r'font-family\s*:\s*([^;!}]+)')
    fs_re = re.compile(r'font-size\s*:\s*([^;!}]+)')
    br_re = re.compile(r'border-radius\s*:\s*([^;!}]+)')
    cp_re = re.compile(r'(--[a-zA-Z0-9_-]+)\s*:\s*([^;!}]+)')
    mq_re = re.compile(r'@media\s*([^{]+)')

    for cf in css_files:
        try:
            content = open(cf, 'r', encoding='utf-8', errors='ignore').read()
            clean = re.sub(r'/\*.*?\*/', '', content, flags=re.DOTALL)
            
            # Count rules (rough count of selector { ... } blocks)
            rules = [r for r in re.findall(r'[^{}]+\{[^{}]+\}', clean) if not r.strip().startswith('@')]
            css_rules_count += len(rules)

            for mq in mq_re.findall(clean):
                mq_clean = re.sub(r'\s+', ' ', mq.strip())
                media_queries.add(mq_clean)
                for px in re.findall(r'(\d+)\s*px', mq_clean):
                    breakpoints.add(int(px))

            for cp in cp_re.findall(clean):
                custom_props.add(cp[0].strip())

            for col in hex_re.findall(clean):
                hex_colors[col.lower()] += 1

            for ff in ff_re.findall(clean):
                font_families[ff.strip()] += 1

            for fs in fs_re.findall(clean):
                font_sizes[fs.strip()] += 1

            for br in br_re.findall(clean):
                border_radii[br.strip()] += 1
        except Exception:
            pass

    # Also check templates for inline styles
    for tf in tmpl_files:
        try:
            content = open(tf, 'r', encoding='utf-8', errors='ignore').read()
            for mq in mq_re.findall(content):
                media_queries.add(re.sub(r'\s+', ' ', mq.strip()))
                for px in re.findall(r'(\d+)\s*px', mq):
                    breakpoints.add(int(px))
            for col in hex_re.findall(content):
                hex_colors[col.lower()] += 1
            for ff in ff_re.findall(content):
                font_families[ff.strip()] += 1
            for fs in fs_re.findall(content):
                font_sizes[fs.strip()] += 1
            for br in br_re.findall(content):
                border_radii[br.strip()] += 1
        except Exception:
            pass

    return {
        'css_rules_count': css_rules_count,
        'media_queries_count': len(media_queries),
        'distinct_breakpoints': sorted(list(breakpoints)),
        'custom_props_count': len(custom_props),
        'hardcoded_hex_colors_count': len(hex_colors),
        'total_hex_color_occurrences': sum(hex_colors.values()),
        'font_families_count': len(font_families),
        'font_sizes_count': len(font_sizes),
        'border_radii_count': len(border_radii),
        'total_css_raw_kb': round(total_css_raw / 1024, 2),
        'total_css_gzip_kb': round(total_css_gzip / 1024, 2),
        'total_js_raw_kb': round(total_js_raw / 1024, 2),
        'total_js_gzip_kb': round(total_js_gzip / 1024, 2),
    }

if __name__ == '__main__':
    metrics = get_phase0_baseline()
    print("=== PHASE 0 BASELINE METRICS ===")
    for k, v in metrics.items():
        print(f"{k}: {v}")
