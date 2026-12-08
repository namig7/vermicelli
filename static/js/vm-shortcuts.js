/* Keyboard shortcuts: "g" then a letter to go to a page, "r" to refresh, "?" for the list.
   Ignored while typing in a field or while a dialog is open. */
(function (window, document) {
    'use strict';

    const GO = {
        o: { page: 'overview', label: 'Overview' },
        a: { page: 'applications', label: 'Applications' },
        p: { page: 'projects', label: 'Projects' },
        s: { page: 'settings', label: 'Account settings' },
        u: { page: 'users', label: 'Users', optional: true },
        g: { page: 'guide', label: 'Documentation' }
    };
    let pendingG = null;

    function isTyping(target) {
        if (!target) return false;
        const tag = target.tagName;
        return target.isContentEditable || tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT';
    }

    function pageAvailable(page) {
        return !!document.querySelector('.vm-app-header a[data-page="' + page + '"], .vm-header a[data-page="' + page + '"]');
    }

    function go(page) {
        if (typeof window.loadPage !== 'function') return;
        window.loadPage(page);
    }

    function refresh() {
        const area = document.getElementById('content-area');
        const button = area && area.querySelector('[data-shortcut-refresh], #overviewRefresh');
        if (button && !button.disabled) { button.click(); return; }
        const state = window.history.state || {};
        if (typeof window.loadPage === 'function') {
            window.loadPage(state.page || 'overview', state.page === 'application_details' ? state.appId : '', false);
        }
    }

    function key(text) {
        const kbd = document.createElement('kbd');
        kbd.className = 'vm-kbd';
        kbd.textContent = text;
        return kbd;
    }

    function row(keys, label) {
        const tr = document.createElement('tr');
        const keysCell = document.createElement('td');
        // ['g', 'o'] = press g, then o; ['Ctrl', '+', 'K'] = hold Ctrl and press K.
        let joined = false;
        keys.forEach(function (part, index) {
            if (part === '+') { keysCell.appendChild(document.createTextNode(' + ')); joined = true; return; }
            if (index && !joined) {
                const then = document.createElement('span');
                then.className = 'vm-kbd-then';
                then.textContent = ' then ';
                keysCell.appendChild(then);
            }
            joined = false;
            keysCell.appendChild(key(part));
        });
        const labelCell = document.createElement('td');
        labelCell.textContent = label;
        tr.appendChild(keysCell);
        tr.appendChild(labelCell);
        return tr;
    }

    function showHelp() {
        const table = document.createElement('table');
        table.className = 'vm-shortcuts';
        const body = document.createElement('tbody');
        Object.keys(GO).forEach(function (letter) {
            const target = GO[letter];
            if (target.optional && !pageAvailable(target.page)) return;
            body.appendChild(row(['g', letter], 'Go to ' + target.label));
        });
        body.appendChild(row(['r'], 'Refresh the current page'));
        body.appendChild(row(['/'], 'Search applications, projects and labels'));
        body.appendChild(row(['Ctrl', '+', 'K'], 'Search (also ⌘ K)'));
        body.appendChild(row(['?'], 'Show this list'));
        body.appendChild(row(['Esc'], 'Close a dialog or menu'));
        table.appendChild(body);
        if (window.VM && VM.dialog) {
            VM.dialog({ title: 'Keyboard shortcuts', content: table, confirmButtonText: 'Close' });
        }
    }

    document.addEventListener('keydown', function (event) {
        if (event.metaKey || event.ctrlKey || event.altKey || event.defaultPrevented) return;
        if (isTyping(event.target) || document.querySelector('dialog[open]')) return;
        const k = event.key;
        if (pendingG) {
            clearTimeout(pendingG);
            pendingG = null;
            const target = GO[k.toLowerCase()];
            if (target && (!target.optional || pageAvailable(target.page))) {
                event.preventDefault();
                go(target.page);
            }
            return;
        }
        if (k === 'g') {
            pendingG = setTimeout(function () { pendingG = null; }, 1200);
        } else if (k === 'r') {
            event.preventDefault();
            refresh();
        } else if (k === '?') {
            event.preventDefault();
            showHelp();
        }
    });

    window.VM = Object.assign(window.VM || {}, { shortcuts: { help: showHelp } });
}(window, document));
