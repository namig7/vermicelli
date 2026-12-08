/* About page: icons, install option tabs and copy buttons. */
(function () {
    'use strict';
    var root = document.querySelector('.vm-about');
    if (!root) return;
    root.querySelectorAll('[data-vm-icon]').forEach(function (node) {
        if (window.VM && VM.iconHtml) node.innerHTML = VM.iconHtml(node.getAttribute('data-vm-icon'), 'vm-icon');
    });
    var tabs = Array.prototype.slice.call(root.querySelectorAll('.vm-about-install [role="tab"]'));

    function select(tab, focus) {
        tabs.forEach(function (other) {
            var on = other === tab;
            other.setAttribute('aria-selected', on ? 'true' : 'false');
            other.tabIndex = on ? 0 : -1;
            other.classList.toggle('is-active', on);
            document.getElementById(other.getAttribute('aria-controls')).hidden = !on;
        });
        if (focus) tab.focus();
    }

    tabs.forEach(function (tab, index) {
        tab.addEventListener('click', function () { select(tab, false); });
        tab.addEventListener('keydown', function (event) {
            var step = event.key === 'ArrowRight' ? 1 : event.key === 'ArrowLeft' ? -1 : 0;
            if (!step) return;
            event.preventDefault();
            select(tabs[(index + step + tabs.length) % tabs.length], true);
        });
    });
    if (tabs.length) select(tabs[0], false);

    root.querySelectorAll('.vm-about-copy').forEach(function (button) {
        button.addEventListener('click', function () {
            var text = button.parentNode.querySelector('pre').textContent;
            var done = function () {
                button.textContent = 'Copied';
                setTimeout(function () { button.textContent = 'Copy'; }, 1600);
            };
            if (navigator.clipboard && navigator.clipboard.writeText) {
                navigator.clipboard.writeText(text).then(done, function () { button.textContent = 'Copy failed'; });
            } else {
                var area = document.createElement('textarea');
                area.value = text;
                document.body.appendChild(area);
                area.select();
                try { document.execCommand('copy'); done(); } catch (error) { button.textContent = 'Copy failed'; }
                area.remove();
            }
        });
    });
}());
