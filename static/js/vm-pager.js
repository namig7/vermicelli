/* Shared pagination: "1–10 of 57" · page buttons with gaps · rows per page.

   var pager = VM.pager(container, {
       id: 'applications',        // remembers rows per page in this browser
       sizes: [10, 25, 50, 100],   // or null for no rows-per-page choice
       defaultSize: 10,
       onChange: function (page, size) { ... }   // render or fetch that page
   });
   pager.update({ page: 1, total: 57 });          // after the data changes
   pager.size                                     // current rows per page
   With sizes: null and hideInfo: true, pass total = number of pages and defaultSize: 1.
*/
(function () {
    'use strict';
    var VM = window.VM = window.VM || {};
    var STORE = 'vermicelli:rows-per-page:';
    function CHEVRON_LEFT_HTML() { return VM.iconHtml('chevron-left'); }
    function CHEVRON_RIGHT_HTML() { return VM.iconHtml('chevron-right'); }

    function storedSize(id, sizes, fallback) {
        try {
            var value = Number(localStorage.getItem(STORE + id));
            if (sizes && sizes.indexOf(value) !== -1) return value;
        } catch (error) { /* private mode */ }
        return fallback;
    }

    // 1 … 4 5 [6] 7 8 … 20 — always the first and last page, two around the current one.
    function pageList(page, pages) {
        if (pages <= 7) return Array.from({ length: pages }, function (_, index) { return index + 1; });
        var list = [1];
        var from = Math.max(2, page - 2);
        var to = Math.min(pages - 1, page + 2);
        if (page <= 4) { from = 2; to = 5; }
        if (page >= pages - 3) { from = pages - 4; to = pages - 1; }
        if (from > 2) list.push('gap');
        for (var number = from; number <= to; number++) list.push(number);
        if (to < pages - 1) list.push('gap');
        list.push(pages);
        return list;
    }

    VM.pager = function (container, options) {
        var root = typeof container === 'string' ? document.querySelector(container) : (container && container.jquery ? container[0] : container);
        options = options || {};
        var sizes = options.sizes === undefined ? [10, 25, 50, 100] : options.sizes;
        var state = {
            page: 1,
            total: 0,
            size: sizes ? storedSize(options.id || 'default', sizes, options.defaultSize || sizes[0]) : (options.defaultSize || 10)
        };
        var api = {};

        function change(page, size) {
            if (typeof options.onChange === 'function') options.onChange(page, size);
        }

        function button(label, page, extra) {
            var node = document.createElement('button');
            node.type = 'button';
            node.className = 'vm-pager-btn' + (extra || '');
            node.innerHTML = label;
            node.addEventListener('click', function () {
                if (node.disabled || node.getAttribute('aria-current') === 'page') return;
                change(page, state.size);
            });
            return node;
        }

        function render() {
            if (!root) return;
            var pages = Math.max(1, Math.ceil(state.total / state.size));
            root.textContent = '';
            root.className = 'vm-pager';
            root.setAttribute('role', 'navigation');
            root.setAttribute('aria-label', options.label || 'Pagination');
            root.hidden = !state.total || (pages <= 1 && (!sizes || state.total <= sizes[0]));
            if (root.hidden) return;

            var first = (state.page - 1) * state.size + 1;
            var last = Math.min(state.total, state.page * state.size);
            var info = document.createElement('p');
            info.className = 'vm-pager-info';
            // hideInfo: pages of uneven size (grouped cards), where "rows" would mislead.
            info.textContent = options.hideInfo ? 'Page ' + state.page + ' of ' + pages : first + '–' + last + ' of ' + state.total;
            root.appendChild(info);

            if (sizes) {
                var label = document.createElement('label');
                label.className = 'vm-pager-size';
                var text = document.createElement('span');
                text.textContent = 'Rows per page';
                var select = document.createElement('select');
                select.className = 'vm-input';
                sizes.forEach(function (size) {
                    var option = document.createElement('option');
                    option.value = String(size);
                    option.textContent = String(size);
                    if (size === state.size) option.selected = true;
                    select.appendChild(option);
                });
                select.addEventListener('change', function () {
                    var size = Number(select.value);
                    try { localStorage.setItem(STORE + (options.id || 'default'), String(size)); } catch (error) { /* private mode */ }
                    // Keep the first visible row on screen.
                    var page = Math.floor(((state.page - 1) * state.size) / size) + 1;
                    state.size = size;
                    change(page, size);
                });
                label.appendChild(text);
                label.appendChild(select);
                root.appendChild(label);
            }

            var nav = document.createElement('div');
            nav.className = 'vm-pager-pages';
            var prev = button(CHEVRON_LEFT_HTML(), state.page - 1, ' vm-pager-step');
            prev.setAttribute('aria-label', 'Previous page');
            prev.disabled = state.page <= 1;
            nav.appendChild(prev);
            pageList(state.page, pages).forEach(function (item) {
                if (item === 'gap') {
                    var gap = document.createElement('span');
                    gap.className = 'vm-pager-gap';
                    gap.setAttribute('aria-hidden', 'true');
                    gap.textContent = '…';
                    nav.appendChild(gap);
                    return;
                }
                var node = button(String(item), item);
                node.setAttribute('aria-label', 'Page ' + item);
                if (item === state.page) node.setAttribute('aria-current', 'page');
                nav.appendChild(node);
            });
            var next = button(CHEVRON_RIGHT_HTML(), state.page + 1, ' vm-pager-step');
            next.setAttribute('aria-label', 'Next page');
            next.disabled = state.page >= pages;
            nav.appendChild(next);
            root.appendChild(nav);
        }

        api.update = function (values) {
            values = values || {};
            if (values.total !== undefined) state.total = Math.max(0, Number(values.total) || 0);
            if (values.size) state.size = Number(values.size);
            var pages = Math.max(1, Math.ceil(state.total / state.size));
            if (values.page !== undefined) state.page = Number(values.page) || 1;
            state.page = Math.min(Math.max(state.page, 1), pages);
            render();
            return api;
        };
        Object.defineProperty(api, 'size', { get: function () { return state.size; } });
        Object.defineProperty(api, 'page', { get: function () { return state.page; } });
        api.pages = function () { return Math.max(1, Math.ceil(state.total / state.size)); };
        return api;
    };
}());
