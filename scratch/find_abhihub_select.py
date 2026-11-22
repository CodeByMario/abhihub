import glob, os

for root, dirs, files in os.walk('.'):
    if '.venv' in root or '.git' in root or 'node_modules' in root:
        continue
    for file in files:
        if file.endswith(('.js', '.html', '.py')):
            path = os.path.join(root, file)
            try:
                with open(path, 'r', encoding='utf-8') as f:
                    content = f.read()
                    if 'abhihub-select' in content or 'data-entity="subject"' in content:
                        print('Found in:', path)
            except Exception:
                pass
