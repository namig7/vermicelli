(function() {
    const themeMedia = window.matchMedia('(prefers-color-scheme: dark)');
    const themeButtons = document.querySelectorAll('.theme-toggle-button');
    const userMenuButton = document.getElementById('userMenuButton');
    const userMenuDropdown = document.getElementById('userMenuDropdown');

    function getSavedTheme() {
        try {
            const savedTheme = localStorage.getItem('themePreference');
            return savedTheme === 'dark' || savedTheme === 'light' || savedTheme === 'system' ? savedTheme : null;
        } catch (error) {
            return null;
        }
    }

    function applyTheme(theme) {
        const themeSetting = theme || getSavedTheme() || 'system';
        const activeTheme = themeSetting === 'dark' || themeSetting === 'light'
            ? themeSetting
            : (themeMedia.matches ? 'dark' : 'light');
        document.documentElement.dataset.theme = activeTheme;
        document.documentElement.style.colorScheme = activeTheme;
        themeButtons.forEach(function(button) {
            button.setAttribute('aria-pressed', button.dataset.themeValue === themeSetting ? 'true' : 'false');
        });
    }
    window.applyThemePreference = applyTheme;

    themeButtons.forEach(function(button) {
        button.addEventListener('click', function() {
            try { localStorage.setItem('themePreference', button.dataset.themeValue); } catch (error) {}
            applyTheme(button.dataset.themeValue);
        });
    });
    const onSchemeChange = function() {
        const savedTheme = getSavedTheme();
        if (!savedTheme || savedTheme === 'system') applyTheme('system');
    };
    if (themeMedia.addEventListener) themeMedia.addEventListener('change', onSchemeChange);
    else if (themeMedia.addListener) themeMedia.addListener(onSchemeChange);
    applyTheme();

    if (userMenuButton && userMenuDropdown) {
        const items = function() { return Array.from(userMenuDropdown.querySelectorAll('a.vm-menu-item')); };
        function closeUserMenu(returnFocus) {
            userMenuDropdown.classList.add('hidden');
            userMenuButton.setAttribute('aria-expanded', 'false');
            if (returnFocus) userMenuButton.focus();
        }
        function openUserMenu() {
            userMenuDropdown.classList.remove('hidden');
            userMenuButton.setAttribute('aria-expanded', 'true');
            const first = items()[0];
            if (first) first.focus();
        }
        userMenuButton.addEventListener('click', function(event) {
            event.stopPropagation();
            if (userMenuDropdown.classList.contains('hidden')) openUserMenu();
            else closeUserMenu(false);
        });
        userMenuDropdown.addEventListener('click', function(event) {
            if (event.target.closest('a')) closeUserMenu(false);
        });
        userMenuDropdown.addEventListener('keydown', function(event) {
            const list = items();
            const index = list.indexOf(document.activeElement);
            if (event.key === 'ArrowDown') { event.preventDefault(); (list[index + 1] || list[0]).focus(); }
            if (event.key === 'ArrowUp') { event.preventDefault(); (list[index - 1] || list[list.length - 1]).focus(); }
        });
        document.addEventListener('click', function(event) {
            if (!userMenuDropdown.classList.contains('hidden') && !event.target.closest('.user-menu')) closeUserMenu(false);
        });
        document.addEventListener('keydown', function(event) {
            if (event.key === 'Escape' && !userMenuDropdown.classList.contains('hidden')) closeUserMenu(true);
        });
    }

    const shortcutLabel = document.querySelector('[data-shortcut-label]');
    if (shortcutLabel && /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent)) shortcutLabel.textContent = '⌘K';
})();

window.currentUsername = document.body.dataset.username || '';

const NAV_SECTION = {
    overview: 'overview',
    applications: 'applications',
    application_details: 'applications',
    projects: 'projects'
};

function markActiveNav(page) {
    const section = NAV_SECTION[page] || '';
    document.querySelectorAll('.vm-primary-nav a[data-page]').forEach(function(link) {
        if (link.dataset.page === section) link.setAttribute('aria-current', 'page');
        else link.removeAttribute('aria-current');
    });
    $('.tab-link').removeClass('active');
    $(`.tab-link[data-page="${page}"]`).addClass('active');
}

/* Page loader. Partials link their own stylesheet and scripts (static/css/pages, static/js/pages).
   The content stays hidden until its stylesheets are ready, so a page never flashes unstyled, and
   scripts run in document order after the markup is in place (what jQuery's .load used to do, minus
   its synchronous XHR). A newer navigation cancels an older one that is still loading. */
