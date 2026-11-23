import glob
import re
from bs4 import BeautifulSoup
from collections import defaultdict

def check_labels_and_aria():
    tmpl_files = glob.glob("templates/**/*.html", recursive=True)
    
    missing_label_for = defaultdict(list)
    missing_aria_refs = defaultdict(list)
    
    for tf in tmpl_files:
        try:
            content = open(tf, 'r', encoding='utf-8', errors='ignore').read()
            soup = BeautifulSoup(content, 'html.parser')
            
            # Collect all IDs in template (including Jinja-interpolated approximations)
            ids = set()
            for el in soup.find_all(True):
                if el.get('id'):
                    ids.add(el.get('id'))
                    
            # Check <label for="...">
            for label in soup.find_all('label'):
                for_id = label.get('for')
                if for_id:
                    # ignore Jinja variables like {{ ... }}
                    if '{{' in for_id or '{%' in for_id:
                        continue
                    if for_id not in ids:
                        # Check if it wraps an input directly
                        if not label.find(['input', 'select', 'textarea']):
                            missing_label_for[tf].append((for_id, str(label)[:60]))
                            
            # Check aria-labelledby, aria-describedby, aria-controls
            for el in soup.find_all(True):
                for aria_attr in ['aria-labelledby', 'aria-describedby', 'aria-controls']:
                    aria_val = el.get(aria_attr)
                    if aria_val:
                        for ref_id in aria_val.split():
                            if '{{' in ref_id or '{%' in ref_id:
                                continue
                            if ref_id not in ids:
                                missing_aria_refs[tf].append((aria_attr, ref_id, el.name))
        except Exception:
            pass

    print(f"Templates with missing label for: {len(missing_label_for)}")
    for tf, items in list(missing_label_for.items())[:10]:
        print(f"  {tf}: {items[:3]}")

    print(f"\nTemplates with unresolved aria references: {len(missing_aria_refs)}")
    for tf, items in list(missing_aria_refs.items())[:10]:
        print(f"  {tf}: {items[:3]}")

if __name__ == '__main__':
    check_labels_and_aria()
