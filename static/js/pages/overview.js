(function () {
    'use strict';

    function el(tag, attrs, children) {
        var node = document.createElement(tag);
        Object.keys(attrs || {}).forEach(function (key) {
            var value = attrs[key];
            if (value === undefined || value === null || value === false) return;
            if (key === 'class') node.className = value;
            else if (key === 'text') node.textContent = value;
            else node.setAttribute(key, value);
        });
        (children || []).forEach(function (child) {
            if (child === null || child === undefined) return;
            node.appendChild(typeof child === 'string' ? document.createTextNode(child) : child);
        });
        return node;
    }

    function openApp(id) {
        if (typeof window.loadPage === 'function') window.loadPage('application_details', id);
        else window.location.href = '/application/' + id + '/details';
    }

    var appProjects = {};
    function appButton(className, id, name, options) {
        var project = appProjects[String(id)];
        var button = el('button', { type: 'button', class: className, 'data-open-app': String(id), title: 'Open ' + (project ? project + ' / ' : '') + name });
        button.appendChild(window.VM && VM.appLabel ? VM.appLabel(project, name, options) : document.createTextNode(name));
        button.addEventListener('click', function () { openApp(id); });
        return button;
    }

    // art: plate (nothing yet), nest (all good), bowl (nothing matches), broken (could not load).
    function empty(title, text, art) {
        return el('div', { class: 'vm-empty vm-art-' + (art || 'plate') }, [el('h3', { text: title }), el('p', { text: text })]);
    }

    function stat(label, valueNodes, delta, viz) {
        return el('div', { class: 'vm-stat' }, [
            el('div', { class: 'vm-stat-label', text: label }),
            el('div', { class: 'vm-stat-value' }, valueNodes),
            delta,
            viz ? el('div', { class: 'vm-stat-viz' }, [viz]) : null
        ]);
    }

    /* Data-heavy cards: a scrolling body in the card and a "View all" dialog with every row and a filter. */
    var viewAll = {};
    // A scrolling list fills its card down to the bottom (the row is as tall as its tallest card),
    // but never asks for more room than its own content up to 336 px.
    function fitScroll(node) {
        requestAnimationFrame(function () { node.style.minHeight = Math.min(336, node.scrollHeight) + 'px'; });
        return node;
    }

    // The expand button shows whenever the card has something to open.
    function setViewAll(key, count, builder) {
        var button = document.querySelector('[data-view-all="' + key + '"]');
        viewAll[key] = builder;
        if (!button) return;
        button.hidden = !count;
        button.title = 'View all · ' + count;
        button.setAttribute('aria-label', 'View all · ' + count);
    }

    function openViewAll(key, title) {
        var builder = viewAll[key];
        if (!builder || !window.VM || !VM.dialog) return;
        var list = el('div', { class: 'vm-ov-modal-list' }, [builder()]);
        var rows = list.querySelectorAll('[data-ov-row]');
        var count = el('span', { class: 'vm-ov-modal-count', text: rows.length + ' shown' });
        var filter = el('input', { type: 'search', class: 'vm-input', placeholder: ({ heatmap: 'Filter by application', promotion: 'Filter by application', feed: 'Filter by application or version' })[key] || 'Filter by application, environment or version', 'aria-label': 'Filter' });
        filter.addEventListener('input', function () {
            var query = filter.value.trim().toLowerCase();
            var shown = 0;
            rows.forEach(function (row) {
                var match = !query || row.textContent.toLowerCase().indexOf(query) !== -1;
                row.hidden = !match;
                if (match) shown += 1;
            });
            list.querySelectorAll('[data-ov-group]').forEach(function (group) {
                group.hidden = !group.querySelector('[data-ov-row]:not([hidden])');
            });
            count.textContent = shown + ' shown';
        });
        var content = el('div', {}, [el('div', { class: 'vm-ov-modal-tools' }, [filter, count]), list]);
        // Opening an application from the dialog closes it first.
        content.addEventListener('click', function (event) {
            if (!event.target.closest('[data-open-app]')) return;
            var dialogNode = content.closest('dialog');
            var close = dialogNode && dialogNode.querySelector('.vm-modal-head .vm-icon-btn');
            if (close) close.click();
        });
        VM.dialog({ title: title, content: content, wide: true, confirmButtonText: 'Close' });
    }

    function renderTotals(totals) {
        var line = document.getElementById('overviewTotals');
        if (!totals || !line) return;
        line.textContent = '';
        [['projects', 'project', 'projects'], ['applications', 'application', 'applications'], ['deployments', 'deployment', 'deployments'], ['releases', 'release recorded', 'releases recorded']].forEach(function (part, index) {
            var value = totals[part[0]] || 0;
            if (index) line.appendChild(el('span', { class: 'vm-overview-totals-sep', 'aria-hidden': 'true', text: '·' }));
            // One phrase per total ("12 projects") so translations can reorder it.
            line.appendChild(el('span', { text: value + ' ' + (value === 1 ? part[1] : part[2]) }));
        });
    }

    var ENV_ORDER = [['development', 'Dev'], ['testing', 'Test'], ['staging', 'Stage'], ['production', 'Prod']];

    function weekBars(daily) {
        var max = Math.max.apply(null, daily.concat([1]));
        var bars = el('div', { class: 'vm-kpi-week', role: 'img', 'aria-label': 'Releases per day, last 7 days: ' + daily.join(', ') });
        var days = el('div', { class: 'vm-kpi-days', 'aria-hidden': 'true' });
        var today = new Date();
        daily.forEach(function (count, index) {
            var date = new Date(today.getTime() - (6 - index) * 86400000);
            var bar = el('i', { class: count ? null : 'is-zero', title: date.toLocaleDateString(document.documentElement.lang || undefined, { weekday: 'short', day: 'numeric', month: 'short' }) + ': ' + count });
            bar.style.height = count ? Math.max(12, Math.round(count / max * 100)) + '%' : '3px';
            bars.appendChild(el('span', {}, [bar]));
            days.appendChild(el('span', { text: date.toLocaleDateString(document.documentElement.lang || undefined, { weekday: 'narrow' }) }));
        });
        return el('div', {}, [bars, days]);
    }

    function healthStack(stats) {
        var total = stats.deployments_total;
        var parts = [['is-ok', stats.deployments_healthy, 'Up', 'var(--ing-basil)'], ['is-down', stats.deployments_down, 'Down', 'var(--ing-tomato)'], ['is-unknown', stats.deployments_unknown || 0, 'Unknown', 'var(--ing-olive)']];
        var bar = el('div', { class: 'vm-kpi-stack', role: 'img', 'aria-label': parts.map(function (p) { return p[2] + ' ' + p[1]; }).join(', ') });
        parts.forEach(function (part) {
            if (!part[1]) return;
            var seg = el('i', { class: part[0] });
            seg.style.flex = part[1] + ' 1 0';
            bar.appendChild(seg);
        });
        var keys = el('div', { class: 'vm-kpi-keys', 'aria-hidden': 'true' });
        parts.forEach(function (part) {
            if (!part[1] && part[0] !== 'is-ok') return;
            keys.appendChild(el('span', {}, [el('i', { style: 'background:' + part[3] }), el('b', { text: String(part[1]) }), part[2]]));
        });
        return total ? el('div', {}, [bar, keys]) : null;
    }

    // Per environment type: how many checked deployments already run the latest release.
    function latestCounts(drift) {
        var counts = { all: { current: 0, behind: 0 } };
        ((drift && drift.rows) || []).forEach(function (row) {
            row.deployments.forEach(function (dep) {
                if (dep.state !== 'current' && dep.state !== 'behind') return;
                var c = counts[dep.type] || (counts[dep.type] = { current: 0, behind: 0 });
                c[dep.state] += 1;
                counts.all[dep.state] += 1;
            });
        });
        return counts;
    }

    function latestByEnv(counts) {
        var box = el('div', { class: 'vm-kpi-envs' });
        // Production first, as in the uptime rings next to it.
        ENV_ORDER.slice().reverse().forEach(function (env) {
            var c = counts[env[0]];
            if (!c) return;
            var total = c.current + c.behind;
            var fill = el('i', { class: c.current ? null : 'is-zero' });
            fill.style.width = (c.current ? Math.max(6, Math.round(c.current / total * 100)) : 0) + '%';
            box.appendChild(el('div', { class: 'vm-kpi-env env-' + env[0] + (c.behind ? '' : ' is-clear'), title: c.current + ' of ' + total + ' on the latest version, ' + c.behind + ' behind' }, [
                el('span', { class: 'vm-env env-' + env[0], text: env[1] }),
                el('span', { class: 'vm-kpi-track' }, [fill]),
                el('span', { text: c.current + '/' + total })
            ]));
        });
        return box.childNodes.length ? box : null;
    }

    // Dot strip: one dot per application on a time axis, coloured by how it compares with the
    // median; close dots stack instead of covering each other. Used by the KPI and Pipeline cards.
    function promoStrip(rows, mini) {
        var hours = rows.map(function (row) { return row.average_hours; });
        var max = Math.max.apply(null, hours.concat([0.1]));
        var scale = promoScale(max);
        var mid = median(hours);
        var levels = 3;
        var strip = el('div', { class: 'vm-promo-strip' + (mini ? ' vm-promo-strip-mini' : ''), role: 'img',
            'aria-label': (mini ? 'Spread across applications' : 'Spread of staging to production times') });
        strip.appendChild(el('span', { class: 'vm-promo-axis' }));
        var last = [];
        rows.slice().sort(function (a, b) { return a.average_hours - b.average_hours; }).forEach(function (row) {
            var left = scale(row.average_hours);
            var level = 0;
            while (level < levels - 1 && last[level] !== undefined && left - last[level] < (mini ? 6 : 2.5)) level += 1;
            last[level] = left;
            var tone = promoBucket(row.average_hours)[2];
            var dot = el('span', { class: 'vm-promo-dot is-' + tone, title: row.application_name + ' · ' + hoursLabel(row.average_hours) });
            dot.style.left = left + '%';
            dot.style.setProperty('--lvl', level);
            strip.appendChild(dot);
        });
        var mark = el('span', { class: 'vm-promo-median', title: 'Median ' + hoursLabel(mid) });
        mark.style.left = scale(mid) + '%';
        if (!mini) mark.appendChild(el('b', { text: 'Median ' + hoursLabel(mid) }));
        strip.appendChild(mark);
        if (mini) return strip;
        strip.appendChild(el('div', { class: 'vm-promo-ticks', 'aria-hidden': 'true' }, [el('span', { text: '0' }), el('span', { text: hoursLabel(max / 4) }), el('span', { text: hoursLabel(max) })]));
        var legend = el('div', { class: 'vm-promo-legend', 'aria-hidden': 'true' }, PROMO_BUCKETS.map(function (bucket) {
            return el('span', {}, [el('i', { class: 'vm-promo-dot is-' + bucket[2] }), bucket[1]]);
        }));
        return el('div', { class: 'vm-promo-wrap' }, [strip, legend]);
    }

    // KPI card: how many applications fall into each time bucket, as one stacked bar with counts.
    var PROMO_BUCKETS = [[4, 'Under 4 h', 'fast'], [24, '4–24 h', 'normal'], [72, '1–3 d', 'slow'], [Infinity, 'Over 3 d', 'very-slow']];
    function promoBucket(hours) { return PROMO_BUCKETS.filter(function (bucket) { return hours < bucket[0]; })[0]; }
    function promotionMini(rows) {
        if (!rows.length) return null;
        return el('div', { class: 'vm-promo-mini' }, [promoTimer(rows)]);
    }

    // Kitchen timer: the four buckets are equal quarters of a half dial drawn as pasta strands,
    // each application is a dot on the rim and the needle points at the median.
    var TIMER_ZONE_COLOR = { fast: 'var(--ing-basil)', normal: 'var(--ing-egg)', slow: 'var(--ing-crust)', 'very-slow': 'var(--ing-tomato)' };
    function promoTimer(rows) {
        var NS = 'http://www.w3.org/2000/svg';
        var cx = 100, cy = 98, R = 70, edges = [0, 4, 24, 72, 168];
        function angle(hours) {
            var h = Math.max(0, Math.min(hours, 167.9));
            var i = 0;
            while (i < 3 && h >= edges[i + 1]) i += 1;
            return Math.PI + (i + (h - edges[i]) / (edges[i + 1] - edges[i])) * Math.PI / 4;
        }
        function at(a, r) { return [cx + r * Math.cos(a), cy + r * Math.sin(a)]; }
        function arc(a0, a1, r) {
            var p0 = at(a0, r), p1 = at(a1, r);
            return 'M' + p0[0].toFixed(2) + ' ' + p0[1].toFixed(2) + ' A' + r + ' ' + r + ' 0 0 1 ' + p1[0].toFixed(2) + ' ' + p1[1].toFixed(2);
        }
        function node(tag, attrs) {
            var n = document.createElementNS(NS, tag);
            Object.keys(attrs).forEach(function (key) { n.setAttribute(key, attrs[key]); });
            return n;
        }
        var svg = node('svg', { viewBox: '0 -6 200 112', class: 'vm-promo-timer', role: 'img',
            'aria-label': 'Median ' + hoursLabel(median(rows.map(function (row) { return row.average_hours; }))) + ' on a dial from under 4 hours to over 3 days' });
        PROMO_BUCKETS.forEach(function (bucket, i) {
            var gap = 0.035, a0 = Math.PI + i * Math.PI / 4 + gap, a1 = Math.PI + (i + 1) * Math.PI / 4 - gap;
            var d = arc(a0, a1, R), color = TIMER_ZONE_COLOR[bucket[2]];
            svg.appendChild(node('path', { d: d, class: 'vm-timer-zone', style: 'stroke:' + color }));
            svg.appendChild(node('path', { d: d, class: 'vm-timer-zone-fill', style: 'stroke:color-mix(in srgb, ' + color + ' 38%, var(--surface))' }));
            svg.appendChild(node('path', { d: d, class: 'vm-timer-zone-core' }));
        });
        [[4, '4 h'], [24, '1 d'], [72, '3 d']].forEach(function (tick) {
            var a = angle(tick[0]), p0 = at(a, R - 9), p1 = at(a, R - 14), t = at(a, R - 23);
            svg.appendChild(node('path', { d: 'M' + p0[0].toFixed(2) + ' ' + p0[1].toFixed(2) + ' L' + p1[0].toFixed(2) + ' ' + p1[1].toFixed(2), class: 'vm-timer-tick' }));
            var label = node('text', { x: t[0].toFixed(1), y: (t[1] + 3).toFixed(1), class: 'vm-timer-label' });
            label.textContent = window.VMi18n ? window.VMi18n.t(tick[1]) : tick[1];
            svg.appendChild(label);
        });
        // Dots sit in tidy rows along the rim of their own quarter, in order of time.
        PROMO_BUCKETS.forEach(function (bucket, zone) {
            var lower = zone ? PROMO_BUCKETS[zone - 1][0] : 0;
            var inZone = rows.filter(function (row) { return row.average_hours >= lower && row.average_hours < bucket[0]; })
                .sort(function (a, b) { return a.average_hours - b.average_hours; });
            if (!inZone.length) return;
            var a0 = Math.PI + zone * Math.PI / 4 + 0.09, a1 = Math.PI + (zone + 1) * Math.PI / 4 - 0.09;
            var perRow = Math.max(1, Math.floor((a1 - a0) * (R + 12) / 7.6) + 1);
            inZone.forEach(function (row, i) {
                var level = Math.floor(i / perRow), inRow = Math.min(perRow, inZone.length - level * perRow), k = i % perRow;
                var a = inRow === 1 ? (a0 + a1) / 2 : a0 + (a1 - a0) * (k + (perRow - inRow) / 2) / (perRow - 1);
                var p = at(a, R + 12 + level * 7.4);
                var dot = node('circle', { cx: p[0].toFixed(2), cy: p[1].toFixed(2), r: 3.2, class: 'vm-timer-dot', style: 'fill:' + TIMER_ZONE_COLOR[bucket[2]] });
                var title = node('title', {});
                title.textContent = row.application_name + ' · ' + hoursLabel(row.average_hours);
                dot.appendChild(title);
                svg.appendChild(dot);
            });
        });
        var mid = median(rows.map(function (row) { return row.average_hours; }));
        var tip = at(angle(mid), R - 36);
        svg.appendChild(node('path', { d: 'M' + cx + ' ' + cy + ' L' + tip[0].toFixed(2) + ' ' + tip[1].toFixed(2), class: 'vm-timer-needle' }));
        svg.appendChild(node('circle', { cx: cx, cy: cy, r: 5.5, class: 'vm-timer-hub' }));
        svg.appendChild(node('circle', { cx: cx, cy: cy, r: 2, class: 'vm-timer-hub-core' }));
        return svg;
    }

    // A KPI card that opens the card holding its details, when that card is shown.
    function jumpable(card, target, label) {
        var node = document.getElementById(target);
        if (!node || node.hidden) return card;
        card.classList.add('is-link');
        card.setAttribute('role', 'link');
        card.setAttribute('tabindex', '0');
        card.setAttribute('aria-label', label);
        function go() {
            if (target === 'overviewPipelineCard') {
                try { localStorage.setItem(DRIFT_KEY, 'drifting'); } catch (error) { /* private mode */ }
                if (driftData) renderDrift();
            }
            node.scrollIntoView({ behavior: 'smooth', block: 'start' });
            node.classList.remove('is-flash');
            void node.offsetWidth;
            node.classList.add('is-flash');
        }
        card.addEventListener('click', go);
        card.addEventListener('keydown', function (event) { if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); go(); } });
        return card;
    }

    function renderStats(stats, drift, promotion, uptime) {
        var container = document.getElementById('overviewStats');
        container.textContent = '';

        container.appendChild(jumpable(stat('Deployments up',
            stats.deployments_total ? [String(stats.deployments_healthy), el('small', { text: ' / ' + stats.deployments_total })] : ['—'],
            el('div', { class: 'vm-stat-delta' + (stats.deployments_down ? ' down' : ''), text: stats.deployments_total ? (stats.deployments_down ? stats.deployments_down + ' down' : 'None down') : 'No deployments configured' }),
            healthStack(stats)), 'overviewAttentionCard', 'Deployments up: open Needs attention'));

        var percent = uptime && uptime.percent !== null && uptime.percent !== undefined ? uptime.percent : null;
        container.appendChild(stat('Uptime, 30 days',
            percent === null ? ['—'] : [String(Math.round(percent * 100) / 100), el('small', { text: '%' })],
            el('div', { class: 'vm-stat-delta' + (percent !== null && percent < 99 ? ' down' : ''), text: percent === null ? 'No health checks yet' : uptime.checks.toLocaleString('en-US') + ' checks' + (percent < 99 ? ' · below 99%' : '') }),
            uptime && uptime.checks ? VM.uptimeRings(uptime.environments) : null));

        var latest = latestCounts(drift);
        var checked = latest.all.current + latest.all.behind;
        container.appendChild(jumpable(stat('On latest version',
            checked ? [String(latest.all.current), el('small', { text: ' / ' + checked })] : ['—'],
            el('div', { class: 'vm-stat-delta' + (latest.all.behind ? ' warn' : ''), text: !checked ? 'No checked environments yet' : latest.all.behind ? latest.all.behind + ' behind latest' : 'All checked environments current' }),
            latestByEnv(latest)), 'overviewPipelineCard', 'On latest version: open Pipeline'));

        var rows = (promotion && promotion.rows) || [];
        container.appendChild(jumpable(stat('Time to production',
            rows.length ? [hoursLabel(median(rows.map(function (row) { return row.average_hours; })))] : ['—'],
            el('div', { class: 'vm-stat-delta', text: rows.length ? 'Median across ' + rows.length + (rows.length === 1 ? ' application' : ' applications') : 'Needs staging and production deployments' }),
            promotionMini(rows)), 'overviewLeadCard', 'Time to production: open details'));
    }

    var SEGMENT_LABEL = { major: 'Major', minor: 'Minor', patch: 'Patch', build: 'Build', prerelease: 'Pre-release', initial: 'First release' };
    var SEGMENT_CLASS = { major: 'vm-badge vm-seg-major', minor: 'vm-badge vm-seg-minor', patch: 'vm-badge vm-seg-patch', initial: 'vm-badge vm-badge-outline' };

    var releasePop = null;
    function showReleasePop(release, row) {
        if (!releasePop) {
            releasePop = el('div', { class: 'vm-rel-pop', role: 'tooltip', hidden: true });
            document.body.appendChild(releasePop);
        }
        releasePop.textContent = '';
        var facts = el('dl');
        function fact(term, value) { if (value) { facts.appendChild(el('dt', { text: term })); facts.appendChild(el('dd', {}, [value])); } }
        fact('Released', release.when_full || release.when);
        fact('By', release.actor ? el('span', { class: 'vm-person-link', 'data-person-name': release.actor, role: 'button', tabindex: '0', 'data-i18n-skip': '', text: release.actor }) : 'Unknown');
        fact('Commit', release.commit_short ? el('code', { text: release.commit_short }) : null);
        releasePop.appendChild(facts);
        releasePop.appendChild(el('p', { class: 'vm-rel-notes', text: release.notes || 'No release notes.' }));
        releasePop.hidden = false;
        var rect = row.getBoundingClientRect();
        var popRect = releasePop.getBoundingClientRect();
        var top = rect.bottom + 6;
        if (top + popRect.height > window.innerHeight - 8) top = Math.max(8, rect.top - popRect.height - 6);
        releasePop.style.top = top + 'px';
        releasePop.style.left = Math.max(8, Math.min(rect.left + 24, window.innerWidth - popRect.width - 8)) + 'px';
    }
    function hideReleasePop() { if (releasePop) releasePop.hidden = true; }

    function releaseTable(releases) {
        var body = el('tbody');
        releases.forEach(function (release) {
            var change = window.VM && VM.versionChange
                ? el('span', { class: 'vm-rel-change' }, [VM.versionChange(release.previous, release.version)])
                : el('span', { class: 'vm-rel-change' }, release.previous
                    ? [el('s', { text: release.previous }), el('span', { 'aria-hidden': 'true', text: '→' }), el('span', { class: 'sr-only', text: ' to ' }), el('b', { text: release.version })]
                    : [el('b', { text: release.version })]);
            var segment = release.segment ? el('span', { class: SEGMENT_CLASS[release.segment] || 'vm-badge', text: SEGMENT_LABEL[release.segment] || release.segment }) : null;
            var commit = release.commit_url
                ? el('a', { class: 'vm-commit', href: release.commit_url, target: '_blank', rel: 'noopener noreferrer', title: 'Commit ' + release.commit_short, text: release.commit_short })
                : null;
            var row = el('tr', { 'data-ov-row': '1' }, [
                el('td', { class: 'c-app' }, [appButton('vm-release-app', release.application_id, release.application_name, { stack: true }),
                    el('span', { class: 'sr-only' }, [release.actor ? ' by ' + release.actor + ' ' : '', commit])]),
                el('td', { class: 'c-change' }, [change]),
                el('td', { class: 'c-bump' }, [segment]),
                el('td', { class: 'c-when' }, [el('time', { title: release.when_full, text: release.when })])
            ]);
            row.addEventListener('mouseenter', function () { showReleasePop(release, row); });
            row.addEventListener('mouseleave', hideReleasePop);
            row.addEventListener('focusin', function () { showReleasePop(release, row); });
            row.addEventListener('focusout', hideReleasePop);
            body.appendChild(row);
        });
        return el('table', { class: 'vm-rel' }, [
            el('thead', {}, [el('tr', {}, [
                el('th', { class: 'c-app', scope: 'col', text: 'Application' }),
                el('th', { class: 'c-change', scope: 'col', text: 'Version' }),
                el('th', { class: 'c-bump', scope: 'col', text: 'Bump' }),
                el('th', { class: 'c-when', scope: 'col', text: 'When' })
            ])]),
            body
        ]);
    }

    var STATE_TEXT = { current: 'Current', behind: 'Behind', down: 'Down', unknown: 'No version', unchecked: 'Not checked' };
    var DRIFT_KEY = 'vermicelli:overview-drift';
    var driftData = null;
    var promotionData = null;

    function driftMode() {
        try { return localStorage.getItem(DRIFT_KEY) === 'all' ? 'all' : 'drifting'; } catch (error) { return 'drifting'; }
    }

    function shipsButton(row, dep) {
        if (dep.state !== 'behind' || !dep.version || !row) return null;
        return el('button', Object.assign({ type: 'button', class: 'vm-dep-ships', title: 'Releases between ' + dep.version + ' and ' + (row.latest || 'latest'), text: 'What ships' },
            VM.shipsAttrs(row.application_id, row.application_name, dep.version, row.latest)));
    }

    // Pipeline as a branching strand. Environments are columns in promotion order; several
    // deployments of one environment are branches of the strand. Between two columns the strand
    // gathers on a short spine and forks again. The line into a deployment is solid when it runs
    // the latest release, dashed when it is behind (with how many releases it is behind), torn
    // and tomato-red when it is down, dotted when nothing is known.
    function pipeStrand(row) {
        // Every environment of the promotion path gets a column, so the columns line up from row to
        // row; one the application is not deployed to is a hollow, dotted stop.
        var byType = {};
        var extra = [];
        row.deployments.forEach(function (dep) {
            if (!byType[dep.type]) {
                byType[dep.type] = { type: dep.type, label: dep.type_label, items: [] };
                if (STAGE_ORDER.indexOf(dep.type) < 0) extra.push(byType[dep.type]);
            }
            byType[dep.type].items.push(dep);
        });
        var groups = STAGE_ORDER.map(function (type) {
            return byType[type] || { type: type, label: STAGE_LABEL[type], items: [{ type: type, type_label: STAGE_LABEL[type], state: 'none', missing: true }] };
        }).concat(extra);
        var n = groups.length;
        // Branches in the last column carry their labels on the right, so they can sit close together;
        // a fork in a middle column keeps labels above and below the knot and needs more room.
        var middleFork = groups.some(function (g, i) { return i < n - 1 && g.items.length > 1; });
        var rowH = middleFork ? 56 : 40;
        var most = Math.max.apply(null, groups.map(function (g) { return g.items.length; }));
        // Columns are not labelled in every row: the knot's colour is the environment (see the legend).
        var top = 8;
        var height = top + most * rowH + (n > 1 && groups[n - 1].items.length === most && !middleFork ? 0 : 14);
        var mid = top + (most * rowH) / 2;
        function colX(i) { return n === 1 ? 10 : 8 + i * (62 / (n - 1)); }
        function stopY(g, j) { return mid + (j - (g.items.length - 1) / 2) * rowH; }

        var box = el('div', { class: 'vm-flow vm-pipe-deps', role: 'group', 'aria-label': row.application_name + ' deployments' });
        box.style.height = height + 'px';
        var ns = 'http://www.w3.org/2000/svg';
        // x runs 0..100 (percent of the width), y is in pixels; strokes keep their width.
        var svg = document.createElementNS(ns, 'svg');
        svg.setAttribute('class', 'vm-flow-lines');
        svg.setAttribute('aria-hidden', 'true');
        svg.setAttribute('viewBox', '0 0 100 ' + height);
        svg.setAttribute('preserveAspectRatio', 'none');
        var paths = [];
        // One path per connection: out of the previous knot, round the corner onto the spine,
        // round again into the next knot. The colour is the destination's state, unbroken.
        function link(x0, y0, x1, y1, state) {
            var spine = (x0 + x1) / 2;
            var d = 'M' + x0 + ' ' + y0;
            if (Math.abs(y1 - y0) < 1) {
                d += ' H' + x1;
            } else {
                var dir = y1 > y0 ? 1 : -1;
                var r = Math.min(12, Math.abs(y1 - y0) / 2);
                var rx = Math.min(3.2, (x1 - x0) / 4);
                d += ' H' + (spine - rx) + ' Q' + spine + ' ' + y0 + ' ' + spine + ' ' + (y0 + dir * r) +
                    ' V' + (y1 - dir * r) + ' Q' + spine + ' ' + y1 + ' ' + (spine + rx) + ' ' + y1 + ' H' + x1;
            }
            paths.push({ d: d, state: state });
        }
        groups.forEach(function (g, i) {
            if (i === 0) return;
            var prev = groups[i - 1];
            prev.items.forEach(function (from, j) {
                g.items.forEach(function (to, k) { link(colX(i - 1), stopY(prev, j), colX(i), stopY(g, k), (from.missing || to.missing) ? 'none' : to.state); });
            });
        });
        // Healthy lines last, so a shared trunk shows the strand that is still running.
        var order = { none: -1, down: 0, unknown: 1, unchecked: 1, behind: 2, current: 3 };
        paths.sort(function (a, b) { return order[a.state] - order[b.state]; }).forEach(function (item) {
            var path = document.createElementNS(ns, 'path');
            path.setAttribute('d', item.d);
            path.setAttribute('class', 'vm-flow-line is-' + item.state);
            path.setAttribute('vector-effect', 'non-scaling-stroke');
            svg.appendChild(path);
        });
        box.appendChild(svg);

        groups.forEach(function (g, i) {
            g.items.forEach(function (dep, j) {
                var y = stopY(g, j);
                if (dep.missing) {
                    var gap = el('div', { class: 'vm-flow-stop is-none ' + envClass(g.type) + (i === n - 1 ? ' is-end' : ''), title: dep.type_label + ' · not deployed' }, [
                        el('span', { class: 'vm-flow-version', text: '—' }),
                        el('i', { class: 'vm-flow-knot', 'aria-hidden': 'true' }),
                        el('span', { class: 'sr-only', text: dep.type_label + ' (not deployed)' })
                    ]);
                    gap.style.left = colX(i) + '%';
                    gap.style.top = y + 'px';
                    box.appendChild(gap);
                    return;
                }
                var showName = g.items.length > 1 || (dep.name && dep.name.toLowerCase() !== dep.type_label.toLowerCase());
                var title = (dep.name || dep.type_label) + ' · ' + STATE_TEXT[dep.state] + (dep.version ? ' · reports ' + dep.version : '') +
                    (dep.behind_by ? ' · ' + dep.behind_by + (dep.behind_by === 1 ? ' release behind' : ' releases behind') : '') + ' · ' + dep.checked;
                var stop = el('div', { class: 'vm-flow-stop is-' + dep.state + ' ' + envClass(g.type) + (i === n - 1 && n > 1 ? ' is-end' : ''), title: title }, [
                    el('span', { class: 'vm-flow-version', text: dep.version || (dep.state === 'down' ? 'down' : '—') }),
                    el('i', { class: 'vm-flow-knot', 'aria-hidden': 'true' }),
                    showName ? el('span', { class: 'vm-flow-name', text: dep.name || dep.type_label }) : null,
                    el('span', { class: 'sr-only', text: dep.type_label + ' (' + STATE_TEXT[dep.state] + ')' })
                ]);
                stop.style.left = colX(i) + '%';
                stop.style.top = y + 'px';
                box.appendChild(stop);
                // Releases this deployment is behind, on the line leading into it; opens "What ships".
                if (dep.state === 'behind' && dep.behind_by && i > 0) {
                    var badge = el('button', Object.assign({ type: 'button', class: 'vm-flow-behind', title: 'Releases between ' + dep.version + ' and ' + (row.latest || 'latest'), text: '−' + dep.behind_by },
                        VM.shipsAttrs(row.application_id, row.application_name, dep.version, row.latest)));
                    badge.style.left = ((colX(i - 1) + colX(i)) / 2 + colX(i)) / 2 + 2 + '%';
                    badge.style.top = y + 'px';
                    box.appendChild(badge);
                } else if (dep.state === 'behind' && dep.behind_by) {
                    var lone = shipsButton(row, dep);
                    if (lone) { lone.textContent = '−' + dep.behind_by; lone.className = 'vm-flow-behind is-first'; lone.style.left = colX(i) + '%'; lone.style.top = (y + 30) + 'px'; box.appendChild(lone); }
                }
            });
        });
        return box;
    }

    function renderDrift(data) {
        if (data) { driftData = data; }
        data = driftData;
        var container = document.getElementById('overviewDrift');
        var mode = driftMode();
        document.querySelectorAll('#driftFilter [data-drift]').forEach(function (button) {
            button.setAttribute('aria-pressed', button.getAttribute('data-drift') === mode ? 'true' : 'false');
            if (button.getAttribute('data-drift') === 'drifting') button.textContent = data.drifting ? 'Drifting · ' + data.drifting : 'Drifting';
        });
        container.textContent = '';
        setViewAll('drift', 0, null);
        if (!data.rows.length) {
            container.appendChild(empty('No deployments to compare', 'Add a deployment URL on an application to see which version each environment runs.'));
            return;
        }
        var rows = mode === 'all' ? data.rows : data.rows.filter(function (row) { return row.worst === 'down' || row.worst === 'behind'; });
        if (!rows.length) {
            container.appendChild(empty('No drift', 'Every checked deployment runs the latest release.', 'none'));
            return;
        }
        container.appendChild(fitScroll(el('div', { class: 'vm-ov-scroll vm-pipe-scroll', tabindex: '0', 'aria-label': 'Pipeline' }, [driftList(rows)])));
        setViewAll('drift', rows.length, function () { return el('div', { class: 'vm-pipe-modal' }, [driftLegend(), driftList(rows)]); });
        container.appendChild(el('div', { class: 'vm-ov-foot' }, [driftLegend()]));
    }

    // Pipeline shows Stage -> Prod for every row. It does not follow the pair picked in the Time to
    // production card: that choice belongs to that card only.
    var PIPE_PAIR = 'staging>production';
    function promotionByApp() {
        var map = {};
        var data = promotionPairs[PIPE_PAIR] || promotionData || {};
        (data.rows || []).forEach(function (row) { map[row.application_id] = row; });
        return map;
    }

    // Time between two environments: the pair is chosen in the card head and kept in this browser.
    var LEAD_PAIR_KEY = 'vermicelli:overview-lead-pair';
    var STAGE_SHORT = { development: 'Dev', testing: 'Test', staging: 'Stage', production: 'Prod' };
    var STAGE_ORDER = ['development', 'testing', 'staging', 'production'];
    var STAGE_LABEL = { development: 'Development', testing: 'Testing', staging: 'Staging', production: 'Production' };
    var promotionPairs = {};
    function leadPair() {
        try { return localStorage.getItem(LEAD_PAIR_KEY) || 'staging>production'; } catch (error) { return 'staging>production'; }
    }
    function pairLabel(key) {
        var parts = key.split('>');
        return (STAGE_SHORT[parts[0]] || parts[0]) + ' → ' + (STAGE_SHORT[parts[1]] || parts[1]);
    }
    function leadData() {
        var key = leadPair();
        if (promotionPairs[key]) return promotionPairs[key];
        if (key === 'staging>production') return promotionData;
        return { rows: [] };
    }
    // The pair is picked on a discrete range slider (VM.rangeSlider): Dev · Test · Stage · Prod,
    // with the two thumbs on the source and target environments.
    var leadSlider = null;
    function leadPairSlider() {
        var host = document.getElementById('leadPair');
        if (!host || !window.VM || !VM.rangeSlider) return;
        var parts = leadPair().split('>');
        // The card can be rendered again (page switches); build the slider for each new host.
        if (!leadSlider || host._vmRangeSlider !== leadSlider) {
            leadSlider = VM.rangeSlider(host, {
                stops: STAGE_ORDER.map(function (stage) { return { value: stage, label: STAGE_SHORT[stage], title: STAGE_LABEL[stage] }; }),
                from: parts[0], to: parts[1], label: 'Environments', fromLabel: 'From environment', toLabel: 'To environment',
                onChange: function (from, to) {
                    try { localStorage.setItem(LEAD_PAIR_KEY, from + '>' + to); } catch (error) { /* private mode */ }
                    renderLead({ keepHeight: true });
                }
            });
            host.hidden = false;
        } else {
            leadSlider.set(parts[0], parts[1]);
        }
    }

    // Median time across applications for the chosen pair, with the fastest and slowest named.
    function promotionSummary(data) {
        var rows = (data && data.rows) || [];
        if (!rows.length) return null;
        var hours = rows.map(function (row) { return row.average_hours; });
        var mid = median(hours);
        var fastest = rows[rows.length - 1];
        var slowest = rows[0];
        var strip = promoStrip(rows, false);
        return el('div', { class: 'vm-pipe-summary' }, [
            el('p', { class: 'vm-promo-big' }, [hoursLabel(mid), el('small', { text: 'Median ' + pairLabel(leadPair()) + ' · ' + rows.length + (rows.length === 1 ? ' application' : ' applications') })]),
            rows.length > 1 ? el('p', { class: 'vm-promo-range' }, ['Fastest ', el('b', { text: fastest.application_name }), ' · ' + hoursLabel(fastest.average_hours), el('br'), 'Slowest ', el('b', { text: slowest.application_name }), ' · ' + hoursLabel(slowest.average_hours)]) : null,
            strip
        ]);
    }

    // Time to production card: median, fastest and slowest, the dot strip, and every application
    // with its time in "View all".
    // keepHeight (a new pair on the slider): the card keeps at least its current height, so
    // switching between a long list and an empty one does not make the page jump.
    function renderLead(options) {
        var container = document.getElementById('overviewLead');
        if (!container) return;
        container.style.minHeight = options && options.keepHeight ? container.offsetHeight + 'px' : '';
        container.textContent = '';
        leadPairSlider();
        var data = leadData();
        var rows = (data && data.rows) || [];
        setViewAll('promotion', rows.length, rows.length ? function () { return leadList(rows); } : null);
        if (!rows.length) {
            container.appendChild(empty('No times yet', 'A version needs to reach both environments while they are checked.', 'plate'));
            return;
        }
        container.appendChild(promotionSummary(data));
        container.appendChild(el('p', { class: 'vm-attn-group-head', text: 'Slowest first' }));
        container.appendChild(el('div', { class: 'vm-ov-scroll vm-lead-scroll', tabindex: '0', 'aria-label': 'Time to production' }, [leadList(rows)]));
    }

    function leadList(rows) {
        var list = el('ul', { class: 'vm-lead-list' });
        rows.slice().sort(function (a, b) { return b.average_hours - a.average_hours; }).forEach(function (row) {
            list.appendChild(el('li', { class: 'vm-lead-row', 'data-ov-row': '1' }, [
                appButton('vm-release-app', row.application_id, row.application_name),
                el('span', { class: 'vm-lead-samples', text: row.samples + (row.samples === 1 ? ' version' : ' versions') }),
                el('b', { class: 'vm-time-pill is-' + promoBucket(row.average_hours)[2], text: hoursLabel(row.average_hours) })
            ]));
        });
        return list;
    }

    function envClass(type) { return 'env-' + (STAGE_LABEL[type] ? type : 'other'); }

    // Two lines: which colour is which environment, then what the shape of a circle says.
    // The samples are the same circles as in the diagram (.vm-flow-knot), not legend squares.
    function driftLegend() {
        function knot(state, type) {
            return el('span', { class: 'vm-flow-stop vm-flow-key is-' + state + ' ' + envClass(type || 'other') }, [el('i', { class: 'vm-flow-knot' })]);
        }
        function item(nodes, title) { return el('span', { class: 'vm-flow-legend-item', title: title || null }, nodes); }
        return el('div', { class: 'vm-flow-legend', role: 'note', 'aria-label': 'Legend' }, [
            el('span', { class: 'vm-flow-legend-label', text: 'Environment' }),
            el('div', { class: 'vm-flow-legend-items' }, STAGE_ORDER.map(function (type) {
                return item([knot('current', type), STAGE_LABEL[type]]);
            })),
            el('span', { class: 'vm-flow-legend-label', text: 'State' }),
            el('div', { class: 'vm-flow-legend-items' }, [
                item([knot('current'), 'Runs the latest release']),
                item([knot('behind'), 'Behind'], 'Runs an older release; the line into it is dashed'),
                item([el('b', { class: 'vm-flow-behind-key', text: '−3' }), 'Releases behind (click it to see them)']),
                item([knot('down'), 'Down']),
                item([knot('unknown'), 'No version reported yet']),
                item([knot('none'), 'Not deployed'])
            ])
        ]);
    }

    function driftList(rows) {
        var promo = promotionByApp();
        var pair = pairLabel(PIPE_PAIR);
        var list = el('ul', { class: 'vm-drift vm-pipe' });
        rows.forEach(function (row) {
            var chips = pipeStrand(row);
            var timing = promo[row.application_id];
            var time = timing
                ? el('div', { class: 'vm-pipe-time', title: pair + ', average of ' + timing.samples + (timing.samples === 1 ? ' version' : ' versions') }, [
                    el('span', { class: 'vm-pipe-time-label', text: pair }),
                    el('b', { class: 'vm-time-pill is-' + promoBucket(timing.average_hours)[2], text: hoursLabel(timing.average_hours) })
                ])
                : el('div', { class: 'vm-pipe-time is-none' }, [el('span', { class: 'vm-pipe-time-label', text: pair }), el('b', { text: '—' })]);
            list.appendChild(el('li', { class: 'vm-drift-row vm-pipe-row vm-drift-' + row.worst, 'data-ov-row': '1' }, [
                el('div', { class: 'vm-pipe-app' }, [
                    appButton('vm-release-app', row.application_id, row.application_name, { stack: true }),
                    el('span', { class: 'vm-drift-latest' }, ['Latest ', el('span', { class: 'vm-version', text: row.latest || '—' }), ' · ', el('span', { class: 'vm-drift-count', text: row.current + ' / ' + row.total + ' current' })])
                ]),
                chips,
                time
            ]));
        });
        return list;
    }

    var HEALTH_TEXT = { healthy: 'Health OK', down: 'Health failing', unknown: 'Health unknown', none: 'No deployments' };
    var PROJECT_KEY = 'vermicelli:overview-project';

    function starButton(item) {
        var button = el('button', {
            type: 'button', class: 'vm-star',
            'aria-pressed': item.favorite ? 'true' : 'false',
            'aria-label': (item.favorite ? 'Remove from starred: ' : 'Star ') + item.application_name,
            title: item.favorite ? 'Starred' : 'Star'
        });
        button.innerHTML = VM.toggleIconHtml('star', 'star-off');
        button.addEventListener('click', function () {
            var on = button.getAttribute('aria-pressed') !== 'true';
            button.disabled = true;
            fetch('/api/me/favorites/' + item.application_id, { method: on ? 'PUT' : 'DELETE', credentials: 'same-origin', headers: { 'Accept': 'application/json' } })
                .then(function (response) { if (!response.ok) throw new Error(); load(); })
                .catch(function () { button.disabled = false; });
        });
        return button;
    }

    // A pulse icon rather than a coloured dot: dots on this page mean version drift (see the drift legend).
    function healthBadge(state) {
        var svg = VM.icon(state === 'down' ? 'heart-crack' : 'activity');
        var badge = el('span', { class: 'vm-health vm-health-' + state, title: 'Health checks of this application\'s deployments' });
        badge.appendChild(svg);
        badge.appendChild(document.createTextNode(HEALTH_TEXT[state] || state));
        return badge;
    }

    function renderMyApps(data) {
        var container = document.getElementById('overviewMyApps');
        var count = document.getElementById('overviewMyAppsCount');
        container.textContent = '';
        count.textContent = data.total > data.items.length ? data.items.length + ' of ' + data.total : '';
        document.getElementById('overviewMyAppsAll').hidden = !(data.total > data.items.length);
        if (!data.items.length) {
            container.appendChild(empty('No applications yet', 'Applications you are given access to show up here. Star one on its page to keep it first.'));
            return;
        }
        var grid = el('div', { class: 'vm-myapps' });
        data.items.forEach(function (item) {
            grid.appendChild(el('div', { class: 'vm-myapp' + (item.can_write ? '' : ' is-readonly') }, [
                el('div', { class: 'vm-myapp-top' }, [appButton('vm-release-app', item.application_id, item.application_name, { stack: true }), starButton(item)]),
                el('div', { class: 'vm-myapp-meta' }, [
                    el('span', { class: 'vm-version', text: item.latest || '—' }),
                    item.released ? el('span', { text: item.released }) : null
                ]),
                el('div', { class: 'vm-myapp-meta' }, [
                    healthBadge(item.health),
                    item.can_write ? el('span', { class: 'vm-badge vm-tone-write', text: 'Can change' }) : el('span', { class: 'vm-badge vm-badge-muted vm-tone-read', text: 'View only' })
                ])
            ]));
        });
        container.appendChild(grid);
    }

    var ATTENTION_GROUPS = [
        { key: 'backup', title: 'Backups', types: ['backup'], tone: 'is-danger', help: null },
        { key: 'down', title: 'Down', types: ['health'], tone: 'is-danger',
          help: 'Deployments whose last health check failed.' },
        { key: 'releases', title: 'Releases', types: ['unverified', 'unreleased', 'commit', 'behind'], tone: '',
          help: 'Versions that do not match what was released: a release no healthy deployment reports, a deployment running a version that was never released or was built from another commit, or one still on an older release after the rollout window (System settings).' },
        { key: 'house', title: 'Housekeeping', types: ['owner', 'key'], tone: 'is-muted',
          help: 'Release keys that need tidying up. The application keeps working, but a key without an active owner can no longer release, and a key unused for more than 90 days is probably safe to turn off.' }
    ];

    // How a never-released version follows the latest release, in semantic versioning terms.
    var STEP_TAG = {
        next: function (step) { return 'next ' + (step.part || 'version'); },
        jump: function () { return 'skips versions'; },
        prerelease: function () { return 'pre-release'; },
        older: function () { return 'older build'; }
    };

    function attentionText(item) {
        if (item.type === 'backup') return [];
        if (item.type === 'health') {
            var people = [];
            if (item.oncall) people.push(el('span', { class: 'vm-attn-person', title: 'On call' }, ['On call ', el('b', { text: item.oncall, 'data-i18n-skip': true })]));
            if (item.app_owner) people.push(el('span', { class: 'vm-attn-person', title: 'Owner' }, ['Owner ', el('b', { text: item.app_owner, 'data-i18n-skip': true })]));
            return VM.envWhere(item).concat([' failing · ' + (item.checked ? 'checked ' + item.checked : 'never checked')])
                .concat(people.length ? [el('span', { class: 'vm-attn-people' }, people)] : []);
        }
        if (item.type === 'unverified') {
            var where = item.status === 'failing'
                ? ' deployed to ' + (item.seen_in || []).join(', ') + ' but failing checks'
                : ' not seen in any deployment for ' + item.age;
            return [el('span', { class: 'vm-version', text: item.version || '?' }), where];
        }
        if (item.type === 'behind') {
            return VM.envWhere(item).concat([' still runs ', el('span', { class: 'vm-version', text: item.from || '?' }),
                ' · ', el('span', { class: 'vm-version', text: item.to || '?' }), ' released ' + (item.released || '') + ' ago']);
        }
        if (item.type === 'commit') {
            return VM.envWhere(item).concat([' runs ', el('span', { class: 'vm-version', text: item.version || '?' }),
                ' from commit ', el('span', { class: 'vm-version', text: item.commit_short }), ' · released from ', el('span', { class: 'vm-version', text: item.released_commit_short })]);
        }
        if (item.type === 'unreleased') {
            var how = item.withdrawn ? ' · withdrawn release' : item.ahead ? ' · never released, newer than ' : ' · not in the release history';
            var kind = item.step && STEP_TAG[item.step.kind] ? el('span', { class: 'vm-attn-tag is-' + item.step.kind, text: STEP_TAG[item.step.kind](item.step), title: item.step.text }) : null;
            return VM.envWhere(item).concat([' runs ', el('span', { class: 'vm-version', text: item.version || '?' }),
                how, item.ahead && !item.withdrawn ? el('span', { class: 'vm-version', text: item.latest || '?' }) : null, kind]);
        }
        if (item.type === 'owner') {
            var reason = item.reason === 'disabled' ? item.owner + ' is disabled' : (item.reason === 'no_access' ? item.owner + ' lost access' : 'owner removed');
            return ['Increment ', el('b', { text: item.increment || '' }), ' · ' + reason];
        }
        return ['Key ', el('b', { text: item.increment || '' }), ' unused ' + item.days + ' days'];
    }

    function checkNow(button, deploymentId) {
        button.disabled = true;
        button.textContent = 'Checking…';
        fetch('/api/application_deployments/' + deploymentId + '/check', { method: 'POST', credentials: 'same-origin', headers: { 'Accept': 'application/json', 'X-Requested-With': 'XMLHttpRequest' } })
            .then(function (response) { return response.json().then(function (body) { return { ok: response.ok, body: body }; }); })
            .then(function (result) {
                if (window.VM && VM.toast) VM.toast({ title: result.body && result.body.message ? result.body.message : 'Check finished', type: result.ok ? 'success' : 'error' });
                load();
            })
            .catch(function () { button.disabled = false; button.textContent = 'Check now'; });
    }

    function attentionAction(item) {
        if (item.type === 'backup') {
            var settings = el('button', { type: 'button', class: 'vm-btn vm-btn-ghost vm-btn-sm vm-attn-act', text: 'Open' });
            settings.addEventListener('click', function () { window.location.href = '/system-settings#backups'; });
            return settings;
        }
        if (item.options && item.options.length && window.VM && VM.resolveAttention) {
            var resolve = el('button', { type: 'button', class: 'vm-btn vm-btn-secondary vm-btn-sm vm-attn-act', text: 'Options',
                title: 'Check it now, change the release history or hide it' });
            resolve.addEventListener('click', function () { VM.resolveAttention(item, function () { load(); }); });
            return resolve;
        }
        if (item.type === 'health' && item.deployment_id) {
            var check = el('button', { type: 'button', class: 'vm-btn vm-btn-secondary vm-btn-sm vm-attn-act', text: 'Check now' });
            check.addEventListener('click', function () { checkNow(check, item.deployment_id); });
            return check;
        }
        var open = el('button', { type: 'button', class: 'vm-btn vm-btn-ghost vm-btn-sm vm-attn-act', 'data-open-app': String(item.application_id), text: 'Open' });
        open.addEventListener('click', function () { openApp(item.application_id); });
        return open;
    }

    function ackLine(item) {
        var ack = item.acknowledgement;
        var when = ack.until_change ? '' : ' · returns in ' + ack.remaining;
        return el('span', { class: 'vm-attn-ack' }, [el('b', { text: ack.action_label }), ' by ' + (ack.by || 'someone') + when + (ack.note ? ' · “' + ack.note + '”' : '')]);
    }

    function undoButton(item) {
        var undo = el('button', { type: 'button', class: 'vm-btn vm-btn-ghost vm-btn-sm vm-attn-act', text: 'Show again' });
        undo.addEventListener('click', function () {
            undo.disabled = true;
            VM.undoAcknowledgement(item.acknowledgement.id).then(load).catch(function () { undo.disabled = false; });
        });
        return undo;
    }

    // Items someone hid (rolling back, deploying, kept on purpose): folded under the list.
    function hiddenBlock(hidden) {
        if (!hidden || !hidden.length) return null;
        var details = el('details', { class: 'vm-attn-hidden' }, [
            el('summary', { text: hidden.length + (hidden.length === 1 ? ' hidden item' : ' hidden items') })
        ]);
        details.appendChild(attentionGroups(hidden, true));
        return details;
    }

    function attentionGroups(items, quiet) {
        var box = el('div');
        ATTENTION_GROUPS.forEach(function (group) {
            var rows = items.filter(function (item) { return group.types.indexOf(item.type) !== -1; });
            if (!rows.length) return;
            box.appendChild(el('section', { class: 'vm-attn-group ' + group.tone, 'data-ov-group': group.key }, [
                el('h3', { class: 'vm-attn-group-head' }, [el('i', { 'aria-hidden': 'true' }), group.title, el('span', { text: String(rows.length) })]),
                group.help && !quiet ? el('p', { class: 'vm-attn-help', text: group.help }) : null,
                el('ul', { class: 'vm-attn-list' }, rows.map(function (item) {
                    return el('li', { class: 'vm-attn-row', 'data-ov-row': '1' }, [
                        el('div', { class: 'vm-attn-main' }, [
                            item.application_id ? appButton('vm-release-app', item.application_id, item.application_name) : el('b', { text: item.title }),
                            el('span', { class: 'vm-attn-text' }, attentionText(item)),
                            item.resolution && item.detail ? el('span', { class: 'vm-attn-fix', text: item.detail }) : null,
                            item.acknowledgement ? ackLine(item) : null
                        ]),
                        item.acknowledgement ? undoButton(item) : attentionAction(item)
                    ]);
                }))
            ]));
        });
        return box;
    }

    function renderAttention(data) {
        var container = document.getElementById('overviewAttention');
        container.textContent = '';
        setViewAll('attention', data.items.length, function () { return el('div', null, [attentionGroups(data.items), hiddenBlock(data.hidden)]); });
        if (!data.writable_count && !data.items.length) {
            container.appendChild(empty('Nothing you can change', 'Problems are listed for applications where you have write access.', 'bowl'));
            return;
        }
        if (!data.items.length) {
            container.appendChild(empty('All clear', 'No failing checks, version mismatches, stale keys or orphaned increments.', 'none'));
            var setAside = hiddenBlock(data.hidden);
            if (setAside) container.appendChild(setAside);
            return;
        }
        var chips = el('div', { class: 'vm-attn-chips' });
        ATTENTION_GROUPS.forEach(function (group) {
            var count = group.types.reduce(function (sum, type) { return sum + (data.counts[type] || 0); }, 0);
            if (count) chips.appendChild(el('span', { class: 'vm-attn-chip ' + group.tone, title: group.help || null }, [el('i', { 'aria-hidden': 'true' }), el('b', { text: String(count) }), group.title]));
        });
        container.appendChild(chips);
        container.appendChild(fitScroll(el('div', { class: 'vm-ov-scroll', tabindex: '0', 'aria-label': 'Needs attention' }, [attentionGroups(data.items), hiddenBlock(data.hidden)])));
    }

    function hoursLabel(hours) {
        if (hours < 1) return Math.max(1, Math.round(hours * 60)) + ' min';
        if (hours < 48) return (Math.round(hours * 10) / 10) + ' h';
        return (Math.round(hours / 24 * 10) / 10) + ' d';
    }

    function median(values) {
        var sorted = values.slice().sort(function (a, b) { return a - b; });
        var mid = Math.floor(sorted.length / 2);
        return sorted.length % 2 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2;
    }

    // Square-root scale: one slow application must not squash everyone else to the left edge.
    function promoScale(max) { return function (hours) { return Math.sqrt(Math.max(0, hours)) / Math.sqrt(max) * 100; }; }

    var PERIOD_KEY = 'vermicelli:overview-period';
    var DAY = 86400000;

    function fmtDay(date) {
        return date.toLocaleDateString(document.documentElement.lang || undefined, { day: 'numeric', month: 'short', year: 'numeric' });
    }

    function fmtShort(date) {
        return date.toLocaleDateString(document.documentElement.lang || undefined, { day: 'numeric', month: 'short' });
    }

    // "View all" dialog of Release activity: the same chart, then every application.
    function heatmapGrid(data) {
        var start = new Date(data.start + 'T00:00:00');
        var end = new Date(data.end + 'T00:00:00');
        var chartDays = data.chart_days || data.bucket_days || 1;
        var total = data.totals.reduce(function (a, b) { return a + b; }, 0);
        return el('div', { class: 'vm-act-modal' }, [
            el('p', { class: 'vm-act-modal-head' }, [fmtDay(start) + ' – ' + fmtDay(end) + ' · ', el('b', { text: total + (total === 1 ? ' release' : ' releases') })]),
            activityChart(data, chartDays, start).node,
            el('p', { class: 'vm-attn-group-head vm-act-head', text: 'Applications by releases' }),
            activityRows(data.rows, start)
        ]);
    }

    // Release activity answers two questions: how many releases, and who made them.
    // One colour for the bars (the kind of release is in the tooltip), and a ranked list of
    // applications with a bar for their share and the date of their last release.
    var ACTIVITY_KINDS = [['major', 'major'], ['minor', 'minor'], ['patch', 'patch'], ['other', 'other']];
    var ACTIVITY_TOP = 5;

    function activitySummary(data, total) {
        var periods = data.days / 7;
        var change = data.previous_total ? Math.round((total - data.previous_total) / data.previous_total * 100) : null;
        var before = change === null ? (data.previous_total === 0 && total ? 'None in the previous period' : null) : (change >= 0 ? '+' : '') + change + '% vs previous period';
        function fact(label, value, note) {
            return el('div', { class: 'vm-act-fact' }, [
                el('div', { class: 'vm-stat-label', text: label }),
                el('div', { class: 'vm-act-figure' }, [
                    el('span', { class: 'vm-stat-value', text: value }),
                    note ? el('span', { class: 'vm-stat-delta', text: note }) : null
                ])
            ]);
        }
        return el('div', { class: 'vm-act-facts' }, [
            fact('Releases', total.toLocaleString('en-US'), before),
            fact('Per week', (Math.round(total / Math.max(periods, 1) * 10) / 10).toLocaleString('en-US')),
            fact('Applications', data.rows.length + ' of ' + (data.application_count || data.rows.length), 'with a release')
        ]);
    }

    // Releases per day (up to a month) or per week.
    function activityChart(data, chartDays, start) {
        var chart = data.chart || {};
        var n = (chart.major || data.totals).length;
        var sums = [];
        for (var i = 0; i < n; i++) sums.push(chart.major ? ACTIVITY_KINDS.reduce(function (acc, kind) { return acc + ((chart[kind[0]] || [])[i] || 0); }, 0) : (data.totals[i] || 0));
        var max = Math.max.apply(null, sums.concat([1]));
        var unit = chartDays === 1 ? 'day' : 'week';
        var dense = n > 31 ? ' is-dense' : '';
        var cols = el('div', { class: 'vm-act-cols' + dense, role: 'img', 'aria-label': 'Releases per ' + unit + ': ' + sums.join(', ') });
        var axis = el('div', { class: 'vm-act-axis' + dense, 'aria-hidden': 'true' });
        var lastMonth = -1;
        // The first column names its month only when the next month's label is far enough not to touch it.
        var daysLeft = new Date(start.getFullYear(), start.getMonth() + 1, 1) - start;
        var firstFits = daysLeft / DAY / chartDays >= Math.ceil(n / 16);
        for (var j = 0; j < n; j++) {
            var from = new Date(start.getTime() + j * chartDays * DAY);
            var kinds = ACTIVITY_KINDS.filter(function (kind) { return (chart[kind[0]] || [])[j]; }).map(function (kind) { return chart[kind[0]][j] + ' ' + kind[1]; });
            var col = el('div', { class: 'vm-act-col', title: (chartDays === 1 ? fmtShort(from) : 'Week of ' + fmtShort(from)) + ': ' + sums[j] + (sums[j] === 1 ? ' release' : ' releases') + (kinds.length ? ' (' + kinds.join(', ') + ')' : '') });
            var bar = el('i', { class: 'vm-act-bar' + (sums[j] ? ' is-on' : '') });
            if (sums[j]) bar.style.height = Math.max(8, sums[j] / max * 100) + '%';
            col.appendChild(bar);
            cols.appendChild(col);
            var tick = el('span');
            if (from.getMonth() !== lastMonth && (j === 0 ? firstFits || from.getDate() <= chartDays : from.getDate() <= chartDays)) {
                tick.textContent = from.toLocaleDateString(document.documentElement.lang || undefined, { month: 'short' });
                lastMonth = from.getMonth();
            }
            axis.appendChild(tick);
        }
        axis.style.gridTemplateColumns = cols.style.gridTemplateColumns = 'repeat(' + n + ', minmax(0, 1fr))';
        var scale = el('div', { class: 'vm-act-scale', 'aria-hidden': 'true' }, [el('span', { text: String(max) }), el('span', { text: '0' })]);
        return { node: el('div', { class: 'vm-act-chart' }, [
            el('p', { class: 'vm-act-caption', text: 'Releases per ' + unit }),
            el('div', { class: 'vm-act-plot' }, [scale, cols, el('span'), axis])
        ]), sums: sums };
    }

    function kindText(marks) {
        var counts = {};
        marks.forEach(function (mark) { counts[mark[1]] = (counts[mark[1]] || 0) + 1; });
        return ACTIVITY_KINDS.filter(function (kind) { return counts[kind[0]]; }).map(function (kind) { return counts[kind[0]] + ' ' + kind[1]; }).join(', ');
    }

    // Applications, most releases first: name and last release, a bar for the count, the count.
    function activityRows(rows, start) {
        var most = Math.max.apply(null, rows.map(function (row) { return row.total; }).concat([1]));
        var list = el('ul', { class: 'vm-act-top' });
        rows.forEach(function (row) {
            var marks = row.marks || [];
            var lastDay = marks.reduce(function (acc, mark) { return Math.max(acc, mark[0]); }, -1);
            var last = lastDay >= 0 ? 'Last release ' + fmtShort(new Date(start.getTime() + lastDay * DAY)) : '';
            var bar = el('span', { class: 'vm-act-share', 'aria-hidden': 'true' }, [el('i')]);
            bar.firstChild.style.width = Math.max(2, row.total / most * 100) + '%';
            list.appendChild(el('li', { class: 'vm-act-row', 'data-ov-row': '1', title: marks.length ? kindText(marks) : null }, [
                el('div', { class: 'vm-act-name' }, [
                    appButton('vm-release-app', row.application_id, row.application_name),
                    last ? el('span', { class: 'vm-act-last', text: last }) : null
                ]),
                bar,
                el('span', { class: 'vm-act-total', text: String(row.total) })
            ]));
        });
        return list;
    }

    function renderHeatmap(data) {
        var container = document.getElementById('overviewHeatmap');
        var sub = document.getElementById('heatmapSub');
        var start = new Date(data.start + 'T00:00:00');
        var end = new Date(data.end + 'T00:00:00');
        var chartDays = data.chart_days || data.bucket_days || 1;
        container.textContent = '';
        sub.textContent = 'Releases recorded ' + fmtDay(start) + ' – ' + fmtDay(end);
        setViewAll('heatmap', data.rows.length, function () { return heatmapGrid(data); });
        if (!data.rows.length) {
            container.appendChild(empty('No releases in this period', fmtDay(start) + ' – ' + fmtDay(end)));
            return;
        }
        var total = data.totals.reduce(function (a, b) { return a + b; }, 0);
        container.appendChild(activitySummary(data, total));
        container.appendChild(activityChart(data, chartDays, start).node);
        container.appendChild(el('p', { class: 'vm-attn-group-head vm-act-head', text: data.rows.length > ACTIVITY_TOP ? 'Top ' + ACTIVITY_TOP + ' applications' : 'Applications' }));
        container.appendChild(activityRows(data.rows.slice(0, ACTIVITY_TOP), start));
    }

    function storedPeriod() {
        try {
            var value = JSON.parse(localStorage.getItem(PERIOD_KEY) || 'null');
            if (value && (value.days || (value.from && value.to))) return value;
        } catch (error) { /* ignore */ }
        return { days: 90 };
    }

    function storePeriod(value) {
        try { localStorage.setItem(PERIOD_KEY, JSON.stringify(value)); } catch (error) { /* private mode */ }
    }

    function periodQuery(period) {
        return period.from ? 'from=' + encodeURIComponent(period.from) + '&to=' + encodeURIComponent(period.to) : 'days=' + encodeURIComponent(period.days);
    }

    function syncPeriodControls(period) {
        var custom = !!period.from;
        document.querySelectorAll('#heatmapPeriod [data-days]').forEach(function (button) {
            var value = button.getAttribute('data-days');
            button.setAttribute('aria-pressed', (custom ? value === 'custom' : value === String(period.days)) ? 'true' : 'false');
        });
        var form = document.getElementById('heatmapCustom');
        if (custom) {
            document.getElementById('heatmapFrom').value = period.from;
            document.getElementById('heatmapTo').value = period.to;
        }
        form.hidden = !custom && !form.dataset.open;
    }

    function loadHeatmap(period) {
        var error = document.getElementById('heatmapError');
        var project = storedProject();
        var url = '/api/overview/heatmap?' + periodQuery(period) + (project ? '&project_id=' + encodeURIComponent(project) : '');
        error.textContent = '';
        return fetch(url, { credentials: 'same-origin', headers: { 'Accept': 'application/json' } })
            .then(function (response) {
                return response.json().then(function (body) {
                    if (!response.ok) throw new Error(body && body.error ? body.error : 'Could not load releases.');
                    return body;
                });
            })
            .then(function (data) {
                storePeriod(period);
                syncPeriodControls(period);
                renderHeatmap(data);
            })
            .catch(function (err) { error.textContent = err.message; });
    }

    function storedProject() {
        try { return localStorage.getItem(PROJECT_KEY) || ''; } catch (error) { return ''; }
    }

    function storeProject(value) {
        try { if (value) localStorage.setItem(PROJECT_KEY, value); else localStorage.removeItem(PROJECT_KEY); } catch (error) { /* private mode */ }
    }

    function renderProjects(data) {
        var select = document.getElementById('overviewProject');
        var label = select.closest('.vm-overview-filter');
        select.textContent = '';
        select.appendChild(el('option', { value: '', text: 'All projects' }));
        data.projects.forEach(function (project) {
            select.appendChild(el('option', { value: String(project.id), text: project.name, 'data-nest': (project.nest || []).join(',') }));
        });
        select.value = data.project_id ? String(data.project_id) : '';
        if (label) label.hidden = !data.projects.length;
        if (window.VM && window.VM.searchSelect) window.VM.searchSelect(select, { placeholder: 'Find a project', empty: 'No projects found.' });
    }

    /* Updates feed: releases, deployments picking up versions, health failing / recovering. */
    var FEED_TEXT = {
        starred: 'Releases, deployments and health changes of your starred applications over the last 7 days.',
        writable: 'Releases, deployments and health changes of the applications you can change, last 7 days. Star applications to narrow this down.',
        visible: 'Releases, deployments and health changes over the last 7 days. Star applications to narrow this down.',
        all: 'Releases, deployments and health changes of every application you can open, last 7 days.'
    };
    var FEED_KINDS = [
        { key: 'all', label: 'All', kinds: null },
        { key: 'release', label: 'Releases', kinds: ['release'] },
        { key: 'deployed', label: 'Deploys', kinds: ['deployed'] },
        { key: 'health', label: 'Health', kinds: ['down', 'recovered'] }
    ];
    var FEED_FILTER_KEY = 'vermicelli:overview-feed-filter';
    var FEED_ICONS = { release: 'tag', deployed: 'rocket', down: 'warning', recovered: 'circle-check', change: 'pencil' };
    var feedData = null;
    var FEED_SCOPE_KEY = 'vermicelli:overview-feed-scope';
    var feedScope = (function () { try { return localStorage.getItem(FEED_SCOPE_KEY) === 'all' ? 'all' : 'mine'; } catch (error) { return 'mine'; } }());
    var feedFilter = (function () { try { return localStorage.getItem(FEED_FILTER_KEY) || 'all'; } catch (error) { return 'all'; } }());

    function feedIcon(kind) {
        var svg = VM.icon(FEED_ICONS[kind] || FEED_ICONS.release);
        return el('span', { class: 'vm-feed-icon' }, [svg]);
    }

    function envName(item) {
        return VM.envWhere(item);
    }

    function feedLine(item) {
        var text;
        if (item.kind === 'release') {
            text = ['released ', VM.versionChange(item.previous, item.version)];
            if (item.actor) text.push(el('span', { class: 'vm-feed-meta' }, [' · ', el('span', { class: 'vm-person-link', 'data-person-name': item.actor, role: 'button', tabindex: '0', 'data-i18n-skip': '', text: item.actor })]));
        } else if (item.kind === 'deployed') {
            text = envName(item).concat([' now runs ', el('span', { class: 'vm-version', text: item.version })]);
            if (item.after_release_hours !== null && item.after_release_hours !== undefined) text.push(el('span', { class: 'vm-feed-meta', text: ' · ' + hoursLabel(item.after_release_hours) + ' after release' }));
        } else if (item.kind === 'down') {
            text = envName(item).concat([' health check failing']);
        } else {
            text = envName(item).concat([' recovered']);
            if (item.down_hours) text.push(el('span', { class: 'vm-feed-meta', text: ' · after ' + hoursLabel(item.down_hours) + ' down' }));
        }
        if (item.project_name && !appProjects[String(item.application_id)]) appProjects[String(item.application_id)] = item.project_name;
        return el('li', { class: 'vm-feed-item vm-feed-' + item.kind + (item.new ? ' is-new' : ''), 'data-ov-row': '1' }, [
            feedIcon(item.kind),
            el('div', { class: 'vm-feed-body' }, [appButton('vm-feed-app', item.application_id, item.application_name, { stack: false }), el('span', { class: 'vm-feed-text' }, text)]),
            el('time', { class: 'vm-feed-when', datetime: item.at, title: item.when_full, text: item.when }),
            item.new ? el('span', { class: 'sr-only', text: ' (new)' }) : null
        ]);
    }

    function dayLabel(date) {
        var today = new Date();
        today.setHours(0, 0, 0, 0);
        var day = new Date(date.getTime());
        day.setHours(0, 0, 0, 0);
        var diff = Math.round((today - day) / 86400000);
        if (diff === 0) return 'Today';
        if (diff === 1) return 'Yesterday';
        return day.toLocaleDateString(document.documentElement.lang || undefined, { weekday: 'short', day: 'numeric', month: 'short' });
    }

    function feedGroups(items) {
        var box = el('div', { class: 'vm-feed-groups' });
        var current = null;
        var list = null;
        items.forEach(function (item) {
            var label = dayLabel(new Date(item.at));
            if (label !== current) {
                current = label;
                list = el('ol', { class: 'vm-feed' });
                box.appendChild(el('section', { class: 'vm-feed-day', 'data-ov-group': label }, [el('h3', { class: 'vm-attn-group-head', text: label }), list]));
            }
            list.appendChild(feedLine(item));
        });
        return box;
    }

    function feedVisible(items) {
        var filter = FEED_KINDS.filter(function (kind) { return kind.key === feedFilter; })[0] || FEED_KINDS[0];
        return filter.kinds ? items.filter(function (item) { return filter.kinds.indexOf(item.kind) !== -1; }) : items;
    }

    function renderFeedFilter(items) {
        var bar = document.getElementById('overviewFeedFilter');
        if (!bar) return;
        bar.textContent = '';
        bar.hidden = !items.length;
        FEED_KINDS.forEach(function (kind) {
            var count = kind.kinds ? items.filter(function (item) { return kind.kinds.indexOf(item.kind) !== -1; }).length : items.length;
            var button = el('button', { type: 'button', 'aria-pressed': kind.key === feedFilter ? 'true' : 'false' }, [kind.label + ' ', el('span', { class: 'vm-feed-count', text: String(count) })]);
            button.disabled = !count && kind.key !== 'all';
            button.addEventListener('click', function () {
                feedFilter = kind.key;
                try { localStorage.setItem(FEED_FILTER_KEY, feedFilter); } catch (error) { /* private mode */ }
                renderFeed();
            });
            bar.appendChild(button);
        });
    }

    function renderFeed(data) {
        if (data) { feedData = data; }
        data = feedData;
        var container = document.getElementById('overviewFeed');
        if (!container || !data) return;
        var sub = document.getElementById('overviewFeedSub');
        if (sub) sub.textContent = FEED_TEXT[data.scope] || FEED_TEXT.visible;
        var unseen = document.getElementById('overviewFeedUnseen');
        if (unseen) { unseen.hidden = !data.unseen; unseen.textContent = data.unseen + ' new'; }
        var seen = document.getElementById('overviewFeedSeen');
        if (seen) seen.hidden = !data.unseen;
        container.textContent = '';
        document.querySelectorAll('#overviewFeedScope [data-feed-scope]').forEach(function (button) {
            button.setAttribute('aria-pressed', button.getAttribute('data-feed-scope') === feedScope ? 'true' : 'false');
        });
        renderFeedFilter(data.items);
        hideReleasePop();
        var items = feedVisible(data.items);
        // Releases on their own read best as a table: old → new, bump, and details on hover.
        var build = feedFilter === 'release'
            ? function () { return releaseTable(items); }
            : function () { return feedGroups(items); };
        setViewAll('feed', items.length, build);
        if (!data.items.length) {
            container.appendChild(empty('Nothing new this week', 'Releases, deployments picking up a version and health changes will show up here.'));
            return;
        }
        container.appendChild(fitScroll(el('div', { class: 'vm-ov-scroll', tabindex: '0', 'aria-label': 'Activity' }, [build()])));
    }

    function loadFeed() {
        if (!document.getElementById('overviewFeed')) return;
        fetch('/api/me/feed' + (feedScope === 'all' ? '?scope=all' : ''), { credentials: 'same-origin', headers: { 'Accept': 'application/json' } })
            .then(function (response) { if (!response.ok) throw new Error(); return response.json(); })
            .then(renderFeed)
            .catch(function () {
                var container = document.getElementById('overviewFeed');
                if (container) { container.textContent = ''; container.appendChild(empty('Updates are unavailable', 'Try Refresh.', 'broken')); }
            });
    }

    function markFeedSeen() {
        fetch('/api/me/feed/seen', { method: 'POST', credentials: 'same-origin', headers: { 'Accept': 'application/json', 'X-Requested-With': 'XMLHttpRequest' } })
            .then(function () {
                if (!feedData) return;
                feedData.items.forEach(function (item) { item.new = false; });
                feedData.unseen = 0;
                renderFeed();
                document.dispatchEvent(new CustomEvent('vm:feed-seen', { detail: { source: 'overview' } }));
            });
    }

    // The header bell marked everything read: drop the "new" marks here as well.
    if (!window.__vmOverviewSeenHook) {
        window.__vmOverviewSeenHook = true;
        document.addEventListener('vm:feed-seen', function (event) {
            if (!event.detail || event.detail.source !== 'bell' || !document.getElementById('overviewFeed')) return;
            if (typeof window.__vmOverviewFeedSeen === 'function') window.__vmOverviewFeedSeen();
        });
    }
    window.__vmOverviewFeedSeen = function () {
        if (!feedData) return;
        feedData.items.forEach(function (item) { item.new = false; });
        feedData.unseen = 0;
        renderFeed();
    };

    function load() {
        loadFeed();
        var refresh = document.getElementById('overviewRefresh');
        if (refresh) refresh.disabled = true;
        var project = storedProject();
        var period = storedPeriod();
        syncPeriodControls(period);
        var url = '/api/overview?' + periodQuery(period) + (project ? '&project_id=' + encodeURIComponent(project) : '');
        fetch(url, { credentials: 'same-origin', headers: { 'Accept': 'application/json' } })
            .then(function (response) {
                if (response.status === 404 && project) {
                    storeProject('');
                    return fetch('/api/overview?' + periodQuery(period), { credentials: 'same-origin', headers: { 'Accept': 'application/json' } });
                }
                return response;
            })
            .then(function (response) {
                if (!response.ok) throw new Error('HTTP ' + response.status);
                return response.json();
            })
            .then(function (data) {
                appProjects = data.app_projects || {};
                renderProjects(data);
                renderTotals(data.totals);
                promotionData = data.promotion;
                promotionPairs = data.promotion_pairs || {};
                renderStats(data.stats, data.drift, data.promotion, data.uptime);
                renderMyApps(data.my_applications);
                renderDrift(data.drift);
                renderLead();
                renderAttention(data.attention);
                renderHeatmap(data.heatmap);
            })
            .catch(function () {
                ['overviewDrift', 'overviewMyApps', 'overviewAttention', 'overviewHeatmap', 'overviewLead'].forEach(function (id) {
                    var node = document.getElementById(id);
                    if (node) node.textContent = '';
                });
                var drift = document.getElementById('overviewDrift');
                if (drift) drift.appendChild(empty('Could not load the overview', 'Check your connection and press Refresh.', 'broken'));
            })
            .then(function () { if (refresh) refresh.disabled = false; });
    }

    document.getElementById('overviewRefresh').addEventListener('click', load);
    document.querySelectorAll('#overviewFeedScope [data-feed-scope]').forEach(function (button) {
        button.addEventListener('click', function () {
            feedScope = button.getAttribute('data-feed-scope') === 'all' ? 'all' : 'mine';
            try { localStorage.setItem(FEED_SCOPE_KEY, feedScope); } catch (error) { /* private mode */ }
            loadFeed();
        });
    });
    var feedSeenButton = document.getElementById('overviewFeedSeen');
    if (feedSeenButton) feedSeenButton.addEventListener('click', markFeedSeen);
    // First load straight away, so nothing set up below can keep the page empty.
    load();

    /* Customize: choose which cards Overview shows. Saved to the account (also in Settings → Preferences). */
    var customizeButton = document.getElementById('overviewCustomize');
    var customizePanel = document.getElementById('overviewCustomizePanel');
    if (customizeButton && customizePanel) {
    function applyModules(hidden) {
        var all = document.querySelectorAll('[data-overview-module]');
        all.forEach(function (node) { node.hidden = hidden.indexOf(node.getAttribute('data-overview-module')) !== -1; });
        var none = document.getElementById('overviewNone');
        if (none) none.hidden = hidden.length < all.length;
    }
    function selectedHidden() {
        return Array.prototype.filter.call(customizePanel.querySelectorAll('[data-overview-toggle]'), function (box) { return !box.checked; })
            .map(function (box) { return box.getAttribute('data-overview-toggle'); });
    }
    function setCustomizeOpen(open) {
        customizePanel.hidden = !open;
        customizeButton.setAttribute('aria-expanded', open ? 'true' : 'false');
    }
    customizeButton.addEventListener('click', function (event) {
        event.stopPropagation();
        setCustomizeOpen(customizePanel.hidden);
    });
    customizePanel.addEventListener('click', function (event) { event.stopPropagation(); });
    customizePanel.addEventListener('change', function (event) {
        if (!event.target.matches('[data-overview-toggle]')) return;
        var hidden = selectedHidden();
        var status = document.getElementById('overviewCustomizeStatus');
        applyModules(hidden);
        status.textContent = '';
        fetch('/api/me', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ overview_hidden: hidden }) })
            .then(function (response) { if (!response.ok) throw new Error(); status.textContent = 'Saved'; })
            .catch(function () { status.textContent = 'Could not save'; });
    });
    }
    if (!window.__vmOverviewCustomizeClose) {
        // Registered once: the overview page is loaded again on every visit.
        window.__vmOverviewCustomizeClose = true;
        document.addEventListener('click', function () {
            var panel = document.getElementById('overviewCustomizePanel');
            if (panel && !panel.hidden) { panel.hidden = true; document.getElementById('overviewCustomize').setAttribute('aria-expanded', 'false'); }
        });
        document.addEventListener('keydown', function (event) {
            var panel = document.getElementById('overviewCustomizePanel');
            if (event.key === 'Escape' && panel && !panel.hidden) { panel.hidden = true; document.getElementById('overviewCustomize').focus(); document.getElementById('overviewCustomize').setAttribute('aria-expanded', 'false'); }
        });
    }
    var VIEW_ALL_TITLES = { feed: 'Activity', heatmap: 'Release activity', drift: 'Pipeline', attention: 'Needs attention', promotion: 'Time to production' };
    document.querySelectorAll('[data-view-all]').forEach(function (button) {
        button.addEventListener('click', function () {
            var key = button.getAttribute('data-view-all');
            openViewAll(key, VIEW_ALL_TITLES[key]);
        });
    });
    document.querySelectorAll('#driftFilter [data-drift]').forEach(function (button) {
        button.addEventListener('click', function () {
            try { localStorage.setItem(DRIFT_KEY, button.getAttribute('data-drift')); } catch (error) { /* private mode */ }
            if (driftData) renderDrift();
        });
    });
    document.querySelectorAll('#heatmapPeriod [data-days]').forEach(function (button) {
        button.addEventListener('click', function () {
            var value = button.getAttribute('data-days');
            var form = document.getElementById('heatmapCustom');
            if (value === 'custom') {
                form.dataset.open = '1';
                form.hidden = false;
                document.querySelectorAll('#heatmapPeriod [data-days]').forEach(function (other) { other.setAttribute('aria-pressed', other === button ? 'true' : 'false'); });
                var from = document.getElementById('heatmapFrom');
                if (!from.value) {
                    var today = new Date();
                    var past = new Date(today.getTime() - 29 * DAY);
                    var iso = function (d) { return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0'); };
                    from.value = iso(past);
                    document.getElementById('heatmapTo').value = iso(today);
                }
                from.focus();
                return;
            }
            delete form.dataset.open;
            loadHeatmap({ days: Number(value) });
        });
    });
    document.getElementById('heatmapCustom').addEventListener('submit', function (event) {
        event.preventDefault();
        var from = document.getElementById('heatmapFrom').value;
        var to = document.getElementById('heatmapTo').value;
        if (!from || !to) {
            document.getElementById('heatmapError').textContent = 'Choose both a start and an end date.';
            return;
        }
        loadHeatmap({ from: from, to: to });
    });
    document.getElementById('overviewProject').addEventListener('change', function () {
        storeProject(this.value);
        load();
    });

    // Live: reload the numbers when a deployment goes down, recovers or changes version, and at
    // most every two minutes for plain checks (static/js/vm-live.js).
    var lastLiveLoad = Date.now();
    if (window.VM && VM.live) VM.live.on('overview', function (event) {
        if (!document.getElementById('overviewDrift')) return;
        var meaningful = event.changes.some(function (change) { return change.kind !== 'checked'; });
        var stale = event.changes.length && Date.now() - lastLiveLoad > 120000;
        if (meaningful || stale) {
            lastLiveLoad = Date.now();
            load();
        }
    });
}());
