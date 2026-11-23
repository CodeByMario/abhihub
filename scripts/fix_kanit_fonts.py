import re

def fix_kanit():
    filepath = "static/premium/css/style.css"
    content = open(filepath, 'r', encoding='utf-8').read()
    
    # Replace "Kanit", serif with var(--font-primary)
    updated = re.sub(r'font-family:\s*["\']Kanit["\'],\s*serif;?', 'font-family: var(--font-primary);', content)
    
    # Also replace any "Kanit", -apple-system... with var(--font-primary)
    updated = re.sub(r'font-family:\s*["\']Kanit["\'],\s*-apple-system[^;]+;?', 'font-family: var(--font-primary);', updated)
    
    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(updated)
        
    print("Updated static/premium/css/style.css: replaced Kanit serif with var(--font-primary)")

if __name__ == '__main__':
    fix_kanit()
