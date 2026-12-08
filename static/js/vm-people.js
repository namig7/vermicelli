/* Usernames across the platform (access chips, project dialog, release and activity feeds) open the
   user details dialog for admins: the same editable record as on the Users page. For everyone else
   names are plain text for now. */
(function () {
    'use strict';

    const PENDING_KEY = 'vm.openUserDetails';

    function canOpen() {
        return !!(window.VM && VM.userDetails && VM.userDetails.available());
    }

    function openPerson(userId, username) {
        if (!canOpen()) return;
        if (userId) { VM.userDetails.open(Number(userId)); return; }
        if (!username) return;
        fetch('/api/people/by-name/' + encodeURIComponent(username), { headers: { Accept: 'application/json' }, credentials: 'same-origin' })
            .then(function (response) { return response.ok ? response.json() : Promise.reject(response); })
            .then(function (person) { VM.userDetails.open(person.id); })
            .catch(function () { if (VM.toast) VM.toast({ type: 'error', title: 'Could not load this user' }); });
    }

    // On the Users page its own list handlers open the same dialog; elsewhere this listener does.
    document.addEventListener('click', function (event) {
        const trigger = event.target.closest('[data-person-id], [data-person-name], .open-access-user-details[data-user-id]');
        if (!trigger || !canOpen()) return;
        if (trigger.classList.contains('open-access-user-details') && document.getElementById('usersTableBody')) return;
        event.preventDefault();
        event.stopPropagation();
        openPerson(trigger.getAttribute('data-person-id') || trigger.getAttribute('data-user-id'), trigger.getAttribute('data-person-name'));
    }, true);

    document.addEventListener('keydown', function (event) {
        if (event.key !== 'Enter' && event.key !== ' ') return;
        const trigger = event.target.closest && event.target.closest('.vm-person-link[data-person-name]');
        if (!trigger || !canOpen()) return;
        event.preventDefault();
        openPerson(null, trigger.getAttribute('data-person-name'));
    });

    window.VM = Object.assign(window.VM || {}, {
        openPerson: openPerson,
        takePendingUserDetails: function () {
            let value = null;
            try { value = sessionStorage.getItem(PENDING_KEY); sessionStorage.removeItem(PENDING_KEY); } catch (error) { /* private mode */ }
            return value ? Number(value) : null;
        }
    });
}());
