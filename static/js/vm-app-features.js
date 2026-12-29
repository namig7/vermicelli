/*
 * Vermicelli release features (design system "New features" group):
 *   ManualVersionDialog, ReleaseTimeline, ApiKeySnippet, VersionBadge,
 *   per-application Activity, and project release settings
 *   (notification webhooks).
 *
 * Exposed as window.VMAppFeatures; templates loaded into #content-area call
 *   VMAppFeatures.initDetails(root, { appId, appName, canEdit, latest })
 *   VMAppFeatures.mountKeySnippet(root, increment, { appId, releaseScript })
 *   VMAppFeatures.mountProjectReleaseSettings(container, projectId)
 */
(function (window, document) {
    'use strict';

    /* ---------- helpers ---------- */

    function el(tag, attrs, children) {
        const node = document.createElement(tag);
        Object.keys(attrs || {}).forEach(function (key) {
            const value = attrs[key];
            if (value === undefined || value === null || value === false) return;
            if (key === 'class') node.className = value;
            else if (key === 'text') node.textContent = value;
            else if (key === 'html') node.innerHTML = value; // only used with static markup
            else if (key.indexOf('on') === 0 && typeof value === 'function') node.addEventListener(key.slice(2), value);
            else node.setAttribute(key, value === true ? '' : value);
        });
        (children || []).forEach(function (child) {
            if (child === null || child === undefined || child === false) return;
            node.appendChild(typeof child === 'string' ? document.createTextNode(child) : child);
        });
        return node;
    }

    /* Hairline icon names (static/js/vm-icons.js). */
    const ICON = { copy: 'copy', eye: 'eye', eyeOff: 'eye-off', download: 'download', close: 'x', rocket: 'arrow-up', clock: 'clock', badge: 'tag' };

    function icon(name, cls) {
        return window.VM.icon(ICON[name] || name, cls || 'vm-icon');
    }

    function request(url, options) {
        const opts = options || {};
        const init = {
            method: opts.method || 'GET',
            credentials: 'same-origin',
            headers: { Accept: 'application/json' }
        };
        if (opts.body !== undefined) {
            init.headers['Content-Type'] = 'application/json';
            init.body = JSON.stringify(opts.body);
        }
        return fetch(url, init).then(function (response) {
            return response.json().catch(function () { return {}; }).then(function (data) {
                return { ok: response.ok, status: response.status, data: data };
            });
        }).catch(function () {
            return { ok: false, status: 0, data: { error: 'Network error. Check your connection.' } };
        });
    }

    function toast(options) {
        if (window.VM && window.VM.toast) return window.VM.toast(options);
        return null;
    }

    function copy(text, what) {
        const done = function () { toast({ type: 'success', text: (what || 'Text') + ' copied to clipboard.' }); };
        if (navigator.clipboard && window.isSecureContext) {
            navigator.clipboard.writeText(text).then(done, function () { fallbackCopy(text) ? done() : toast({ type: 'error', text: 'Copy failed. Select the text and copy it manually.' }); });
            return;
        }
        if (fallbackCopy(text)) done();
        else toast({ type: 'error', text: 'Copy failed. Select the text and copy it manually.' });
    }

    window.VM = Object.assign(window.VM || {}, { copy: copy });

    function fallbackCopy(text) {
        const area = el('textarea', { style: 'position:fixed;opacity:0;top:0;left:0', 'aria-hidden': 'true' });
        area.value = text;
        document.body.appendChild(area);
        area.select();
        let ok = false;
        try { ok = document.execCommand('copy'); } catch (error) { ok = false; }
        document.body.removeChild(area);
        return ok;
    }

    function download(filename, text, type) {
        const blob = new Blob([text], { type: type || 'text/plain' });
        const url = URL.createObjectURL(blob);
        const link = el('a', { href: url, download: filename, style: 'display:none' });
        document.body.appendChild(link);
        link.click();
        setTimeout(function () { URL.revokeObjectURL(url); link.remove(); }, 0);
    }

    function reloadDetails(appId) {
        if (typeof window.loadPage === 'function') window.loadPage('application_details', appId, false);
        else window.location.reload();
    }

    const SEGMENT_WORD = { major: 'Major', minor: 'Minor', patch: 'Patch', build: 'Build', prerelease: 'Pre-release', initial: 'First release' };
    const SEGMENT_BADGE = { major: 'vm-badge vm-seg-major', minor: 'vm-badge vm-seg-minor', patch: 'vm-badge vm-seg-patch', initial: 'vm-badge vm-badge-outline' };

    function emptyState(title, text, action, art) {
        return el('div', { class: 'vm-empty vm-art-' + (art || 'plate') }, [el('h3', { text: title }), el('p', { text: text }), action || null]);
    }

    function sectionHead(id, title, sub, actions) {
        return el('div', { class: 'vm-feature-head' }, [
            el('div', {}, [el('h2', { class: 'vm-card-title', id: id, text: title }), sub ? el('p', { class: 'vm-feature-sub', text: sub }) : null]),
            actions ? el('div', { class: 'vm-feature-actions' }, actions) : null
        ]);
    }

    /* ---------- Set a version by hand (platform admins) ----------
       Releases come from pipelines. This is only for fixing a mistake, so it warns about what can
       break and asks for the admin's password. */
    function openManualVersionDialog(ctx) {
        const titleId = 'vmManualTitle';
        const errorNode = el('p', { class: 'vm-error', role: 'alert', hidden: true });
        const versionInput = el('input', { type: 'text', class: 'vm-input', id: 'vmManualVersion', required: true, autocomplete: 'off', spellcheck: 'false', placeholder: ctx.latest || '1.4.2', 'data-i18n-skip': true });
        const notesInput = el('textarea', { class: 'vm-input', id: 'vmManualNotes', rows: '3', placeholder: 'Why the version is set by hand' });
        const passwordInput = el('input', { type: 'password', class: 'vm-input', id: 'vmManualPassword', required: true, autocomplete: 'current-password' });
        const confirmBtn = el('button', { type: 'submit', class: 'vm-btn vm-btn-danger', text: 'Set version' });
        const cancelBtn = el('button', { type: 'button', class: 'vm-btn vm-btn-ghost', text: 'Cancel' });
        const form = el('form', { method: 'dialog', novalidate: true }, [
            el('div', { class: 'vm-modal-head' }, [el('h2', { id: titleId, class: 'vm-modal-title', text: 'Set version by hand' })]),
            el('div', { class: 'vm-modal-body' }, [
                el('div', { class: 'vm-manual-warning', role: 'note' }, [
                    el('p', { class: 'vm-manual-warning-title', text: 'This can break releases' }),
                    el('ul', {}, [
                        el('li', { text: 'Pipelines compute the next version from the latest one. A wrong number can make the next pipeline release fail or skip versions.' }),
                        el('li', { text: 'Deployments that report another version will show as behind, and release webhooks fire for this version.' }),
                        el('li', { text: 'Use this only to fix a mistake. The change is recorded with your name.' })
                    ])
                ]),
                el('label', { class: 'vm-field' }, [el('span', { class: 'vm-label', text: 'New version' }), versionInput,
                    ctx.latest ? el('span', { class: 'vm-help', text: 'Latest now: ' + ctx.latest }) : null]),
                el('label', { class: 'vm-field' }, [el('span', { class: 'vm-label', text: 'Notes' }), notesInput]),
                el('label', { class: 'vm-field' }, [el('span', { class: 'vm-label', text: 'Your password' }), passwordInput,
                    el('span', { class: 'vm-help', text: 'Confirms that you, a platform admin, are making this change.' })]),
                errorNode
            ]),
            el('div', { class: 'vm-modal-foot' }, [cancelBtn, confirmBtn])
        ]);
        const dialog = el('dialog', { class: 'vm-modal vm-manual-dialog', 'aria-labelledby': titleId }, [form]);
        function close() { if (dialog.open) dialog.close(); dialog.remove(); }
        function fail(message, field) {
            errorNode.textContent = message;
            errorNode.hidden = false;
            confirmBtn.disabled = false;
            (field || versionInput).focus();
        }
        form.addEventListener('submit', function (event) {
            event.preventDefault();
            errorNode.hidden = true;
            if (!versionInput.value.trim()) return fail('Enter the new version.');
            if (!passwordInput.value) return fail('Enter your password to confirm.', passwordInput);
            confirmBtn.disabled = true;
            request('/api/app/' + ctx.appId + '/versions/manual', { method: 'POST', body: { version: versionInput.value.trim(), notes: notesInput.value, password: passwordInput.value } }).then(function (result) {
                if (!result.ok) {
                    passwordInput.value = '';
                    return fail(result.data.error || 'Could not set the version.', /password/i.test(result.data.error || '') ? passwordInput : versionInput);
                }
                close();
                toast({ type: 'success', title: 'Version set', text: (result.data.from ? result.data.from + ' → ' : '') + result.data.version });
                reloadDetails(ctx.appId);
            });
        });
        cancelBtn.addEventListener('click', close);
        dialog.addEventListener('cancel', function (event) { event.preventDefault(); close(); });
        document.body.appendChild(dialog);
        dialog.showModal();
        versionInput.focus();
    }

    /* ---------- ReleaseTimeline ---------- */

    const TIMELINE_PREVIEW = 5;

    // The full history with filters and search; used inside the "All releases" dialog.
    function fullTimeline(entries) {
        let filter = 'all';
        let query = '';
        const list = el('ol', { class: 'vm-timeline', 'aria-label': 'Releases, newest first' });
        const count = el('span', { class: 'vm-tl-count', 'aria-live': 'polite' });
        const filterTabs = el('div', { class: 'vm-tabs', role: 'tablist', 'aria-label': 'Filter by change' });
        ['all', 'major', 'minor', 'patch'].forEach(function (name) {
            const tab = el('button', { type: 'button', class: 'vm-tab', role: 'tab', 'aria-selected': name === filter ? 'true' : 'false', text: name === 'all' ? 'All' : SEGMENT_WORD[name] });
            tab.addEventListener('click', function () {
                filter = name;
                filterTabs.querySelectorAll('.vm-tab').forEach(function (other) { other.setAttribute('aria-selected', other === tab ? 'true' : 'false'); });
                render();
            });
            filterTabs.appendChild(tab);
        });
        const search = el('input', { type: 'search', class: 'vm-input vm-input-sm vm-tl-search', placeholder: 'Search versions and notes', 'aria-label': 'Search versions and notes' });
        search.addEventListener('input', function () { query = search.value.trim().toLowerCase(); render(); });
        const scroller = el('div', { class: 'vm-tl-scroll', tabindex: '0', 'aria-label': 'Releases' }, [list]);

        function render() {
            const filtered = entries.filter(function (entry) {
                if (filter !== 'all' && entry.segment !== filter) return false;
                if (!query) return true;
                return (entry.number + ' ' + entry.notes + ' ' + entry.actor + ' ' + entry.source + ' ' + entry.commit).toLowerCase().indexOf(query) >= 0;
            });
            list.textContent = '';
            count.textContent = filtered.length + ' of ' + entries.length + ' releases';
            if (!filtered.length) list.appendChild(el('li', { class: 'vm-timeline-empty' }, [emptyState('No matching releases', 'Try another filter or search.', null, 'bowl')]));
            filtered.forEach(function (entry) { list.appendChild(timelineItem(entry)); });
            scroller.scrollTop = 0;
        }
        render();
        return el('div', { class: 'vm-timeline-full' }, [
            el('div', { class: 'vm-tl-toolbar' }, [filterTabs, search, count]),
            scroller
        ]);
    }

    function mountTimeline(container, ctx) {
        let entries = [];
        const list = el('ol', { class: 'vm-timeline', 'aria-label': 'Latest releases, newest first' });
        const allBtn = el('button', { type: 'button', class: 'vm-btn vm-btn-secondary vm-btn-sm', disabled: true, 'data-vm-timeline-all': true }, [icon('history'), 'All releases']);
        const exportMd = el('button', { type: 'button', class: 'vm-btn vm-btn-ghost vm-btn-sm' }, [icon('download'), 'Markdown']);
        const exportJson = el('button', { type: 'button', class: 'vm-btn vm-btn-ghost vm-btn-sm' }, [icon('download'), 'JSON']);
        exportMd.addEventListener('click', function () {
            const lines = ['# ' + ctx.appName + ' release history', ''];
            entries.forEach(function (entry) {
                lines.push('## ' + entry.number + ' (' + entry.date_short + ')');
                const meta = [SEGMENT_WORD[entry.segment] || '', entry.actor ? 'by ' + entry.actor : '', entry.source,
                    entry.commit_short ? 'commit ' + (entry.commit_url ? '[' + entry.commit_short + '](' + entry.commit_url + ')' : entry.commit_short) : ''].filter(Boolean).join(' · ');
                if (meta) lines.push('_' + meta + '_');
                lines.push('', entry.notes || 'No release notes.', '');
            });
            download(slug(ctx.appName) + '-releases.md', lines.join('\n'), 'text/markdown');
        });
        exportJson.addEventListener('click', function () {
            download(slug(ctx.appName) + '-releases.json', JSON.stringify({ application: ctx.appName, releases: entries }, null, 2), 'application/json');
        });
        allBtn.addEventListener('click', function () {
            if (!entries.length || !window.VM || !window.VM.dialog) return;
            window.VM.dialog({
                title: ctx.appName,
                subtitle: 'Release history · ' + entries.length + (entries.length === 1 ? ' release' : ' releases'),
                content: fullTimeline(entries),
                wide: true,
                className: 'vm-modal-history',
                initialFocus: '.vm-tl-search',
                confirmButtonText: 'Close'
            });
        });

        container.textContent = '';
        container.appendChild(sectionHead('releaseTimelineTitle', 'Release timeline', 'The latest five versions: what changed, who released it and where it runs now.', [allBtn, exportMd, exportJson]));
        container.appendChild(list);

        list.appendChild(el('li', { class: 'vm-timeline-empty' }, [el('div', { class: 'vm-loading', role: 'status', 'aria-label': 'Loading releases' }, [el('div', { class: 'vm-spinner' })])]));
        request('/api/app/' + ctx.appId + '/timeline').then(function (result) {
            list.textContent = '';
            if (!result.ok) {
                list.appendChild(el('li', { class: 'vm-timeline-empty' }, [emptyState('Could not load releases', result.data.error || 'Try again in a moment.', null, 'broken')]));
                return;
            }
            entries = result.data.entries || [];
            if (!entries.length) {
                list.appendChild(el('li', { class: 'vm-timeline-empty' }, [emptyState('No releases yet', 'Releases from your CI pipeline will show up here.')]));
                return;
            }
            entries.slice(0, TIMELINE_PREVIEW).forEach(function (entry) { list.appendChild(timelineItem(entry)); });
            allBtn.disabled = false;
            allBtn.lastChild.textContent = 'All releases (' + entries.length + ')';
        });
    }

    function slug(value) {
        return String(value || 'application').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') || 'application';
    }

    function timelineItem(entry) {
        const segmentClass = ['major', 'minor', 'patch'].indexOf(entry.segment) >= 0 ? entry.segment : '';
        const title = el('div', { class: 'vm-tl-title' }, [
            window.VM.versionChange(entry.previous, entry.number, { arrow: false }),
            entry.segment ? el('span', { class: SEGMENT_BADGE[entry.segment] || 'vm-badge', text: SEGMENT_WORD[entry.segment] || entry.segment }) : null
        ]);
        const order = function (run) { return VM.ENV_TYPES.indexOf(run.type); };       // Production first there, last here
        const runs = (entry.deployed_in || []).slice().sort(function (a, b) { return order(b) - order(a); });
        runs.forEach(function (deployment) {
            const other = deployment.commit_check === 'mismatch';
            const several = runs.filter(function (run) { return run.type === deployment.type; }).length > 1;
            const chip = VM.envTag(deployment.type, several ? deployment.label + ' · ' + deployment.name : deployment.label, { chip: true,
                title: deployment.name + ' runs this version' + (other ? ' built from another commit, ' + deployment.commit_short : deployment.commit_check === 'match' ? ' and the same commit' : '') });
            if (other) chip.append(icon('warning'), el('span', { class: 'sr-only', text: 'built from another commit' }));
            title.appendChild(chip);
        });

        let notesNode = null;
        if (entry.notes) {
            const lines = entry.notes.split('\n');
            const long = lines.length > 3 || entry.notes.length > 280;
            notesNode = el('div', { class: 'vm-tl-notes' });
            const text = el('p', { class: long ? 'vm-tl-notes-text is-clamped' : 'vm-tl-notes-text', text: entry.notes });
            notesNode.appendChild(text);
            if (long) {
                const toggle = el('button', { type: 'button', class: 'vm-link-btn', 'aria-expanded': 'false', text: 'Show more' });
                toggle.addEventListener('click', function () {
                    const expanded = toggle.getAttribute('aria-expanded') === 'true';
                    toggle.setAttribute('aria-expanded', expanded ? 'false' : 'true');
                    toggle.textContent = expanded ? 'Show more' : 'Show less';
                    text.classList.toggle('is-clamped', expanded);
                });
                notesNode.appendChild(toggle);
            }
        }
        const meta = [entry.actor ? 'by ' + entry.actor : '', entry.source || '', entry.date_display].filter(Boolean).join(' · ');
        return el('li', {}, [
            el('time', { class: 'vm-tl-date', datetime: entry.date || '', text: entry.date_short }),
            el('span', { class: 'vm-tl-node ' + segmentClass, 'aria-hidden': 'true' }),
            el('div', { class: 'vm-tl-body' }, [title, notesNode, el('p', { class: 'vm-tl-meta' }, [
                meta,
                entry.commit_short ? ' · ' : null,
                entry.commit_short ? (entry.commit_url
                    ? el('a', { class: 'vm-commit', href: entry.commit_url, target: '_blank', rel: 'noopener noreferrer', title: 'Commit ' + entry.commit, text: entry.commit_short })
                    : el('code', { class: 'vm-commit', title: 'Commit ' + entry.commit, text: entry.commit_short })) : null
            ])])
        ]);
    }

    /* ---------- Activity ---------- */

    // One chronology: releases, deployments picking up a version, health failing/recovering and setting changes.
    const ACT_KINDS = [
        { key: 'all', label: 'All', kinds: null },
        { key: 'release', label: 'Releases', kinds: ['release'] },
        { key: 'deployed', label: 'Deploys', kinds: ['deployed'] },
        { key: 'health', label: 'Health', kinds: ['down', 'recovered'] },
        { key: 'change', label: 'Changes', kinds: ['change'] }
    ];
    const ACT_ICONS = { release: 'tag', deployed: 'rocket', down: 'warning', recovered: 'circle-check', change: 'pencil' };

    function actIcon(kind) {
        const svg = window.VM.icon(ACT_ICONS[kind] || ACT_ICONS.change);
        return el('span', { class: 'vm-act-icon' }, [svg]);
    }

    function actHours(hours) {
        if (hours < 1) return Math.max(1, Math.round(hours * 60)) + ' min';
        if (hours < 48) return (Math.round(hours * 10) / 10) + ' h';
        return (Math.round(hours / 24 * 10) / 10) + ' d';
    }

    function actWhere(item) {
        return VM.envWhere(item);
    }

    function actLine(item) {
        let text;
        if (item.kind === 'release') {
            text = ['Released ', VM.versionChange(item.previous, item.version)];
            if (item.actor) text.push(el('span', { class: 'vm-act-meta', text: ' · ' + item.actor }));
        } else if (item.kind === 'deployed') {
            text = actWhere(item).concat([' now runs ', el('span', { class: 'vm-mono', text: item.version })]);
            if (item.after_release_hours !== null && item.after_release_hours !== undefined) text.push(el('span', { class: 'vm-act-meta', text: ' · ' + actHours(item.after_release_hours) + ' after release' }));
        } else if (item.kind === 'down') {
            text = actWhere(item).concat([' health check failing']);
        } else if (item.kind === 'recovered') {
            text = actWhere(item).concat([' recovered']);
            if (item.down_hours) text.push(el('span', { class: 'vm-act-meta', text: ' · after ' + actHours(item.down_hours) + ' down' }));
        } else {
            text = [el('span', { class: 'vm-act-actor', text: item.actor, 'data-i18n-skip': true }), ' ', item.details || (item.action + ' ' + item.entity_type)];
        }
        const notes = item.kind === 'release' && item.notes ? el('p', { class: 'vm-act-notes', text: item.notes.split('\n')[0] }) : null;
        return el('li', { class: 'vm-act-item vm-act-' + item.kind }, [
            actIcon(item.kind),
            el('div', { class: 'vm-act-body' }, [el('p', { class: 'vm-act-text' }, text), notes]),
            el('time', { class: 'vm-act-when', datetime: item.at || '', title: item.when_full || item.when_display || '', text: item.when })
        ]);
    }

    function actDay(iso) {
        if (!iso) return 'Earlier';
        const today = new Date(); today.setHours(0, 0, 0, 0);
        const day = new Date(iso); day.setHours(0, 0, 0, 0);
        const diff = Math.round((today - day) / 86400000);
        if (diff === 0) return 'Today';
        if (diff === 1) return 'Yesterday';
        return day.toLocaleDateString(document.documentElement.lang || undefined, { weekday: 'short', day: 'numeric', month: 'short' });
    }

    function mountActivity(container, ctx) {
        let loaded = false;
        let items = [];
        let filter = 'all';
        container.textContent = '';
        const refresh = el('button', { type: 'button', class: 'vm-btn vm-btn-secondary vm-btn-sm' }, [icon('refresh'), 'Refresh']);
        container.appendChild(sectionHead('activityTitle', 'Activity', 'Releases, deployments, health and setting changes of this application, newest first. Events cover the last 30 days.', [refresh]));
        const bar = el('div', { class: 'vm-act-filter', role: 'group', 'aria-label': 'Show' });
        const body = el('div', { class: 'vm-act' });
        container.appendChild(bar);
        container.appendChild(body);

        function renderBar() {
            bar.textContent = '';
            ACT_KINDS.forEach(function (kind) {
                const count = kind.kinds ? items.filter(function (item) { return kind.kinds.indexOf(item.kind) !== -1; }).length : items.length;
                const button = el('button', { type: 'button', 'aria-pressed': kind.key === filter ? 'true' : 'false' }, [kind.label + ' ', el('span', { class: 'vm-act-count', text: String(count) })]);
                button.disabled = !count && kind.key !== 'all';
                button.addEventListener('click', function () { filter = kind.key; render(); });
                bar.appendChild(button);
            });
            bar.hidden = !items.length;
        }

        function render() {
            renderBar();
            body.textContent = '';
            const kind = ACT_KINDS.filter(function (k) { return k.key === filter; })[0];
            const shown = kind.kinds ? items.filter(function (item) { return kind.kinds.indexOf(item.kind) !== -1; }) : items;
            if (!shown.length) {
                body.appendChild(emptyState('No activity yet', 'Releases, deployments, health changes and edits will show up here.'));
                return;
            }
            let current = null;
            let list = null;
            shown.forEach(function (item) {
                const label = actDay(item.at);
                if (label !== current) {
                    current = label;
                    list = el('ol', { class: 'vm-act-list' });
                    body.appendChild(el('section', { class: 'vm-act-day' }, [el('h3', { class: 'vm-act-day-head', text: label }), list]));
                }
                list.appendChild(actLine(item));
            });
        }

        function load() {
            body.textContent = '';
            body.appendChild(el('div', { class: 'vm-loading', role: 'status', 'aria-label': 'Loading activity' }, [el('div', { class: 'vm-spinner' })]));
            Promise.all([request('/api/app/' + ctx.appId + '/events'), request('/api/app/' + ctx.appId + '/activity')]).then(function (results) {
                loaded = true;
                if (!results[0].ok && !results[1].ok) {
                    body.textContent = '';
                    body.appendChild(emptyState('Could not load activity', (results[1].data && results[1].data.error) || 'Try again in a moment.', null, 'broken'));
                    return;
                }
                const events = results[0].ok ? (results[0].data.items || []) : [];
                const changes = results[1].ok ? results[1].data.map(function (log) { return Object.assign({ kind: 'change' }, log); }) : [];
                // Releases are already events; their "Released new version." log lines would only repeat them.
                items = events.concat(changes.filter(function (log) { return !/^Released new version/.test(log.details || ''); }))
                    .sort(function (a, b) { return (b.at || '').localeCompare(a.at || ''); });
                render();
            });
        }
        refresh.addEventListener('click', load);
        // Load lazily the first time the Activity tab is shown.
        const view = container.closest('[data-app-details-view]');
        if (view && view.classList.contains('hidden') && 'MutationObserver' in window) {
            const observer = new MutationObserver(function () {
                if (!view.classList.contains('hidden') && !loaded) { observer.disconnect(); load(); }
            });
            observer.observe(view, { attributes: true, attributeFilter: ['class'] });
        } else {
            load();
        }
    }

    /* ---------- VersionBadge ---------- */

    function mountBadge(container, ctx) {
        let isPublic = container.dataset.public === 'true';
        const hasDeployments = container.dataset.hasDeployments === 'true';
        let env = '';
        container.textContent = '';

        const preview = el('img', { class: 'vm-badge-preview', alt: 'Version badge preview', height: '20' });
        const envSelect = hasDeployments ? el('select', { class: 'vm-input vm-input-sm', 'aria-label': 'Badge environment' }, [
            el('option', { value: '', text: 'Latest version' }),
            el('option', { value: 'development', text: 'Development' }),
            el('option', { value: 'testing', text: 'Testing' }),
            el('option', { value: 'staging', text: 'Staging' }),
            el('option', { value: 'production', text: 'Production' })
        ]) : null;
        const markdownCode = el('pre');
        const htmlCode = el('pre');
        const status = el('p', { class: 'vm-feature-sub' });

        function badgeUrl() {
            return (window.VMUrl ? window.VMUrl.base() : window.location.origin) + '/badge/' + ctx.appId + '.svg' + (env ? '?env=' + encodeURIComponent(env) : '');
        }
        function render() {
            const url = badgeUrl();
            preview.src = url + (url.indexOf('?') >= 0 ? '&' : '?') + 't=' + Date.now();
            markdownCode.textContent = '![' + ctx.appName + ' version](' + url + ')';
            htmlCode.textContent = '<img src="' + url + '" alt="' + ctx.appName.replace(/"/g, '&quot;') + ' version" height="20">';
            status.textContent = isPublic
                ? 'On: anyone with the link can see this version badge. It does not show the application name and is cached for 5 minutes.'
                : 'Off: the badge shows "unknown" so the version stays private.';
        }

        let toggle = null;
        if (ctx.canEdit) {
            const input = el('input', { type: 'checkbox', role: 'switch', checked: isPublic });
            input.addEventListener('change', function () {
                input.disabled = true;
                request('/api/app/' + ctx.appId + '/badge', { method: 'PUT', body: { public: input.checked } }).then(function (result) {
                    input.disabled = false;
                    if (!result.ok) {
                        input.checked = isPublic;
                        toast({ type: 'error', text: result.data.error || 'Could not change the badge.' });
                        return;
                    }
                    isPublic = result.data.public;
                    toast({ type: 'success', text: isPublic ? 'Public badge turned on.' : 'Public badge turned off.' });
                    render();
                });
            });
            toggle = el('label', { class: 'vm-switch' }, [input, el('span', { class: 'vm-switch-track', 'aria-hidden': 'true' }), 'Public badge']);
        }
        if (envSelect) envSelect.addEventListener('change', function () { env = envSelect.value; render(); });

        function codeBlock(label, pre) {
            const copyBtn = el('button', { type: 'button', class: 'vm-btn vm-btn-ghost vm-btn-sm' }, [icon('copy'), 'Copy']);
            copyBtn.addEventListener('click', function () { copy(pre.textContent, label + ' snippet'); });
            return el('div', { class: 'vm-code' }, [el('div', { class: 'vm-code-head' }, [el('span', { text: label }), copyBtn]), pre]);
        }

        container.appendChild(sectionHead('badgeTitle', 'Version badge', 'Embed the current version in a README or wiki.', toggle ? [toggle] : null));
        container.appendChild(el('div', { class: 'vm-badge-row' }, [preview, envSelect]));
        container.appendChild(status);
        container.appendChild(el('div', { class: 'vm-badge-snippets' }, [codeBlock('Markdown', markdownCode), codeBlock('HTML', htmlCode)]));
        render();
    }

    /* ---------- ApiKeySnippet ---------- */

    function ciSnippets(appId, releaseScript) {
        const useVariable = window.VMUrl && window.VMUrl.mode() === 'variable';
        const endpoint = window.VMUrl
            ? window.VMUrl.join('/app/' + appId + '/update_version')
            : '"' + window.location.origin + '/app/' + appId + '/update_version"';
        const gh = '$' + '{{ ';
        // Only the git providers this instance uses (System settings → General); all of them when unknown.
        const enabled = document.body.dataset.gitProviders;
        const providers = enabled === undefined ? null : enabled.split(',').filter(Boolean);
        return [
            { id: 'script', label: 'Script', code: releaseScript },
            {
                id: 'curl', label: 'curl', code: [
                    'curl -fsS -X POST ' + endpoint + ' \\',
                    '  -H "X-API-Key: $VERMICELLI_API_KEY" \\',
                    '  -H "Content-Type: application/json" \\',
                    '  -H "X-Commit-Sha: $(git rev-parse HEAD)" \\',
                    '  -d \'{"release_notes": "Describe this release"}\''
                ].join('\n')
            },
            {
                id: 'github', label: 'GitHub Actions', code: [
                    '- name: Release with Vermicelli',
                    '  env:',
                    useVariable ? '    VERMICELLI_URL: ' + gh + 'vars.VERMICELLI_URL }}' : null,
                    '    VERMICELLI_API_KEY: ' + gh + 'secrets.VERMICELLI_API_KEY }}',
                    '  run: |',
                    '    # Release notes are drafted from the pushed commits',
                    '    git log --pretty=%s "' + gh + 'github.event.before }}..' + gh + 'github.sha }}" \\',
                    '      | jq -R . | jq -s \'{git: {commits: .}}\' \\',
                    '      | curl -fsS -X POST ' + endpoint + ' \\',
                    '          -H "X-API-Key: $VERMICELLI_API_KEY" \\',
                    '          -H "X-Commit-Sha: $GITHUB_SHA" \\',
                    '          -H "Content-Type: application/json" -d @-'
                ].filter(function (line) { return line !== null; }).join('\n')
            },
            {
                id: 'gitlab', label: 'GitLab CI', code: [
                    'vermicelli_release:',
                    '  stage: deploy',
                    '  image: alpine:3.20',
                    '  rules:',
                    '    - if: $CI_COMMIT_BRANCH == $CI_DEFAULT_BRANCH',
                    '  script:',
                    '    - apk add --no-cache curl jq git',
                    '    - |',
                    '      # Release notes are drafted from the pushed commits',
                    '      git log --pretty=%s "$CI_COMMIT_BEFORE_SHA..$CI_COMMIT_SHA" | jq -R . | jq -s \'{git: {commits: .}}\' \\',
                    '        | curl -fsS -X POST ' + endpoint + ' \\',
                    '            -H "X-API-Key: $VERMICELLI_API_KEY" \\',
                    '            -H "X-Commit-Sha: $CI_COMMIT_SHA" \\',
                    '            -H "Content-Type: application/json" -d @-'
                ].join('\n')
            },
            {
                id: 'bitbucket', label: 'Bitbucket Pipelines', code: [
                    'pipelines:',
                    '  branches:',
                    '    main:',
                    '      - step:',
                    '          name: Release with Vermicelli',
                    '          image: alpine:3.20',
                    '          script:',
                    '            - apk add --no-cache curl jq git',
                    '            - |',
                    '              # Release notes are drafted from the pushed commits',
                    '              git log -1 --pretty=%s "$BITBUCKET_COMMIT" | jq -R . | jq -s \'{git: {commits: .}}\' \\',
                    '                | curl -fsS -X POST ' + endpoint + ' \\',
                    '                    -H "X-API-Key: $VERMICELLI_API_KEY" \\',
                    '                    -H "X-Commit-Sha: $BITBUCKET_COMMIT" \\',
                    '                    -H "Content-Type: application/json" -d @-'
                ].join('\n')
            }
        ].filter(function (snippet) {
            return !providers || ['github', 'gitlab', 'bitbucket'].indexOf(snippet.id) === -1 || providers.indexOf(snippet.id) !== -1;
        });
    }

    function mountKeySnippet(root, increment, ctx) {
        if (!root || !increment) return;
        const keySlot = root.querySelector('[data-vm-secret-slot]');
        if (keySlot) {
            const mask = increment.api_key_mask || '••••';
            keySlot.textContent = mask;
            keySlot.classList.add('vm-mono');
            if (increment.can_copy_key && increment.api_key) {
                let revealed = false;
                const reveal = el('button', { type: 'button', class: 'table-action-button', 'aria-label': 'Show API key', title: 'Show API key', 'aria-pressed': 'false' }, [icon('eye', 'w-4 h-4')]);
                reveal.addEventListener('click', function () {
                    revealed = !revealed;
                    keySlot.textContent = revealed ? increment.api_key : mask;
                    reveal.setAttribute('aria-pressed', revealed ? 'true' : 'false');
                    reveal.setAttribute('aria-label', revealed ? 'Hide API key' : 'Show API key');
                    reveal.title = revealed ? 'Hide API key' : 'Show API key';
                    reveal.textContent = '';
                    reveal.appendChild(icon(revealed ? 'eyeOff' : 'eye', 'w-4 h-4'));
                });
                const actions = keySlot.parentNode.querySelector('.version-key-actions');
                if (actions) actions.insertBefore(reveal, actions.firstChild);
            }
        }

        const slot = root.querySelector('[data-vm-snippets-slot]');
        if (!slot) return;
        function currentReleaseScript() {
            return typeof ctx.releaseScript === 'function' ? ctx.releaseScript() : ctx.releaseScript;
        }
        let snippets = ciSnippets(ctx.appId, currentReleaseScript());
        let active = snippets[0].id;
        const note = el('p', { class: 'vm-feature-sub' });
        const pre = el('pre');
        const tabs = el('div', { class: 'vm-tabs', role: 'tablist', 'aria-label': 'Integration' });
        const copyBtn = el('button', { type: 'button', class: 'vm-btn vm-btn-ghost vm-btn-sm' }, [icon('copy'), 'Copy']);
        function render() {
            snippets = ciSnippets(ctx.appId, currentReleaseScript());
            note.textContent = window.VMUrl && window.VMUrl.mode() === 'variable'
                ? 'Store the key as a secret named VERMICELLI_API_KEY and the address as a CI variable named VERMICELLI_URL. Snippets never contain the key itself.'
                : 'Store the key as a secret named VERMICELLI_API_KEY. The address is the Vermicelli URL from System settings → General. Snippets never contain the key itself.';
            const current = snippets.filter(function (snippet) { return snippet.id === active; })[0];
            pre.textContent = current.code;
            tabs.querySelectorAll('.vm-tab').forEach(function (tab) { tab.setAttribute('aria-selected', tab.dataset.id === active ? 'true' : 'false'); });
        }
        snippets.forEach(function (snippet) {
            const tab = el('button', { type: 'button', class: 'vm-tab', role: 'tab', 'data-id': snippet.id, text: snippet.label });
            tab.addEventListener('click', function () { active = snippet.id; render(); });
            tabs.appendChild(tab);
        });
        copyBtn.addEventListener('click', function () { copy(pre.textContent, 'Snippet'); });
        slot.textContent = '';
        slot.appendChild(el('p', { class: 'detail-label', text: 'Use in CI' }));
        slot.appendChild(note);
        slot.appendChild(el('div', { class: 'vm-snippet-tabs' }, [tabs]));
        if (window.VMUrl) slot.appendChild(window.VMUrl.toggle());
        document.addEventListener('vm:url-mode', function () { if (slot.isConnected) render(); });
        slot.appendChild(el('div', { class: 'vm-code' }, [el('div', { class: 'vm-code-head' }, [el('span', { text: 'POST /app/' + ctx.appId + '/update_version' }), copyBtn]), pre]));
        render();
    }

    /* ---------- Project release settings: notifications ---------- */

    function mountProjectReleaseSettings(container, projectId) {
        if (!container) return;
        container.textContent = '';
        container.appendChild(el('div', { class: 'vm-loading', role: 'status', 'aria-label': 'Loading release settings' }, [el('div', { class: 'vm-spinner' })]));
        request('/api/projects/' + projectId + '/release-settings').then(function (result) {
            container.textContent = '';
            if (!result.ok) {
                container.appendChild(el('p', { class: 'vm-feature-sub', text: result.data.error || 'Release settings are unavailable.' }));
                return;
            }
            renderProjectReleaseSettings(container, projectId, result.data);
        });
    }

    function renderProjectReleaseSettings(container, projectId, data) {
        const uid = 'vmrs' + projectId;
        const canManage = data.can_manage;
        container.textContent = '';

        const events = data.webhook_events || [];
        const notifyCard = el('section', { class: 'vm-release-setting', 'aria-labelledby': uid + 'n' }, [
            el('div', { class: 'vm-feature-head' }, [el('h3', { class: 'vm-setting-title', id: uid + 'n', text: 'Notifications' }), el('span', { class: data.webhook_url ? 'vm-badge vm-badge-success' : 'vm-badge', text: data.webhook_url ? 'On' : 'Off' })]),
            el('p', { class: 'vm-feature-sub', text: 'Post to a Slack, Teams or any JSON webhook when a version is released, a deployment turns unhealthy or a release needs attention. A message that does not arrive is sent again for about nine hours.' })
        ]);
        if (canManage) {
            const urlInput = el('input', { type: 'url', class: 'vm-input vm-input-sm', id: uid + 'url', placeholder: 'https://hooks.slack.com/services/…', autocomplete: 'off' });
            urlInput.value = data.webhook_url || '';
            const releaseBox = el('input', { type: 'checkbox', id: uid + 'er', checked: events.indexOf('release') >= 0 || !data.webhook_url });
            const healthBox = el('input', { type: 'checkbox', id: uid + 'eh', checked: events.indexOf('health') >= 0 || !data.webhook_url });
            const attentionBox = el('input', { type: 'checkbox', id: uid + 'ea', checked: events.indexOf('attention') >= 0 || !data.webhook_url });
            const error = el('p', { class: 'vm-error', role: 'alert', hidden: true });
            const test = data.webhook_url ? el('button', { type: 'button', class: 'vm-btn vm-btn-ghost vm-btn-sm', text: 'Send test' }) : null;
            const form = el('form', { class: 'vm-setting-form', novalidate: true }, [
                el('div', { class: 'vm-field vm-field-wide' }, [el('label', { class: 'vm-label', for: uid + 'url', text: 'Webhook URL' }), urlInput]),
                el('fieldset', { class: 'vm-field vm-field-wide vm-checks' }, [
                    el('legend', { class: 'vm-label', text: 'Send when' }),
                    el('label', { for: uid + 'er' }, [releaseBox, ' A version is released']),
                    el('label', { for: uid + 'eh' }, [healthBox, ' A deployment turns unhealthy']),
                    el('label', { for: uid + 'ea' }, [attentionBox, ' A release needs attention: it did not reach a deployment, or another version or commit runs there'])
                ]),
                error,
                el('div', { class: 'vm-setting-actions' }, [test, el('button', { type: 'submit', class: 'vm-btn vm-btn-primary vm-btn-sm', text: 'Save notifications' })])
            ]);
            form.addEventListener('submit', function (event) {
                event.preventDefault();
                const chosen = [];
                if (releaseBox.checked) chosen.push('release');
                if (healthBox.checked) chosen.push('health');
                if (attentionBox.checked) chosen.push('attention');
                submit({ webhook_url: urlInput.value.trim(), webhook_events: chosen }, urlInput.value.trim() ? 'Notifications saved.' : 'Notifications turned off.', error);
            });
            if (test) {
                test.addEventListener('click', function () {
                    test.disabled = true;
                    request('/api/projects/' + projectId + '/webhook-test', { method: 'POST' }).then(function (result) {
                        test.disabled = false;
                        if (result.ok) toast({ type: 'success', text: result.data.message });
                        else toast({ type: 'error', title: 'Test failed', text: result.data.error });
                        mountProjectReleaseSettings(container, projectId);
                    });
                });
            }
            notifyCard.appendChild(form);
            if (data.webhook_url) {
                notifyCard.appendChild(signingBlock());
                if ((data.webhook_deliveries || []).length) notifyCard.appendChild(deliveriesBlock(data.webhook_deliveries));
            }
        }

        // The signing secret is in the answer only right after it was created.
        function signingBlock() {
            const error = el('p', { class: 'vm-error', role: 'alert', hidden: true });
            const create = el('button', { type: 'button', class: 'vm-btn vm-btn-ghost vm-btn-sm', text: data.webhook_signed ? 'New secret' : 'Create secret' });
            create.addEventListener('click', function () {
                if (!data.webhook_signed) { submit({ webhook_signing: 'enable' }, 'Webhooks are signed now.', error); return; }
                VM.dialog({ title: 'Create a new secret?', text: 'Receivers that check the signature refuse messages until they have the new secret.', confirmButtonText: 'Create new secret', showCancelButton: true }).then(function (result) {
                    if (result && result.isConfirmed) submit({ webhook_signing: 'enable' }, 'New signing secret created.', error);
                });
            });
            const off = data.webhook_signed ? el('button', { type: 'button', class: 'vm-btn vm-btn-ghost vm-btn-sm', text: 'Stop signing' }) : null;
            if (off) off.addEventListener('click', function () { submit({ webhook_signing: 'disable' }, 'Webhooks are no longer signed.', error); });
            let shown = null;
            if (data.webhook_secret) {
                const field = el('input', { type: 'text', class: 'vm-input vm-input-sm', readonly: true, 'aria-label': 'Signing secret', 'data-i18n-skip': true });
                field.value = data.webhook_secret;
                const copyBtn = el('button', { type: 'button', class: 'vm-btn vm-btn-ghost vm-btn-sm' }, [icon('copy'), 'Copy']);
                copyBtn.addEventListener('click', function () { copy(data.webhook_secret, 'Secret'); });
                shown = el('div', {}, [el('div', { class: 'vm-status-link' }, [field, copyBtn]), el('p', { class: 'vm-feature-sub', text: 'Copy it now: it is not shown again.' })]);
            }
            return el('div', { class: 'vm-hook-block' }, [
                el('div', { class: 'vm-hook-head' }, [
                    el('h4', { class: 'vm-hook-title', text: 'Signature' }),
                    el('span', { class: data.webhook_signed ? 'vm-badge vm-badge-success' : 'vm-badge', text: data.webhook_signed ? 'On' : 'Off' }),
                    el('span', { class: 'vm-hook-actions' }, [off, create])
                ]),
                el('p', { class: 'vm-feature-sub', text: 'Lets your own receiver check that a message came from Vermicelli. Slack and Teams do not need it.' }),
                shown, error
            ]);
        }

        function deliveriesBlock(rows) {
            const EVENT = { release: 'Release', health: 'Health', attention: 'Needs attention', test: 'Test message' };
            const STATUS = { sent: ['Delivered', 'vm-badge vm-badge-success'], pending: ['Waiting', 'vm-badge vm-badge-warning'], failed: ['Failed', 'vm-badge vm-badge-danger'] };
            return el('div', { class: 'vm-hook-block' }, [
                el('h4', { class: 'vm-hook-title', text: 'Recent messages' }),
                el('ul', { class: 'vm-hook-log' }, rows.map(function (row) {
                    const again = row.status === 'sent' ? null : el('button', { type: 'button', class: 'vm-btn vm-btn-ghost vm-btn-sm', text: 'Send again' });
                    if (again) {
                        again.addEventListener('click', function () {
                            again.disabled = true;
                            request('/api/projects/' + projectId + '/webhook-deliveries/' + row.id + '/retry', { method: 'POST' }).then(function (result) {
                                if (!result.ok) {
                                    again.disabled = false;
                                    toast({ type: 'error', text: result.data.error || 'Could not send.' });
                                    return;
                                }
                                renderProjectReleaseSettings(container, projectId, result.data);
                            });
                        });
                    }
                    return el('li', { class: 'vm-hook-row' }, [
                        el('div', { class: 'vm-hook-main' }, [
                            el('span', { class: 'vm-hook-what' }, [el('span', { class: STATUS[row.status][1], text: STATUS[row.status][0] }), el('b', { text: EVENT[row.event] || row.event }), el('span', { class: 'vm-hook-time', text: row.created_at_display, 'data-i18n-skip': true })]),
                            row.error ? el('span', { class: 'vm-hook-error', text: row.error }) : null,
                            row.attempts > 1 ? el('span', { class: 'vm-hook-note', text: row.attempts + ' attempts' }) : null,
                            row.next_attempt_display ? el('span', { class: 'vm-hook-note', text: 'Next attempt: ' + row.next_attempt_display }) : null
                        ]),
                        again
                    ]);
                }))
            ]);
        }

        function submit(body, message, errorNode) {
            request('/api/projects/' + projectId + '/release-settings', { method: 'PUT', body: body }).then(function (result) {
                if (!result.ok) {
                    errorNode.textContent = result.data.error || 'Could not save.';
                    errorNode.hidden = false;
                    return;
                }
                toast({ type: 'success', text: message });
                renderProjectReleaseSettings(container, projectId, result.data);
            });
        }

        // Public status page: a secret, read-only link people can open without an account.
        const statusCard = el('section', { class: 'vm-release-setting', 'aria-labelledby': uid + 's' }, [
            el('div', { class: 'vm-feature-head' }, [el('h3', { class: 'vm-setting-title', id: uid + 's', text: 'Public status page' }), el('span', { class: data.status_page_enabled ? 'vm-badge vm-badge-success' : 'vm-badge', text: data.status_page_enabled ? 'On' : 'Off' })]),
            el('p', { class: 'vm-feature-sub', text: 'A read-only page with each application\'s environments, versions and 30-day uptime. Anyone with the link can open it; deployment URLs and release notes are not shown.' })
        ]);
        if (canManage) {
            const statusError = el('p', { class: 'vm-error', role: 'alert', hidden: true });
            const actions = el('div', { class: 'vm-setting-actions' });
            if (data.status_page_url) {
                const link = el('input', { type: 'text', class: 'vm-input vm-input-sm', readonly: true, 'aria-label': 'Status page link', 'data-i18n-skip': true });
                link.value = data.status_page_url;
                const copyLink = el('button', { type: 'button', class: 'vm-btn vm-btn-ghost vm-btn-sm' }, [icon('copy'), 'Copy']);
                copyLink.addEventListener('click', function () { copy(data.status_page_url, 'Link'); });
                const open = el('a', { class: 'vm-btn vm-btn-ghost vm-btn-sm', href: data.status_page_url, target: '_blank', rel: 'noopener noreferrer', text: 'Open' });
                statusCard.appendChild(el('div', { class: 'vm-status-link' }, [link, copyLink, open]));
                const regenerate = el('button', { type: 'button', class: 'vm-btn vm-btn-ghost vm-btn-sm', text: 'New link' });
                regenerate.addEventListener('click', function () {
                    VM.dialog({ title: 'Create a new link?', text: 'The current link stops working.', confirmButtonText: 'Create new link', showCancelButton: true }).then(function (result) {
                        if (result && result.isConfirmed) submit({ status_page: 'regenerate' }, 'New status link created.', statusError);
                    });
                });
                const turnOff = el('button', { type: 'button', class: 'vm-btn vm-btn-ghost vm-btn-sm', text: 'Turn off' });
                turnOff.addEventListener('click', function () { submit({ status_page: 'disable' }, 'Status page turned off.', statusError); });
                actions.appendChild(regenerate);
                actions.appendChild(turnOff);
            } else {
                const turnOn = el('button', { type: 'button', class: 'vm-btn vm-btn-primary vm-btn-sm', text: 'Turn on status page' });
                turnOn.addEventListener('click', function () { submit({ status_page: 'enable' }, 'Status page turned on.', statusError); });
                actions.appendChild(turnOn);
            }
            statusCard.appendChild(statusError);
            statusCard.appendChild(actions);
        }

        container.appendChild(el('div', { class: 'vm-release-settings' }, [notifyCard, statusCard]));
    }

    /* ---------- entry point for the application details page ---------- */

    function initDetails(root, ctx) {
        if (!root || !ctx) return;
        root.querySelectorAll('[data-vm-manual-version]').forEach(function (button) {
            button.addEventListener('click', function () { openManualVersionDialog(Object.assign({}, ctx, { latest: button.getAttribute('data-latest') || '' })); });
        });
        const timeline = root.querySelector('[data-vm-timeline]');
        if (timeline) mountTimeline(timeline, ctx);
        const activity = root.querySelector('[data-vm-activity]');
        if (activity) mountActivity(activity, ctx);
        const badge = root.querySelector('[data-vm-badge]');
        if (badge) mountBadge(badge, ctx);
    }

    window.VMAppFeatures = {
        initDetails: initDetails,
        mountKeySnippet: mountKeySnippet,
        mountProjectReleaseSettings: mountProjectReleaseSettings
    };
}(window, document));
