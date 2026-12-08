/* Vermicelli interface translation.
   The server renders English; when the user's language is not English, base.html puts the
   dictionary for that language in window.VM_I18N and this script translates text nodes and
   the placeholder/title/aria-label/alt attributes as they appear (including content loaded
   later by the page loader, dialogs and toasts).

   Dictionary keys are the English text with whitespace collapsed. Keys with {name} placeholders
   are patterns: {n}, {n2}… match a number, any other name matches any text (translated again if it
   is itself in the dictionary). Mark an element with data-i18n-skip to leave it and its
   children untouched (user content, code, version numbers). */
(function () {
    'use strict';

    var dict = window.VM_I18N || null;
    var exact = Object.create(null);
    var reverse = Object.create(null);
    var patterns = [];
    var ATTRS = ['placeholder', 'title', 'aria-label', 'alt'];
    var SKIP_TAGS = { SCRIPT: 1, STYLE: 1, CODE: 1, PRE: 1, TEXTAREA: 1, NOSCRIPT: 1, KBD: 1 };
    var SKIP_SELECTOR = '[data-i18n-skip], [contenteditable="true"], .vm-guide-body, .vm-guide-toc';

    function norm(text) {
        return String(text).replace(/\s+/g, ' ').trim();
    }

    function escapeRegExp(text) {
        return text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    }

    function compile(source, target) {
        var names = [];
        var body = source.split(/(\{\w+\})/).map(function (part) {
            var match = part.match(/^\{(\w+)\}$/);
            if (!match) return escapeRegExp(part);
            names.push(match[1]);
            return /^n\d*$/.test(match[1]) ? '(\\d[\\d.,]*)' : '(.+?)';
        }).join('');
        return { re: new RegExp('^' + body + '$'), names: names, target: target };
    }

    if (dict) {
        Object.keys(dict).forEach(function (key) {
            var value = dict[key];
            if (!value) return;
            if (/\{\w+\}/.test(key)) patterns.push(compile(norm(key), value));
            else {
                exact[norm(key)] = value;
                reverse[norm(value)] = norm(key);
            }
        });
        // Longer patterns first so specific ones win over general ones.
        patterns.sort(function (a, b) { return b.re.source.length - a.re.source.length; });
    }

    function translate(text, nested) {
        var key = norm(text);
        if (!key || !dict) return null;
        if (key in exact) return exact[key];
        for (var i = 0; i < patterns.length; i++) {
            var pattern = patterns[i];
            var match = key.match(pattern.re);
            if (!match) continue;
            return pattern.target.replace(/\{(\w+)\}/g, function (whole, name) {
                var index = pattern.names.indexOf(name);
                if (index < 0) return whole;
                var value = match[index + 1];
                return nested ? value : (translate(value, true) || value);
            });
        }
        if (nested) return null;
        // Composed text: "prod-us · Behind · reports 4.6.11", "(Runs it)", "· 19h ago". Translate
        // each part between the dots and brackets when the whole has no entry of its own.
        var parts = key.split(/(\s·\s|^[(·]\s?|\s?[)]$)/);
        if (parts.length > 1) {
            var changed = false;
            var out = parts.map(function (part) {
                if (!part || /^(\s·\s|[(·]\s?|\s?[)])$/.test(part)) return part;
                var value = translate(part, true);
                if (value === null) return part;
                changed = true;
                return value;
            });
            if (changed) return out.join('');
        }
        return null;
    }

    function skipped(element) {
        while (element && element.nodeType === 1) {
            if (SKIP_TAGS[element.tagName]) return true;
            if (element.matches && element.matches(SKIP_SELECTOR)) return true;
            element = element.parentNode;
        }
        return false;
    }

    function translateText(node) {
        var value = node.nodeValue;
        if (!value || !/[A-Za-z]/.test(value)) return;
        if (skipped(node.parentNode)) return;
        var translated = translate(value);
        if (translated === null) return;
        var lead = value.match(/^\s*/)[0];
        var trail = value.match(/\s*$/)[0];
        var next = lead + translated + trail;
        if (next !== value) node.nodeValue = next;
    }

    function translateAttributes(element) {
        // A textarea's text is the user's, but its placeholder and title are ours to translate.
        if (element.tagName === 'TEXTAREA' ? skipped(element.parentNode) || element.matches(SKIP_SELECTOR) : skipped(element)) return;
        for (var i = 0; i < ATTRS.length; i++) {
            var name = ATTRS[i];
            var value = element.getAttribute(name);
            if (!value) continue;
            var translated = translate(value);
            if (translated !== null && translated !== value) element.setAttribute(name, translated);
        }
        if (element.tagName === 'INPUT' && /^(submit|button|reset)$/i.test(element.type) && element.value) {
            var buttonText = translate(element.value);
            if (buttonText !== null && buttonText !== element.value) element.value = buttonText;
        }
    }

    function translateTree(root) {
        if (!dict || !root) return;
        if (root.nodeType === 3) { translateText(root); return; }
        if (root.nodeType !== 1 && root.nodeType !== 9 && root.nodeType !== 11) return;
        if (root.nodeType === 1) {
            if (skipped(root)) return;
            translateAttributes(root);
        }
        var walker = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT, {
            acceptNode: function (node) {
                if (node.nodeType === 1 && node.tagName === 'TEXTAREA' && !node.matches(SKIP_SELECTOR)) translateAttributes(node);
                if (node.nodeType === 1 && (SKIP_TAGS[node.tagName] || (node.matches && node.matches(SKIP_SELECTOR)))) return NodeFilter.FILTER_REJECT;
                return NodeFilter.FILTER_ACCEPT;
            }
        });
        var node;
        while ((node = walker.nextNode())) {
            if (node.nodeType === 3) translateText(node);
            else translateAttributes(node);
        }
    }

    window.VMi18n = {
        lang: (document.documentElement.getAttribute('lang') || 'en'),
        active: !!dict,
        t: function (text) { var value = translate(text); return value === null ? text : value; },
        source: function (text) { var key = norm(text); return reverse[key] || text; },
        translate: translateTree
    };
    /* English value of a translated label read back from the page (statuses, names). */
    window.vmSourceText = function (text) { return window.VMi18n.source(text); };

    if (!dict) return;

    var observer = new MutationObserver(function (records) {
        for (var i = 0; i < records.length; i++) {
            var record = records[i];
            if (record.type === 'childList') {
                for (var j = 0; j < record.addedNodes.length; j++) translateTree(record.addedNodes[j]);
            } else if (record.type === 'characterData') {
                translateText(record.target);
            } else if (record.type === 'attributes' && record.target.nodeType === 1) {
                translateAttributes(record.target);
            }
        }
    });
    observer.observe(document.documentElement, {
        childList: true, subtree: true, characterData: true,
        attributes: true, attributeFilter: ATTRS.concat(['value'])
    });
    translateTree(document.documentElement);
    document.addEventListener('DOMContentLoaded', function () { translateTree(document.body); });
}());
