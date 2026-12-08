/* Documentation: a table of contents built from the sections, copy buttons and the current section. */
(function () {
    const root = document.querySelector('.vm-guide');
    if (!root) return;
    const toc = root.querySelector('.vm-guide-toc');
    root.querySelectorAll('.vm-guide-body > section[id]').forEach(function (section) {
        const heading = section.querySelector('h2');
        if (!heading || !toc) return;
        const group = section.getAttribute('data-group');
        if (group) {
            const label = document.createElement('span');
            label.className = 'vm-guide-toc-group';
            label.textContent = group;
            toc.appendChild(label);
        }
        const link = document.createElement('a');
        link.href = '#' + section.id;
        link.textContent = heading.textContent;
        toc.appendChild(link);
    });
    root.querySelectorAll('[data-guide-copy]').forEach(function (button) {
        button.addEventListener('click', function () {
            const text = button.closest('.vm-guide-code').querySelector('pre').innerText;
            navigator.clipboard.writeText(text).then(function () {
                if (window.VM && VM.toast) VM.toast({ type: 'success', text: 'Copied to the clipboard.' });
            });
        });
    });
    root.querySelectorAll('.vm-guide-toc a').forEach(function (link) {
        link.addEventListener('click', function (event) {
            const target = document.querySelector(link.getAttribute('href'));
            if (!target) return;
            event.preventDefault();
            target.scrollIntoView({ behavior: 'smooth', block: 'start' });
            history.replaceState(history.state, '', link.getAttribute('href'));
        });
    });
    const links = Array.from(root.querySelectorAll('.vm-guide-toc a'));
    if ('IntersectionObserver' in window) {
        const observer = new IntersectionObserver(function (entries) {
            entries.forEach(function (entry) {
                if (!entry.isIntersecting) return;
                links.forEach(function (a) { a.classList.toggle('is-current', a.getAttribute('href') === '#' + entry.target.id); });
            });
        }, { rootMargin: '-30% 0px -60% 0px' });
        root.querySelectorAll('.vm-guide-body section').forEach(function (section) { observer.observe(section); });
    }
}());
