/*
 * Vermicelli command palette.
 * Opens on Ctrl/⌘+K, "/" (outside text fields) or the header search button.
 * Searches pages, actions, and the applications (by name, project or label) and projects the user can see.
 */
(function (window, document) {
    'use strict';

    const trigger = document.getElementById('paletteTrigger');
    const canManageUsers = !!document.querySelector('.vm-user-dropdown a[href="/users"], .vm-user-dropdown [data-page="users"]');
    const isAdmin = !!document.querySelector('.vm-user-dropdown a[href="/system-settings"], .vm-user-dropdown [data-page="system-settings"]');

    const PAGES = [
        { label: 'Overview', hint: 'Page', keywords: 'home dashboard drift releases', run: function () { go('overview'); } },
        { label: 'Applications', hint: 'Page', keywords: 'apps list versions', run: function () { go('applications'); } },
        { label: 'Projects', hint: 'Page', keywords: 'groups teams', run: function () { go('projects'); } },
        { label: 'Account settings', hint: 'Page', keywords: 'profile password timezone api key', run: function () { go('settings'); } }
    ];
    if (canManageUsers) PAGES.push({ label: 'Users', hint: 'Page', keywords: 'people members access', run: function () { go('users'); } });
    if (isAdmin) PAGES.push({ label: 'System settings', hint: 'Page', keywords: 'logs backup admin', run: function () { go('system-settings'); } });

    const ACTIONS = [
        { label: 'Switch to light theme', hint: 'Theme', keywords: 'appearance mode', run: function () { setTheme('light'); } },
        { label: 'Switch to dark theme', hint: 'Theme', keywords: 'appearance mode night', run: function () { setTheme('dark'); } },
        { label: 'Use system theme', hint: 'Theme', keywords: 'appearance mode auto', run: function () { setTheme('system'); } },
        { label: 'Documentation', hint: 'Help', keywords: 'docs guide help manual api integration ci', run: function () { go('guide'); } },
        { label: 'Vermicelli website', hint: 'Help', keywords: 'landing home site install', run: function () { window.open('https://namig7.github.io/vermicelli/', '_blank', 'noopener'); } },
        { label: 'Sign out', hint: 'Account', keywords: 'logout log out', run: function () { window.location.href = '/logout'; } }
    ];

    let apps = null;
    let projects = [];
    let appsPromise = null;
    let node = null;
    let input = null;
    let list = null;
    let items = [];
    let active = 0;
    let returnFocus = null;

    function go(page, appId) {
        if (typeof window.loadPage === 'function') window.loadPage(page, appId || '');
        else window.location.href = page === 'application_details' ? '/application/' + appId : '/' + (page === 'overview' ? '' : page);
    }

    function setTheme(value) {
        try { localStorage.setItem('themePreference', value); } catch (error) { /* storage unavailable */ }
        if (typeof window.applyThemePreference === 'function') {
            window.applyThemePreference(value);
            return;
        }
        const dark = value === 'dark' || (value === 'system' && window.matchMedia('(prefers-color-scheme: dark)').matches);
        document.documentElement.dataset.theme = dark ? 'dark' : 'light';
    }

    function getJson(url) {
        return fetch(url, { credentials: 'same-origin', headers: { Accept: 'application/json' } })
            .then(function (response) { return response.ok ? response.json() : []; })
            .catch(function () { return []; });
    }

    function openProject(id) {
        try { sessionStorage.setItem('pendingProjectDetailsId', String(id)); } catch (error) { /* storage unavailable */ }
        go('projects');
    }

    // Applications (found by name, project or label) and projects, loaded once per page.
    function loadApps() {
        if (appsPromise) return appsPromise;
        appsPromise = Promise.all([getJson('/get_applications_data'), getJson('/get_projects')])
            .then(function (results) {
                const appData = Array.isArray(results[0]) ? results[0] : [];
                const projectData = Array.isArray(results[1]) ? results[1] : [];
                apps = appData.map(function (app) {
                    const labels = (app.label || '').split(',').map(function (part) { return part.trim(); }).filter(Boolean);
                    const version = app.version_info && app.version_info !== 'No versions available' ? app.version_info : '';
                    return {
                        label: app.project_name ? app.project_name + ' / ' + app.name : app.name,
                        hint: [labels.join(', '), version].filter(Boolean).join(' · '),
                        mono: !labels.length,
                        keywords: [app.project_name || ''].concat(labels).join(' '),
                        run: function () { go('application_details', app.id); }
                    };
                });
                projects = projectData.map(function (project) {
                    return {
                        label: project.name,
                        hint: 'Project',
                        keywords: project.description || '',
                        run: function () { openProject(project.id); }
                    };
                });
                return apps;
            });
        return appsPromise;
    }

    /* Subsequence match; consecutive and word-start hits score higher. */
    function score(text, query) {
        if (!query) return 1;
        const haystack = text.toLowerCase();
        const needle = query.toLowerCase();
        const direct = haystack.indexOf(needle);
        if (direct >= 0) return 100 - direct + (direct === 0 || haystack[direct - 1] === ' ' ? 50 : 0);
        let total = 0;
        let position = -1;
        let streak = 0;
        for (let i = 0; i < needle.length; i += 1) {
            const found = haystack.indexOf(needle[i], position + 1);
            if (found < 0) return 0;
            streak = found === position + 1 ? streak + 1 : 0;
            total += 1 + streak * 2 + (found === 0 || haystack[found - 1] === ' ' ? 3 : 0);
            position = found;
        }
        return total;
    }

    function filter(entries, query, limit) {
        return entries
            .map(function (entry) {
                const best = Math.max(score(entry.label, query), entry.keywords ? score(entry.keywords, query) * 0.6 : 0);
                return { entry: entry, score: best };
            })
            .filter(function (result) { return result.score > 0; })
            .sort(function (a, b) { return b.score - a.score; })
            .slice(0, limit)
            .map(function (result) { return result.entry; });
    }

    function el(tag, attrs, text) {
        const element = document.createElement(tag);
        Object.keys(attrs || {}).forEach(function (key) {
            if (attrs[key] === null || attrs[key] === undefined) return;
            if (key === 'class') element.className = attrs[key];
            else element.setAttribute(key, attrs[key]);
        });
        if (text !== undefined) element.textContent = text;
        return element;
    }

    function render() {
        const query = input.value.trim();
        const groups = [];
        if (apps === null) {
            groups.push({ title: 'Applications', entries: [], note: 'Loading applications…' });
        } else {
            const appMatches = filter(apps, query, query ? 8 : 5);
            if (appMatches.length) groups.push({ title: 'Applications', entries: appMatches });
            const projectMatches = query ? filter(projects, query, 5) : [];
            if (projectMatches.length) groups.push({ title: 'Projects', entries: projectMatches });
        }
        const pageMatches = filter(PAGES, query, 6);
        if (pageMatches.length) groups.push({ title: 'Go to', entries: pageMatches });
        const actionMatches = filter(ACTIONS, query, query ? 5 : 3);
        if (actionMatches.length) groups.push({ title: 'Actions', entries: actionMatches });

        list.textContent = '';
        items = [];
        groups.forEach(function (group, groupIndex) {
            const groupNode = el('div', { class: 'vm-palette-group', role: 'group', 'aria-labelledby': 'vm-palette-g' + groupIndex });
            groupNode.appendChild(el('p', { id: 'vm-palette-g' + groupIndex }, group.title));
            if (group.note) groupNode.appendChild(el('p', { class: 'vm-palette-note' }, group.note));
            group.entries.forEach(function (entry) {
                const index = items.length;
                const option = el('div', { class: 'vm-menu-item', role: 'option', id: 'vm-palette-o' + index, 'aria-selected': 'false' });
                option.appendChild(el('span', { class: 'vm-palette-label' }, entry.label));
                if (entry.hint) option.appendChild(el('span', { class: entry.mono ? 'vm-palette-hint vm-mono' : 'vm-palette-hint' }, entry.hint));
                option.addEventListener('mousemove', function () { if (active !== index) select(index); });
                option.addEventListener('click', function () { choose(index); });
                groupNode.appendChild(option);
                items.push({ entry: entry, node: option });
            });
            list.appendChild(groupNode);
        });
        if (!items.length && apps !== null) {
            list.appendChild(el('div', { class: 'vm-palette-empty vm-empty is-compact vm-art-bowl' }, 'No results for “' + query + '”'));
        }
        select(0);
    }

    function select(index) {
        if (!items.length) {
            input.removeAttribute('aria-activedescendant');
            return;
        }
        active = (index + items.length) % items.length;
        items.forEach(function (item, i) { item.node.setAttribute('aria-selected', i === active ? 'true' : 'false'); });
        const current = items[active].node;
        input.setAttribute('aria-activedescendant', current.id);
        current.scrollIntoView({ block: 'nearest' });
    }

    function choose(index) {
        const item = items[index];
        if (!item) return;
        close(false);
        item.entry.run();
    }

    function build() {
        node = el('dialog', { class: 'vm-palette-dialog', 'aria-label': 'Search or jump to' });
        const panel = el('div', { class: 'vm-palette' });
        const inputRow = el('div', { class: 'vm-palette-input' });
        inputRow.appendChild(window.VM.icon('search', 'vm-icon'));
        input = el('input', {
            type: 'text',
            role: 'combobox',
            'aria-expanded': 'true',
            'aria-controls': 'vm-palette-list',
            'aria-autocomplete': 'list',
            'aria-label': 'Search applications, pages and actions',
            placeholder: 'Search applications, pages, actions…',
            autocomplete: 'off',
            spellcheck: 'false'
        });
        inputRow.appendChild(input);
        inputRow.appendChild(el('span', { class: 'vm-kbd' }, 'Esc'));
        list = el('div', { class: 'vm-palette-list', id: 'vm-palette-list', role: 'listbox', 'aria-label': 'Results' });
        const foot = el('div', { class: 'vm-palette-foot', 'aria-hidden': 'true' });
        foot.appendChild(el('span', {}, '↑↓ to move'));
        foot.appendChild(el('span', {}, '↵ to open'));
        foot.appendChild(el('span', {}, 'Esc to close'));
        panel.appendChild(inputRow);
        panel.appendChild(list);
        panel.appendChild(foot);
        node.appendChild(panel);
        document.body.appendChild(node);

        input.addEventListener('input', render);
        input.addEventListener('keydown', function (event) {
            if (event.key === 'ArrowDown') { event.preventDefault(); select(active + 1); }
            else if (event.key === 'ArrowUp') { event.preventDefault(); select(active - 1); }
            else if (event.key === 'Home' && event.ctrlKey) { event.preventDefault(); select(0); }
            else if (event.key === 'End' && event.ctrlKey) { event.preventDefault(); select(items.length - 1); }
            else if (event.key === 'Enter') { event.preventDefault(); choose(active); }
        });
        node.addEventListener('cancel', function (event) { event.preventDefault(); close(true); });
        node.addEventListener('click', function (event) { if (event.target === node) close(true); });
    }

    function open() {
        if (!node) build();
        if (node.open) return;
        returnFocus = document.activeElement;
        input.value = '';
        node.showModal();
        if (trigger) trigger.setAttribute('aria-expanded', 'true');
        render();
        input.focus();
        loadApps().then(function () { if (node.open) render(); });
    }

    function close(restoreFocus) {
        if (!node || !node.open) return;
        node.close();
        if (trigger) trigger.setAttribute('aria-expanded', 'false');
        if (restoreFocus && returnFocus && document.contains(returnFocus)) returnFocus.focus();
    }

    function isTyping(target) {
        if (!target) return false;
        const tag = target.tagName;
        return target.isContentEditable || tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT';
    }

    document.addEventListener('keydown', function (event) {
        if ((event.metaKey || event.ctrlKey) && !event.altKey && event.key.toLowerCase() === 'k') {
            if (document.querySelector('dialog.vm-modal[open]')) return;
            event.preventDefault();
            if (node && node.open) close(true); else open();
        } else if (event.key === '/' && !event.metaKey && !event.ctrlKey && !event.altKey && !isTyping(event.target) && !document.querySelector('dialog[open]')) {
            event.preventDefault();
            open();
        }
    });
    if (trigger) {
        trigger.setAttribute('aria-expanded', 'false');
        trigger.addEventListener('click', open);
    }

    /* Invalidate the cached application list after navigation, so new apps appear. */
    const originalLoadPage = window.loadPage;
    if (typeof originalLoadPage === 'function') {
        window.loadPage = function () {
            apps = null;
            appsPromise = null;
            return originalLoadPage.apply(this, arguments);
        };
    }

    window.VM = Object.assign(window.VM || {}, { palette: { open: open, close: close } });
}(window, document));
