/* Header bell: what happened to the applications you follow (starred, else the ones you can change).
   Same events as the Activity module on Overview; "unread" is everything after you last marked them read. */
(function () {
    'use strict';

    var button = document.getElementById('notifButton');
    var panel = document.getElementById('notifPanel');
    if (!button || !panel) return;
    var badge = document.getElementById('notifBadge');
    var POLL_MS = 120000;
    var SHOWN = 12;
    var data = null;
    var ICONS = { release: 'tag', deployed: 'rocket', down: 'warning', recovered: 'circle-check', change: 'pencil' };
    var SCOPE_TEXT = {
        starred: 'Your starred applications, last 7 days',
        writable: 'Applications you can change, last 7 days',
        visible: 'All applications you can open, last 7 days',
        all: 'All applications you can open, last 7 days'
    };

    function el(tag, attrs, children) {
        var node = document.createElement(tag);
        Object.keys(attrs || {}).forEach(function (key) {
            var value = attrs[key];
            if (value === null || value === undefined || value === false) return;
            if (key === 'text') node.textContent = value;
            else if (key === 'class') node.className = value;
            else node.setAttribute(key, value === true ? '' : value);
        });
        (children || []).forEach(function (child) {
            if (child === null || child === undefined || child === false || child === '') return;
            node.appendChild(typeof child === 'string' ? document.createTextNode(child) : child);
        });
        return node;
    }

    function icon(kind) {
        var svg = window.VM.icon(ICONS[kind] || ICONS.release);
        return el('span', { class: 'vm-notif-icon' }, [svg]);
    }

    function where(item) {
        return item.deployment && item.environment && item.deployment.toLowerCase() !== item.environment.toLowerCase()
            ? item.environment + ' (' + item.deployment + ')' : item.environment;
    }

    function line(item) {
        if (item.kind === 'release') return ['Released ', el('b', { class: 'vm-mono', text: item.version, 'data-i18n-skip': true })];
        if (item.kind === 'deployed') return [where(item) + ' now runs ', el('b', { class: 'vm-mono', text: item.version, 'data-i18n-skip': true })];
        if (item.kind === 'down') return [where(item) + ' health check failing'];
        return [where(item) + ' recovered'];
    }

    function openApp(id) {
        close();
        if (typeof window.loadPage === 'function') window.loadPage('application_details', id);
        else window.location.href = '/application/' + id + '/details';
    }

    function render() {
        panel.textContent = '';
        var unseen = data ? data.unseen : 0;
        var markRead = el('button', { type: 'button', class: 'vm-link-btn', text: 'Mark all as read', disabled: !unseen });
        markRead.addEventListener('click', markAllRead);
        panel.appendChild(el('div', { class: 'vm-notif-head' }, [
            el('div', {}, [el('p', { class: 'vm-notif-title', text: 'Notifications' }), el('p', { class: 'vm-notif-sub', text: data ? (SCOPE_TEXT[data.scope] || SCOPE_TEXT.visible) : '' })]),
            markRead
        ]));
        if (!data) {
            panel.appendChild(el('p', { class: 'vm-notif-empty', text: 'Loading…' }));
            return;
        }
        if (!data.items.length) {
            panel.appendChild(el('p', { class: 'vm-notif-empty', text: 'Nothing new this week. Star applications to follow them here.' }));
        } else {
            var list = el('ul', { class: 'vm-notif-list', role: 'list' });
            data.items.slice(0, SHOWN).forEach(function (item) {
                var row = el('button', { type: 'button', class: 'vm-notif-item vm-notif-' + item.kind + (item.new ? ' is-new' : '') }, [
                    icon(item.kind),
                    el('span', { class: 'vm-notif-body' }, [
                        el('span', { class: 'vm-notif-app', text: item.application_name, 'data-i18n-skip': true }),
                        el('span', { class: 'vm-notif-text' }, line(item))
                    ]),
                    el('time', { class: 'vm-notif-when', datetime: item.at, title: item.when_full, text: item.when }),
                    item.new ? el('span', { class: 'sr-only', text: '(new)' }) : null
                ]);
                row.addEventListener('click', function () { openApp(item.application_id); });
                list.appendChild(el('li', {}, [row]));
            });
            panel.appendChild(list);
        }
        var all = el('button', { type: 'button', class: 'vm-notif-all', text: 'Open Activity on Overview' });
        all.addEventListener('click', function () {
            close();
            if (typeof window.loadPage === 'function') window.loadPage('overview');
            else window.location.href = '/';
        });
        panel.appendChild(all);
    }

    function setBadge() {
        var count = data ? data.unseen : 0;
        badge.hidden = !count;
        badge.textContent = count > 9 ? '9+' : String(count);
        button.setAttribute('aria-label', count ? 'Notifications, ' + count + ' unread' : 'Notifications');
        button.classList.toggle('has-unread', !!count);
    }

    function load() {
        return fetch('/api/me/feed', { credentials: 'same-origin', headers: { Accept: 'application/json' } })
            .then(function (response) { if (!response.ok) throw new Error(); return response.json(); })
            .then(function (body) { data = body; setBadge(); if (!panel.hidden) render(); })
            .catch(function () { /* keep the last state */ });
    }

    function markAllRead() {
        fetch('/api/me/feed/seen', { method: 'POST', credentials: 'same-origin', headers: { Accept: 'application/json', 'X-Requested-With': 'XMLHttpRequest' } })
            .then(function () {
                if (data) { data.unseen = 0; data.items.forEach(function (item) { item.new = false; }); }
                setBadge();
                render();
                document.dispatchEvent(new CustomEvent('vm:feed-seen', { detail: { source: 'bell' } }));
            });
    }

    function open() {
        panel.hidden = false;
        button.setAttribute('aria-expanded', 'true');
        render();
        load();
    }

    function close(returnFocus) {
        if (panel.hidden) return;
        panel.hidden = true;
        button.setAttribute('aria-expanded', 'false');
        if (returnFocus) button.focus();
    }

    button.addEventListener('click', function (event) {
        event.stopPropagation();
        if (panel.hidden) open(); else close();
    });
    document.addEventListener('click', function (event) {
        if (!panel.hidden && !panel.contains(event.target)) close();
    });
    document.addEventListener('keydown', function (event) {
        if (event.key === 'Escape' && !panel.hidden) close(true);
    });
    // Overview marks the feed read too; keep the badge in step.
    document.addEventListener('vm:feed-seen', function (event) { if (!(event.detail && event.detail.source === 'bell')) load(); });

    load();
    setInterval(function () { if (!document.hidden) load(); }, POLL_MS);
    document.addEventListener('visibilitychange', function () { if (!document.hidden) load(); });
    window.VMNotifications = { reload: load };
}());
