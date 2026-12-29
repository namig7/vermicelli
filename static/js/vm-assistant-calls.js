/* The log of what AI assistants asked (/mcp): one table for a user's own keys (Settings → AI assistants)
   and one for everybody's (System settings → AI assistants). VM.assistantCalls(element, { url, id, owners }). */
(function () {
    'use strict';

    const VM = window.VM = window.VM || {};

    function cell(label, text, options) {
        const node = document.createElement('td');
        node.setAttribute('data-label', label);
        if (options && options.className) node.className = options.className;
        if (options && options.raw) node.setAttribute('data-i18n-skip', '');
        node.textContent = text;
        if (options && options.note) {
            const note = document.createElement('small');
            note.className = 'vm-calls-note';
            note.setAttribute('data-i18n-skip', '');
            note.textContent = note.title = options.note;
            node.appendChild(note);
        }
        return node;
    }

    function row(item, owners) {
        const tr = document.createElement('tr');
        tr.appendChild(cell('Time', item.at_display, { className: 'date-time-text', raw: true }));
        if (owners) tr.appendChild(cell('User', item.user, { raw: true }));
        tr.appendChild(cell('Key', item.key_name, { raw: true, note: item.key_mask }));
        tr.appendChild(cell('Question', item.tool_title, { note: item.tool }));
        tr.appendChild(cell('Asked about', item.subject || '—', { raw: true, className: 'vm-calls-subject' }));
        const state = cell('Result', '');
        const badge = document.createElement('span');
        badge.className = item.ok ? 'vm-badge vm-badge-success' : 'vm-badge vm-badge-danger';
        badge.textContent = item.ok ? 'Answered' : 'Not answered';
        state.appendChild(badge);
        tr.appendChild(state);
        tr.appendChild(cell('Came from', item.ip_address || '—', { raw: true, note: item.client }));
        return tr;
    }

    VM.assistantCalls = function (root, options) {
        root.innerHTML = '<div class="vm-table-wrap"><table class="vm-table vm-calls-table"><thead><tr></tr></thead><tbody></tbody></table></div>'
            + '<p class="vm-calls-empty" role="status"></p><div data-pager></div>';
        const wrap = root.querySelector('.vm-table-wrap');
        const empty = root.querySelector('.vm-calls-empty');
        ['Time'].concat(options.owners ? ['User'] : [], ['Key', 'Question', 'Asked about', 'Result', 'Came from']).forEach(function (title) {
            const head = document.createElement('th');
            head.scope = 'col';
            head.textContent = title;
            root.querySelector('thead tr').appendChild(head);
        });
        const pager = VM.pager(root.querySelector('[data-pager]'), { id: options.id, onChange: load });

        function load(page) {
            return fetch(options.url + '?page=' + (page || 1) + '&per_page=' + pager.size, { headers: { Accept: 'application/json' } })
                .then(function (response) {
                    return response.json().then(function (data) {
                        if (!response.ok) throw new Error(data.error || 'Request failed.');
                        return data;
                    });
                })
                .then(function (data) {
                    root.querySelector('tbody').replaceChildren.apply(root.querySelector('tbody'), data.calls.map(function (item) { return row(item, options.owners); }));
                    wrap.hidden = !data.calls.length;
                    empty.textContent = data.calls.length ? '' : 'No assistant has asked anything in the last 30 days.';
                    pager.update({ page: data.page, total: data.total_items, size: data.per_page });
                })
                .catch(function (error) {
                    wrap.hidden = true;
                    empty.textContent = error.message;
                });
        }

        return { load: load };
    };
})();
