/*
 * Live deployment status for every signed-in page.
 *
 * Polls /api/deployments/live every few seconds while the tab is visible (paused when hidden,
 * refreshed at once when it comes back), compares each deployment with the previous answer and
 *   - shows a toast when a deployment goes down, recovers or starts running another version;
 *   - keeps every [data-vm-live] badge up to date ("Live · checked 12 s ago", or "Offline");
 *   - calls the pages that subscribed:
 *       VM.live.on('overview', function (event) { ... })            // event.changes, event.deployments
 *       VM.live.on('app-details', fn, { applicationId: 12 })        // also event.applicationDeployments
 *     A key holds one subscriber: pages that load again replace theirs instead of adding another.
 */
(function (window, document) {
    'use strict';

    var DEFAULT_POLL = 10;
    var MAX_TOASTS = 3;
    var subscribers = {};
    var previous = null;       // id -> state from the last answer
    var lastAnswerAt = null;   // Date of the last good answer
    var latestCheck = null;    // newest last_checked_at among the deployments
    var poll = DEFAULT_POLL;
    var timer = null;
    var inFlight = false;
    var failed = false;
    var stopped = false;

    function signedIn() {
        return !!(document.body && document.body.getAttribute('data-username'));
    }

    function applicationScope() {
        var ids = Object.keys(subscribers).map(function (key) { return subscribers[key].applicationId; }).filter(Boolean);
        return ids.length ? ids[ids.length - 1] : null;
    }

    // Newest check of the scoped application we already passed on: the server sends its rows
    // again only after a newer one.
    var scopeSince = {};

    function label(state) {
        return state.application_name + ' · ' + state.name;
    }

    function isDown(state) { return state.health_status === 'unhealthy'; }
    function isUp(state) { return state.health_status === 'healthy' || state.health_status === 'reachable'; }

    function diff(deployments) {
        var changes = [];
        if (!previous) return changes;
        deployments.forEach(function (state) {
            var before = previous[state.id];
            if (!before) return;
            if (isDown(state) && !isDown(before)) changes.push({ kind: 'down', state: state, before: before });
            else if (isUp(state) && isDown(before)) changes.push({ kind: 'recovered', state: state, before: before });
            if (state.version && before.version && (state.version !== before.version || (state.commit_check === 'mismatch' && before.commit_check !== 'mismatch'))) changes.push({ kind: 'version', state: state, before: before });
            else if (state.last_checked_at !== before.last_checked_at) changes.push({ kind: 'checked', state: state, before: before });
        });
        return changes;
    }

    function announce(changes) {
        if (!window.VM || !VM.toast) return;
        var visible = changes.filter(function (change) { return change.kind !== 'checked'; });
        visible.slice(0, MAX_TOASTS).forEach(function (change) {
            var state = change.state;
            if (change.kind === 'down') {
                VM.toast({ type: 'error', title: label(state) + ' is down', text: state.last_error || 'The health check failed.', timeout: 8000 });
            } else if (change.kind === 'recovered') {
                VM.toast({ type: 'success', title: label(state) + ' recovered', text: 'Healthy again' + (state.response_ms != null ? ', answered in ' + state.response_ms + ' ms.' : '.') });
            } else if (change.kind === 'version') {
                if (state.release_relation === 'withdrawn') {
                    VM.toast({ type: 'warning', title: label(state) + ' runs ' + state.version + ', which was withdrawn',
                        text: 'Roll back to ' + state.latest + ', or undo the withdrawal of ' + state.version + '. See Overview > Needs attention.', timeout: 10000 });
                } else if (state.release_relation === 'ahead' || state.release_relation === 'unreleased') {
                    VM.toast({ type: 'warning', title: label(state) + ' runs ' + state.version + ', which was never released',
                        text: (state.release_relation === 'ahead' ? 'Newer than the latest release ' + state.latest + '. ' : '') + 'See Overview > Needs attention.', timeout: 10000 });
                } else if (state.commit_check === 'mismatch') {
                    VM.toast({ type: 'warning', title: label(state) + ' runs ' + state.version + ' built from another commit',
                        text: 'Released from ' + state.released_commit_short + ', running ' + state.commit_short + '. See Overview > Needs attention.', timeout: 10000 });
                } else if (state.release_relation === 'current') {
                    VM.toast({ type: 'success', title: label(state) + ' runs ' + state.version, text: 'The latest release. It ran ' + change.before.version + ' before.' });
                } else {
                    VM.toast({ type: 'info', title: label(state) + ' runs ' + state.version, text: 'It ran ' + change.before.version + ' before' + (state.latest ? '; the latest release is ' + state.latest + '.' : '.') });
                }
            }
        });
        if (visible.length > MAX_TOASTS) {
            VM.toast({ type: 'info', title: (visible.length - MAX_TOASTS) + ' more deployment changes', text: 'Open Overview or the application to see them.' });
        }
    }

    function ago(date) {
        var seconds = Math.max(0, Math.round((Date.now() - date.getTime()) / 1000));
        if (seconds < 60) return seconds + ' s ago';
        var minutes = Math.round(seconds / 60);
        if (minutes < 60) return minutes + ' min ago';
        return Math.round(minutes / 60) + ' h ago';
    }

    function paintBadges() {
        document.querySelectorAll('[data-vm-live]').forEach(function (badge) {
            if (!lastAnswerAt && !failed) { badge.hidden = true; return; }
            badge.hidden = false;
            badge.classList.toggle('is-offline', failed);
            badge.classList.toggle('is-paused', document.hidden);
            var text = failed ? 'Offline · retrying' : (latestCheck ? 'Live · checked ' + ago(latestCheck) : 'Live');
            badge.textContent = text;
            badge.title = failed
                ? 'Vermicelli did not answer the last status request.'
                : 'Deployment status updates every ' + poll + ' s while this tab is open.' + (lastAnswerAt ? ' Last update ' + ago(lastAnswerAt) + '.' : '');
        });
    }

    function schedule(seconds) {
        clearTimeout(timer);
        if (stopped) return;
        timer = setTimeout(tick, seconds * 1000);
    }

    function tick() {
        if (stopped || inFlight) return;
        if (document.hidden) { paintBadges(); return; }  // resumes on visibilitychange
        inFlight = true;
        var scope = applicationScope();
        var query = scope ? '?application_id=' + encodeURIComponent(scope) + (scopeSince[scope] ? '&since=' + encodeURIComponent(scopeSince[scope]) : '') : '';
        fetch('/api/deployments/live' + query, {
            credentials: 'same-origin', headers: { 'Accept': 'application/json' }
        }).then(function (response) {
            if (response.status === 401 || response.status === 403) { stopped = true; throw new Error('signed out'); }
            if (!response.ok) throw new Error('HTTP ' + response.status);
            return response.json();
        }).then(function (data) {
            failed = false;
            lastAnswerAt = new Date();
            poll = data.poll_seconds || DEFAULT_POLL;
            var deployments = data.deployments || [];
            var changes = diff(deployments);
            latestCheck = null;
            previous = {};
            deployments.forEach(function (state) {
                previous[state.id] = state;
                if (state.last_checked_at) {
                    var at = new Date(state.last_checked_at);
                    if (!latestCheck || at > latestCheck) latestCheck = at;
                }
            });
            if (scope && data.application_deployments) {
                scopeSince[scope] = data.application_deployments.reduce(function (newest, row) {
                    return row.last_checked_at && (!newest || row.last_checked_at > newest) ? row.last_checked_at : newest;
                }, null);
            }
            announce(changes);
            var event = { changes: changes, deployments: deployments, applicationDeployments: data.application_deployments || null };
            Object.keys(subscribers).forEach(function (key) {
                try { subscribers[key].fn(event); } catch (error) { if (window.console) console.error(error); }
            });
        }).catch(function () {
            if (!stopped) failed = true;
        }).then(function () {
            inFlight = false;
            paintBadges();
            schedule(failed ? Math.min(poll * 3, 60) : poll);
        });
    }

    function on(key, fn, options) {
        subscribers[key] = { fn: fn, applicationId: options && options.applicationId };
        if (options && options.applicationId) delete scopeSince[options.applicationId];
        if (options && options.applicationId) refresh();  // load this application's rows right away
    }

    function off(key) { delete subscribers[key]; }

    function refresh() {
        if (!stopped && !inFlight) { clearTimeout(timer); tick(); }
    }

    document.addEventListener('visibilitychange', function () {
        if (!document.hidden) refresh(); else paintBadges();
    });
    setInterval(paintBadges, 5000);

    window.VM = Object.assign(window.VM || {}, { live: { on: on, off: off, refresh: refresh } });

    if (signedIn()) {
        if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', tick);
        else tick();
    }
}(window, document));
