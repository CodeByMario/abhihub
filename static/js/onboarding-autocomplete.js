/* Accessible, cached-data autocomplete used by the welcome flow and profile wizard. */
(function () {
  'use strict';

  function normalize(value) {
    return String(value || '')
      .normalize('NFKD')
      .replace(/[\u0300-\u036f]/g, '')
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, ' ')
      .trim();
  }

  function collegeAcronym(name) {
    const ignored = new Set(['and', 'of', 'the', 'for', 'at', 'in', 'a', 'an']);
    return String(name || '').split(/[^a-z0-9]+/i)
      .filter(word => word && !ignored.has(word.toLowerCase()))
      .map(word => word[0])
      .join('')
      .toLowerCase();
  }

  function parts(item) {
    const name = item.name || item.college_name || item.branch_name || item.full_name || item.university_name || '';
    const abbreviation = item.abbreviation || item.abbr || item.short_name || item.code || '';
    const location = [item.city, item.state].filter(Boolean).join(', ');
    const aliases = [name, abbreviation, item.alias, item.aliases, item.short_name,
      item.code, location, item.university_name, item.full_name]
      .flatMap(value => Array.isArray(value) ? value : [value])
      .map(normalize)
      .filter(Boolean);
    const acronym = collegeAcronym(name);
    if (acronym) aliases.push(acronym);
    return { name, abbreviation, location, aliases };
  }

  function rank(item, query) {
    const meta = parts(item);
    if (meta.aliases.includes(query)) return 0;
    if (meta.aliases.some(alias => alias.startsWith(query))) return 1;
    if (meta.aliases.some(alias => alias.split(' ').some(word => word.startsWith(query)))) return 2;
    if (meta.aliases.some(alias => alias.includes(query))) return 3;
    return Infinity;
  }

  function mount(input, hidden, list, options) {
    if (!input || !hidden || !list) return null;
    const config = options || {};
    const listId = list.id || `${input.id}-suggestions`;
    list.id = listId;
    input.setAttribute('role', 'combobox');
    input.setAttribute('aria-autocomplete', 'list');
    input.setAttribute('aria-controls', listId);
    input.setAttribute('aria-expanded', 'false');
    input.setAttribute('aria-haspopup', 'listbox');
    list.setAttribute('role', 'listbox');
    list.hidden = true;

    let items = [];
    let visibleItems = [];
    let activeIndex = -1;
    let selectedItem = null;

    function close() {
      list.hidden = true;
      input.setAttribute('aria-expanded', 'false');
      input.removeAttribute('aria-activedescendant');
      activeIndex = -1;
    }

    function choose(item) {
      if (!item) return;
      const meta = parts(item);
      const id = item.id || item.college_id || item.branch_id || item.value;
      if (id == null || id === '') return;
      selectedItem = item;
      hidden.value = String(id);
      input.value = meta.abbreviation ? `${meta.name} (${meta.abbreviation})` : meta.name;
      input.setCustomValidity('');
      close();
      if (typeof config.onSelect === 'function') config.onSelect(item, input.value);
    }

    function setActive(index) {
      activeIndex = index;
      Array.from(list.children).forEach((option, i) => {
        option.classList.toggle('is-active', i === activeIndex);
        option.setAttribute('aria-selected', i === activeIndex ? 'true' : 'false');
      });
      const active = list.children[activeIndex];
      if (active) {
        input.setAttribute('aria-activedescendant', active.id);
        active.scrollIntoView({ block: 'nearest' });
      } else input.removeAttribute('aria-activedescendant');
    }

    function render() {
      const query = normalize(input.value);
      hidden.value = '';
      selectedItem = null;
      if (typeof config.onInput === 'function') config.onInput(input.value);
      if (!query || !items.length) {
        close();
        return;
      }

      visibleItems = items
        .map((item, index) => ({ item, index, score: rank(item, query) }))
        .filter(match => Number.isFinite(match.score))
        .sort((a, b) => a.score - b.score || parts(a.item).name.localeCompare(parts(b.item).name))
        .slice(0, config.limit || 8)
        .map(match => match.item);

      list.replaceChildren();
      if (!visibleItems.length) {
        const empty = document.createElement('li');
        empty.className = 'autocomplete-empty';
        empty.setAttribute('role', 'presentation');
        empty.textContent = config.emptyText || 'No matches. Try a full name, abbreviation, or acronym.';
        list.appendChild(empty);
      } else {
        visibleItems.forEach((item, index) => {
          const meta = parts(item);
          const option = document.createElement('li');
          option.id = `${listId}-option-${index}`;
          option.className = 'autocomplete-option';
          option.setAttribute('role', 'option');
          option.setAttribute('aria-selected', 'false');

          const title = document.createElement('span');
          title.className = 'autocomplete-option-title';
          title.textContent = meta.name;
          option.appendChild(title);

          const detail = document.createElement('span');
          detail.className = 'autocomplete-option-detail';
          detail.textContent = [meta.abbreviation, meta.location].filter(Boolean).join(' · ');
          if (detail.textContent) option.appendChild(detail);

          option.addEventListener('mousedown', event => event.preventDefault());
          option.addEventListener('click', () => choose(item));
          list.appendChild(option);
        });
      }
      list.hidden = false;
      input.setAttribute('aria-expanded', 'true');
      setActive(-1);
    }

    function setItems(nextItems) {
      items = Array.isArray(nextItems) ? nextItems : [];
      const currentId = hidden.value;
      if (currentId) {
        const match = items.find(item => String(item.id || item.college_id || item.branch_id || item.value || '') === String(currentId));
        if (match) choose(match);
      }
    }

    input.addEventListener('input', render);
    input.addEventListener('focus', () => { if (input.value.trim()) render(); });
    input.addEventListener('keydown', event => {
      if (event.key === 'ArrowDown' && !list.hidden) {
        event.preventDefault();
        setActive(Math.min(activeIndex + 1, visibleItems.length - 1));
      } else if (event.key === 'ArrowUp' && !list.hidden) {
        event.preventDefault();
        setActive(Math.max(activeIndex - 1, 0));
      } else if (event.key === 'Enter' && !list.hidden && activeIndex >= 0) {
        event.preventDefault();
        choose(visibleItems[activeIndex]);
      } else if (event.key === 'Escape') close();
    });
    input.addEventListener('blur', () => setTimeout(close, 120));

    return {
      setItems,
      get selectedItem() { return selectedItem; },
      getSelectedLabel() { return selectedItem ? input.value : ''; },
      choose
    };
  }

  window.AbhiAutocomplete = { mount };
})();
