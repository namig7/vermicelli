/* Overview tab of the application page: summary numbers, environments, recent releases, build. */
(function () {
    'use strict';

    var root = document.getElementById('appOverview');
    if (!root) return;
    var appId = root.getAttribute('data-app-id');
    var loaded = false;
    var ENV_ORDER = ['development', 'testing', 'staging', 'production'];
    var ENV_LABELS = { development: 'Development', testing: 'Testing', staging: 'Staging', production: 'Production' };
    var STATE_TEXT = { current: 'Current', behind: 'Behind latest', down: 'Down', unchecked: 'Not checked', unknown: 'Unknown' };
    var SEGMENT_TEXT = { major: 'Major', minor: 'Minor', patch: 'Patch', build: 'Build', prerelease: 'Pre-release', initial: 'First release' };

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
            if (child === null || child === undefined || child === false) return;
            node.appendChild(typeof child === 'string' ? document.createTextNode(child) : child);
        });
        return node;
    }

    function hoursLabel(hours) {
        if (hours < 1) return Math.max(1, Math.round(hours * 60)) + ' min';
        if (hours < 48) return (Math.round(hours * 10) / 10) + ' h';
        return (Math.round(hours / 24 * 10) / 10) + ' d';
    }

    function stat(label, value, delta, extra, tone) {
        return el('div', { class: 'vm-stat' }, [
            el('div', { class: 'vm-stat-label', text: label }),
            el('div', { class: 'vm-stat-value' }, value),
            delta ? el('div', { class: 'vm-stat-delta' + (tone ? ' ' + tone : ''), text: delta }) : null,
            extra || null
        ]);
    }

    function weekBars(weekly) {
        var max = Math.max.apply(null, weekly.concat([1]));
        var bars = el('div', { class: 'vm-app-weeks', role: 'img', 'aria-label': 'Releases per week, last ' + weekly.length + ' weeks: ' + weekly.join(', ') });
        weekly.forEach(function (count, index) {
            var bar = el('i', { title: (weekly.length - index === 1 ? 'This week' : (weekly.length - index - 1) + ' weeks ago') + ': ' + count });
            bar.style.height = Math.max(count ? 12 : 4, Math.round(count / max * 100)) + '%';
            if (!count) bar.className = 'is-empty';
            bars.appendChild(bar);
        });
        return bars;
    }

    function renderStats(data) {
        var box = document.getElementById('appSummaryStats');
        box.textContent = '';
        var deps = data.deployments;
        var states = {};
        deps.pipeline.forEach(function (group) { group.deployments.forEach(function (dep) { states[dep.state] = (states[dep.state] || 0) + 1; }); });
        var depDelta = !deps.total ? 'No deployments yet' : states.down ? states.down + ' down' : deps.other_commit ? deps.other_commit + ' from another commit' : states.behind ? states.behind + ' behind latest' : 'All on the latest version';
        box.appendChild(stat('On latest version', [String(deps.current), el('small', { text: ' / ' + deps.total })], depDelta, null, states.down ? 'down' : ''));

        var percent = data.uptime.percent;
        box.appendChild(stat('Uptime, 30 days', percent === null ? ['—'] : [String(percent), el('small', { text: '%' })],
            percent === null ? 'No health checks yet' : data.uptime.checks.toLocaleString('en-US') + ' checks' + (percent < 99 ? ' · below 99%' : ''),
            percent === null ? null : VM.uptimeRings(data.uptime.environments), percent !== null && percent < 99 ? 'down' : ''));

        var promo = data.promotion;
        box.appendChild(stat('Staging to production', promo ? [hoursLabel(promo.average_hours)] : ['—'],
            promo ? 'Average of the last ' + promo.samples + (promo.samples === 1 ? ' version' : ' versions') + ' · last ' + hoursLabel(promo.last_hours) : 'Needs staging and production deployments'));

        var rel = data.releases;
        var change = rel.previous_90_days ? Math.round((rel.last_90_days - rel.previous_90_days) * 100 / rel.previous_90_days) : null;
        box.appendChild(stat('Releases, 90 days', [String(rel.last_90_days)],
            change === null ? (rel.total + ' in total') : (change >= 0 ? '+' : '') + change + '% vs previous 90 days',
            weekBars(rel.weekly), change !== null && change > 0 ? 'up' : ''));
    }

    function depChip(dep) {
        var title = dep.name + ' · ' + (STATE_TEXT[dep.state] || dep.state) + ' · ' + dep.checked;
        return el('li', { class: 'vm-dep vm-dep-' + dep.state + (dep.commit_check === 'mismatch' ? ' is-other-commit' : ''), title: title }, [
            el('i', { 'aria-hidden': 'true' }),
            dep.name && dep.name.toLowerCase() !== (dep.type_label || '').toLowerCase() ? el('span', { class: 'vm-dep-name', text: dep.name }) : null,
            el('span', { class: 'vm-dep-version', text: dep.version || '—' }),
            window.VM && VM.commitMark ? VM.commitMark(dep) : null,
            el('span', { class: 'sr-only', text: '(' + (STATE_TEXT[dep.state] || dep.state) + ')' }),
            dep.state === 'behind' && dep.version && window.VM && window.VM.shipsAttrs
                ? el('button', Object.assign({ type: 'button', class: 'vm-dep-ships', text: 'What ships' }, window.VM.shipsAttrs(appId, '', dep.version, latestVersion)))
                : null
        ]);
    }

    var latestVersion = '';

    function renderPipeline(data) {
        var box = document.getElementById('appPipeline');
        box.textContent = '';
        var groups = {};
        data.deployments.pipeline.forEach(function (group) { groups[group.type] = group; });
        var types = ENV_ORDER.slice();
        Object.keys(groups).forEach(function (type) { if (types.indexOf(type) === -1) types.push(type); });
        var row = el('ol', { class: 'vm-app-pipe' });
        types.forEach(function (type, index) {
            var group = groups[type];
            var worst = !group ? 'none' : group.deployments.some(function (d) { return d.state === 'down'; }) ? 'down'
                : group.deployments.some(function (d) { return d.state === 'behind' || d.commit_check === 'mismatch'; }) ? 'behind'
                : group.deployments.every(function (d) { return d.state === 'current'; }) ? 'current' : 'unknown';
            row.appendChild(el('li', { class: 'vm-app-pipe-step is-' + worst }, [
                el('div', { class: 'vm-app-pipe-head' }, [
                    el('span', { class: 'vm-app-pipe-index', text: String(index + 1) }),
                    el('span', { class: 'vm-app-pipe-env vm-env env-' + (ENV_LABELS[type] ? type : 'other'), text: group ? group.type_label : (ENV_LABELS[type] || type) })
                ]),
                group
                    ? el('ul', { class: 'vm-deps' }, group.deployments.map(depChip))
                    : el('p', { class: 'vm-app-pipe-empty', text: 'Not set up' })
            ]));
        });
        box.appendChild(row);
        if (data.promotion) {
            box.appendChild(el('p', { class: 'vm-app-pipe-note' }, [
                'Staging → production takes ', el('b', { text: hoursLabel(data.promotion.average_hours) }),
                ' on average; ' + data.promotion.last_version + ' took ' + hoursLabel(data.promotion.last_hours) + '.'
            ]));
        }
    }

    function renderRecent(data) {
        var box = document.getElementById('appRecent');
        box.textContent = '';
        if (!data.recent.length) {
            box.appendChild(el('p', { class: 'vm-muted', text: 'No releases yet.' }));
            return;
        }
        var list = el('ol', { class: 'vm-app-rel' });
        data.recent.forEach(function (item) {
            var meta = [item.when];
            if (item.actor) meta.push('by ' + item.actor);
            if (item.source) meta.push(item.source);
            list.appendChild(el('li', { class: 'vm-app-rel-item is-' + item.segment }, [
                el('span', { class: 'vm-app-rel-dot', 'aria-hidden': 'true' }),
                el('div', { class: 'vm-app-rel-main' }, [
                    el('div', { class: 'vm-app-rel-top' }, [
                        window.VM && VM.versionChange
                            ? el('span', { class: 'vm-app-rel-version', 'data-i18n-skip': true }, [VM.versionChange(item.previous, item.version, { arrow: false })])
                            : el('span', { class: 'vm-app-rel-version', text: item.version, 'data-i18n-skip': true }),
                        item.segment === 'initial' || !(window.VM && VM.versionChange) ? el('span', { class: 'vm-app-rel-seg', text: SEGMENT_TEXT[item.segment] || item.segment }) : null,
                        item.running_on.map ? el('span', { class: 'vm-app-rel-envs' }, item.running_on.map(function (env) { return VM.envTag(env, env, { chip: true, title: 'Runs this version now' }); })) : null
                    ]),
                    item.notes ? el('p', { class: 'vm-app-rel-notes', text: item.notes }) : null,
                    el('p', { class: 'vm-app-rel-meta', title: item.date }, [
                        meta.join(' · '),
                        item.commit_short ? ' · ' : null,
                        item.commit_short ? (item.commit_url
                            ? el('a', { href: item.commit_url, target: '_blank', rel: 'noopener noreferrer', class: 'vm-app-rel-commit', text: item.commit_short })
                            : el('code', { class: 'vm-app-rel-commit', text: item.commit_short })) : null
                    ])
                ])
            ]));
        });
        box.appendChild(list);
    }

    function renderFacts(data) {
        var build = document.getElementById('appBuild');
        build.textContent = '';
        if (data.build) {
            var tone = { success: 'ok', failure: 'bad', error: 'bad', pending: 'busy' }[data.build.status] || 'unknown';
            build.appendChild(el('span', { class: 'vm-app-build is-' + tone }, [el('i', { 'aria-hidden': 'true' }), data.build.status_label]));
            build.appendChild(el('span', { class: 'vm-muted' }, [' on ', el('code', { text: data.build.branch }),
                data.build.when ? ' · ' + data.build.when : '']));
        } else {
            build.appendChild(el('span', { class: 'vm-muted', text: 'No repository data' }));
        }
        var rhythm = document.getElementById('appRhythm');
        rhythm.textContent = data.releases.average_gap_days === null
            ? (data.releases.total + (data.releases.total === 1 ? ' release' : ' releases'))
            : 'Every ' + data.releases.average_gap_days + ' days on average · ' + data.releases.total + ' releases';
        var first = document.getElementById('appFirstRelease');
        first.textContent = data.releases.first || '—';
        var head = document.getElementById('appHeadMeta');
        if (head && data.latest.version) head.textContent = 'Released ' + data.latest.when + (data.latest.segment && SEGMENT_TEXT[data.latest.segment] ? ' · ' + SEGMENT_TEXT[data.latest.segment] : '');
    }

    // ---- Compare two versions ----
    var versionChoices = [];

    function versionSelect(id, label, selected, extra) {
        var select = el('select', { id: id, class: 'vm-select' });
        (extra || []).forEach(function (option) { select.appendChild(el('option', { value: option[0], text: option[1] })); });
        versionChoices.forEach(function (number) {
            var option = el('option', { value: number, text: number, 'data-i18n-skip': true });
            if (number === selected) option.selected = true;
            select.appendChild(option);
        });
        return el('div', { class: 'vm-field' }, [el('label', { class: 'vm-label', for: id, text: label }), select]);
    }

    function openCompare(fromVersion) {
        if (!window.VM || !VM.dialog) return;
        if (versionChoices.length < 2) {
            VM.toast({ title: 'Needs at least two versions to compare', type: 'info' });
            return;
        }
        var name = (document.getElementById('appCompareOpen') || {}).getAttribute ? document.getElementById('appCompareOpen').getAttribute('data-app-name') : '';
        var from = versionSelect('appCompareFrom', 'From (not included)', fromVersion || versionChoices[Math.min(versionChoices.length - 1, 5)]);
        var to = versionSelect('appCompareTo', 'Up to', '', [['', 'Latest (' + versionChoices[0] + ')']]);
        var content = el('div', { class: 'vm-app-compare' }, [
            el('p', { class: 'vm-modal-text', text: 'Every release after the first version up to the second, with notes and commits. Pick only “From” to see what changed since then.' }),
            el('div', { class: 'vm-app-compare-grid' }, [from, to])
        ]);
        VM.dialog({
            title: 'Compare versions',
            content: content,
            confirmButtonText: 'Show changes',
            showCancelButton: true,
            preConfirm: function () {
                return { from: document.getElementById('appCompareFrom').value, to: document.getElementById('appCompareTo').value };
            }
        }).then(function (result) {
            if (!result.isConfirmed) return;
            var a = result.value.from, b = result.value.to || versionChoices[0];
            if (a === b) { VM.toast({ title: 'Pick two different versions', type: 'info' }); return; }
            // The list is newest first: the older version is always the start of the range.
            if (versionChoices.indexOf(a) < versionChoices.indexOf(b)) { var swap = a; a = b; b = swap; }
            VM.showChanges(appId, name, a, b === versionChoices[0] && !result.value.to ? '' : b, { compare: true });
        });
        if (VM.searchSelect) {
            VM.searchSelect(document.getElementById('appCompareFrom'), { placeholder: 'Find a version', empty: 'No version matches' });
            VM.searchSelect(document.getElementById('appCompareTo'), { placeholder: 'Find a version', empty: 'No version matches' });
        }
    }

    var compareButton = document.getElementById('appCompareOpen');
    if (compareButton) compareButton.addEventListener('click', function () { openCompare(); });

    // ---- Owner and on call ----
    function personName(person) {
        return person.full_name ? person.full_name + ' (' + person.username + ')' : person.username;
    }

    function renderOwnership(data) {
        var info = data.ownership;
        var owner = document.getElementById('appOwner');
        var oncall = document.getElementById('appOncall');
        if (!owner || !oncall) return;
        owner.textContent = '';
        oncall.textContent = '';
        if (info.owner) {
            owner.appendChild(el('span', { 'data-i18n-skip': true, text: personName(info.owner) }));
            if (!info.owner.active) owner.appendChild(el('span', { class: 'vm-muted', text: ' · disabled' }));
        } else {
            owner.appendChild(el('span', { class: 'vm-muted', text: 'Not set' }));
        }
        if (info.oncall) {
            var link = /^https?:\/\//i.test(info.oncall) ? el('a', { href: info.oncall, target: '_blank', rel: 'noopener noreferrer', text: info.oncall, 'data-i18n-skip': true })
                : /^[^\s@]+@[^\s@]+$/.test(info.oncall) ? el('a', { href: 'mailto:' + info.oncall, text: info.oncall, 'data-i18n-skip': true })
                : el('span', { text: info.oncall, 'data-i18n-skip': true });
            oncall.appendChild(link);
        } else {
            oncall.appendChild(el('span', { class: 'vm-muted', text: 'Not set' }));
        }
        if (info.can_edit) {
            [owner, oncall].forEach(function (cell) {
                var button = el('button', { type: 'button', class: 'vm-icon-btn', 'aria-label': 'Edit owner and on call', title: 'Edit owner and on call' });
                button.innerHTML = VM.iconHtml('pencil', 'vm-icon');
                button.addEventListener('click', function () { editOwnership(info); });
                cell.appendChild(el('span', { class: 'vm-app-row-actions' }, [button]));
            });
        }
        var head = document.getElementById('appHeadPeople');
        if (head) {
            head.textContent = info.owner && info.oncall ? 'Owner ' + info.owner.username + ' · On call ' + info.oncall
                : info.owner ? 'Owner ' + info.owner.username : info.oncall ? 'On call ' + info.oncall : '';
            head.hidden = !(info.owner || info.oncall);
        }
    }

    function editOwnership(info) {
        var select = el('select', { id: 'appOwnerSelect', class: 'vm-select' }, [el('option', { value: '', text: 'No owner' })]);
        (info.candidates || []).forEach(function (person) {
            var option = el('option', { value: String(person.id), text: personName(person), 'data-i18n-skip': true });
            if (info.owner && info.owner.id === person.id) option.selected = true;
            select.appendChild(option);
        });
        var contact = el('input', { id: 'appOncallInput', class: 'vm-input', type: 'text', maxlength: '200', placeholder: 'Phone, email, chat channel or rota link' });
        contact.value = info.oncall || '';
        var content = el('div', { class: 'vm-app-compare' }, [
            el('div', { class: 'vm-field' }, [el('label', { class: 'vm-label', for: 'appOwnerSelect', text: 'Owner' }), select,
                el('p', { class: 'vm-help', text: 'Only active people who can see this application.' })]),
            el('div', { class: 'vm-field' }, [el('label', { class: 'vm-label', for: 'appOncallInput', text: 'On-call contact' }), contact,
                el('p', { class: 'vm-help', text: 'Shown in the header and next to outages in Needs attention.' })])
        ]);
        VM.dialog({
            title: 'Owner and on call',
            content: content,
            confirmButtonText: 'Save',
            showCancelButton: true,
            preConfirm: function () { return { owner_user_id: select.value || null, oncall: contact.value.trim() }; }
        }).then(function (result) {
            if (!result.isConfirmed) return;
            var token = document.querySelector('meta[name="csrf-token"]');
            fetch('/api/application/' + appId + '/ownership', {
                method: 'PUT', credentials: 'same-origin',
                headers: Object.assign({ 'Content-Type': 'application/json', Accept: 'application/json', 'X-Requested-With': 'XMLHttpRequest' }, token ? { 'X-CSRFToken': token.content } : {}),
                body: JSON.stringify(result.value)
            }).then(function (response) { return response.json().then(function (body) { return { ok: response.ok, body: body }; }); })
                .then(function (res) {
                    if (!res.ok) { VM.toast({ title: res.body.error || 'Could not save', type: 'error' }); return; }
                    renderOwnership({ ownership: res.body });
                    VM.toast({ title: 'Saved', type: 'success', timeout: 2000 });
                })
                .catch(function () { VM.toast({ title: 'Could not save', type: 'error' }); });
        });
        if (VM.searchSelect) VM.searchSelect(select, { placeholder: 'Find a person', empty: 'Nobody matches' });
    }

    // ---- Outages and MTTR ----
    // Application health: a ring of this application's deployments (all environments, or the one
    // picked) by state, a legend naming the deployments in each state, and 30-day uptime.
    var HEALTH_KEY = 'vm.appHealthEnv';
    var HEALTH_STATES = [
        ['down', 'Down', 'Its last health check failed.'],
        ['behind', 'Behind the latest release', 'Up, but runs an older version.'],
        ['ok', 'Healthy and current', 'Up and runs the latest release.'],
        ['none', 'Not checked yet', 'No health check result or no version reported yet.']
    ];
    function healthState(state) {
        return state === 'current' ? 'ok' : state === 'down' || state === 'behind' ? state : 'none';
    }
    function renderHealth(data) {
        var card = document.getElementById('appHealthCard');
        var box = document.getElementById('appHealth');
        var picker = document.getElementById('appHealthEnv');
        if (!card || !box || !picker) return;
        var groups = (data.deployments.pipeline || []).slice().sort(function (a, b) {
            var ia = ENV_ORDER.indexOf(a.type), ib = ENV_ORDER.indexOf(b.type);
            return (ia === -1 ? 99 : ia) - (ib === -1 ? 99 : ib);
        });
        if (!groups.length || !window.VM || !VM.nest) { card.hidden = true; return; }
        card.hidden = false;
        var chosen = '';
        try { chosen = localStorage.getItem(HEALTH_KEY) || ''; } catch (error) { /* private mode */ }
        if (chosen && !groups.some(function (group) { return group.type === chosen; })) chosen = '';
        picker.textContent = '';
        picker.appendChild(new Option('All environments', ''));
        groups.forEach(function (group) { picker.appendChild(new Option(group.type_label, group.type)); });
        picker.value = chosen;
        picker.onchange = function () {
            try { localStorage.setItem(HEALTH_KEY, picker.value); } catch (error) { /* private mode */ }
            renderHealth(data);
        };
        var rows = [];
        groups.forEach(function (group) {
            if (chosen && group.type !== chosen) return;
            group.deployments.forEach(function (dep) {
                rows.push({ name: dep.name, env: group.type_label, state: dep.state === 'current' && dep.commit_check === 'mismatch' ? 'behind' : healthState(dep.state), other: dep.commit_check === 'mismatch', version: dep.version, checked: dep.checked });
            });
        });
        var counts = VM.nestCounts(rows.map(function (row) { return row.state; }));
        var chosenLabel = chosen ? groups.filter(function (group) { return group.type === chosen; })[0].type_label : '';
        document.getElementById('appHealthSub').textContent = chosen
            ? 'Deployments in ' + chosenLabel + ' by their last health check and version.'
            : 'Every deployment of this application by its last health check and version.';
        box.textContent = '';
        var chart = el('div', { class: 'vm-app-health-chart' });
        chart.innerHTML = VM.nest(rows.map(function (row) { return row.state; }), 132);
        chart.appendChild(el('span', { class: 'vm-app-health-center' }, [
            el('b', {}, [String(counts.ok), el('small', { text: '/' + rows.length })]),
            el('span', { text: 'healthy' })
        ]));
        var legend = el('ul', { class: 'vm-app-health-legend' });
        HEALTH_STATES.forEach(function (item) {
            var inState = rows.filter(function (row) { return row.state === item[0]; });
            var li = el('li', { class: 'is-' + item[0] + (inState.length ? '' : ' is-zero'), title: item[2] }, [
                el('i', { 'aria-hidden': 'true' }),
                el('b', { text: String(inState.length) }),
                el('span', { class: 'vm-app-health-label', text: item[0] === 'behind' && inState.some(function (row) { return row.other; }) ? 'Behind or built from another commit' : item[1] })
            ]);
            if (inState.length) {
                li.appendChild(el('span', { class: 'vm-app-health-deps' }, inState.map(function (row) {
                    return el('span', { class: 'vm-env is-chip ' + VM.envClass(row.env), title: row.env + ' · ' + row.name + (row.version ? ' · ' + row.version : '') + ' · ' + row.checked, 'data-i18n-skip': true },
                        [chosen ? row.name : row.name.toLowerCase() === row.env.toLowerCase() ? row.env : row.env + ' · ' + row.name]);
                })));
            }
            legend.appendChild(li);
        });
        var side = el('div', { class: 'vm-app-health-side' }, [legend]);
        var uptime = data.uptime || {};
        var envUptime = chosen ? (uptime.environments || []).filter(function (env) { return env.type === chosen; })[0] : null;
        var percent = chosen ? (envUptime ? envUptime.percent : null) : uptime.percent;
        side.appendChild(el('p', { class: 'vm-app-health-uptime' }, percent === null || percent === undefined
            ? ['No health checks in the last 30 days.']
            : ['Uptime, 30 days: ', el('b', { text: percent + '%' })]));
        box.appendChild(chart);
        box.appendChild(side);
    }

    function renderOutages(data) {
        var box = document.getElementById('appOutages');
        if (!box) return;
        box.textContent = '';
        var info = data.incidents;
        if (!info.total) {
            box.appendChild(el('p', { class: 'vm-muted', text: data.uptime.percent === null ? 'No health checks yet.' : 'No outages in the last ' + info.days + ' days.' }));
            return;
        }
        var envs = el('ul', { class: 'vm-app-mttr' });
        envs.appendChild(el('li', { class: 'vm-app-mttr-all' }, [
            el('span', { class: 'vm-app-mttr-env', text: 'All environments' }),
            el('b', { text: info.mttr_hours === null ? '—' : hoursLabel(info.mttr_hours) }),
            el('span', { class: 'vm-app-mttr-sub', text: info.total + (info.total === 1 ? ' outage' : ' outages') + (info.ongoing ? ' · ' + info.ongoing + ' ongoing' : '') })
        ]));
        info.environments.forEach(function (env) {
            envs.appendChild(el('li', { class: VM.envClass(env.type) }, [
                el('span', { class: 'vm-app-mttr-env vm-env ' + VM.envClass(env.type), text: env.type_label }),
                el('b', { text: env.mttr_hours === null ? '—' : hoursLabel(env.mttr_hours) }),
                el('span', { class: 'vm-app-mttr-sub', text: env.count + (env.count === 1 ? ' outage' : ' outages') + ' · ' + hoursLabel(env.downtime_hours) + ' down' })
            ]));
        });
        box.appendChild(el('p', { class: 'vm-app-mttr-cap', text: 'Mean time to recover' }));
        box.appendChild(envs);

        var table = el('table', { class: 'vm-table vm-app-outages' }, [
            el('thead', {}, [el('tr', {}, [
                el('th', { scope: 'col', text: 'Started' }), el('th', { scope: 'col', text: 'Environment' }),
                el('th', { scope: 'col', text: 'Deployment' }), el('th', { scope: 'col', class: 'is-num', text: 'Duration' })
            ])])
        ]);
        var body = el('tbody');
        info.items.forEach(function (item) {
            body.appendChild(el('tr', { class: item.ongoing ? 'is-ongoing' : '' }, [
                el('td', { title: item.started }, [item.when, el('span', { class: 'vm-app-outage-date', text: item.started })]),
                el('td', {}, [VM.envTag(item.type_label, item.type_label, { chip: true })]),
                el('td', { 'data-i18n-skip': true, text: item.deployment }),
                el('td', { class: 'is-num' }, [item.ongoing ? el('span', { class: 'vm-app-outage-live', text: 'Ongoing · ' + hoursLabel(item.duration_hours) }) : hoursLabel(item.duration_hours)])
            ]));
        });
        table.appendChild(body);
        box.appendChild(el('div', { class: 'vm-table-wrap' }, [table]));
        if (info.total > info.items.length) box.appendChild(el('p', { class: 'vm-muted', text: 'Showing the latest ' + info.items.length + ' of ' + info.total + '.' }));
    }

    // ---- Versions tab: the latest version with its changed part highlighted ----
    function renderLatestMark(data) {
        var node = document.getElementById('appLatestVersion');
        if (!node || !data.recent.length || !(window.VM && VM.versionChange)) return;
        var item = data.recent[0];
        node.textContent = '';
        node.appendChild(VM.versionChange(item.previous, item.version, { arrow: false }));
        if (item.previous) node.appendChild(el('span', { class: 'vm-latest-from', text: 'after ' + item.previous }));
    }

    // ---- Version rollout: how many deployments already run a version (or a newer one) ----
    var RELATION_TEXT = { exact: 'Runs it', newer: 'Runs a newer version', older: 'Still on an older version', unknown: 'No version reported' };
    function rolloutRing(reached, total) {
        var ns = 'http://www.w3.org/2000/svg';
        var r = 34, length = 2 * Math.PI * r;
        var svg = document.createElementNS(ns, 'svg');
        svg.setAttribute('viewBox', '0 0 84 84');
        svg.setAttribute('aria-hidden', 'true');
        [['vm-rollout-track', length], ['vm-rollout-arc' + (total && reached === total ? ' is-complete' : ''), total ? length * reached / total : 0]].forEach(function (part) {
            var circle = document.createElementNS(ns, 'circle');
            circle.setAttribute('class', part[0]);
            circle.setAttribute('cx', 42); circle.setAttribute('cy', 42); circle.setAttribute('r', r);
            circle.setAttribute('stroke-dasharray', part[1].toFixed(2) + ' ' + length.toFixed(2));
            svg.appendChild(circle);
        });
        return el('div', { class: 'vm-rollout-ring' }, [svg, el('span', { class: 'vm-rollout-count' }, [el('b', { text: String(reached) }), el('small', { text: '/' + total })])]);
    }

    function renderRollout(box, data) {
        var body = box.querySelector('.vm-rollout-body');
        body.textContent = '';
        if (!data.version) { body.appendChild(el('p', { class: 'vm-muted', text: 'No releases yet.' })); return; }
        if (!data.total) { body.appendChild(el('p', { class: 'vm-muted', text: 'No deployments yet. Add one on the Deployments tab.' })); return; }
        var summary = data.reached === data.total ? 'On every deployment' : data.reached ? data.reached + ' of ' + data.total + ' deployments' : 'Not deployed anywhere yet';
        var list = el('ul', { class: 'vm-rollout-list' });
        data.deployments.forEach(function (dep) {
            var name = dep.name && dep.name.toLowerCase() !== (dep.type_label || '').toLowerCase() ? dep.name : null;
            list.appendChild(el('li', { class: 'is-' + dep.relation, title: RELATION_TEXT[dep.relation] + (dep.down ? ' · health check failing' : '') + ' · checked ' + dep.checked }, [
                el('i', { 'aria-hidden': 'true' }),
                el('span', { class: 'vm-rollout-env' }, [VM.envTag(dep.type_label, dep.type_label, { chip: true }), name ? el('span', { class: 'vm-rollout-name', 'data-i18n-skip': true, text: name }) : null]),
                el('span', { class: 'vm-rollout-version', 'data-i18n-skip': true, text: dep.version || '—' }),
                el('span', { class: 'sr-only', text: '(' + RELATION_TEXT[dep.relation] + ')' })
            ]));
        });
        var notes = [];
        if (data.older) notes.push(data.older + ' on an older version');
        if (data.unknown) notes.push(data.unknown + ' without a reported version');
        body.appendChild(rolloutRing(data.reached, data.total));
        body.appendChild(el('div', { class: 'vm-rollout-main' }, [
            el('p', { class: 'vm-rollout-summary', text: summary }),
            notes.length ? el('p', { class: 'vm-rollout-note', text: notes.join(' · ') }) : null,
            list
        ]));
    }

    function loadRollout(box, version) {
        var body = box.querySelector('.vm-rollout-body');
        body.classList.add('is-loading');
        fetch('/api/application/' + appId + '/rollout?version=' + encodeURIComponent(version || ''), { credentials: 'same-origin', headers: { Accept: 'application/json' } })
            .then(function (response) { if (!response.ok) throw new Error(response.status); return response.json(); })
            .then(function (data) { renderRollout(box, data); })
            .catch(function () { body.textContent = ''; body.appendChild(el('p', { class: 'vm-muted', text: 'Could not load the rollout. Try again later.' })); })
            .then(function () { body.classList.remove('is-loading'); });
    }

    var rolloutCount = 0;
    function mountRollouts(versions) {
        document.querySelectorAll('[data-vm-rollout]').forEach(function (box) {
            box.textContent = '';
            var id = 'appRollout' + (++rolloutCount);
            var select = el('select', { id: id, 'aria-label': 'Version' });
            versions.forEach(function (number, index) {
                select.appendChild(el('option', { value: number, text: index ? number : number + ' (latest)' }));
            });
            box.appendChild(el('div', { class: 'vm-rollout-head' }, [
                el('div', {}, [
                    el('h3', { class: 'vm-rollout-title', text: 'Version rollout' }),
                    el('p', { class: 'vm-rollout-sub', text: 'Which deployments already run this version or a newer one.' })
                ]),
                versions.length ? el('div', { class: 'vm-rollout-pick' }, [select]) : null
            ]));
            box.appendChild(el('div', { class: 'vm-rollout-body' }));
            if (versions.length && window.VM && VM.searchSelect) VM.searchSelect(select, { placeholder: 'Find a version', empty: 'No versions found.' });
            select.addEventListener('change', function () { loadRollout(box, select.value); });
            loadRollout(box, versions[0] || '');
        });
    }

    function load(force) {
        if (loaded && !force) return;
        loaded = true;
        fetch('/api/application/' + appId + '/summary', { credentials: 'same-origin', headers: { Accept: 'application/json' } })
            .then(function (response) { if (!response.ok) throw new Error(response.status); return response.json(); })
            .then(function (data) {
                latestVersion = data.latest.version || '';
                renderStats(data);
                renderPipeline(data);
                renderHealth(data);
                renderRecent(data);
                renderFacts(data);
                versionChoices = data.versions || [];
                renderLatestMark(data);
                mountRollouts(versionChoices);
                renderOwnership(data);
                renderOutages(data);
            })
            .catch(function () {
                loaded = false;
                var box = document.getElementById('appPipeline');
                if (box) box.textContent = 'Could not load the summary. Refresh the page to try again.';
            });
    }

    window.VMAppSummary = { load: load };
    load();
}());
