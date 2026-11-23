def clean_p_resource():
    filepath = "static/css/pages/p_resource.css"
    content = open(filepath, 'r', encoding='utf-8').read()
    marker = "/* ── Consolidated Resource Page Components ── */"
    idx = content.find(marker)
    if idx != -1:
        new_content = content[idx:]
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(new_content)
        print(f"Removed dead first {idx} characters ({content[:idx].count(chr(10))} lines) from {filepath}")
    else:
        print("Marker not found")

clean_p_resource()
