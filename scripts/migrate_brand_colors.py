import glob
import re

def migrate_colors():
    css_files = [f for f in glob.glob("static/**/*.css", recursive=True) if not ("pdfjs" in f or ".min." in f or "01_tokens.css" in f)]
    
    total_replaced = 0
    modified_files = []
    
    for f in css_files:
        try:
            content = open(f, 'r', encoding='utf-8').read()
            # replace #2563eb with var(--brand-primary)
            new_content = re.sub(r'#2563eb\b', 'var(--brand-primary)', content, flags=re.IGNORECASE)
            # replace #1d4ed8 (hover) with var(--brand-primary-hover)
            new_content = re.sub(r'#1d4ed8\b', 'var(--brand-primary-hover)', new_content, flags=re.IGNORECASE)
            
            if new_content != content:
                with open(f, 'w', encoding='utf-8') as out:
                    out.write(new_content)
                modified_files.append(f)
                total_replaced += 1
        except Exception as e:
            print(f"Error on {f}: {e}")
            
    print(f"Updated {len(modified_files)} files with var(--brand-primary).")

if __name__ == '__main__':
    migrate_colors()
