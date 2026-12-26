/* User details dialog (admins): the same editable record as on the Users page, available from any
   username on the platform. The Users page sets VM.userDetails.onChange to refresh its lists. */
(function() {
    'use strict';
    let currentDetailsUser = null;
    let detailDraftIsActive = null;
    let detailDraftCanCreateProjects = null;
    let editingUserField = null;
    let editingUserFieldLabel = '';
    const currentSessionUserId = Number(document.body.dataset.userId || 0) || null;
    const hooks = { onChange: null };

    function escapeHtml(value) { return VM.escapeHtml(value); }
    function notifyChanged() {
        if (typeof hooks.onChange === 'function') hooks.onChange();
    }

    const passwordVisibleIcon = `
        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" data-icon="eye" class="h-5 w-5" aria-hidden="true"><path d="M1.92 8.73 C1.6 8.28 1.6 7.71 1.92 7.26 C3.56 4.88 5.70 3.48 8 3.48 C10.29 3.48 12.43 4.88 14.07 7.26 C14.4 7.71 14.4 8.28 14.07 8.73 C12.43 11.11 10.29 12.51 8 12.51 C5.70 12.51 3.56 11.11 1.92 8.73 Z"/><circle cx="8" cy="8" r="2.46"/></svg>`;

    const passwordHiddenIcon = `
        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" data-icon="eye-off" class="h-5 w-5" aria-hidden="true"><mask id="vmi-eye-off-m0" maskUnits="userSpaceOnUse" x="0" y="0" width="16" height="16" stroke="none"><rect width="16" height="16" fill="#fff"/><path d="M2.56 2.56 L13.43 13.43" stroke="#000" stroke-width="5" stroke-linecap="round" stroke-linejoin="round" fill="none"/></mask><g mask="url(#vmi-eye-off-m0)"><path d="M1.80 8.75 C1.47 8.29 1.47 7.70 1.80 7.24 C3.48 4.82 5.65 3.39 8 3.39 C10.34 3.39 12.51 4.82 14.19 7.24 C14.52 7.70 14.52 8.29 14.19 8.75 C12.51 11.18 10.34 12.60 8 12.60 C5.65 12.60 3.48 11.18 1.80 8.75 Z"/><circle cx="8" cy="8" r="2.30"/></g><path d="M2.56 2.56 L13.43 13.43"/></svg>`;

    const editIcon = `
        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" data-icon="pencil" class="size-6" aria-hidden="true"><path d="M1.93 12.73 L2.33 10.54 A0.91 0.91 0 0 1 2.58 10.05 L9.06 3.58 A2.18 2.18 0 0 1 12.15 3.58 L12.41 3.84 A2.18 2.18 0 0 1 12.41 6.93 L5.94 13.41 A0.91 0.91 0 0 1 5.46 13.66 L3.26 14.06 A1.14 1.14 0 0 1 1.93 12.73 Z"/><path d="M9.48 5.10 L10.89 6.51"/></svg>`;

    function showError(error) {
        Swal.fire({
            title: 'Error',
            text: error && error.responseJSON && error.responseJSON.error ? error.responseJSON.error : 'Request failed.',
            icon: 'error',
            confirmButtonText: 'OK',
            customClass: {
                popup: 'users-page-swal bg-white rounded-lg shadow-lg',
                title: 'text-xl font-bold text-gray-800',
                content: 'text-gray-700',
                confirmButton: 'btn btn-danger',
                actions: 'flex justify-center'
            },
            buttonsStyling: false,
            scrollbarPadding: false
        });
    }

    function showSuccess(title, text, callback) {
        Swal.fire({
            title,
            text,
            icon: 'success',
            confirmButtonText: 'OK',
            customClass: {
                popup: 'users-page-swal bg-white rounded-lg shadow-lg',
                title: 'text-xl font-bold text-gray-800',
                content: 'text-gray-700',
                confirmButton: 'btn btn-success',
                actions: 'flex justify-center'
            },
            buttonsStyling: false,
            scrollbarPadding: false
        }).then(function() {
            if (callback) callback();
        });
    }

    function showConfirm(title, text, confirmText, callback) {
        Swal.fire({
            title,
            text,
            icon: 'warning',
            showCancelButton: true,
            confirmButtonText: confirmText,
            cancelButtonText: 'Cancel',
            customClass: {
                popup: 'users-page-swal bg-white rounded-lg shadow-lg',
                title: 'text-xl font-bold text-gray-800',
                content: 'text-gray-700',
                confirmButton: 'btn btn-primary users-page-primary',
                cancelButton: 'btn btn-secondary',
                actions: 'flex justify-center space-x-4'
            },
            buttonsStyling: false,
            scrollbarPadding: false
        }).then(function(result) {
            if (result.isConfirmed && callback) callback();
        });
    }

    function showInfo(title, text) {
        Swal.fire({
            title,
            text,
            icon: 'info',
            confirmButtonText: 'OK',
            customClass: {
                popup: 'users-page-swal bg-white rounded-lg shadow-lg',
                title: 'text-xl font-bold text-gray-800',
                content: 'text-gray-700',
                confirmButton: 'btn btn-primary users-page-primary',
                actions: 'flex justify-center'
            },
            buttonsStyling: false,
            scrollbarPadding: false
        });
    }

    function accessBadge(item) {
        const code = item.project_role_code || item.access_code || '';
        const classes = 'vm-tone ' + window.VMTone.forAccess(code);
        return `<span class="inline-flex items-center rounded-md border px-2.5 py-1 text-xs font-semibold ${classes}">${escapeHtml(window.VMTone.label(code) || 'N/A')}</span>`;
    }

    function projectCreationAllowedForUser(user) {
        return user && (user.platform_role === 'admin' || !!user.can_create_projects);
    }

    function isCurrentSessionUser(user) {
        return Boolean(user && currentSessionUserId && Number(user.id) === Number(currentSessionUserId));
    }

    function showLockedRoleMessage() {
        Swal.fire({
            title: 'Role locked',
            text: 'You cannot change your own platform role from the user details window.',
            icon: 'info',
            confirmButtonText: 'OK',
            customClass: {
                popup: 'users-page-swal bg-white rounded-lg shadow-lg',
                title: 'text-xl font-bold text-gray-800',
                content: 'text-gray-700',
                confirmButton: 'btn btn-primary users-page-primary',
                actions: 'flex justify-center'
            },
            buttonsStyling: false,
            scrollbarPadding: false
        });
    }

    function applyDetailRoleStyles() {
        if (!currentDetailsUser) return;
        const isSelf = isCurrentSessionUser(currentDetailsUser);
        $('.detail-role-button').each(function() {
            const isActive = $(this).data('role') === currentDetailsUser.platform_role;
            $(this)
                .toggleClass('is-active', isActive)
                .toggleClass('opacity-60 cursor-not-allowed', isSelf)
                .prop('disabled', isSelf);
        });
    }

    function detailProjectCreationEnabled() {
        return currentDetailsUser && (currentDetailsUser.platform_role === 'admin' || !!detailDraftCanCreateProjects);
    }

    function detailHasPendingChanges() {
        if (!currentDetailsUser) {
            return false;
        }
        const statusChanged = detailDraftIsActive !== null && detailDraftIsActive !== Boolean(currentDetailsUser.is_active);
        const projectCreationChanged = currentDetailsUser.platform_role !== 'admin'
            && detailDraftCanCreateProjects !== null
            && detailDraftCanCreateProjects !== Boolean(currentDetailsUser.can_create_projects);
        return statusChanged || projectCreationChanged;
    }

    function updateDetailSaveButton() {
        $('#saveUserDetailsChanges').toggleClass('hidden', !detailHasPendingChanges());
    }

    function applyDetailStatusStyles() {
        if (!currentDetailsUser) return;
        const isEnabled = detailDraftIsActive !== null ? detailDraftIsActive : Boolean(currentDetailsUser.is_active);
        const isDisabled = isCurrentSessionUser(currentDetailsUser) && currentDetailsUser.platform_role === 'admin' && currentDetailsUser.is_active;
        $('#detailUserStatusToggle')
            .toggleClass('bg-yellow-100 border-yellow-300', isEnabled)
            .toggleClass('bg-gray-100 border-gray-300', !isEnabled)
            .toggleClass('opacity-60 cursor-not-allowed', isDisabled)
            .toggleClass('cursor-pointer', !isDisabled)
            .prop('disabled', isDisabled)
            .attr('aria-pressed', isEnabled ? 'true' : 'false')
            .attr('aria-label', isDisabled ? 'Admins cannot disable their own account' : (isEnabled ? 'Disable user' : 'Enable user'));
        $('#detailUserStatusToggleTrack')
            .toggleClass('bg-yellow-400', isEnabled)
            .toggleClass('bg-gray-300', !isEnabled);
        $('#detailUserStatusToggleKnob')
            .toggleClass('ring-yellow-200', isEnabled)
            .toggleClass('ring-gray-300', !isEnabled)
            .css('transform', isEnabled ? 'translateX(1.5rem)' : 'translateX(0.25rem)');
        $('#detailUserStatusToggleIconOn').toggleClass('hidden', !isEnabled);
        $('#detailUserStatusToggleIconOff').toggleClass('hidden', isEnabled);
        $('#detailUserStatusText').text(statusText(currentDetailsUser, isEnabled));
        updateDetailSaveButton();
    }

    function statusText(user, enabled) {
        if (!enabled) return 'User sign-in is disabled.';
        if (user.state === 'invited') return 'Can sign in after accepting the invitation.';
        if (user.state === 'unconfirmed') return 'Can sign in after confirming the email address and choosing a password.';
        return 'User can sign in.';
    }

    function applyDetailProjectCreationStyles() {
        if (!currentDetailsUser) return;
        const isEnabled = detailProjectCreationEnabled();
        const isDisabled = currentDetailsUser.platform_role === 'admin';
        $('#detailProjectCreationToggle')
            .toggleClass('bg-yellow-100 border-yellow-300', isEnabled)
            .toggleClass('bg-gray-100 border-gray-300', !isEnabled)
            .toggleClass('opacity-60 cursor-not-allowed', isDisabled)
            .toggleClass('cursor-pointer', !isDisabled)
            .prop('disabled', isDisabled)
            .attr('aria-pressed', isEnabled ? 'true' : 'false');
        $('#detailProjectCreationToggleTrack')
            .toggleClass('bg-yellow-400', isEnabled)
            .toggleClass('bg-gray-300', !isEnabled);
        $('#detailProjectCreationToggleKnob')
            .toggleClass('ring-yellow-200', isEnabled)
            .toggleClass('ring-gray-300', !isEnabled)
            .css('transform', isEnabled ? 'translateX(1.5rem)' : 'translateX(0.25rem)');
        $('#detailProjectCreationToggleIconOn').toggleClass('hidden', !isEnabled);
        $('#detailProjectCreationToggleIconOff').toggleClass('hidden', isEnabled);
        $('#detailProjectCreationText').text(isEnabled ? 'Can create new projects.' : 'Cannot create new projects.');
        updateDetailSaveButton();
    }

    function renderUserDetails(user) {
        currentDetailsUser = user;
        detailDraftIsActive = Boolean(user.is_active);
        detailDraftCanCreateProjects = Boolean(user.can_create_projects);
        const assignedProjects = user.assigned_projects || [];
        const assignedApplications = user.assigned_applications || [];
        const recentProjects = assignedProjects.slice(0, 1);
        const detailProjectCreationEnabled = projectCreationAllowedForUser(user);
        const isSelf = isCurrentSessionUser(user);
        const detailStatusLocked = isSelf && user.platform_role === 'admin' && user.is_active;

        const recentProjectsHtml = recentProjects.length
            ? recentProjects.map(project => `
                <div class="rounded-md border border-gray-200 bg-white px-3 py-3">
                    <div class="flex items-center justify-between gap-3">
                        <div class="min-w-0">
                            <p class="truncate text-sm font-medium text-gray-800">${escapeHtml(project.name)}</p>
                            <p class="text-xs text-gray-500">${escapeHtml(project.project_role_label || 'No project role')}</p>
                        </div>
                        ${accessBadge(project)}
                    </div>
                    <div class="mt-3 space-y-2">
                        ${(project.applications || []).length
                            ? project.applications.slice(0, 3).map(app => `
                                <div class="flex items-center justify-between gap-3 rounded-md border border-gray-200 bg-gray-50 px-3 py-2">
                                    <div class="min-w-0">
                                        <p class="truncate text-sm font-medium text-gray-700">${escapeHtml(app.name)}</p>
                                        <p class="text-xs text-gray-500">Application access</p>
                                    </div>
                                    ${accessBadge(app)}
                                </div>
                            `).join('')
                            : '<p class="text-sm text-gray-500">No assigned applications in this project.</p>'}
                    </div>
                </div>
            `).join('')
            : '<p class="text-sm text-gray-500">No assigned projects.</p>';

        const detailName = user.full_name || user.username;
        const detailWork = [user.job_title, user.organization].filter(Boolean).join(' · ');
        $('#userDetailsContent').html(`
            <div class="user-detail-identity">
                <span class="vm-person-avatar vm-av-${escapeHtml(user.avatar_color || 'egg')}${(user.avatar_text || '?').length === 1 ? ' is-single' : ''}" aria-hidden="true" data-i18n-skip>${escapeHtml(user.avatar_text || '?')}</span>
                <div class="min-w-0">
                    <h4 data-i18n-skip>${escapeHtml(detailName)}</h4>
                    <p data-i18n-skip>@${escapeHtml(user.username)}${detailWork ? ' · ' + escapeHtml(detailWork) : ''}</p>
                </div>
            </div>
            ${(user.email_shared_with || []).length ? `
            <div class="vm-banner vm-banner-warning" role="note">
                <p>Other accounts use the same email address: <span data-i18n-skip>${escapeHtml(user.email_shared_with.join(', '))}</span></p>
            </div>` : ''}
            ${user.state === 'invited' || user.state === 'unconfirmed' ? `
            <div class="vm-banner vm-banner-info user-detail-invited" role="note">
                <div>
                    <p>${user.state === 'invited' ? 'Waiting for the user to accept the invitation.' : 'Waiting for the user to confirm the email address.'}</p>
                    <p class="date-time-text">Sent: <span data-i18n-skip>${escapeHtml(user.waiting_since_display || '')}</span></p>
                </div>
                ${user.can_send_link ? '<button type="button" id="resendInvitation" class="vm-btn vm-btn-secondary vm-btn-sm">Send again</button>' : ''}
            </div>` : ''}
            <div class="space-y-3">
                <div class="user-detail-field flex items-center gap-3 px-3">
                    <span class="user-detail-field-label text-xs font-semibold uppercase tracking-wide text-gray-500">Username</span>
                    <span id="detailUsername" class="min-w-0 flex-1 truncate text-sm font-medium text-gray-700">${escapeHtml(user.username)}</span>
                    <span class="user-detail-divider" aria-hidden="true"></span>
                    <button class="edit-detail-field user-detail-icon-button" data-field="username" data-label="Username" aria-label="Edit username" title="Edit username">${editIcon}</button>
                </div>
                <div class="user-detail-field flex items-center gap-3 px-3">
                    <span class="user-detail-field-label text-xs font-semibold uppercase tracking-wide text-gray-500">Full name</span>
                    <span id="detailFullName" class="min-w-0 flex-1 truncate text-sm font-medium text-gray-700">${escapeHtml(user.full_name || 'N/A')}</span>
                    <span class="user-detail-divider" aria-hidden="true"></span>
                    <button class="edit-detail-field user-detail-icon-button" data-field="full_name" data-label="Full name" aria-label="Edit full name" title="Edit full name">${editIcon}</button>
                </div>
                <div class="user-detail-field flex items-center gap-3 px-3">
                    <span class="user-detail-field-label text-xs font-semibold uppercase tracking-wide text-gray-500">Email</span>
                    <span id="detailEmail" class="min-w-0 flex-1 truncate text-sm font-medium text-gray-700">${escapeHtml(user.email || 'N/A')}</span>
                    <span class="user-detail-divider" aria-hidden="true"></span>
                    <button class="edit-detail-field user-detail-icon-button" data-field="email" data-label="Email" aria-label="Edit email" title="Edit email">${editIcon}</button>
                </div>
                <div class="user-detail-field flex items-center gap-3 px-3">
                    <span class="user-detail-field-label text-xs font-semibold uppercase tracking-wide text-gray-500">Job title</span>
                    <span class="min-w-0 flex-1 truncate text-sm font-medium ${user.job_title ? 'text-gray-700' : 'text-gray-400'}">${escapeHtml(user.job_title || 'Not set')}</span>
                    <span class="user-detail-divider" aria-hidden="true"></span>
                    <button class="edit-detail-field user-detail-icon-button" data-field="job_title" data-label="Job title" aria-label="Edit job title" title="Edit job title">${editIcon}</button>
                </div>
                <div class="user-detail-field flex items-center gap-3 px-3">
                    <span class="user-detail-field-label text-xs font-semibold uppercase tracking-wide text-gray-500">Organization</span>
                    <span class="min-w-0 flex-1 truncate text-sm font-medium ${user.organization ? 'text-gray-700' : 'text-gray-400'}">${escapeHtml(user.organization || 'Not set')}</span>
                    <span class="user-detail-divider" aria-hidden="true"></span>
                    <button class="edit-detail-field user-detail-icon-button" data-field="organization" data-label="Organization" aria-label="Edit organization" title="Edit organization">${editIcon}</button>
                </div>
                <div class="user-detail-field flex items-center gap-3 px-3">
                    <span class="user-detail-field-label text-xs font-semibold uppercase tracking-wide text-gray-500">Department</span>
                    <span class="min-w-0 flex-1 truncate text-sm font-medium ${user.department ? 'text-gray-700' : 'text-gray-400'}">${escapeHtml(user.department || 'Not set')}</span>
                    <span class="user-detail-divider" aria-hidden="true"></span>
                    <button class="edit-detail-field user-detail-icon-button" data-field="department" data-label="Department" aria-label="Edit department" title="Edit department">${editIcon}</button>
                </div>
                <div class="user-detail-field flex items-center gap-3 px-3">
                    <span class="user-detail-field-label text-xs font-semibold uppercase tracking-wide text-gray-500">Location</span>
                    <span class="min-w-0 flex-1 truncate text-sm font-medium ${user.location ? 'text-gray-700' : 'text-gray-400'}">${escapeHtml(user.location || 'Not set')}</span>
                    <span class="user-detail-divider" aria-hidden="true"></span>
                    <button class="edit-detail-field user-detail-icon-button" data-field="location" data-label="Location" aria-label="Edit location" title="Edit location">${editIcon}</button>
                </div>
                <div class="user-detail-field flex items-center gap-3 px-3">
                    <span class="user-detail-field-label text-xs font-semibold uppercase tracking-wide text-gray-500">Password</span>
                    <span class="min-w-0 flex-1 truncate text-sm font-medium text-gray-700">********</span>
                    <span class="user-detail-divider" aria-hidden="true"></span>
                    <button type="button" class="open-user-password-modal user-detail-icon-button" aria-label="Change password" title="Change password">${editIcon}</button>
                </div>
            </div>
            <div class="space-y-3">
                <div class="user-detail-meta flex items-center gap-3 px-3 py-2">
                    <span class="user-detail-field-label text-xs font-semibold uppercase tracking-wide text-gray-500">ID</span>
                    <span class="min-w-0 flex-1 truncate text-sm font-medium text-gray-700">${user.id}</span>
                </div>
                <div class="user-detail-meta flex items-center gap-3 px-3 py-2">
                    <span class="user-detail-field-label text-xs font-semibold uppercase tracking-wide text-gray-500">Created</span>
                    <span class="date-time-text min-w-0 flex-1 whitespace-normal break-words text-sm font-medium text-gray-700">${escapeHtml(user.created_at_display || 'N/A')}</span>
                </div>
                <div class="user-detail-meta flex items-center gap-3 px-3 py-2">
                    <span class="user-detail-field-label text-xs font-semibold uppercase tracking-wide text-gray-500">Last login</span>
                    <span class="date-time-text min-w-0 flex-1 whitespace-normal break-words text-sm font-medium text-gray-700">${escapeHtml(user.last_login_display || 'Never')}</span>
                </div>
            </div>
            <div class="user-detail-setting px-4 py-3">
                <div class="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                    <div>
                        <p class="text-xs font-semibold uppercase tracking-wide text-gray-500">Role</p>
                        ${isSelf ? '<p class="mt-1 text-xs text-gray-500">Your own platform role is locked here to avoid accidental access loss.</p>' : ''}
                    </div>
                    <div class="inline-flex flex-wrap items-center gap-2 rounded-full border border-gray-200 bg-white p-1" role="group" aria-label="User role">
                        <button type="button" class="detail-role-button rounded-full px-4 py-2 text-sm font-medium transition" data-role="admin">Admin</button>
                        <button type="button" class="detail-role-button rounded-full px-4 py-2 text-sm font-medium transition" data-role="user">User</button>
                    </div>
                </div>
            </div>
            <div class="grid gap-3 sm:grid-cols-2">
                <div class="user-detail-setting px-4 py-3">
                    <div class="flex items-center justify-between gap-4">
                        <div>
                            <p class="text-xs font-semibold uppercase tracking-wide text-gray-500">Enabled</p>
                            <p id="detailUserStatusText" class="mt-1 text-sm text-gray-600">${statusText(user, user.is_active)}</p>
                        </div>
                        <button type="button" id="detailUserStatusToggle" class="relative inline-flex h-7 w-12 flex-shrink-0 items-center rounded-full border transition focus:outline-none focus:ring-2 focus:ring-yellow-500 focus:ring-offset-2 ${user.is_active ? 'bg-yellow-100 border-yellow-300' : 'bg-gray-100 border-gray-300'} ${detailStatusLocked ? 'cursor-not-allowed opacity-60' : ''}" aria-label="${detailStatusLocked ? 'Admins cannot disable their own account' : (user.is_active ? 'Disable user' : 'Enable user')}" aria-pressed="${user.is_active ? 'true' : 'false'}" ${detailStatusLocked ? 'disabled' : ''}>
                            <span id="detailUserStatusToggleTrack" class="absolute inset-0 rounded-full transition ${user.is_active ? 'bg-yellow-400' : 'bg-gray-300'}"></span>
                            <span id="detailUserStatusToggleKnob" class="relative inline-flex h-5 w-5 items-center justify-center rounded-full bg-white shadow-sm ring-1 transition-transform duration-200 ease-out ${user.is_active ? 'ring-yellow-200' : 'ring-gray-300'}" style="transform: ${user.is_active ? 'translateX(1.5rem)' : 'translateX(0.25rem)'};">
                                ${user.is_active ? `
                                    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" data-icon="check" id="detailUserStatusToggleIconOn" class="h-3.5 w-3.5 text-yellow-500" aria-hidden="true"><path d="M2.8 8.41 L4.95 10.56 C5.60 11.21 6.65 11.21 7.30 10.56 L13.2 4.67"/></svg>
                                    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" data-icon="x" id="detailUserStatusToggleIconOff" class="hidden h-3.5 w-3.5 text-gray-500" aria-hidden="true"><path d="M3.84 3.84 L12.16 12.16 M12.16 3.84 L3.84 12.16"/></svg>
                                ` : `
                                    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" data-icon="check" id="detailUserStatusToggleIconOn" class="hidden h-3.5 w-3.5 text-yellow-500" aria-hidden="true"><path d="M2.8 8.41 L4.95 10.56 C5.60 11.21 6.65 11.21 7.30 10.56 L13.2 4.67"/></svg>
                                    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" data-icon="x" id="detailUserStatusToggleIconOff" class="h-3.5 w-3.5 text-gray-500" aria-hidden="true"><path d="M3.84 3.84 L12.16 12.16 M12.16 3.84 L3.84 12.16"/></svg>
                                `}
                            </span>
                        </button>
                    </div>
                </div>
                <div class="user-detail-setting px-4 py-3">
                    <div class="flex items-center justify-between gap-4">
                        <div>
                            <p class="text-xs font-semibold uppercase tracking-wide text-gray-500">Can create projects</p>
                            <p id="detailProjectCreationText" class="mt-1 text-sm text-gray-600">${detailProjectCreationEnabled ? 'Can create new projects.' : 'Cannot create new projects.'}</p>
                        </div>
                        <button type="button" id="detailProjectCreationToggle" class="relative inline-flex h-7 w-12 flex-shrink-0 items-center rounded-full border border-gray-300 bg-white transition focus:outline-none focus:ring-2 focus:ring-yellow-500 focus:ring-offset-2" aria-label="Toggle project creation permission" aria-pressed="${detailProjectCreationEnabled ? 'true' : 'false'}">
                            <span id="detailProjectCreationToggleTrack" class="absolute inset-0 rounded-full transition"></span>
                            <span id="detailProjectCreationToggleKnob" class="relative inline-flex h-5 w-5 items-center justify-center rounded-full bg-white shadow-sm ring-1 ring-gray-300 transition-transform duration-200 ease-out" style="transform: ${detailProjectCreationEnabled ? 'translateX(1.5rem)' : 'translateX(0.25rem)'};">
                                <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" data-icon="check" id="detailProjectCreationToggleIconOn" class="${detailProjectCreationEnabled ? '' : 'hidden '}h-3.5 w-3.5 text-yellow-500" aria-hidden="true"><path d="M2.8 8.41 L4.95 10.56 C5.60 11.21 6.65 11.21 7.30 10.56 L13.2 4.67"/></svg>
                                <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" data-icon="x" id="detailProjectCreationToggleIconOff" class="${detailProjectCreationEnabled ? 'hidden ' : ''}h-3.5 w-3.5 text-gray-500" aria-hidden="true"><path d="M3.84 3.84 L12.16 12.16 M12.16 3.84 L3.84 12.16"/></svg>
                            </span>
                        </button>
                    </div>
                </div>
            </div>
            <div class="space-y-4">
                <h4 class="text-sm font-semibold text-gray-800">Assigned projects</h4>
                <div class="rounded-lg border border-gray-200 bg-gray-50 p-4">
                    <div class="flex flex-wrap items-center justify-between gap-3">
                        <h5 class="text-sm font-semibold text-gray-800">Recent project</h5>
                        <div class="flex flex-wrap items-center gap-3">
                            ${assignedProjects.length ? `<button type="button" class="open-user-projects-page text-sm font-medium text-yellow-600 hover:text-yellow-800" data-user-id="${user.id}">More projects</button>` : ''}
                            ${assignedApplications.length ? `<button type="button" class="open-user-applications-page text-sm font-medium text-yellow-600 hover:text-yellow-800" data-user-id="${user.id}">More applications</button>` : ''}
                        </div>
                    </div>
                    <div class="mt-3 space-y-3">${recentProjectsHtml}</div>
                </div>
            </div>
        `);
        $('#deleteUserFromDetails')
            .toggleClass('hidden', isSelf)
            .data('user-id', user.id)
            .data('username', user.username || '');
        applyDetailRoleStyles();
        applyDetailStatusStyles();
        applyDetailProjectCreationStyles();
    }

    function saveCurrentUserDetails(overrides, successMessage) {
        if (!currentDetailsUser) return;
        const payload = {
            username: currentDetailsUser.username,
            full_name: currentDetailsUser.full_name || '',
            email: currentDetailsUser.email || '',
            platform_role: currentDetailsUser.platform_role,
            can_create_projects: currentDetailsUser.can_create_projects,
            timezone: currentDetailsUser.timezone
        };
        $.ajax({
            url: `/api/users/${currentDetailsUser.id}`,
            method: 'PUT',
            contentType: 'application/json',
            data: JSON.stringify(Object.assign(payload, overrides))
        }).done(function() {
            notifyChanged();
            openUserDetails(currentDetailsUser.id);
            if (successMessage) {
                showSuccess('Saved', successMessage);
            }
        }).fail(showError);
    }

    function openUserDetails(userId) {
        $.getJSON(`/api/users/${userId}`).done(function(user) {
            renderUserDetails(user);
            $('#userDetailsModal').removeClass('hidden');
        }).fail(showError);
    }

    function openUserFieldEditModal(field, label) {
        if (!currentDetailsUser) return;
        editingUserField = field;
        editingUserFieldLabel = label;
        $('#userFieldEditTitle').text(`Edit ${label}`);
        $('#userFieldEditLabel').text(label);
        $('#userFieldEditInput')
            .attr('type', field === 'email' ? 'email' : 'text')
            .attr('maxlength', ['job_title', 'organization', 'department', 'location'].indexOf(field) === -1 ? null : 120)
            .val(currentDetailsUser[field] || '');
        $('#userFieldEditMessage').text('').removeClass('text-red-600');
        $('#userFieldEditModal').removeClass('hidden');
        setTimeout(function() {
            $('#userFieldEditInput').trigger('focus').trigger('select');
        }, 0);
    }

    function closeUserFieldEditModal() {
        $('#userFieldEditModal').addClass('hidden');
        $('#userFieldEditForm')[0].reset();
        $('#userFieldEditMessage').text('').removeClass('text-red-600');
        editingUserField = null;
        editingUserFieldLabel = '';
    }

    function openUserPasswordModal() {
        if (!currentDetailsUser) return;
        $('#detailNewPassword, #detailPasswordConfirmation').val('').attr('type', 'password');
        $('#userPasswordModalMessage').text('').removeClass('text-red-600');
        $('.toggle-detail-password-visibility')
            .attr('aria-pressed', 'false')
            .each(function() {
                const target = $(this).data('target');
                $(this)
                    .attr('aria-label', target === 'detailPasswordConfirmation' ? 'Show password confirmation' : 'Show new password')
                    .html(passwordVisibleIcon);
            });
        $('#userPasswordModal').removeClass('hidden');
    }

    function closeUserPasswordModal() {
        $('#userPasswordModal').addClass('hidden');
        $('#userPasswordForm')[0].reset();
        $('#detailNewPassword, #detailPasswordConfirmation').attr('type', 'password');
        $('#userPasswordModalMessage').text('').removeClass('text-red-600');
    }

    window.closeUserDetailsModal = function() {
        $('#userDetailsModal').addClass('hidden');
        currentDetailsUser = null;
        detailDraftIsActive = null;
        detailDraftCanCreateProjects = null;
        closeUserFieldEditModal();
        closeUserPasswordModal();
        $('#deleteUserFromDetails').addClass('hidden').removeData('user-id').removeData('username');
        $('#saveUserDetailsChanges').addClass('hidden').prop('disabled', false);
    }

    $('#userDetailsContent').on('click', '.edit-detail-field', function() {
        if (!currentDetailsUser) return;
        const field = $(this).data('field');
        const label = $(this).data('label');
        openUserFieldEditModal(field, label);
    });

    $('#userFieldEditForm').on('submit', function(event) {
        event.preventDefault();
        if (!currentDetailsUser || !editingUserField) return;
        const nextValue = String($('#userFieldEditInput').val() || '').trim();
        if (editingUserField === 'username' && !nextValue) {
            $('#userFieldEditMessage').text('Username is required.').addClass('text-red-600');
            return;
        }
        const payload = {
            username: currentDetailsUser.username,
            full_name: currentDetailsUser.full_name || '',
            email: currentDetailsUser.email || '',
            platform_role: currentDetailsUser.platform_role,
            can_create_projects: currentDetailsUser.can_create_projects,
            timezone: currentDetailsUser.timezone
        };
        payload[editingUserField] = nextValue;
        const userId = currentDetailsUser.id;
        const label = editingUserFieldLabel;
        $.ajax({
            url: `/api/users/${userId}`,
            method: 'PUT',
            contentType: 'application/json',
            data: JSON.stringify(payload)
        }).done(function() {
            closeUserFieldEditModal();
            notifyChanged();
            openUserDetails(userId);
            showSuccess('Saved', `${label} was updated successfully.`);
        }).fail(function(error) {
            $('#userFieldEditMessage')
                .text(error && error.responseJSON && error.responseJSON.error ? error.responseJSON.error : 'Request failed.')
                .addClass('text-red-600');
        });
    });

    $('#userDetailsContent').on('click', '.detail-role-button', function() {
        if (!currentDetailsUser) return;
        if (isCurrentSessionUser(currentDetailsUser)) {
            showLockedRoleMessage();
            return;
        }
        const nextRole = $(this).data('role') === 'admin' ? 'admin' : 'user';
        if (nextRole === currentDetailsUser.platform_role) return;
        saveCurrentUserDetails({
            platform_role: nextRole,
            can_create_projects: false
        }, 'Role was updated successfully.');
    });

    $('#userDetailsContent').on('click', '#detailProjectCreationToggle', function() {
        if (!currentDetailsUser || currentDetailsUser.platform_role === 'admin') return;
        detailDraftCanCreateProjects = !detailDraftCanCreateProjects;
        applyDetailProjectCreationStyles();
    });

    $('#userDetailsContent').on('click', '#detailUserStatusToggle', function() {
        if (!currentDetailsUser) return;
        if (isCurrentSessionUser(currentDetailsUser) && currentDetailsUser.platform_role === 'admin' && currentDetailsUser.is_active) {
            showInfo('Disable blocked', 'Admins cannot disable their own account.');
            return;
        }
        detailDraftIsActive = !detailDraftIsActive;
        applyDetailStatusStyles();
    });

    $('#saveUserDetailsChanges').on('click', function() {
        if (!currentDetailsUser || !detailHasPendingChanges()) return;
        const userId = currentDetailsUser.id;
        const requests = [];
        if (detailDraftIsActive !== Boolean(currentDetailsUser.is_active)) {
            requests.push($.ajax({
                url: `/api/users/${userId}/status`,
                method: 'PUT',
                contentType: 'application/json',
                data: JSON.stringify({ is_active: detailDraftIsActive })
            }));
        }
        if (currentDetailsUser.platform_role !== 'admin' && detailDraftCanCreateProjects !== Boolean(currentDetailsUser.can_create_projects)) {
            requests.push($.ajax({
                url: `/api/users/${userId}`,
                method: 'PUT',
                contentType: 'application/json',
                data: JSON.stringify({
                    username: currentDetailsUser.username,
                    full_name: currentDetailsUser.full_name || '',
                    email: currentDetailsUser.email || '',
                    platform_role: currentDetailsUser.platform_role,
                    can_create_projects: detailDraftCanCreateProjects,
                    timezone: currentDetailsUser.timezone
                })
            }));
        }
        $(this).prop('disabled', true);
        $.when.apply($, requests)
            .done(function() {
                notifyChanged();
                openUserDetails(userId);
                showSuccess('Saved', 'User details were updated successfully.');
            })
            .fail(showError)
            .always(function() {
                $('#saveUserDetailsChanges').prop('disabled', false);
            });
    });

    $('#userDetailsContent').on('click', '.open-user-password-modal', openUserPasswordModal);

    $('#userDetailsContent').on('click', '#resendInvitation', function() {
        if (!currentDetailsUser) return;
        const button = $(this).prop('disabled', true);
        const invited = currentDetailsUser.state === 'invited';
        $.ajax({ url: `/api/users/${currentDetailsUser.id}/${invited ? 'invitation' : 'confirmation'}`, method: 'POST' })
            .done(function(user) {
                notifyChanged();
                renderUserDetails(user);
                if (invited) showSuccess('Invitation sent', `The invitation was sent to ${user.email}.`);
                else showSuccess('Message sent', `The confirmation link was sent to ${user.email}.`);
            })
            .fail(function(error) {
                button.prop('disabled', false);
                showError(error);
            });
    });

    $('#userPasswordForm').on('submit', function(event) {
        event.preventDefault();
        if (!currentDetailsUser) return;
        const password = $('#detailNewPassword').val();
        const passwordConfirmation = $('#detailPasswordConfirmation').val();
        if (!password || !passwordConfirmation) {
            $('#userPasswordModalMessage').text('Enter and confirm the new password.').addClass('text-red-600');
            return;
        }
        if (password !== passwordConfirmation) {
            $('#userPasswordModalMessage').text('Password confirmation does not match.').addClass('text-red-600');
            return;
        }
        const payload = {
            username: currentDetailsUser.username,
            full_name: currentDetailsUser.full_name || '',
            email: currentDetailsUser.email || '',
            platform_role: currentDetailsUser.platform_role,
            can_create_projects: currentDetailsUser.can_create_projects,
            timezone: currentDetailsUser.timezone,
            password,
            password_confirmation: passwordConfirmation
        };
        $.ajax({
            url: `/api/users/${currentDetailsUser.id}`,
            method: 'PUT',
            contentType: 'application/json',
            data: JSON.stringify(payload)
        }).done(function() {
            const userId = currentDetailsUser.id;
            closeUserPasswordModal();
            notifyChanged();
            openUserDetails(userId);
            showSuccess('Saved', 'Password was updated successfully.');
        }).fail(function(error) {
            $('#userPasswordModalMessage')
                .text(error && error.responseJSON && error.responseJSON.error ? error.responseJSON.error : 'Request failed.')
                .addClass('text-red-600');
        });
    });

    $('#userPasswordForm').on('click', '.toggle-detail-password-visibility', function() {
        const targetId = $(this).data('target');
        const input = $(`#${targetId}`);
        const reveal = input.attr('type') === 'password';
        input.attr('type', reveal ? 'text' : 'password');
        $(this)
            .attr('aria-pressed', reveal ? 'true' : 'false')
            .attr('aria-label', targetId === 'detailPasswordConfirmation'
                ? `${reveal ? 'Hide' : 'Show'} password confirmation`
                : `${reveal ? 'Hide' : 'Show'} new password`)
            .html(reveal ? passwordHiddenIcon : passwordVisibleIcon);
    });

    $('#deleteUserFromDetails').on('click', function() {
        const userId = Number($(this).data('user-id'));
        const username = String($(this).data('username') || 'this user');
        if (!userId || !currentDetailsUser) return;
        if (currentSessionUserId && userId === Number(currentSessionUserId)) {
            showInfo('Deletion blocked', 'You cannot delete your own account.');
            return;
        }
        showConfirm(
            'Delete user',
            `Delete ${username}? This permanently removes the user. User ID ${userId} cannot be used again.`,
            'Delete',
            function() {
                $.ajax({
                    url: `/api/users/${userId}`,
                    method: 'DELETE'
                }).done(function(response) {
                    closeUserDetailsModal();
                    notifyChanged();
                    showSuccess('Deleted', response && response.message ? response.message : 'User deleted successfully.');
                }).fail(showError);
            }
        );
    });

    $('#userPasswordCancel, #userPasswordModalClose').on('click', closeUserPasswordModal);
    $('#userPasswordModal').on('click', function(event) {
        if (event.target.id === 'userPasswordModal') {
            closeUserPasswordModal();
        }
    });
    $('#userFieldEditCancel, #userFieldEditModalClose').on('click', closeUserFieldEditModal);
    $('#userFieldEditModal').on('click', function(event) {
        if (event.target.id === 'userFieldEditModal') {
            closeUserFieldEditModal();
        }
    });

    $('#userDetailsContent').on('click', '.open-user-projects-page', function() {
        if (!currentDetailsUser) return;
        const ids = (currentDetailsUser.assigned_projects || []).map(project => project.id).join(',');
        window.location.href = ids ? `/projects?ids=${encodeURIComponent(ids)}` : '/projects';
    });

    $('#userDetailsContent').on('click', '.open-user-applications-page', function() {
        if (!currentDetailsUser) return;
        const ids = (currentDetailsUser.assigned_applications || []).map(app => app.id).join(',');
        window.location.href = ids ? `/applications?ids=${encodeURIComponent(ids)}` : '/applications';
    });
    $('#userDetailsModal').on('click', function(e) {
        if (e.target.id === 'userDetailsModal') closeUserDetailsModal();
    });

    window.VM = Object.assign(window.VM || {}, {
        userDetails: Object.assign(hooks, {
            open: openUserDetails,
            available: function() { return document.body.dataset.platformRole === 'admin' && !!document.getElementById('userDetailsModal'); }
        })
    });
}());