let pageLoadToken = 0;

function pageLoadError() {
    $('#content-area').removeAttr('aria-busy').html('<div class="vm-empty vm-art-broken"><h3>This page could not be loaded</h3><p>Check your connection or permissions, then try again.</p><button type="button" class="vm-btn vm-btn-secondary vm-btn-sm" onclick="window.location.reload()">Reload</button></div>');
}

function stylesheetsReady(container) {
    const links = Array.from(container.querySelectorAll('link[rel="stylesheet"]'));
    return Promise.race([
        Promise.all(links.map((link) => link.sheet ? null : new Promise((resolve) => {
            link.addEventListener('load', resolve, { once: true });
            link.addEventListener('error', resolve, { once: true });
        }))),
        new Promise((resolve) => setTimeout(resolve, 3000))
    ]);
}

function runScripts(scripts, token) {
    return scripts.reduce((chain, original) => chain.then(() => new Promise((resolve) => {
        if (token !== pageLoadToken) return resolve();
        const script = document.createElement('script');
        Array.from(original.attributes).forEach((attr) => script.setAttribute(attr.name, attr.value));
        if (original.src) {
            script.addEventListener('load', resolve, { once: true });
            script.addEventListener('error', resolve, { once: true });
        } else {
            script.textContent = original.textContent;
        }
        original.replaceWith(script);
        if (!original.src) resolve();
    })), Promise.resolve());
}

// The session ended, for example after signing out in another tab: leave for the sign-in page instead of
// showing errors. Background polls are left alone, so a half-written form is not lost to one of them.
function leaveWhenSignedOut(signedOut) {
    if (!signedOut || document.body.classList.contains('is-signed-out')) return;
    document.body.classList.add('is-signed-out');
    window.location.assign('/login?ended=1');
}
$(document).ajaxError(function(event, xhr) {
    leaveWhenSignedOut(xhr.getResponseHeader('X-Signed-Out'));
});
const BACKGROUND_POLLS = ['/api/deployments/live', '/api/me/feed'];
const plainFetch = window.fetch.bind(window);
window.fetch = function(resource, options) {
    const url = String(resource && resource.url ? resource.url : resource);
    return plainFetch(resource, options).then(function(response) {
        if (!BACKGROUND_POLLS.some((path) => url.startsWith(path))) leaveWhenSignedOut(response.headers.get('X-Signed-Out'));
        return response;
    });
};

window.loadPage = function(page, appId = '', pushState = true) {
    const token = ++pageLoadToken;
    const area = document.getElementById('content-area');
    markActiveNav(page);
    $(area).html('<div class="vm-loading" role="status" aria-label="Loading"><div class="vm-spinner"></div></div>');
    const url = page === 'application_details' && appId
        ? `/content/application_details/${appId}`
        : `/content/${page}`;
    $.ajax({ url: url, dataType: 'html' }).done(function(html) {
        if (token !== pageLoadToken) return;
        const template = document.createElement('template');
        template.innerHTML = html;
        const runnable = Array.from(template.content.querySelectorAll('script'))
            .filter((node) => !node.type || /javascript|module/i.test(node.type));
        area.setAttribute('aria-busy', 'true');
        $(area).empty();
        area.appendChild(template.content);
        stylesheetsReady(area).then(() => {
            if (token === pageLoadToken) area.removeAttribute('aria-busy');
        });
        runScripts(runnable, token);
    }).fail(function() {
        if (token === pageLoadToken) pageLoadError();
    });
    if (pushState) {
        if (page === 'application_details' && appId) {
            history.pushState({page: page, appId: appId}, '', `/application/${appId}`);
        } else {
            history.pushState({page: page}, '', page === 'overview' ? '/' : `/${page}`);
        }
    }
};

$(document).ready(function() {
    $(document).on('click', '.vm-app-header a[data-page], #content-area a[data-page], .tab-link[data-page]', function(e) {
        if (e.metaKey || e.ctrlKey || e.shiftKey || e.button === 1) return;
        e.preventDefault();
        window.loadPage($(this).data('page'));
    });

    window.onpopstate = function(event) {
        if (event.state && event.state.page) {
            window.loadPage(event.state.page, event.state.page === 'application_details' ? event.state.appId : '', false);
        } else {
            window.loadPage('overview', '', false);
        }
    };

    const initialPage = $('body').data('initial-page') || 'overview';
    const appId = $('body').data('app-id') || '';
    window.loadPage(initialPage, appId, false);
});

