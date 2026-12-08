// Vermicelli site: theme switch, phone menu, copy buttons and the current section in the table of contents.
// Everything still reads fine without it: the page follows the system theme from the inline script in <head>.
(function () {
  var root = document.documentElement;
  var KEY = 'vermicelli-site-theme';

  var themeBtn = document.querySelector('[data-theme-toggle]');
  if (themeBtn) {
    themeBtn.addEventListener('click', function () {
      var next = root.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
      root.setAttribute('data-theme', next);
      try { localStorage.setItem(KEY, next); } catch (e) {}
      themeBtn.setAttribute('aria-label', next === 'dark' ? 'Switch to light theme' : 'Switch to dark theme');
    });
    themeBtn.setAttribute('aria-label', root.getAttribute('data-theme') === 'dark' ? 'Switch to light theme' : 'Switch to dark theme');
  }

  var head = document.querySelector('.site-head');
  var menuBtn = document.querySelector('[data-menu-toggle]');
  if (head && menuBtn) {
    menuBtn.addEventListener('click', function () {
      var open = head.classList.toggle('is-open');
      menuBtn.setAttribute('aria-expanded', open ? 'true' : 'false');
    });
  }

  document.querySelectorAll('.code').forEach(function (block) {
    var pre = block.querySelector('pre');
    var btn = block.querySelector('.copy');
    if (!pre || !btn || !navigator.clipboard) return;
    btn.hidden = false;
    btn.addEventListener('click', function () {
      navigator.clipboard.writeText(pre.innerText.replace(/\n$/, '')).then(function () {
        btn.textContent = 'Copied';
        setTimeout(function () { btn.textContent = 'Copy'; }, 1500);
      });
    });
  });

  // Copy buttons of the documentation (rendered from the app's templates/docs/).
  document.querySelectorAll('[data-guide-copy]').forEach(function (btn) {
    if (!navigator.clipboard) { btn.hidden = true; return; }
    var label = btn.textContent;
    btn.addEventListener('click', function () {
      var pre = btn.closest('.vm-guide-code').querySelector('pre');
      navigator.clipboard.writeText(pre.innerText.replace(/\n$/, '')).then(function () {
        btn.textContent = '✓';
        setTimeout(function () { btn.textContent = label; }, 1500);
      });
    });
  });

  var links = Array.prototype.slice.call(document.querySelectorAll('.toc a[href^="#"]'));
  if (links.length && 'IntersectionObserver' in window) {
    var byId = {};
    links.forEach(function (a) { byId[a.getAttribute('href').slice(1)] = a; });
    var visible = {};
    var observer = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) { visible[e.target.id] = e.isIntersecting; });
      var current = null;
      for (var i = 0; i < links.length; i++) {
        var id = links[i].getAttribute('href').slice(1);
        if (visible[id]) { current = id; break; }
      }
      if (!current) return;
      links.forEach(function (a) { a.classList.toggle('is-current', a === byId[current]); });
    }, { rootMargin: '-80px 0px -55% 0px' });
    Object.keys(byId).forEach(function (id) {
      var el = document.getElementById(id);
      if (el) observer.observe(el);
    });
  }
})();
