/* "What's new" for the running release (APP_VERSION in core.py, keep it in step with CHANGELOG.md).
   Any [data-whats-new] element opens it. Until someone has opened it for this version, those
   elements carry a small dot (remembered per browser). */
(function () {
    'use strict';

    const META = document.querySelector('meta[name="vm-version"]');
    const VERSION = META ? META.content : '';
    const SEEN_KEY = 'vm.seenWhatsNew';
    const RELEASES = 'https://github.com/namig7/vermicelli/releases';

    const SECTIONS = [
        {
            icon: 'terminal', title: 'AI assistants',
            items: [
                'Claude Code, Codex and other MCP assistants can ask Vermicelli what runs where.',
                'They can look into an outage, compare versions by speed and sum up a week of releases.',
                'Compare environments, find the release of a commit, and see what changed before a problem.',
                'Personal keys that only read, with an end date, in Settings → AI assistants.',
                'A log of what assistants asked, for you and for admins.'
            ]
        },
        {
            icon: 'shield-check', title: 'Reliability and protection',
            items: [
                'The sign-in waits 15 minutes after several wrong passwords.',
                'Encrypted backups on a schedule, checked after they are made, with a warning when one fails.',
                'Webhooks are sent again when they do not arrive, can be signed, and have a log in the project.',
                'Release problems from Needs attention arrive by email and webhooks.'
            ]
        },
        {
            icon: 'message-square-text', title: 'Email',
            items: [
                'A mail server in initial setup or System settings → Email, with a test message.',
                'Password reset from the sign-in page, with a link that works once and for one hour.',
                'Invitations: new users choose their own password with a link that works for 7 days.',
                'One account per email address; sign in with the address or the username.',
                'Sign-up with email on: people confirm their address with a link and then choose a password.',
                'Outage messages to the application owner and the on-call contact.'
            ]
        },
        {
            icon: 'shield-check', title: 'Commit verification',
            items: [
                'A release is verified when a healthy deployment reports both its version and its commit.',
                'The same version built from another commit is listed in Needs attention.',
                'Commits with links on environments, deployments, the latest release and the timeline.'
            ]
        },
        {
            icon: 'branch', title: 'Repositories',
            items: [
                'Branches and builds from GitHub, GitLab, Bitbucket and Gitea, refreshed every hour.',
                'The real build status of every branch, including GitHub Actions.',
                'Access tokens are sent only to their own server.'
            ]
        },
        {
            icon: 'layout-dashboard', title: 'A new overview',
            items: [
                'Four headline numbers: deployments up, 30-day uptime, applications on the latest version and time to production.',
                'My applications with stars, an activity feed you can mark as seen, and a Needs attention list with one-click checks.',
                'Pipeline view of every environment, Dev → Test → Stage → Prod, with drift and releases behind.',
                'Release activity and time to production charts. Pick the modules you want and filter by project.'
            ]
        },
        {
            icon: 'server', title: 'Deployments and health',
            items: [
                'Four environment types and scheduled checks of each deployment\'s version and health endpoints.',
                'Application health per environment, 30-day uptime, outages and time to recover.',
                'A public status page per project and a version badge per application.'
            ]
        },
        {
            icon: 'tag', title: 'Releases',
            items: [
                'Release from CI with increment keys; pre-release and build labels with your own pattern. Admins can set a version by hand to repair history.',
                'Release timeline with search, filters and export, version comparison and commit links.',
                'Repository branches from GitHub, GitLab or Gitea with the last commit and build status.'
            ]
        },
        {
            icon: 'users', title: 'People and access',
            items: [
                'Projects with managers and operators, access per application, statuses and pins.',
                'Profiles with avatars and job details. Admins open anyone\'s details from any username.',
                'Notifications in the header, plus Slack, Teams or JSON webhooks per project.'
            ]
        },
        {
            icon: 'sliders', title: 'Made for every day',
            items: [
                'A new design with light and dark themes, in English, Spanish and Russian.',
                'Command palette (Ctrl K) and keyboard shortcuts.',
                'Your own language, time zone, date format, start page and table density; active sessions per device.',
                'Documentation inside the app and a feedback form that files an issue on GitHub.'
            ]
        },
        {
            icon: 'shield-check', title: 'For administrators',
            items: [
                'System settings: the Vermicelli URL, sign-up, default language, check schedule and Git providers.',
                'Encrypted backups you can restore on another installation, server logs and an exportable audit log.',
                'Database migrations run on start. Ready-made files for Docker, Compose, Kubernetes and systemd.'
            ]
        }
    ];

    function seen() {
        try { return localStorage.getItem(SEEN_KEY) === VERSION; } catch (error) { return true; }
    }

    function markSeen() {
        try { localStorage.setItem(SEEN_KEY, VERSION); } catch (error) { /* private mode */ }
        document.querySelectorAll('[data-whats-new]').forEach(function (node) { node.classList.remove('has-news'); });
    }

    function contentNode() {
        const escape = window.VM.escapeHtml;
        const icon = function (name) { return window.VM.iconHtml ? window.VM.iconHtml(name, 'vm-icon') : ''; };
        const node = document.createElement('div');
        node.className = 'vm-whats-new';
        node.innerHTML = `
            <div class="vm-whats-new-hero">
                <span class="vm-whats-new-version" data-i18n-skip>${escape(VERSION)}</span>
                <p>Vermicelli is now a release control room: versions, environments, deployment health and the people behind every change, in one place.</p>
            </div>
            <div class="vm-whats-new-grid">
                ${SECTIONS.map(function (section) {
                    return `<section class="vm-whats-new-card">
                        <h3><span class="vm-whats-new-icon">${icon(section.icon)}</span>${escape(section.title)}</h3>
                        <ul>${section.items.map(function (item) { return `<li>${escape(item)}</li>`; }).join('')}</ul>
                    </section>`;
                }).join('')}
            </div>
            <p class="vm-whats-new-foot">Upgrading from 2.x? Back up the database first; the new tables are created on the first start.
                <a href="${RELEASES}" target="_blank" rel="noopener noreferrer">All releases on GitHub</a></p>`;
        return node;
    }

    function open() {
        markSeen();
        return window.VM.dialog({
            title: "What's new in Vermicelli",
            content: contentNode(),
            className: 'vm-whats-new-modal',
            wide: true,
            confirmButtonText: 'Got it'
        });
    }

    document.addEventListener('click', function (event) {
        const trigger = event.target.closest('[data-whats-new]');
        if (!trigger) return;
        event.preventDefault();
        open();
    });

    function markUnseen() {
        if (!VERSION || seen()) return;
        document.querySelectorAll('[data-whats-new]').forEach(function (node) { node.classList.add('has-news'); });
    }
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', markUnseen);
    else markUnseen();

    window.VM = Object.assign(window.VM || {}, { whatsNew: open, version: VERSION });
}());
