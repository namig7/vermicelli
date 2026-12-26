/*
 * Vermicelli UI runtime: Modal and Toast from the design system.
 *
 *   VM.toast({ title, text, type: 'success' | 'error' | 'warning' | 'info', timeout })
 *   VM.dialog({ title, text, icon, input, inputLabel, inputValue, inputAttributes,
 *               confirmButtonText, cancelButtonText, denyButtonText,
 *               showCancelButton, showDenyButton, danger, preConfirm })
 *     -> Promise<{ isConfirmed, isDenied, isDismissed, value }>
 *
 * window.Swal is a compatibility layer over these two for the existing
 * Swal.fire(...) call sites, so SweetAlert2 is no longer loaded.
 */
(function (window, document) {
    'use strict';

    /* Hairline icon names (static/js/vm-icons.js) for each notice type. */
    const ICONS = { success: 'circle-check', error: 'warning', warning: 'alert', info: 'info', question: 'help', close: 'x' };

    function el(tag, attrs, children) {
        const node = document.createElement(tag);
        Object.keys(attrs || {}).forEach(function (key) {
            const value = attrs[key];
            if (value === undefined || value === null || value === false) return;
            if (key === 'class') node.className = value;
            else if (key === 'text') node.textContent = value;
            else node.setAttribute(key, value === true ? '' : value);
        });
        (children || []).forEach(function (child) {
            if (child) node.appendChild(typeof child === 'string' ? document.createTextNode(child) : child);
        });
        return node;
    }

    function icon(name, extraClass) {
        return window.VM.icon(ICONS[name] || name, extraClass || 'vm-icon');
    }

    /* ---------- Toast ---------- */

    let region = null;
    let alertRegion = null;

    function ensureRegions() {
        if (region && document.body.contains(region)) return;
        region = el('div', { class: 'vm-toast-region', role: 'status', 'aria-live': 'polite' });
        alertRegion = el('div', { class: 'vm-toast-region', role: 'alert', 'aria-live': 'assertive', style: 'bottom:auto;top:max(16px, env(safe-area-inset-top, 0px))' });
        document.body.appendChild(region);
        document.body.appendChild(alertRegion);
    }

    function toast(options) {
        const opts = typeof options === 'string' ? { title: options } : (options || {});
        const type = ['success', 'error', 'warning', 'info'].indexOf(opts.type) >= 0 ? opts.type : 'info';
        const isError = type === 'error';
        const timeout = opts.timeout !== undefined ? opts.timeout : (isError ? 0 : 5000);
        ensureRegions();

        const colour = { success: 'var(--success)', error: 'var(--danger)', warning: 'var(--warning)', info: 'var(--info)' }[type];
        const iconWrap = el('span', { style: 'color:' + colour + ';display:inline-flex' }, [icon(type, 'vm-icon-md')]);
        const body = el('div', { class: 'vm-toast-body' }, [
            opts.title ? el('b', { text: opts.title }) : null,
            opts.text ? el('span', { text: opts.text }) : null
        ]);
        const close = el('button', { type: 'button', class: 'vm-icon-btn vm-icon-btn-sm vm-toast-close', 'aria-label': 'Dismiss notification' }, [icon('close', 'vm-icon')]);
        const node = el('div', { class: 'vm-toast' }, [iconWrap, body, close]);
        // Several requests that fail for one reason show one message.
        const key = [type, opts.title || '', opts.text || ''].join('|');
        node.dataset.toastKey = key;
        document.querySelectorAll('.vm-toast').forEach(function(shown) { if (shown.dataset.toastKey === key) shown.remove(); });

        let timer = null;
        function dismiss() {
            clearTimeout(timer);
            if (node.parentNode) node.parentNode.removeChild(node);
        }
        function arm() {
            if (timeout > 0) timer = setTimeout(dismiss, timeout);
        }
        close.addEventListener('click', dismiss);
        node.addEventListener('mouseenter', function () { clearTimeout(timer); });
        node.addEventListener('mouseleave', arm);
        node.addEventListener('focusin', function () { clearTimeout(timer); });
        node.addEventListener('focusout', arm);

        (isError ? alertRegion : region).appendChild(node);
        arm();
        return { dismiss: dismiss };
    }

    /* ---------- Modal ---------- */

    let dialogCounter = 0;

    function dialog(options) {
        const opts = options || {};
        return new Promise(function (resolve) {
            dialogCounter += 1;
            const id = 'vm-dialog-' + dialogCounter;
            const returnFocus = document.activeElement;
            const iconName = opts.icon && ICONS[opts.icon] ? opts.icon : null;

            const titleNode = el('h2', { id: id + '-title', text: opts.title || '' });
            const closeBtn = el('button', { type: 'button', class: 'vm-icon-btn', 'aria-label': 'Close' }, [icon('close', 'vm-icon')]);
            const head = el('div', { class: 'vm-modal-head' }, [
                el('div', { class: 'vm-modal-head-title' }, [
                    iconName ? el('span', { class: 'vm-modal-icon vm-modal-icon-' + iconName }, [icon(iconName)]) : null,
                    opts.subtitle ? el('div', { class: 'vm-modal-titles' }, [titleNode, el('p', { class: 'vm-modal-subtitle', text: opts.subtitle })]) : titleNode
                ]),
                closeBtn
            ]);

            const bodyChildren = [];
            if (opts.text) bodyChildren.push(el('p', { class: 'vm-modal-text', id: id + '-text', text: opts.text }));
            if (opts.content) bodyChildren.push(opts.content);  // a DOM node built by the caller

            let inputNode = null;
            const errorNode = el('p', { class: 'vm-error', id: id + '-error', role: 'alert', hidden: true });
            if (opts.input) {
                const inputAttrs = Object.assign({}, opts.inputAttributes || {}, {
                    class: 'vm-input',
                    id: id + '-input',
                    type: opts.input === 'password' ? 'password' : (opts.input === 'email' ? 'email' : 'text'),
                    'aria-describedby': id + '-error',
                    placeholder: opts.inputPlaceholder || null
                });
                inputNode = el('input', inputAttrs);
                if (opts.inputValue !== undefined && opts.inputValue !== null) inputNode.value = opts.inputValue;
                bodyChildren.push(el('div', { class: 'vm-field' }, [
                    el('label', { class: 'vm-label', for: id + '-input', text: opts.inputLabel || opts.title || 'Value' }),
                    inputNode,
                    errorNode
                ]));
            }
            const body = el('div', { class: 'vm-modal-body' }, bodyChildren);

            const danger = !!opts.danger;
            const confirmBtn = el('button', { type: 'submit', class: 'vm-btn ' + (danger ? 'vm-btn-danger' : 'vm-btn-primary'), text: opts.confirmButtonText || 'OK' });
            const denyBtn = opts.showDenyButton ? el('button', { type: 'button', class: 'vm-btn vm-btn-secondary', text: opts.denyButtonText || 'No' }) : null;
            const cancelBtn = opts.showCancelButton ? el('button', { type: 'button', class: 'vm-btn vm-btn-ghost', text: opts.cancelButtonText || 'Cancel' }) : null;
            const foot = el('div', { class: 'vm-modal-foot' }, [cancelBtn, denyBtn ? el('span', { class: 'vm-spacer' }) : null, denyBtn, confirmBtn]);

            const form = el('form', { method: 'dialog', novalidate: true }, [head, body.childNodes.length ? body : null, foot]);
            const node = el('dialog', {
                class: 'vm-modal' + (opts.wide ? ' vm-modal-wide' : '') + (opts.className ? ' ' + opts.className : ''),
                'aria-labelledby': id + '-title',
                'aria-describedby': opts.text ? id + '-text' : null
            }, [form]);

            let settled = false;
            function finish(result) {
                if (settled) return;
                settled = true;
                if (node.open) node.close();
                if (node.parentNode) node.parentNode.removeChild(node);
                if (returnFocus && typeof returnFocus.focus === 'function' && document.contains(returnFocus)) {
                    returnFocus.focus();
                }
                resolve(Object.assign({ isConfirmed: false, isDenied: false, isDismissed: false }, result));
            }
            function showError(message) {
                errorNode.textContent = message;
                errorNode.hidden = false;
                if (inputNode) {
                    inputNode.setAttribute('aria-invalid', 'true');
                    inputNode.focus();
                }
            }

            form.addEventListener('submit', function (event) {
                event.preventDefault();
                let value = inputNode ? inputNode.value : true;
                if (typeof opts.preConfirm === 'function') {
                    activeValidation = showError;
                    errorNode.hidden = true;
                    const checked = opts.preConfirm(value);
                    activeValidation = null;
                    if (checked === false || !errorNode.hidden) return;
                    if (checked !== undefined) value = checked;
                }
                finish({ isConfirmed: true, value: value });
            });
            if (denyBtn) denyBtn.addEventListener('click', function () { finish({ isDenied: true, value: false }); });
            if (cancelBtn) cancelBtn.addEventListener('click', function () { finish({ isDismissed: true, dismiss: 'cancel' }); });
            closeBtn.addEventListener('click', function () { finish({ isDismissed: true, dismiss: 'close' }); });
            node.addEventListener('cancel', function (event) {
                event.preventDefault();
                finish({ isDismissed: true, dismiss: 'esc' });
            });
            node.addEventListener('click', function (event) {
                if (event.target === node) finish({ isDismissed: true, dismiss: 'backdrop' });
            });

            document.body.appendChild(node);
            node.showModal();
            const initial = opts.initialFocus ? node.querySelector(opts.initialFocus) : null;
            (initial || inputNode || (danger && cancelBtn) || confirmBtn).focus({ preventScroll: true });
            if (inputNode && inputNode.select) inputNode.select();
        });
    }

    let activeValidation = null;

    /* ---------- SweetAlert2 compatibility ---------- */

    function wantsDanger(options) {
        const custom = options.customClass || {};
        return /btn-danger/.test(custom.confirmButton || '') || options.icon === 'warning' && /delete|remove|restore|revoke/i.test(options.confirmButtonText || '');
    }

    const Swal = {
        fire: function (titleOrOptions, text, iconName) {
            const options = typeof titleOrOptions === 'object' && titleOrOptions !== null
                ? titleOrOptions
                : { title: titleOrOptions, text: text, icon: iconName };
            const isNotice = !options.showCancelButton && !options.showDenyButton && !options.input && !options.preConfirm;
            if (isNotice && (options.icon === 'success' || options.icon === 'error')) {
                toast({
                    type: options.icon,
                    title: options.text ? (options.title || '').replace(/!+$/, '') : '',
                    text: options.text || options.title || ''
                });
                return Promise.resolve({ isConfirmed: true, isDenied: false, isDismissed: false, value: true });
            }
            return dialog(Object.assign({}, options, { danger: wantsDanger(options) }));
        },
        showValidationMessage: function (message) {
            if (activeValidation) activeValidation(message);
        },
        isVisible: function () {
            return !!document.querySelector('dialog.vm-modal[open]');
        }
    };

    /* ---------- Legacy overlay modals ----------
     * Pages still contain hand-built "fixed inset-0" overlays toggled with the
     * "hidden" class. Give each one dialog semantics while open: role/aria-modal,
     * a label, initial focus, a Tab focus trap, Esc to close and focus return.
     */
    const FOCUSABLE = 'a[href], button:not([disabled]), input:not([disabled]):not([type="hidden"]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';
    const openOverlays = [];
    let overlayCounter = 0;

    function isLegacyOverlay(node) {
        return node && node.nodeType === 1 && node.classList.contains('fixed') && node.classList.contains('inset-0') && node.tagName !== 'DIALOG';
    }
    function overlayVisible(node) {
        return !node.classList.contains('hidden') && window.getComputedStyle(node).display !== 'none';
    }
    function focusables(node) {
        return Array.prototype.filter.call(node.querySelectorAll(FOCUSABLE), function (item) {
            return item.offsetParent !== null || window.getComputedStyle(item).position === 'fixed';
        });
    }
    function closeControl(node) {
        const buttons = node.querySelectorAll('button, [role="button"], a');
        for (let i = 0; i < buttons.length; i += 1) {
            const button = buttons[i];
            const label = (button.getAttribute('aria-label') || button.getAttribute('title') || button.id || '').toLowerCase();
            if (/close|cancel|dismiss/.test(label)) return button;
        }
        for (let i = 0; i < buttons.length; i += 1) {
            if (/^\s*(cancel|close)\s*$/i.test(buttons[i].textContent || '')) return buttons[i];
        }
        return null;
    }
    function onOverlayOpen(node) {
        if (openOverlays.some(function (entry) { return entry.node === node; })) return;
        node.setAttribute('role', 'dialog');
        node.setAttribute('aria-modal', 'true');
        if (!node.getAttribute('aria-labelledby') && !node.getAttribute('aria-label')) {
            const heading = node.querySelector('h1, h2, h3, h4');
            if (heading) {
                if (!heading.id) { overlayCounter += 1; heading.id = 'vm-overlay-title-' + overlayCounter; }
                node.setAttribute('aria-labelledby', heading.id);
            }
        }
        openOverlays.push({ node: node, returnFocus: document.activeElement });
        window.setTimeout(function () {
            if (node.contains(document.activeElement)) return;
            const target = focusables(node)[0];
            if (target) target.focus({ preventScroll: true });
            else { node.setAttribute('tabindex', '-1'); node.focus({ preventScroll: true }); }
        }, 30);
    }
    function onOverlayClose(node) {
        const index = openOverlays.findIndex(function (entry) { return entry.node === node; });
        if (index < 0) return;
        const entry = openOverlays.splice(index, 1)[0];
        const target = entry.returnFocus;
        if (target && document.contains(target) && typeof target.focus === 'function' && !document.querySelector('dialog[open]')) {
            target.focus();
        }
    }
    function topOverlay() {
        for (let i = openOverlays.length - 1; i >= 0; i -= 1) {
            if (document.contains(openOverlays[i].node) && overlayVisible(openOverlays[i].node)) return openOverlays[i].node;
        }
        return null;
    }
    function watchOverlays() {
        if (!('MutationObserver' in window) || !document.body) return;
        new MutationObserver(function (mutations) {
            mutations.forEach(function (mutation) {
                if (mutation.type === 'attributes' && isLegacyOverlay(mutation.target)) {
                    if (overlayVisible(mutation.target)) onOverlayOpen(mutation.target);
                    else onOverlayClose(mutation.target);
                } else if (mutation.type === 'childList') {
                    for (let i = openOverlays.length - 1; i >= 0; i -= 1) {
                        if (!document.contains(openOverlays[i].node)) openOverlays.splice(i, 1);
                    }
                }
            });
        }).observe(document.body, { subtree: true, childList: true, attributes: true, attributeFilter: ['class', 'style'] });

        document.addEventListener('keydown', function (event) {
            if (document.querySelector('dialog[open]')) return;
            const node = topOverlay();
            if (!node) return;
            if (event.key === 'Escape') {
                window.setTimeout(function () {
                    if (!overlayVisible(node)) return;
                    const control = closeControl(node);
                    if (control) control.click();
                    else node.classList.add('hidden');
                }, 0);
            } else if (event.key === 'Tab') {
                const items = focusables(node);
                if (!items.length) { event.preventDefault(); return; }
                const first = items[0];
                const last = items[items.length - 1];
                if (!node.contains(document.activeElement)) { event.preventDefault(); first.focus(); }
                else if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
                else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
            }
        });
    }
    const IB_SKIP = '.vm-ib, .vm-icon-btn, .vm-avatar, .vm-search-trigger, .vm-segmented button, .theme-toggle-button, [role="switch"], [role="tab"], .vm-tab, .toggle-version-increment-enabled, [data-no-ib]';
    function tagIconButtons(root) {
        const scope = root && root.querySelectorAll ? root : document;
        scope.querySelectorAll('button, a.btn, [role="button"]').forEach(function (el) {
            if (el.classList.contains('vm-ib') || el.matches(IB_SKIP)) return;
            if (!el.querySelector('svg')) return;
            if ((el.textContent || '').trim()) return;
            if (el.querySelector('span[class*="absolute"], span[class*="rounded-full"]')) return;
            el.classList.add('vm-ib');
            const label = (el.getAttribute('aria-label') || el.getAttribute('title') || '').toLowerCase();
            if (/delete|remove|revoke/.test(label)) el.classList.add('vm-ib-danger');
        });
    }
    function watchIconButtons() {
        tagIconButtons(document);
        let timer = null;
        new MutationObserver(function () {
            clearTimeout(timer);
            timer = setTimeout(function () { tagIconButtons(document); }, 30);
        }).observe(document.body, { childList: true, subtree: true });
    }
    function start() { watchOverlays(); watchIconButtons(); }
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
    else start();

    /* "Project / Application" label. Inline by default; { stack: true } puts the project on its own
       line for narrow places. Without a project only the application name is shown. */
    function appLabel(projectName, appName, options) {
        options = options || {};
        const label = el('span', { class: 'vm-app-label' + (options.stack ? ' vm-app-label-stack' : ''), 'data-i18n-skip': true });
        if (projectName) label.appendChild(el('span', { class: 'vm-app-label-project', text: projectName + ' /' }));
        label.appendChild(el('span', { class: 'vm-app-label-name', text: appName || '' }));
        return label;
    }

    /* Version change with the changed part highlighted in the colour of its kind
       (major = crust, minor = golden, patch = boiled), e.g. 4.2.7 → 4.[3].0.
       The kind is also given as text for screen readers and on hover. */
    const SEGMENT_KIND = ['major', 'minor', 'patch'];
    const SEGMENT_NAME = { major: 'Major', minor: 'Minor', patch: 'Patch', pre: 'Pre-release' };
    function splitVersion(version) {
        const text = String(version || '');
        const cut = text.search(/[-+]/);
        return { core: (cut < 0 ? text : text.slice(0, cut)).split('.'), suffix: cut < 0 ? '' : text.slice(cut) };
    }
    function versionSegment(previous, version) {
        if (!previous) return null;
        const a = splitVersion(previous), b = splitVersion(version);
        for (let i = 0; i < b.core.length; i += 1) {
            if (a.core[i] !== b.core[i]) return { index: i, kind: SEGMENT_KIND[i] || 'patch' };
        }
        return a.suffix !== b.suffix ? { index: -1, kind: 'pre' } : null;
    }
    function versionMarked(version, change) {
        const node = el('span', { class: 'vm-ver' });
        if (!change) { node.textContent = version || ''; return node; }
        const parts = splitVersion(version);
        parts.core.forEach(function (part, i) {
            if (i) node.appendChild(document.createTextNode('.'));
            if (i === change.index) node.appendChild(el('mark', { class: 'vm-ver-seg is-' + change.kind, text: part }));
            else node.appendChild(document.createTextNode(part));
        });
        if (parts.suffix) {
            if (change.index === -1) node.appendChild(el('mark', { class: 'vm-ver-seg is-pre', text: parts.suffix }));
            else node.appendChild(document.createTextNode(parts.suffix));
        }
        return node;
    }
    // options.arrow === false shows only the new version (still highlighted).
    function versionChange(previous, version, options) {
        options = options || {};
        const change = versionSegment(previous, version);
        const wrap = el('span', { class: 'vm-ver-change', title: change ? SEGMENT_NAME[change.kind] + ' release' : (previous ? '' : 'First release') });
        if (previous && options.arrow !== false) {
            wrap.appendChild(el('span', { class: 'vm-ver vm-ver-from', text: previous }));
            wrap.appendChild(el('span', { class: 'vm-ver-arrow', 'aria-hidden': 'true', text: '→' }));
        }
        wrap.appendChild(versionMarked(version, change));
        if (change) wrap.appendChild(el('span', { class: 'sr-only', text: ' (' + SEGMENT_NAME[change.kind] + ')' }));
        return wrap;
    }

    /* Uptime rings: one ring per environment type (Production outermost). environments come from
       the API as [{type, type_label, percent, checks}], Production first. */
    const RING_SHORT = { production: 'Prod', staging: 'Stage', testing: 'Test', development: 'Dev' };
    function uptimeRings(environments, options) {
        options = options || {};
        const list = (environments || []).slice(0, 4);
        if (!list.length) return null;
        const ns = 'http://www.w3.org/2000/svg';
        function svgEl(tag, attrs) {
            const node = document.createElementNS(ns, tag);
            Object.keys(attrs).forEach(function (key) { node.setAttribute(key, attrs[key]); });
            return node;
        }
        const svg = svgEl('svg', { viewBox: '0 0 68 68', 'aria-hidden': 'true' });
        const legend = el('ul');
        list.forEach(function (env, i) {
            const r = 31 - i * 7.5;
            const length = 2 * Math.PI * r;
            const type = RING_SHORT[env.type] ? env.type : 'other';
            svg.appendChild(svgEl('circle', { class: 'vm-ring-track', cx: 34, cy: 34, r: r }));
            const arc = svgEl('circle', { class: 'vm-ring-arc env-' + type, cx: 34, cy: 34, r: r,
                'stroke-dasharray': (length * Math.max(0, Math.min(100, env.percent)) / 100).toFixed(2) + ' ' + length.toFixed(2) });
            svg.appendChild(arc);
            // The arc is drawn like the Deployments up bars: outline, a lighter fill of the same color, a centre line.
            ['vm-ring-core env-' + type, 'vm-ring-mid env-' + type].forEach(function (cls) {
                svg.appendChild(svgEl('circle', { class: cls, cx: 34, cy: 34, r: r, 'stroke-dasharray': arc.getAttribute('stroke-dasharray') }));
            });
            const percent = env.percent >= 99.95 ? '100' : env.percent.toFixed(env.percent >= 99 ? 2 : 1);
            legend.appendChild(el('li', { class: 'vm-env env-' + type, title: env.type_label + ': ' + percent + '% of ' + env.checks.toLocaleString('en-US') + ' checks passed' }, [
                RING_SHORT[env.type] || env.type_label, el('b', { text: percent + '%' })
            ]));
        });
        return el('div', { class: 'vm-rings', role: 'img', 'aria-label': options.label || ('Uptime by environment: ' + list.map(function (env) { return env.type_label + ' ' + env.percent + '%'; }).join(', ')) }, [svg, legend]);
    }

    /* "What ships": the releases between what a deployment runs and the latest version, with notes,
       ready to copy as Markdown for a release meeting or chat. */
    // opts.compare: two arbitrary versions were picked, so describe the range rather than a deployment.
    function showChanges(appId, appName, fromVersion, toVersion, opts) {
        const compare = !!(opts && opts.compare);
        const content = el('div', { class: 'vm-changes' }, [el('p', { class: 'vm-changes-note', text: 'Loading…' })]);
        let markdown = '';
        dialog({
            title: (appName ? appName + ': ' : '') + (fromVersion || '…') + ' → ' + (toVersion || 'latest'),
            content: content,
            wide: true,
            confirmButtonText: 'Copy as Markdown',
            showCancelButton: true,
            cancelButtonText: 'Close',
            preConfirm: function () {
                if (!markdown) return false;
                if (navigator.clipboard) navigator.clipboard.writeText(markdown).then(function () { toast({ title: 'Copied', type: 'success', timeout: 2000 }); });
                return true;
            }
        });
        const query = new URLSearchParams({ from: fromVersion || '', to: toVersion || '' });
        fetch('/api/application/' + encodeURIComponent(appId) + '/changes?' + query.toString(), { headers: { Accept: 'application/json' } })
            .then(function (response) { return response.json().then(function (body) { return { ok: response.ok, body: body }; }); })
            .then(function (result) {
                content.textContent = '';
                if (!result.ok) {
                    content.appendChild(el('p', { class: 'vm-error', text: result.body.error || 'Could not load the changes.' }));
                    return;
                }
                markdown = result.body.markdown || '';
                const versions = result.body.versions || [];
                content.appendChild(el('p', { class: 'vm-changes-note', text: compare
                    ? (versions.length ? versions.length + (versions.length === 1 ? ' release' : ' releases') + ' in this range, newest first.' : 'No releases in this range.')
                    : versions.length
                    ? versions.length + (versions.length === 1 ? ' release' : ' releases') + ' not yet on this deployment, newest first.'
                    : 'Nothing to ship: this deployment already runs the latest release.' }));
                const list = el('ol', { class: 'vm-changes-list' });
                versions.forEach(function (version) {
                    const head = el('div', { class: 'vm-changes-head' }, [
                        el('span', { class: 'vm-changes-version', text: version.number }),
                        version.segment ? el('span', { class: 'vm-badge vm-seg-' + version.segment, text: version.segment_label }) : null,
                        el('span', { class: 'vm-changes-meta', text: [version.date, version.actor].filter(Boolean).join(' · ') }),
                        version.commit_url ? el('a', { class: 'vm-changes-commit', href: version.commit_url, target: '_blank', rel: 'noopener noreferrer', text: version.commit_short })
                            : (version.commit_short ? el('code', { class: 'vm-changes-commit', text: version.commit_short }) : null)
                    ]);
                    list.appendChild(el('li', {}, [head, version.notes ? el('p', { class: 'vm-changes-notes', text: version.notes, 'data-i18n-skip': true }) : null]));
                });
                content.appendChild(list);
                if (result.body.compare_url) {
                    content.appendChild(el('p', { class: 'vm-changes-note' }, [el('a', { href: result.body.compare_url, target: '_blank', rel: 'noopener noreferrer', text: 'Compare the commits in the repository' })]));
                }
            })
            .catch(function () {
                content.textContent = '';
                content.appendChild(el('p', { class: 'vm-error', text: 'Could not load the changes.' }));
            });
    }

    // Any element with data-ships-app opens the "what ships" changelog (behind chips, deployment rows).
    document.addEventListener('click', function (event) {
        const trigger = event.target.closest && event.target.closest('[data-ships-app]');
        if (!trigger) return;
        event.preventDefault();
        event.stopPropagation();
        showChanges(trigger.getAttribute('data-ships-app'), trigger.getAttribute('data-ships-name') || '', trigger.getAttribute('data-ships-from') || '', trigger.getAttribute('data-ships-to') || '');
    });

    function shipsAttrs(appId, appName, fromVersion, toVersion) {
        return { 'data-ships-app': String(appId), 'data-ships-name': appName || '', 'data-ships-from': fromVersion || '', 'data-ships-to': toVersion || '' };
    }


    /* Searchable select: VM.searchSelect(selectElement) keeps the native <select> as the value
       holder (hidden) and shows a button with a filterable list next to it. Change events still
       fire on the <select>. Call .refresh() after replacing the select's options. */
    var searchSelectCount = 0;
    function searchSelect(select, options) {
        if (!select) return null;
        if (select._vmSearchSelect) { select._vmSearchSelect.refresh(); return select._vmSearchSelect; }
        options = options || {};
        var id = 'vmss' + (++searchSelectCount);
        var wrap = document.createElement('div');
        wrap.className = 'vm-ss' + (options.className ? ' ' + options.className : '');
        var button = document.createElement('button');
        button.type = 'button';
        button.className = 'vm-ss-button';
        button.setAttribute('data-no-ib', '');
        button.setAttribute('aria-haspopup', 'listbox');
        button.setAttribute('aria-expanded', 'false');
        if (select.getAttribute('aria-label')) button.setAttribute('aria-label', select.getAttribute('aria-label'));
        var current = document.createElement('span');
        current.className = 'vm-ss-value';
        button.appendChild(current);
        button.insertAdjacentHTML('beforeend', window.VM.iconHtml('chevron-down', 'vm-ss-caret'));
        var panel = document.createElement('div');
        panel.className = 'vm-ss-panel';
        panel.hidden = true;
        var search = document.createElement('input');
        search.type = 'search';
        search.className = 'vm-ss-search';
        search.placeholder = options.placeholder || 'Type to filter...';
        search.setAttribute('aria-label', options.placeholder || 'Type to filter...');
        search.setAttribute('aria-controls', id);
        search.autocomplete = 'off';
        var list = document.createElement('ul');
        list.className = 'vm-ss-list';
        list.id = id;
        list.setAttribute('role', 'listbox');
        var searchable = options.search !== undefined ? !!options.search : select.options.length > 7;
        if (searchable) panel.appendChild(search);
        else panel.classList.add('is-plain');
        panel.appendChild(list);
        // Keep the select's place in the layout: full width stays full width, otherwise at least as wide.
        var parentWidth = select.parentNode && select.parentNode.clientWidth;
        var ownWidth = select.offsetWidth;
        if (ownWidth && parentWidth && ownWidth >= parentWidth - 2) wrap.classList.add('vm-ss-block');
        else if (ownWidth) wrap.style.minWidth = ownWidth + 'px';
        select.parentNode.insertBefore(wrap, select);
        wrap.appendChild(select);
        wrap.appendChild(button);
        wrap.appendChild(panel);
        select.classList.add('vm-ss-native');
        select.tabIndex = -1;
        select.setAttribute('aria-hidden', 'true');
        var active = -1;

        function items() { return Array.prototype.slice.call(list.querySelectorAll('[role="option"]')); }
        function setActive(index) {
            var all = items();
            if (!all.length) { active = -1; return; }
            active = Math.max(0, Math.min(index, all.length - 1));
            all.forEach(function (item, i) { item.classList.toggle('is-active', i === active); });
            all[active].scrollIntoView({ block: 'nearest' });
            search.setAttribute('aria-activedescendant', all[active].id);
        }
        function renderList() {
            var term = search.value.trim().toLowerCase();
            list.textContent = '';
            var shown = 0;
            Array.prototype.forEach.call(select.options, function (option, index) {
                if (term && option.value === '' ) return;
                if (term && option.text.toLowerCase().indexOf(term) === -1) return;
                var item = document.createElement('li');
                item.id = id + '-' + index;
                item.setAttribute('role', 'option');
                item.className = 'vm-ss-option';
                item.dataset.value = option.value;
                item.setAttribute('aria-selected', option.value === select.value ? 'true' : 'false');
                if (option.disabled) { item.setAttribute('aria-disabled', 'true'); item.classList.add('is-disabled'); }
                item.textContent = option.text;
                if (option.dataset.nest !== undefined) {
                    item.insertAdjacentHTML('afterbegin', nestSvg(option.dataset.nest ? option.dataset.nest.split(',') : [], 20));
                    item.classList.add('has-nest');
                }
                list.appendChild(item);
                shown += 1;
            });
            if (!shown) {
                var none = document.createElement('li');
                none.className = 'vm-ss-empty';
                none.textContent = options.empty || 'Nothing found.';
                list.appendChild(none);
            }
            var selectedIndex = items().findIndex(function (item) { return item.getAttribute('aria-selected') === 'true'; });
            setActive(term ? 0 : Math.max(0, selectedIndex));
        }
        function refresh() {
            var option = select.options[select.selectedIndex];
            current.textContent = option ? option.text : '';
            button.title = current.textContent;
            if (option && option.dataset.nest !== undefined) current.insertAdjacentHTML('afterbegin', nestSvg(option.dataset.nest ? option.dataset.nest.split(',') : [], 18));
            current.classList.toggle('has-nest', !!(option && option.dataset.nest !== undefined));
            button.disabled = select.disabled;
            wrap.hidden = select.hidden || select.classList.contains('hidden');
            if (!panel.hidden) renderList();
        }
        function open() {
            if (!panel.hidden) return;
            panel.hidden = false;
            wrap.classList.add('is-open');
            button.setAttribute('aria-expanded', 'true');
            search.value = '';
            renderList();
            if (searchable) search.focus(); else list.focus();
            document.addEventListener('mousedown', outside, true);
        }
        function close(focusButton) {
            if (panel.hidden) return;
            panel.hidden = true;
            wrap.classList.remove('is-open');
            button.setAttribute('aria-expanded', 'false');
            document.removeEventListener('mousedown', outside, true);
            if (focusButton) button.focus();
        }
        function outside(event) { if (!wrap.contains(event.target)) close(false); }
        function choose(value) {
            var changed = select.value !== value;
            select.value = value;
            refresh();
            close(true);
            if (changed) select.dispatchEvent(new Event('change', { bubbles: true }));
        }
        button.addEventListener('click', function () { if (panel.hidden) open(); else close(true); });
        button.addEventListener('keydown', function (event) {
            if (event.key === 'ArrowDown' || event.key === 'ArrowUp') { event.preventDefault(); open(); }
        });
        search.addEventListener('input', renderList);
        function keys(event) {
            if (event.key === 'ArrowDown') { event.preventDefault(); setActive(active + 1); }
            else if (event.key === 'ArrowUp') { event.preventDefault(); setActive(active - 1); }
            else if (event.key === 'Enter') { event.preventDefault(); var all = items(); if (all[active] && all[active].getAttribute('aria-disabled') !== 'true') choose(all[active].dataset.value); }
            else if (event.key === 'Escape') { event.preventDefault(); close(true); }
            else if (event.key === 'Tab') { close(false); }
        }
        search.addEventListener('keydown', keys);
        list.addEventListener('keydown', keys);
        list.addEventListener('mousedown', function (event) { event.preventDefault(); });
        list.addEventListener('click', function (event) {
            var item = event.target.closest('[role="option"]');
            if (item && item.getAttribute('aria-disabled') !== 'true') choose(item.dataset.value);
        });
        select.addEventListener('change', refresh);
        // Options replaced, disabled or hidden by other scripts: keep the button in step.
        new MutationObserver(function () { queueRefresh(select); }).observe(select, { childList: true, subtree: true, attributes: true, attributeFilter: ['disabled', 'hidden', 'class', 'label'], characterData: true });
        // Layout classes of the select (width, margins) move to the wrapper.
        (select.getAttribute('class') || '').split(/\s+/).forEach(function (name) {
            if (/^(w-|max-w-|min-w-|mt-|mb-|ml-|mr-|flex-1|grow|block$)/.test(name)) wrap.classList.add(name);
        });
        if (/(^|\s)(w-full|block)(\s|$)/.test(select.getAttribute('class') || '')) wrap.classList.add('vm-ss-block');
        var api = { refresh: refresh, open: open, close: close, element: wrap };
        select._vmSearchSelect = api;
        refresh();
        return api;
    }


    // Project health ring: the project's applications grouped by state, one arc per group sized
    // by its count, drawn as a pasta ring (outline, light fill, centre line) like the uptime rings.
    // states: 'ok' | 'behind' | 'down' | 'none' per application.
    var NEST_ORDER = ['down', 'behind', 'ok', 'none'];
    function nestCounts(states) {
        var counts = { ok: 0, behind: 0, down: 0, none: 0 };
        (states || []).forEach(function (state) { counts[counts[state] === undefined ? 'none' : state] += 1; });
        return counts;
    }
    function nestSvg(states, size) {
        size = size || 20;
        var counts = nestCounts(states), n = (states || []).length;
        var big = size >= 64, c = 50, r = big ? 40 : 36, w = big ? 11 : 20;
        var parts = [];
        NEST_ORDER.forEach(function (state) { if (counts[state]) parts.push(counts[state] + ' ' + state); });
        var label = n ? n + (n === 1 ? ' application' : ' applications') : 'No applications';
        var body = '';
        if (!n) {
            body = '<circle cx="50" cy="50" r="' + r + '" class="vm-nest-empty" stroke-width="' + (big ? 3 : 8) + '"/>';
        } else {
            var groups = NEST_ORDER.filter(function (state) { return counts[state]; });
            var gap = groups.length > 1 ? (big ? 0.07 : 0.32) : 0, start = -Math.PI / 2;
            groups.forEach(function (state) {
                var sweep = counts[state] / n * 2 * Math.PI;
                var a0 = start + gap / 2, a1 = start + sweep - gap / 2;
                start += sweep;
                var d;
                if (groups.length === 1) {
                    d = 'M50 ' + (50 - r) + ' A' + r + ' ' + r + ' 0 1 1 49.99 ' + (50 - r);
                } else {
                    d = 'M' + (c + r * Math.cos(a0)).toFixed(2) + ' ' + (c + r * Math.sin(a0)).toFixed(2) + ' A' + r + ' ' + r + ' 0 ' + (a1 - a0 > Math.PI ? 1 : 0) + ' 1 ' + (c + r * Math.cos(a1)).toFixed(2) + ' ' + (c + r * Math.sin(a1)).toFixed(2);
                }
                body += '<path d="' + d + '" class="vm-nest-arc is-' + state + '" stroke-width="' + w + '"/>';
                if (big) {
                    body += '<path d="' + d + '" class="vm-nest-fill is-' + state + '" stroke-width="' + (w - 5) + '"/>';
                    body += '<path d="' + d + '" class="vm-nest-core" stroke-width="1.4"/>';
                }
            });
        }
        return '<svg class="vm-nest' + (big ? ' is-big' : '') + '" viewBox="0 0 100 100" width="' + size + '" height="' + size + '" role="img" aria-label="' + label + '">' + body + '</svg>';
    }

    // Worst deployment state of an application, as a nest state.
    var NEST_RANK = { down: 4, behind: 3, unknown: 2, unchecked: 1, current: 0 };
    function nestState(deployments) {
        var worst = null;
        (deployments || []).forEach(function (dep) {
            if (worst === null || (NEST_RANK[dep.state] || 0) > (NEST_RANK[worst] || 0)) worst = dep.state;
        });
        return worst === 'down' ? 'down' : worst === 'behind' ? 'behind' : worst === 'current' ? 'ok' : 'none';
    }


    /* Every <select> in the app uses the same dropdown (VM.searchSelect): upgraded as soon as it
       appears. A select keeps its native look only with data-native, multiple or size > 1.
       Values set by scripts (select.value, selectedIndex, option.selected, jQuery .val()) are
       mirrored on the button. */
    var refreshQueue = new Set();
    function queueRefresh(select) {
        if (!select || !select._vmSearchSelect) return;
        if (!refreshQueue.size) Promise.resolve().then(function () {
            refreshQueue.forEach(function (item) { if (item._vmSearchSelect) item._vmSearchSelect.refresh(); });
            refreshQueue.clear();
        });
        refreshQueue.add(select);
    }
    function hookSetter(proto, prop, ownerOf) {
        var desc = Object.getOwnPropertyDescriptor(proto, prop);
        if (!desc || !desc.set || desc.set._vmHooked) return;
        var setter = function (value) { desc.set.call(this, value); queueRefresh(ownerOf(this)); };
        setter._vmHooked = true;
        Object.defineProperty(proto, prop, { get: desc.get, set: setter, configurable: true, enumerable: desc.enumerable });
    }
    hookSetter(HTMLSelectElement.prototype, 'value', function (node) { return node; });
    hookSetter(HTMLSelectElement.prototype, 'selectedIndex', function (node) { return node; });
    hookSetter(HTMLOptionElement.prototype, 'selected', function (node) { return node.parentNode && node.closest ? node.closest('select') : null; });

    function upgradeSelect(select) {
        if (select._vmSearchSelect || select.multiple || select.size > 1 || select.hasAttribute('data-native') || select.closest('[data-native-selects]')) return;
        searchSelect(select);
    }
    function upgradeAll(root) {
        if (root.tagName === 'SELECT') { upgradeSelect(root); return; }
        if (root.querySelectorAll) Array.prototype.forEach.call(root.querySelectorAll('select'), upgradeSelect);
    }
    function startUpgrades() {
        upgradeAll(document.body);
        new MutationObserver(function (records) {
            records.forEach(function (record) {
                Array.prototype.forEach.call(record.addedNodes, function (node) { if (node.nodeType === 1) upgradeAll(node); });
            });
        }).observe(document.body, { childList: true, subtree: true });
    }
    if (document.body) startUpgrades(); else document.addEventListener('DOMContentLoaded', startUpgrades);

    // One escaper for the whole platform: null/undefined become '', numbers (0 included) are kept.
    var HTML_ESCAPES = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#039;' };
    // The dot next to a person: green only once they can sign in, an orange ring while they still have to
    // accept the invitation or confirm the address, grey when disabled.
    const USER_STATES = { active: 'Active', invited: 'Invited', unconfirmed: 'Email not confirmed', disabled: 'Disabled' };
    function userDot(user) {
        const state = USER_STATES[user.state] ? user.state : (user.is_active === false ? 'disabled' : 'active');
        return `<span class="user-status-dot is-${state}" title="${USER_STATES[state]}" aria-label="${USER_STATES[state]}"></span>`;
    }

    function escapeHtml(value) {
        return (value == null ? '' : String(value)).replace(/[&<>"']/g, function (ch) { return HTML_ESCAPES[ch]; });
    }

    /* Discrete range picker in the segmented look of the platform's switches (.vm-period): a strip
       of labelled stops with the chosen span raised on it. Both ends are always at least one stop apart.
         var picker = VM.rangeSlider(container, {
             stops: [{ value: 'development', label: 'Dev', title: 'Development' }, ...],
             from: 'staging', to: 'production', label: 'Environments',
             onChange: function (from, to) { ... }   // stop values; not called by set()
         });
         picker.set(from, to);  picker.value() -> { from, to }
       Click a stop outside the span to stretch it there, or inside it to move the nearer end; drag
       an end; or focus an end's grip (Tab) and use the arrows, Home and End.
       Styles: .vm-slider in components.css. */
    function rangeSlider(container, options) {
        var stops = (options.stops || []).slice();
        var count = stops.length;
        var last = count - 1;
        var indexOf = function (value, fallback) {
            for (var i = 0; i < count; i++) if (stops[i].value === value) return i;
            return fallback;
        };
        var state = { from: 0, to: last };
        var onChange = options.onChange || function () {};

        container.textContent = '';
        container.classList.add('vm-slider');
        container.setAttribute('role', 'group');
        if (options.label) container.setAttribute('aria-label', options.label);
        container.style.setProperty('--vm-slider-n', String(count));

        var span = el('span', { class: 'vm-slider-span', 'aria-hidden': 'true' });
        var arrow = el('span', { class: 'vm-slider-arrow', 'aria-hidden': 'true', text: '→' });
        var cells = stops.map(function (stop, i) {
            return el('span', { class: 'vm-slider-stop', 'data-index': String(i), title: stop.title || null, text: stop.label });
        });
        var grips = ['from', 'to'].map(function (which) {
            return el('span', {
                class: 'vm-slider-grip', role: 'slider', tabindex: '0', 'data-end': which,
                'aria-label': which === 'from' ? (options.fromLabel || 'From') : (options.toLabel || 'To'),
                'aria-valuemin': '0', 'aria-valuemax': String(last)
            });
        });
        [span].concat(cells, [arrow], grips).forEach(function (node) { container.appendChild(node); });

        function paint() {
            container.style.setProperty('--vm-slider-from', String(state.from));
            container.style.setProperty('--vm-slider-to', String(state.to));
            container.classList.toggle('is-adjacent', state.to - state.from === 1);
            cells.forEach(function (cell, i) {
                cell.classList.toggle('is-in', i >= state.from && i <= state.to);
                cell.classList.toggle('is-end', i === state.from || i === state.to);
            });
            grips.forEach(function (grip) {
                var i = state[grip.getAttribute('data-end')];
                grip.setAttribute('aria-valuenow', String(i));
                grip.setAttribute('aria-valuetext', stops[i].title || stops[i].label);
            });
        }
        function bounds(which) {
            return which === 'from' ? [0, state.to - 1] : [state.from + 1, last];
        }
        function move(which, index) {
            var range = bounds(which);
            var next = Math.max(range[0], Math.min(range[1], index));
            if (next === state[which]) return;
            state[which] = next;
            paint();
            onChange(stops[state.from].value, stops[state.to].value);
        }
        function indexAt(clientX) {
            var box = container.getBoundingClientRect();
            if (!box.width) return 0;
            return Math.max(0, Math.min(last, Math.floor(((clientX - box.left) / box.width) * count)));
        }
        // A stop outside the span stretches it; a stop inside moves the nearer end (the start on a tie).
        function endFor(index) {
            if (index <= state.from) return 'from';
            if (index >= state.to) return 'to';
            return index - state.from <= state.to - index ? 'from' : 'to';
        }

        var dragging = null;
        container.addEventListener('pointerdown', function (event) {
            if (event.button !== 0 || !count) return;
            var grip = event.target.closest('.vm-slider-grip');
            var index = indexAt(event.clientX);
            var which = grip ? grip.getAttribute('data-end') : (index === state.from ? 'from' : index === state.to ? 'to' : null);
            if (!which) {
                which = endFor(index);
                move(which, index);
            } else {
                dragging = which;
                container.setPointerCapture(event.pointerId);
                container.classList.add('is-dragging');
            }
            grips[which === 'from' ? 0 : 1].focus({ preventScroll: true });
            event.preventDefault();
        });
        container.addEventListener('pointermove', function (event) {
            if (dragging) move(dragging, indexAt(event.clientX));
        });
        function stopDrag() { dragging = null; container.classList.remove('is-dragging'); }
        container.addEventListener('pointerup', stopDrag);
        container.addEventListener('pointercancel', stopDrag);
        container.addEventListener('lostpointercapture', stopDrag);

        grips.forEach(function (grip) {
            grip.addEventListener('keydown', function (event) {
                var which = grip.getAttribute('data-end');
                var range = bounds(which);
                var steps = { ArrowLeft: -1, ArrowDown: -1, PageDown: -1, ArrowRight: 1, ArrowUp: 1, PageUp: 1 };
                var index;
                if (event.key in steps) index = state[which] + steps[event.key];
                else if (event.key === 'Home') index = range[0];
                else if (event.key === 'End') index = range[1];
                else return;
                event.preventDefault();
                move(which, index);
            });
        });

        var api = {
            set: function (from, to) {
                var f = indexOf(from, 0), t = indexOf(to, last);
                if (f >= t) { f = 0; t = last; }
                state.from = f;
                state.to = t;
                paint();
            },
            value: function () { return { from: stops[state.from].value, to: stops[state.to].value }; }
        };
        api.set(options.from, options.to);
        container._vmRangeSlider = api;
        return api;
    }

    // One empty state for every list: a picture, a title and what to do next. compact drops the
    // big padding (in a card), inline also drops the picture (in a table cell or a small panel).
    function emptyHtml(title, text, options) {
        const opts = options || {};
        const classes = ['vm-empty'];
        if (opts.compact || opts.inline) classes.push('is-compact');
        classes.push(opts.inline ? 'vm-art-none' : 'vm-art-' + (opts.art || 'plate'));
        if (opts.inline) classes.push('is-inline');
        return '<div class="' + classes.join(' ') + '" role="status">'
            + (title ? '<h3>' + escapeHtml(title) + '</h3>' : '')
            + (text ? '<p>' + (opts.html ? text : escapeHtml(text)) + '</p>' : '')
            + '</div>';
    }

    /* ---------- Environments ----------
       One look for an environment everywhere: its color (tokens --env-*) as a dot before the name, or
       as a chip ({chip: true}) where it stands alone. The type may also be its label ("Production").
       Lists run Production first; flows (Pipeline, matrix columns) run in promotion order. */
    const ENV_TYPES = ['production', 'staging', 'testing', 'development'];
    const ENV_SHORT = { production: 'Prod', staging: 'Stage', testing: 'Test', development: 'Dev' };
    const ENV_LONG = { production: 'Production', staging: 'Staging', testing: 'Testing', development: 'Development' };
    function envType(type) { const key = String(type || '').toLowerCase(); return ENV_SHORT[key] ? key : 'other'; }
    function envClass(type) { return 'env-' + envType(type); }
    function envTagHtml(type, label, options) {
        const opts = options || {};
        const text = label || (opts.short ? ENV_SHORT : ENV_LONG)[envType(type)] || type || 'Other';
        return '<span class="vm-env ' + envClass(type) + (opts.chip ? ' is-chip' : '') + (opts.className ? ' ' + opts.className : '') + '"' +
            (opts.title ? ' title="' + escapeHtml(opts.title) + '"' : '') + '>' + escapeHtml(text) + '</span>';
    }
    function envTag(type, label, options) {
        const holder = document.createElement('span');
        holder.innerHTML = envTagHtml(type, label, options);
        return holder.firstChild;
    }

    /* The environment of a feed or attention item inside a sentence, with the deployment when its name says more. */
    function envWhere(item) {
        const name = item.environment || '';
        const extra = item.deployment && item.deployment.toLowerCase() !== name.toLowerCase() ? item.deployment : '';
        if (!name) return [el('b', { text: extra, 'data-i18n-skip': true })];
        const tag = envTag(name, name);
        tag.classList.add('is-inline');
        return [tag, extra ? el('span', { 'data-i18n-skip': true, text: ' (' + extra + ')' }) : ''];
    }

    /* ---------- Commits ----------
       The commit a deployment reports, compared with the commit its version was released from
       (commit_check: match, mismatch, unreported or null when the release has no commit). */
    function commitMark(state) {
        const check = state.commit_check;
        if (!state.commit_short) return null;
        const title = check === 'match' ? 'Runs commit ' + state.commit_short + ', the one this version was released from'
            : check === 'mismatch' ? 'Runs commit ' + state.commit_short + ', but this version was released from ' + state.released_commit_short
            : 'Runs commit ' + state.commit_short + '. The release has no commit to compare it with';
        const link = state.commit_url
            ? el('a', { class: 'vm-commit', href: state.commit_url, target: '_blank', rel: 'noopener noreferrer', text: state.commit_short, 'data-i18n-skip': true })
            : el('code', { class: 'vm-commit', text: state.commit_short, 'data-i18n-skip': true });
        return el('span', { class: 'vm-commit-mark' + (check === 'match' || check === 'mismatch' ? ' is-' + check : ''), title: title }, [
            link,
            check === 'match' ? el('span', { class: 'vm-commit-ok', role: 'img', 'aria-label': 'Commit matches the release' }, [window.VM.icon('check')]) : null,
            check === 'mismatch' ? el('span', { class: 'vm-commit-other', text: 'Other commit' }) : null
        ]);
    }

    /* ---------- Resolving a Needs attention item ----------
       The API sends each release item with options (id, label, text, recommended, warning). The dialog
       explains the situation, lists every option with what it does, and runs the chosen one. */
    function jsonRequest(method, url, body) {
        return fetch(url, {
            method: method, credentials: 'same-origin',
            headers: { 'Accept': 'application/json', 'Content-Type': 'application/json', 'X-Requested-With': 'XMLHttpRequest' },
            body: body ? JSON.stringify(body) : undefined
        }).then(function (response) {
            return response.json().catch(function () { return {}; }).then(function (data) {
                if (!response.ok) throw new Error(data.error || data.message || 'The request failed.');
                return data;
            });
        });
    }

    // The button says what Vermicelli does, never what the person still has to do elsewhere.
    const RESOLVE_CONFIRM = { record: 'Record release', redeploy: 'Hide item', accept: 'Hide item', deploy: 'Hide item', hold: 'Hide item',
        snooze: 'Hide item', withdraw: 'Mark as withdrawn', restore: 'Undo withdrawal', check: 'Check now' };

    function resolveAttention(item, onDone) {
        const options = item.options || [];
        if (!options.length) return Promise.resolve(false);
        let chosen = (options.find(function (option) { return option.recommended; }) || options[0]).id;
        const name = 'vm-resolve-' + Date.now();
        const extras = {};
        const list = el('div', { class: 'vm-resolve-options', role: 'radiogroup' });
        options.forEach(function (option) {
            const input = el('input', { type: 'radio', name: name, value: option.id });
            input.checked = option.id === chosen;
            const extra = [];
            if (option.id === 'snooze' && item.snooze_choices) {
                const select = el('select', { class: 'vm-input vm-input-sm', 'aria-label': 'How long' },
                    item.snooze_choices.map(function (choice) { return el('option', { value: String(choice.minutes), text: 'for ' + choice.label }); }));
                select.value = String(item.snooze_choices[1] ? item.snooze_choices[1].minutes : item.snooze_choices[0].minutes);
                extras.minutes = select;
                extra.push(select);
            }
            if (option.id === 'withdraw') {
                extras.reason = el('input', { class: 'vm-input vm-input-sm', type: 'text', maxlength: '300', placeholder: 'Reason (optional): deploy failed, broken build…', 'aria-label': 'Reason' });
                extra.push(extras.reason);
            }
            if (['accept', 'hold'].indexOf(option.id) !== -1) {
                const note = el('input', { class: 'vm-input vm-input-sm', type: 'text', maxlength: '300', placeholder: 'Note for the team (optional)', 'aria-label': 'Note' });
                extras['note_' + option.id] = note;
                extra.push(note);
            }
            const card = el('label', { class: 'vm-resolve-option' + (option.recommended ? ' is-recommended' : '') + (option.id === 'withdraw' ? ' is-danger' : '') }, [
                input,
                el('span', { class: 'vm-resolve-copy' }, [
                    el('span', { class: 'vm-resolve-title' }, [option.label, option.recommended ? el('span', { class: 'vm-resolve-badge', text: 'Suggested' }) : null]),
                    el('span', { class: 'vm-resolve-text', text: option.text }),
                    option.warning ? el('span', { class: 'vm-resolve-warning', text: option.warning }) : null,
                    extra.length ? el('span', { class: 'vm-resolve-extra' }, extra) : null
                ])
            ]);
            list.appendChild(card);
        });
        const links = el('p', { class: 'vm-resolve-links' });
        if (item.type === 'behind') {
            const ships = el('button', { type: 'button', class: 'vm-btn vm-btn-ghost vm-btn-sm', text: 'Releases from ' + item.from + ' to ' + item.to });
            ships.addEventListener('click', function () { showChanges(item.application_id, item.application_name, item.from, item.to); });
            links.appendChild(ships);
        }
        [['released_commit', 'Released commit '], ['commit', 'Running commit ']].forEach(function (pair) {
            if (item.type === 'commit' && item[pair[0] + '_url']) {
                links.appendChild(el('a', { class: 'vm-btn vm-btn-ghost vm-btn-sm', href: item[pair[0] + '_url'], target: '_blank', rel: 'noopener noreferrer', text: pair[1] + item[pair[0] + '_short'] }));
            }
        });
        let openApp = false;
        const open = el('button', { type: 'button', class: 'vm-btn vm-btn-ghost vm-btn-sm', text: 'Open application' });
        open.addEventListener('click', function () {
            openApp = true;
            content.closest('dialog').querySelector('.vm-modal-head .vm-icon-btn').click();
        });
        links.appendChild(open);
        const situation = el('div', { class: 'vm-resolve-situation' }, [el('p', { text: item.detail || (item.step && item.step.text) || '' }), links]);
        const outcome = el('div', { class: 'vm-resolve-outcome', role: 'status', hidden: true });
        const content = el('div', { class: 'vm-resolve' }, [situation, outcome, list]);
        let checked = false;   // a check ran, so the list behind the dialog is out of date
        let closed = false;    // the check closed the item
        let busy = false;
        const promise = dialog({ title: item.title, subtitle: item.application_name + (item.environment ? ' · ' + item.environment : ''),
            content: content, wide: true, showCancelButton: true, confirmButtonText: RESOLVE_CONFIRM[chosen] || 'Continue',
            preConfirm: function () {
                if (closed) return true;
                if (busy) return false;
                if (chosen !== 'check') return true;
                runCheck();
                return false;
            } });
        const modal = content.closest('dialog');
        const submit = modal ? modal.querySelector('.vm-modal-foot [type="submit"]') : null;
        function sync() {
            if (!submit) return;
            submit.disabled = busy;
            submit.textContent = busy ? 'Checking…' : closed ? 'Done' : (RESOLVE_CONFIRM[chosen] || 'Continue');
            submit.classList.toggle('vm-btn-danger', chosen === 'withdraw');
            submit.classList.toggle('vm-btn-primary', chosen !== 'withdraw');
        }
        list.addEventListener('change', function (event) { if (event.target.name === name) { chosen = event.target.value; sync(); } });
        // The result stays in the dialog: what each deployment answered, and whether the item is closed.
        function runCheck() {
            busy = true;
            sync();
            checkAttention(item).then(function (result) {
                checked = true;
                closed = result.closed;
                outcome.className = 'vm-resolve-outcome ' + (closed ? 'is-closed' : 'is-open');
                outcome.textContent = '';
                outcome.appendChild(el('b', { text: result.title }));
                outcome.appendChild(el('ul', null, result.lines.map(function (line) { return el('li', { text: line }); })));
                outcome.hidden = false;
                list.hidden = closed;
                situation.hidden = closed;
            }).catch(function (error) {
                outcome.className = 'vm-resolve-outcome is-open';
                outcome.textContent = 'The check did not run: ' + error.message;
                outcome.hidden = false;
            }).then(function () { busy = false; sync(); });
        }
        sync();
        return promise.then(function (result) {
            if (!result.isConfirmed || closed) {
                if (checked && typeof onDone === 'function') onDone('check');
                if (openApp && window.loadPage) window.loadPage('application_details', item.application_id);
                return closed;
            }
            return runResolution(item, chosen, extras).then(function (message) {
                if (message) toast({ type: 'success', title: message });
                if (typeof onDone === 'function') onDone(chosen);
                return true;
            }).catch(function (error) {
                toast({ type: 'error', title: 'Nothing was changed', text: error.message });
                return false;
            });
        });
    }

    // Check the deployments of an item, then ask the overview whether the item is still there.
    function checkAttention(item) {
        const ids = item.deployment_ids || (item.deployment_id ? [item.deployment_id] : []);
        return Promise.all(ids.map(function (id) { return jsonRequest('POST', '/api/application_deployments/' + id + '/check'); })).then(function (answers) {
            const lines = answers.map(function (answer) {
                const state = answer.deployment;
                return state.name + (state.reported_version ? ' runs ' + state.reported_version : ' does not report a version') + (state.commit_short ? ' (' + state.commit_short + ')' : '') + ' · ' + state.health_status_label.toLowerCase()
                    + (state.last_error ? ' · ' + state.last_error : '');
            });
            return jsonRequest('GET', '/api/overview').then(function (data) {
                const related = data.attention.items.filter(function (entry) {
                    return entry.application_id === item.application_id
                        && (item.type === 'unverified' ? entry.type === 'unverified' && entry.version === item.version : entry.deployment_id === item.deployment_id);
                });
                const same = related.some(function (entry) { return entry.type === item.type && entry.version === item.version && entry.to === item.to; });
                if (same) return { closed: false, title: 'Checked just now: nothing changed', lines: lines };
                if (related.length) return { closed: true, title: 'This item is closed, but there is another one: ' + related[0].title, lines: lines };
                return { closed: true, title: 'Fixed: this item is closed', lines: lines };
            });
        });
    }

    function runResolution(item, action, extras) {
        const appUrl = '/api/application/' + item.application_id;
        if (action === 'record') {
            return jsonRequest('POST', '/api/application_deployments/' + item.deployment_id + '/record_version').then(function (data) { return data.message; });
        }
        if (action === 'withdraw') {
            return jsonRequest('POST', appUrl + '/versions/withdraw', { version: item.version, reason: extras.reason ? extras.reason.value : '' })
                .then(function (data) { return data.message; });
        }
        if (action === 'restore') {
            return jsonRequest('POST', appUrl + '/versions/restore', { version: item.version }).then(function (data) { return data.message; });
        }
        const note = extras['note_' + action];
        return jsonRequest('POST', appUrl + '/attention/acknowledge', {
            kind: item.type, action: action, deployment_id: item.deployment_id || null,
            version: item.type === 'behind' ? item.to : (item.ack_version || item.version),
            minutes: extras.minutes ? Number(extras.minutes.value) : null,
            note: note ? note.value : ''
        }).then(function () {
            return { accept: item.type === 'commit' ? 'Hidden until the commit changes' : 'Hidden until the version changes', hold: 'Hidden until the next release' }[action]
                || 'Hidden for now. It returns if nothing changes';
        });
    }

    function undoAcknowledgement(id) {
        return jsonRequest('DELETE', '/api/attention/acknowledgements/' + id);
    }

    window.VM = Object.assign(window.VM || {}, { userDot: userDot, emptyHtml: emptyHtml, ENV_TYPES: ENV_TYPES, ENV_SHORT: ENV_SHORT, ENV_LONG: ENV_LONG, envClass: envClass, envTag: envTag, envTagHtml: envTagHtml, envWhere: envWhere, commitMark: commitMark, resolveAttention: resolveAttention, undoAcknowledgement: undoAcknowledgement, jsonRequest: jsonRequest, escapeHtml: escapeHtml, toast: toast, dialog: dialog, appLabel: appLabel, versionChange: versionChange, versionSegment: versionSegment, uptimeRings: uptimeRings, showChanges: showChanges, shipsAttrs: shipsAttrs, searchSelect: searchSelect, rangeSlider: rangeSlider, nest: nestSvg, nestState: nestState, nestCounts: nestCounts });
    window.Swal = Swal;
}(window, document));

/* Colour roles for people and access (see "Colour roles" in unified.css).
   One hue per meaning: coral = platform admin, violet = project manager,
   slate = can change things (Operator, Read Write), neutral = read only / none. */
(function() {
    var ACCESS_TONE = {
        'Admin': 'vm-tone-admin',
        'Manager': 'vm-tone-manager',
        'Operator': 'vm-tone-write',
        'RW': 'vm-tone-write',
        'RO': 'vm-tone-read',
        'No Access': 'vm-tone-none'
    };
    // API codes RW / RO stay stable for scripts; people see these words.
    var ACCESS_WORDS = { 'RW': 'Can change', 'RO': 'View only' };
    window.VMTone = {
        forAccess: function(code) { return ACCESS_TONE[code] || 'vm-tone-read'; },
        label: function(code) { return ACCESS_WORDS[code] || code; }
    };
}());

/* Vermicelli URL in copied scripts: the real address (System settings → General) or the
   $VERMICELLI_URL variable for pipelines that keep it in CI settings. The choice is per browser. */
(function() {
    var KEY = 'vermicelli:url-mode';
    function read() { try { return localStorage.getItem(KEY) === 'variable' ? 'variable' : 'address'; } catch (e) { return 'address'; } }
    var VMUrl = {
        base: function() { return (document.body.dataset.baseUrl || window.location.origin).replace(/\/+$/, ''); },
        mode: read,
        setMode: function(mode) {
            try { localStorage.setItem(KEY, mode === 'variable' ? 'variable' : 'address'); } catch (e) { /* private mode */ }
            document.dispatchEvent(new CustomEvent('vm:url-mode', { detail: { mode: read() } }));
        },
        /* quoted shell value: "https://host" or "$VERMICELLI_URL" */
        arg: function() { return read() === 'variable' ? '"$VERMICELLI_URL"' : '"' + VMUrl.base() + '"'; },
        /* quoted shell URL with a path: "https://host/app/1/..." or "$VERMICELLI_URL/app/1/..." */
        join: function(path) { return read() === 'variable' ? '"$VERMICELLI_URL' + path + '"' : '"' + VMUrl.base() + path + '"'; },
        /* a two-option segmented control that stays in sync with every other copy on the page */
        toggle: function() {
            var group = document.createElement('div');
            group.className = 'vm-url-mode';
            group.setAttribute('role', 'group');
            group.setAttribute('aria-label', 'Vermicelli URL in scripts');
            [['address', 'Address'], ['variable', '$VERMICELLI_URL']].forEach(function(option) {
                var button = document.createElement('button');
                button.type = 'button';
                button.className = 'version-format-toggle-button';
                button.dataset.urlMode = option[0];
                button.textContent = option[1];
                if (option[0] === 'variable') button.classList.add('vm-mono');
                button.title = option[0] === 'variable'
                    ? 'Use the $VERMICELLI_URL variable from your CI settings'
                    : 'Write the address from System settings → General: ' + VMUrl.base();
                button.addEventListener('click', function() { VMUrl.setMode(option[0]); });
                group.appendChild(button);
            });
            function sync() {
                group.querySelectorAll('button').forEach(function(button) {
                    button.setAttribute('aria-pressed', button.dataset.urlMode === read() ? 'true' : 'false');
                });
            }
            document.addEventListener('vm:url-mode', sync);
            sync();
            var wrap = document.createElement('div');
            wrap.className = 'vm-url-mode-row';
            var label = document.createElement('span');
            label.className = 'vm-url-mode-label';
            label.textContent = 'URL in scripts';
            wrap.appendChild(label);
            wrap.appendChild(group);
            return wrap;
        }
    };
    window.VMUrl = VMUrl;
}());
