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

    function setViewAll(key, count, limit, builder) {
        var button = document.querySelector('[data-view-all="' + key + '"]');
        viewAll[key] = builder;
        if (!button) return;
        button.hidden = !(count > (limit || 0));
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
        ENV_ORDER.forEach(function (env) {
            var c = counts[env[0]];
            if (!c) return;
            var total = c.current + c.behind;
            var fill = el('i');
            fill.style.width = (c.current ? Math.max(6, Math.round(c.current / total * 100)) : 0) + '%';
            box.appendChild(el('div', { class: 'vm-kpi-env is-' + env[0] + (c.behind ? '' : ' is-clear'), title: c.current + ' of ' + total + ' on the latest version, ' + c.behind + ' behind' }, [
                el('span', { text: env[1] }),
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

    var DRIFT_ENV_KEY = 'vermicelli:overview-drift-env';
    var DRIFT_RANK = { down: 4, behind: 3, unknown: 2, unchecked: 1, current: 0 };
    function driftEnv() {
        try { return localStorage.getItem(DRIFT_ENV_KEY) || ''; } catch (error) { return ''; }
    }

    // Keep only the chosen environment type in each row and recount it.
    function rowsForEnv(rows, env) {
        if (!env) return rows;
        return rows.map(function (row) {
            var deps = row.deployments.filter(function (dep) { return dep.type === env; });
            if (!deps.length) return null;
            var worst = deps.reduce(function (acc, dep) { return DRIFT_RANK[dep.state] > DRIFT_RANK[acc] ? dep.state : acc; }, 'current');
            return Object.assign({}, row, { deployments: deps, worst: worst, total: deps.length,
                current: deps.filter(function (dep) { return dep.state === 'current'; }).length });
        }).filter(Boolean);
    }

    function syncDriftEnv(data) {
        var select = document.getElementById('driftEnv');
        if (!select) return '';
        var types = [];
        var labels = {};
        data.rows.forEach(function (row) {
            row.deployments.forEach(function (dep) { if (!labels[dep.type]) { labels[dep.type] = dep.type_label; types.push(dep.type); } });
        });
        var env = driftEnv();
        if (env && !labels[env]) env = '';
        select.textContent = '';
        select.appendChild(el('option', { value: '', text: 'All environments' }));
        types.forEach(function (type) { select.appendChild(el('option', { value: type, text: labels[type] })); });
        select.value = env;
        select.hidden = types.length < 2;
        return env;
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
        var top = 26;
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
            box.appendChild(el('span', { class: 'vm-flow-head', style: 'left:' + colX(i) + '%', text: g.label }));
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
                    var gap = el('div', { class: 'vm-flow-stop is-none' + (i === n - 1 ? ' is-end' : ''), title: dep.type_label + ' · not deployed' }, [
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
                var stop = el('div', { class: 'vm-flow-stop is-' + dep.state + (i === n - 1 && n > 1 ? ' is-end' : ''), title: title }, [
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
        setViewAll('drift', 0, 0, null);
        if (!data.rows.length) {
            container.appendChild(empty('No deployments to compare', 'Add a deployment URL on an application to see which version each environment runs.'));
            return;
        }
        var envRows = rowsForEnv(data.rows, syncDriftEnv(data));
        var rows = mode === 'all' ? envRows : envRows.filter(function (row) { return row.worst === 'down' || row.worst === 'behind'; });
        if (!rows.length) {
            container.appendChild(empty('No drift', 'Every checked deployment runs the latest release.', 'none'));
            return;
        }
        container.appendChild(fitScroll(el('div', { class: 'vm-ov-scroll vm-pipe-scroll', tabindex: '0', 'aria-label': 'Pipeline' }, [driftList(rows)])));
        setViewAll('drift', rows.length, 6, function () { return driftList(rows); });
        container.appendChild(el('div', { class: 'vm-ov-foot' }, [driftLegend()]));
    }

    function promotionByApp() {
        var map = {};
        ((leadData() || {}).rows || []).forEach(function (row) { map[row.application_id] = row; });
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
    function leadPairSelect() {
        var select = document.getElementById('leadPair');
        if (!select) return;
        var current = leadPair();
        select.textContent = '';
        STAGE_ORDER.forEach(function (source, i) {
            STAGE_ORDER.slice(i + 1).forEach(function (target) {
                var key = source + '>' + target;
                var count = promotionPairs[key] ? promotionPairs[key].rows.length : (key === 'staging>production' && promotionData ? promotionData.rows.length : 0);
                var option = el('option', { value: key, text: count ? pairLabel(key) : pairLabel(key) + ' · no data yet' });
                if (!count && key !== current) option.disabled = true;
                if (key === current) option.selected = true;
                select.appendChild(option);
            });
        });
        select.hidden = false;
        select.onchange = function () {
            try { localStorage.setItem(LEAD_PAIR_KEY, select.value); } catch (error) { /* private mode */ }
            renderLead();
            if (driftData) renderDrift();
        };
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
    function renderLead() {
        var container = document.getElementById('overviewLead');
        if (!container) return;
        container.textContent = '';
        leadPairSelect();
        var data = leadData();
        var rows = (data && data.rows) || [];
        setViewAll('promotion', rows.length, 0, rows.length ? function () { return leadList(rows); } : null);
        if (!rows.length) {
            container.appendChild(empty('No times yet', 'A version needs to reach both environments while they are checked.', 'plate'));
            return;
        }
        container.appendChild(promotionSummary(data));
        container.appendChild(el('p', { class: 'vm-attn-group-head', text: 'Slowest first' }));
        container.appendChild(el('div', { class: 'vm-ov-scroll vm-lead-scroll', tabindex: '0', 'aria-label': 'Time to production' }, [leadList(rows)]));
        container.appendChild(el('div', { class: 'vm-ov-foot' }, [promotionNote()]));
    }

    function leadList(rows) {
        var list = el('ul', { class: 'vm-lead-list' });
        rows.slice().sort(function (a, b) { return b.average_hours - a.average_hours; }).forEach(function (row) {
            list.appendChild(el('li', { class: 'vm-lead-row', 'data-ov-row': '1' }, [
                appButton('vm-release-app', row.application_id, row.application_name, { stack: true }),
                el('span', { class: 'vm-lead-samples', text: row.samples + (row.samples === 1 ? ' version' : ' versions') }),
                el('b', { class: 'vm-time-pill is-' + promoBucket(row.average_hours)[2], text: hoursLabel(row.average_hours) })
            ]));
        });
        return list;
    }

    function promotionNote() {
        return el('span', { class: 'vm-pipe-note', text: 'Time = average of the last 10 versions from their first check on the first environment to their first check on the second.' });
    }

    function driftLegend() {
        return el('div', { class: 'vm-legend', 'aria-hidden': 'true' }, [
            el('span', {}, [el('i', { class: 'vm-flow-swatch is-current' }), 'Current']),
            el('span', {}, [el('i', { class: 'vm-flow-swatch is-behind' }), 'Behind latest']),
            el('span', {}, [el('b', { class: 'vm-flow-behind-key', text: '−3' }), 'Releases behind']),
            el('span', {}, [el('i', { class: 'vm-flow-swatch is-down' }), 'Down']),
            el('span', {}, [el('i', { class: 'vm-flow-swatch is-unknown' }), 'Unknown / not checked']),
            el('span', {}, [el('i', { class: 'vm-flow-swatch is-none' }), 'Not deployed'])
        ]);
    }

    function driftList(rows) {
        var promo = promotionByApp();
        var pair = pairLabel(leadPair());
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
        { key: 'down', title: 'Down', types: ['health'], tone: 'is-danger',
          help: 'Deployments whose last health check failed.' },
        { key: 'house', title: 'Housekeeping', types: ['owner', 'key'], tone: 'is-muted',
          help: 'Release keys that need tidying up. The application keeps working, but a key without an active owner can no longer release, and a key unused for more than 90 days is probably safe to turn off.' }
    ];
    var ATTENTION_CARD = 6;

    function attentionText(item) {
        if (item.type === 'health') {
            var people = [];
            if (item.oncall) people.push(el('span', { class: 'vm-attn-person', title: 'On call' }, ['On call ', el('b', { text: item.oncall, 'data-i18n-skip': true })]));
            if (item.app_owner) people.push(el('span', { class: 'vm-attn-person', title: 'Owner' }, ['Owner ', el('b', { text: item.app_owner, 'data-i18n-skip': true })]));
            return [el('b', { text: item.environment || '' }), item.deployment && item.environment && item.deployment.toLowerCase() !== item.environment.toLowerCase() ? ' (' + item.deployment + ')' : '', ' failing · ' + (item.checked ? 'checked ' + item.checked : 'never checked')]
                .concat(people.length ? [el('span', { class: 'vm-attn-people' }, people)] : []);
        }
        if (item.type === 'behind') {
            return [el('b', { text: item.environment || '' }), ' runs ', el('span', { class: 'vm-version', text: item.from || '?' }), ' → ', el('span', { class: 'vm-version', text: item.to || '?' })];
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
        if (item.type === 'health' && item.deployment_id) {
            var check = el('button', { type: 'button', class: 'vm-btn vm-btn-secondary vm-btn-sm vm-attn-act', text: 'Check now' });
            check.addEventListener('click', function () { checkNow(check, item.deployment_id); });
            return check;
        }
        if (item.type === 'behind' && item.from && item.to && window.VM && VM.shipsAttrs) {
            return el('button', Object.assign({ type: 'button', class: 'vm-btn vm-btn-secondary vm-btn-sm vm-attn-act', text: 'What ships' },
                VM.shipsAttrs(item.application_id, item.application_name, item.from, item.to)));
        }
        var open = el('button', { type: 'button', class: 'vm-btn vm-btn-ghost vm-btn-sm vm-attn-act', 'data-open-app': String(item.application_id), text: 'Open' });
        open.addEventListener('click', function () { openApp(item.application_id); });
        return open;
    }

    function attentionGroups(items) {
        var box = el('div');
        ATTENTION_GROUPS.forEach(function (group) {
            var rows = items.filter(function (item) { return group.types.indexOf(item.type) !== -1; });
            if (!rows.length) return;
            box.appendChild(el('section', { class: 'vm-attn-group ' + group.tone, 'data-ov-group': group.key }, [
                el('h3', { class: 'vm-attn-group-head' }, [el('i', { 'aria-hidden': 'true' }), group.title, el('span', { text: String(rows.length) })]),
                group.help ? el('p', { class: 'vm-attn-help', text: group.help }) : null,
                el('ul', { class: 'vm-attn-list' }, rows.map(function (item) {
                    return el('li', { class: 'vm-attn-row', 'data-ov-row': '1' }, [
                        el('div', { class: 'vm-attn-main' }, [
                            appButton('vm-release-app', item.application_id, item.application_name),
                            el('span', { class: 'vm-attn-text' }, attentionText(item))
                        ]),
                        attentionAction(item)
                    ]);
                }))
            ]));
        });
        return box;
    }

    function renderAttention(data) {
        var container = document.getElementById('overviewAttention');
        container.textContent = '';
        setViewAll('attention', data.items.length, ATTENTION_CARD, function () { return attentionGroups(data.items); });
        if (!data.writable_count) {
            container.appendChild(empty('Nothing you can change', 'Problems are listed for applications where you have write access.', 'bowl'));
            return;
        }
        if (!data.items.length) {
            container.appendChild(empty('All clear', 'No failing checks, lagging environments, stale keys or orphaned increments.', 'none'));
            return;
        }
        var chips = el('div', { class: 'vm-attn-chips' });
        ATTENTION_GROUPS.forEach(function (group) {
            var count = group.types.reduce(function (sum, type) { return sum + (data.counts[type] || 0); }, 0);
            if (count) chips.appendChild(el('span', { class: 'vm-attn-chip ' + group.tone, title: group.help || null }, [el('i', { 'aria-hidden': 'true' }), el('b', { text: String(count) }), group.title]));
        });
        container.appendChild(chips);
        container.appendChild(fitScroll(el('div', { class: 'vm-ov-scroll', tabindex: '0', 'aria-label': 'Needs attention' }, [attentionGroups(data.items)])));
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

    // "View all" dialog of Release activity, drawn like the card: the rigatoni columns for all
    // applications, then every application as a release strand.
    function heatmapGrid(data) {
        var start = new Date(data.start + 'T00:00:00');
        var end = new Date(data.end + 'T00:00:00');
        var chartDays = data.chart_days || data.bucket_days || 1;
        var total = data.totals.reduce(function (a, b) { return a + b; }, 0);
        var chart = activityChart(data, chartDays, start);
        var head = el('div', { class: 'vm-act-modal-head' }, [
            el('p', { class: 'vm-attn-group-head' }, ['All applications · ' + fmtDay(start) + ' – ' + fmtDay(end)]),
            el('span', { class: 'vm-act-total', text: String(total) })
        ]);
        var list = el('ul', { class: 'vm-act-top vm-act-all' });
        var factor = Math.max(1, Math.round(chartDays / (data.bucket_days || 1)));
        data.rows.forEach(function (row) {
            var peak = Math.max.apply(null, regroup(row.counts, factor));
            list.appendChild(el('li', { class: 'vm-act-row', 'data-ov-row': '1' }, [
                appButton('vm-release-app', row.application_id, row.application_name, { stack: true }),
                releaseStrand(row.marks || [], data.days, row.total + ' releases, up to ' + peak + ' per period'),
                el('span', { class: 'vm-act-total', text: String(row.total) })
            ]));
        });
        return el('div', { class: 'vm-act-modal' }, [head, chart.node, strandKey(), list]);
    }

    function strandKey() {
        return el('div', { class: 'vm-strand-key', 'aria-hidden': 'true' }, [['major', 'Major release'], ['minor', 'Minor release'], ['patch', 'Patch']].map(function (item) {
            var knot = strandKnot(item[0]);
            knot.setAttribute('class', 'vm-strand-knot is-' + item[0]);
            return el('span', {}, [knot, item[1]]);
        }));
    }

    var ACTIVITY_SEGMENTS = [['major', 'Major'], ['minor', 'Minor'], ['patch', 'Patch'], ['other', 'Other']];
    var ACTIVITY_TOP = 5;

    // Squeeze per-day counts into the chart's columns (weeks when the period is longer than a month).
    function regroup(counts, factor) {
        if (factor <= 1) return counts.slice();
        var out = [];
        for (var i = 0; i < counts.length; i += factor) out.push(counts.slice(i, i + factor).reduce(function (a, b) { return a + b; }, 0));
        return out;
    }

    function activitySummary(data, total, columns, chartDays, start) {
        var busiest = 0;
        columns.forEach(function (value, index) { if (value > columns[busiest]) busiest = index; });
        var periods = data.days / 7;
        var change = data.previous_total ? Math.round((total - data.previous_total) / data.previous_total * 100) : null;
        function fact(label, value, note, tone) {
            return el('div', { class: 'vm-act-fact' }, [
                el('span', { class: 'vm-act-label', text: label }),
                el('span', { class: 'vm-act-value', text: value }),
                note ? el('span', { class: 'vm-act-note' + (tone ? ' ' + tone : ''), text: note }) : null
            ]);
        }
        var busiestStart = new Date(start.getTime() + busiest * chartDays * DAY);
        return el('div', { class: 'vm-act-facts' }, [
            fact('Releases', total.toLocaleString('en-US'), change === null ? (data.previous_total === 0 && total ? 'None in the previous period' : null) : (change >= 0 ? '+' : '') + change + '% vs previous period', change === null ? '' : (change >= 0 ? 'up' : 'down')),
            fact('Per week', (Math.round(total / Math.max(periods, 1) * 10) / 10).toLocaleString('en-US')),
            fact(chartDays === 1 ? 'Busiest day' : 'Busiest week', String(columns[busiest] || 0), columns[busiest] ? (chartDays === 1 ? fmtShort(busiestStart) : 'Week of ' + fmtShort(busiestStart)) : null),
            fact('Active applications', data.rows.length + ' / ' + (data.application_count || data.rows.length))
        ]);
    }

    function activityChart(data, chartDays, start) {
        var chart = data.chart || {};
        var n = (chart.major || data.totals).length;
        var sums = [];
        for (var i = 0; i < n; i++) sums.push(ACTIVITY_SEGMENTS.reduce(function (acc, seg) { return acc + ((chart[seg[0]] || [])[i] || 0); }, 0));
        var max = Math.max.apply(null, sums.concat([1]));
        var cols = el('div', { class: 'vm-act-cols', role: 'img', 'aria-label': 'Releases per ' + (chartDays === 1 ? 'day' : 'week') + ': ' + sums.join(', ') });
        var axis = el('div', { class: 'vm-act-axis', 'aria-hidden': 'true' });
        var lastMonth = -1;
        for (var j = 0; j < n; j++) {
            var from = new Date(start.getTime() + j * chartDays * DAY);
            var col = el('div', { class: 'vm-act-col', title: (chartDays === 1 ? fmtShort(from) : 'Week of ' + fmtShort(from)) + ': ' + sums[j] + ' · ' + ACTIVITY_SEGMENTS.map(function (seg) { return seg[1] + ' ' + ((chart[seg[0]] || [])[j] || 0); }).join(', ') });
            var stack = el('div', { class: 'vm-act-stack' });
            stack.style.height = (sums[j] ? Math.max(4, sums[j] / max * 100) : 0) + '%';
            ACTIVITY_SEGMENTS.forEach(function (seg) {
                var value = (chart[seg[0]] || [])[j] || 0;
                if (!value) return;
                var part = el('i', { class: 'is-' + seg[0] });
                part.style.flexGrow = String(value);
                stack.appendChild(part);
            });
            col.appendChild(stack);
            cols.appendChild(col);
            var tick = el('span');
            if (from.getMonth() !== lastMonth && (j === 0 || from.getDate() <= chartDays)) {
                tick.textContent = from.toLocaleDateString(document.documentElement.lang || undefined, { month: 'short' });
                lastMonth = from.getMonth();
            }
            axis.appendChild(tick);
        }
        axis.style.gridTemplateColumns = cols.style.gridTemplateColumns = 'repeat(' + n + ', minmax(0, 1fr))';
        var legend = el('div', { class: 'vm-legend vm-act-legend', 'aria-hidden': 'true' }, ACTIVITY_SEGMENTS.map(function (seg) {
            return el('span', {}, [el('i', { class: 'vm-act-swatch is-' + seg[0] }), seg[1]]);
        }));
        return { node: el('div', { class: 'vm-act-chart' }, [cols, axis, legend]), sums: sums };
    }

    // "Most active": each application is one strand across the period. Every release ties a knot
    // where it happened: a big loop for a major bump, a small loop for a minor one, a kink for a
    // patch. Busy weeks look tangled, quiet ones run straight. The newest knot is darker.
    var STRAND_LOOP = { major: 9, minor: 6 };
    function strandKnot(kind) {
        var r = STRAND_LOOP[kind];
        var d, w, h;
        if (r) {
            w = 2 * r + 4; h = Math.ceil(2.1 * r) + 5;
            var x = 2, y = h - 3;
            d = 'M' + x + ' ' + y + ' C' + (x + r) + ' ' + y + ' ' + (x + 1.35 * r) + ' ' + (y - 1.7 * r) + ' ' + (x + 0.55 * r) + ' ' + (y - 1.9 * r) +
                ' C' + (x - 0.25 * r) + ' ' + (y - 2.1 * r) + ' ' + (x - 0.45 * r) + ' ' + (y - 0.7 * r) + ' ' + (x + 0.45 * r) + ' ' + (y - 0.15 * r) +
                ' C' + (x + 0.9 * r) + ' ' + (y + 0.15 * r) + ' ' + (x + 1.5 * r) + ' ' + y + ' ' + (x + 2 * r) + ' ' + y;
        } else {
            w = 14; h = 10; d = 'M1 7 Q7 0 13 7';
        }
        var ns = 'http://www.w3.org/2000/svg';
        var svg = document.createElementNS(ns, 'svg');
        svg.setAttribute('viewBox', '0 0 ' + w + ' ' + h);
        svg.setAttribute('width', w); svg.setAttribute('height', h);
        var path = document.createElementNS(ns, 'path');
        path.setAttribute('d', d);
        svg.appendChild(path);
        svg.style.marginLeft = (-w / 2) + 'px';
        return svg;
    }

    function releaseStrand(marks, days, label) {
        var strand = el('span', { class: 'vm-strand', role: 'img', 'aria-label': label, title: label }, [el('i', { class: 'vm-strand-line' })]);
        var span = Math.max(1, days || 1);
        marks.forEach(function (mark, i) {
            var knot = strandKnot(mark[1]);
            knot.setAttribute('class', 'vm-strand-knot is-' + mark[1] + (i === marks.length - 1 ? ' is-last' : ''));
            knot.style.left = ((mark[0] + 0.5) / span * 100).toFixed(2) + '%';
            strand.appendChild(knot);
        });
        return strand;
    }

    function activityTop(data, factor) {
        var rows = data.rows.slice(0, ACTIVITY_TOP);
        var list = el('ul', { class: 'vm-act-top' });
        rows.forEach(function (row) {
            var values = regroup(row.counts, factor);
            var peak = Math.max.apply(null, values);
            list.appendChild(el('li', { class: 'vm-act-row' }, [
                appButton('vm-release-app', row.application_id, row.application_name, { stack: true }),
                releaseStrand(row.marks || [], data.days, row.total + ' releases, up to ' + peak + ' per period'),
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
        sub.textContent = fmtDay(start) + ' – ' + fmtDay(end);
        setViewAll('heatmap', data.rows.length, 0, function () { return heatmapGrid(data); });
        if (!data.rows.length) {
            container.appendChild(empty('No releases in this period', fmtDay(start) + ' – ' + fmtDay(end)));
            return;
        }
        var total = data.totals.reduce(function (a, b) { return a + b; }, 0);
        var chart = activityChart(data, chartDays, start);
        container.appendChild(activitySummary(data, total, chart.sums, chartDays, start));
        container.appendChild(el('p', { class: 'vm-attn-group-head', text: 'Most active' }));
        container.appendChild(strandKey());
        container.appendChild(activityTop(data, Math.max(1, Math.round(chartDays / (data.bucket_days || 1)))));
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
        return [el('b', { text: item.environment }), item.deployment && item.deployment.toLowerCase() !== item.environment.toLowerCase() ? ' (' + item.deployment + ')' : ''];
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
        setViewAll('feed', items.length, 8, build);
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
    var driftEnvSelect = document.getElementById('driftEnv');
    if (driftEnvSelect) driftEnvSelect.addEventListener('change', function () {
        try { localStorage.setItem(DRIFT_ENV_KEY, driftEnvSelect.value); } catch (error) { /* private mode */ }
        if (driftData) renderDrift();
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
}());
