/* Users and access page. Server values come from the #usersData JSON block. */
var usersPageData = JSON.parse(document.getElementById('usersData').textContent);

(function() {
    let users = [];
    let projects = [];
    let memberships = [];
    let applicationMemberships = [];
    let projectApplicationsById = {};
    let membershipSearchTerm = '';
    let usersPage = 1;
    let usersTotalForPager = 0;
    let membershipsPage = 1;
    let usersSortKey = 'username';
    let usersSortDirection = 'asc';
    const usersSortStorageKey = `vermicelli:${window.currentUsername || 'anonymous'}:users-sort`;
    const usersSortKeys = ['username', 'full_name', 'role', 'created'];
    const usersPager = VM.pager('#usersPagination', {
        id: 'users',
        onChange: function(page) { usersPage = page; renderUsers(); }
    });
    const membershipsPager = VM.pager('#membershipsPagination', {
        sizes: null,
        defaultSize: 1,
        hideInfo: true,
        onChange: function(page) { membershipsPage = page; renderMemberships(); }
    });
    const MEMBERSHIPS_PAGE_SIZE = 10;  // projects per page
    const currentSessionUserId = usersPageData.currentUserId;
    const initialUsersParams = new URLSearchParams(window.location.search);
    const initialUsersSubpage = initialUsersParams.get('tab') === 'access' ? 'projectAccess' : 'usersTable';
    const initialDetailsUserId = Number(initialUsersParams.get('user_id') || 0) || (window.VM && VM.takePendingUserDetails ? VM.takePendingUserDetails() : 0) || 0;
    let initialDetailsOpened = false;

    function loadUsersSortPreference() {
        try {
            const saved = JSON.parse(localStorage.getItem(usersSortStorageKey) || '{}');
            if (usersSortKeys.includes(saved.key)) {
                usersSortKey = saved.key;
            }
            if (saved.direction === 'asc' || saved.direction === 'desc') {
                usersSortDirection = saved.direction;
            }
        } catch (error) {
            localStorage.removeItem(usersSortStorageKey);
        }
    }

    function saveUsersSortPreference() {
        localStorage.setItem(usersSortStorageKey, JSON.stringify({
            key: usersSortKey,
            direction: usersSortDirection
        }));
    }

    loadUsersSortPreference();

    const detailsIcon = `
        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" data-icon="circle-user" class="w-6 h-6" aria-hidden="true"><path d="M1.47 8 A6.52 6.52 0 1 0 14.52 8 A6.52 6.52 0 1 0 1.47 8 Z"/><circle cx="8" cy="5.97" r="2.02"/><path d="M3.72 12.93 C4.17 11.15 5.74 10.47 8 10.47 C10.25 10.47 11.82 11.15 12.27 12.93"/></svg>`;
    const deleteUserIcon = `
        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" data-icon="trash" class="w-6 h-6" aria-hidden="true"><path d="M1.69 3.75 L14.81 3.75 M6.25 3.75 L6.25 3.25 A1.36 1.36 0 0 1 7.75 1.75 L8.75 1.75 A1.36 1.36 0 0 1 10.25 3.25 L10.25 3.75"/><path d="M3.28 3.75 L4.06 11.24 C4.37 14.25 4.92 14.75 8.09 14.75 L8.40 14.75 C11.57 14.75 12.12 14.25 12.43 11.24 L13.21 3.75"/><path d="M6.5 6.95 L6.75 11.54 M10 6.95 L9.75 11.54"/></svg>`;
    const passwordVisibleIcon = `
        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" data-icon="eye" class="h-5 w-5" aria-hidden="true"><path d="M1.92 8.73 C1.6 8.28 1.6 7.71 1.92 7.26 C3.56 4.88 5.70 3.48 8 3.48 C10.29 3.48 12.43 4.88 14.07 7.26 C14.4 7.71 14.4 8.28 14.07 8.73 C12.43 11.11 10.29 12.51 8 12.51 C5.70 12.51 3.56 11.11 1.92 8.73 Z"/><circle cx="8" cy="8" r="2.46"/></svg>`;
    const passwordHiddenIcon = `
        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" data-icon="eye-off" class="h-5 w-5" aria-hidden="true"><mask id="vmi-eye-off-m0" maskUnits="userSpaceOnUse" x="0" y="0" width="16" height="16" stroke="none"><rect width="16" height="16" fill="#fff"/><path d="M2.56 2.56 L13.43 13.43" stroke="#000" stroke-width="5" stroke-linecap="round" stroke-linejoin="round" fill="none"/></mask><g mask="url(#vmi-eye-off-m0)"><path d="M1.80 8.75 C1.47 8.29 1.47 7.70 1.80 7.24 C3.48 4.82 5.65 3.39 8 3.39 C10.34 3.39 12.51 4.82 14.19 7.24 C14.52 7.70 14.52 8.29 14.19 8.75 C12.51 11.18 10.34 12.60 8 12.60 C5.65 12.60 3.48 11.18 1.80 8.75 Z"/><circle cx="8" cy="8" r="2.30"/></g><path d="M2.56 2.56 L13.43 13.43"/></svg>`;
    const editIcon = `
        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" data-icon="pencil" class="size-6" aria-hidden="true"><path d="M1.93 12.73 L2.33 10.54 A0.91 0.91 0 0 1 2.58 10.05 L9.06 3.58 A2.18 2.18 0 0 1 12.15 3.58 L12.41 3.84 A2.18 2.18 0 0 1 12.41 6.93 L5.94 13.41 A0.91 0.91 0 0 1 5.46 13.66 L3.26 14.06 A1.14 1.14 0 0 1 1.93 12.73 Z"/><path d="M9.48 5.10 L10.89 6.51"/></svg>`;
    const accessRemoveIcon = `
        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" data-icon="circle-x" class="h-3.5 w-3.5" aria-hidden="true"><path d="M1.6 8 A6.4 6.4 0 1 0 14.4 8 A6.4 6.4 0 1 0 1.6 8 Z"/><path d="M5.79 5.79 L10.20 10.20 M10.20 5.79 L5.79 10.20"/></svg>`;
    const adminAccessIcon = `
        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" data-icon="shield-check" class="h-4 w-4" aria-hidden="true"><path d="M7.07 2.15 C7.62 1.77 8.37 1.77 8.92 2.15 C9.89 2.83 10.81 3.26 11.69 3.39 A1.70 1.70 0 0 1 13.25 5.09 L13.25 8 C13.25 11.07 11.27 13.12 8.92 14.27 C8.33 14.57 7.66 14.57 7.07 14.27 C4.72 13.12 2.75 11.07 2.75 8 L2.75 5.09 A1.70 1.70 0 0 1 4.30 3.39 C5.18 3.26 6.11 2.83 7.07 2.15 Z"/><path d="M5.9 8 L6.70 8.82 C7.07 9.19 7.66 9.19 8.03 8.82 L10.1 6.72"/></svg>`;
    const managerAccessIcon = `
        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" data-icon="briefcase" class="h-4 w-4" aria-hidden="true"><path d="M6.37 4.75 L10.12 4.75 C13.83 4.75 14.44 5.37 14.44 9.14 L14.44 9.14 C14.44 12.66 13.83 13.25 10.12 13.25 L6.37 13.25 C2.66 13.25 2.05 12.66 2.05 9.14 L2.05 9.14 C2.05 5.37 2.66 4.75 6.37 4.75 Z"/><path d="M5.75 4.75 L5.75 4.06 A1.64 1.64 0 0 1 7.41 2.25 L9.08 2.25 A1.64 1.64 0 0 1 10.75 4.06 L10.75 4.75"/><path d="M7.20 8.75 L9.29 8.75"/></svg>`;
    const sweetAlertShieldIcon = adminAccessIcon
        .replace('stroke-width="1.5"', 'stroke-width="0.5625"')
        .replace('class="h-4 w-4"', 'class="h-28 w-28"');

    function escapeHtml(value) { return VM.escapeHtml(value); }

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

    function confirmProjectApplicationAccessRemoval(details, onDecision) {
        const applications = details && Array.isArray(details.applications) ? details.applications : [];
        if (!applications.length) {
            showConfirm(
                'Remove project access?',
                'This user will be removed from the project access list.',
                'Remove',
                function() {
                    onDecision(false);
                }
            );
            return;
        }

        const accessList = applications
            .map(function(application) {
                return `${application.application_name} (${application.access_label || application.access_code})`;
            })
            .join(', ');
        const projectName = details.project_name || 'this project';
        Swal.fire({
            title: 'Remove project access?',
            text: `The user has access to the applications inside ${projectName}: ${accessList}. Do you want to delete the user from all the applications of the project?`,
            icon: 'warning',
            showCancelButton: true,
            showDenyButton: true,
            confirmButtonText: 'Yes, delete all',
            denyButtonText: 'No, keep application access',
            cancelButtonText: 'Cancel',
            customClass: {
                popup: 'users-page-swal bg-white rounded-lg shadow-lg',
                title: 'text-xl font-bold text-gray-800',
                content: 'text-gray-700',
                confirmButton: 'btn btn-danger',
                denyButton: 'btn btn-secondary',
                cancelButton: 'btn btn-secondary',
                actions: 'flex justify-center space-x-4'
            },
            buttonsStyling: false,
            scrollbarPadding: false
        }).then(function(result) {
            if (result.isConfirmed) {
                onDecision(true);
            } else if (result.isDenied) {
                onDecision(false);
            }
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

    function showShieldInfo(title, text) {
        Swal.fire({
            title,
            text,
            iconHtml: `<span class="users-shield-icon inline-flex items-center justify-center" style="color: var(--info); animation: shield-shake 0.8s ease-in-out infinite;">${sweetAlertShieldIcon}</span>`,
            confirmButtonText: 'OK',
            customClass: {
                popup: 'users-page-swal bg-white rounded-lg shadow-lg',
                title: 'text-xl font-bold text-gray-800',
                content: 'text-gray-700',
                icon: 'border-0 !w-[9.5rem] !h-[9.5rem]',
                confirmButton: 'btn btn-primary users-page-primary',
                actions: 'flex justify-center'
            },
            buttonsStyling: false,
            scrollbarPadding: false
        });
    }

    function userDisplayName(user) {
        if (!user) {
            return '';
        }
        return user.full_name ? `${user.username} (${user.full_name})` : user.username;
    }

    function accessChipUsername(user) {
        return user && user.username ? user.username : '';
    }

    function adminUsers() {
        return users.filter(user => user.platform_role === 'admin');
    }

    function accessModalMode() {
        return $('#accessMode').val() === 'application' ? 'application' : 'project';
    }

    function isApplicationAccessMode() {
        return accessModalMode() === 'application';
    }

    function applicationsForProject(projectId) {
        return projectId ? (projectApplicationsById[projectId] || []) : [];
    }

    function selectedMembershipApplicationId() {
        return Number($('#membershipApplication').val() || 0);
    }

    function selectedApplicationMembershipRecord() {
        const projectId = selectedMembershipProjectId();
        const applicationId = selectedMembershipApplicationId();
        const userId = selectedMembershipUserId();
        if (!projectId || !applicationId || !userId) {
            return null;
        }
        return applicationMemberships.find(membership =>
            Number(membership.project_id) === projectId
            && Number(membership.application_id) === applicationId
            && Number(membership.user_id) === userId
        ) || null;
    }

    function selectedUserHasInheritedApplicationAccess() {
        const membership = selectedMembershipRecord();
        return Boolean(membership && membership.project_role === 'project_admin');
    }

    function applicationAccessLevelForCurrentSelection() {
        const selectedUser = selectedMembershipUser();
        if (!selectedMembershipProjectId() || !selectedMembershipApplicationId() || !selectedUser) {
            return 'view_only';
        }
        if (selectedUser.platform_role === 'admin' || selectedUserHasInheritedApplicationAccess()) {
            return 'read_write';
        }
        const applicationMembership = selectedApplicationMembershipRecord();
        return applicationMembership ? applicationMembership.access_level : 'view_only';
    }

    function applicationAccessEnabled() {
        return ($('#applicationAccessEnabled').val() || 'false') === 'true';
    }

    function applicationAccessEnabledForCurrentSelection() {
        const selectedUser = selectedMembershipUser();
        if (!selectedMembershipProjectId() || !selectedMembershipApplicationId() || !selectedUser) {
            return false;
        }
        if (selectedUser.platform_role === 'admin' || selectedUserHasInheritedApplicationAccess()) {
            return true;
        }
        return Boolean(selectedApplicationMembershipRecord());
    }

    function applicationAccessEnabledToggleDisabled() {
        const selectedUser = selectedMembershipUser();
        return !selectedMembershipProjectId()
            || !selectedMembershipApplicationId()
            || !selectedUser
            || selectedUser.platform_role === 'admin'
            || selectedUserHasInheritedApplicationAccess();
    }

    function applicationAccessToggleDisabled() {
        const selectedUser = selectedMembershipUser();
        return !selectedMembershipApplicationId()
            || !selectedUser
            || !applicationAccessEnabled()
            || selectedUser.platform_role === 'admin'
            || selectedUserHasInheritedApplicationAccess();
    }

    function applyAccessModeButtonStyles() {
        const mode = accessModalMode();
        $('.access-mode-button').each(function() {
            const isActive = $(this).data('access-mode') === mode;
            $(this)
                .toggleClass('is-active', isActive)
                .attr('aria-selected', isActive ? 'true' : 'false');
        });
    }

    function applyAccessModalMode() {
        const applicationMode = isApplicationAccessMode();
        $('#accessApplicationSection').toggleClass('hidden', !applicationMode);
        $('#applicationAccessEnabledSection').toggleClass('hidden', !applicationMode);
        $('#applicationAccessToggleSection').toggleClass('hidden', !applicationMode);
        $('#projectRoleSection').toggleClass('hidden', applicationMode);
        if (!applicationMode) {
            $('#membershipApplication').val('');
            $('#accessApplicationDropdownSelected').text('Select application');
            $('#accessApplicationDropdownPanel').addClass('hidden');
            $('#accessApplicationSearchInput').val('');
            $('#applicationAccessEnabled').val('false');
            $('#applicationAccessLevel').val('view_only');
        }
        applyAccessModeButtonStyles();
    }

    function setAccessModalMode(mode) {
        const normalizedMode = mode === 'application' ? 'application' : 'project';
        if (accessModalMode() === normalizedMode) {
            return;
        }
        $('#accessMode').val(normalizedMode);
        clearAccessModalMessage();
        applyAccessModalMode();
        renderAccessApplicationOptions();
        syncMembershipRoleFromSelection();
    }

    function renderAdminAccessSummary() {
        const admins = adminUsers();
        if (!admins.length) {
            $('#adminAccessSummary').empty();
            return;
        }

        const adminChips = admins.map(function(user) {
            return `
                <span class="vm-access-chip is-admin">
                    ${VM.userDot(user)}
                    <button type="button" class="open-access-user-details" data-user-id="${user.id}">${escapeHtml(accessChipUsername(user))}</button>
                    <span class="vm-access-chip-mark is-admin" title="Platform Admin" aria-label="Platform Admin">${adminAccessIcon}</span>
                </span>
            `;
        }).join('');

        $('#adminAccessSummary').html(`
            <div class="admin-access-summary-card users-blue-surface rounded-xl border p-4">
                <div class="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                    <div>
                        <h3 class="admin-access-summary-title users-blue-strong text-sm font-semibold">Platform admins</h3>
                        <p class="admin-access-summary-text users-blue-text mt-1 text-sm">Admins have access to every project and application, so they are listed once here and not repeated below.</p>
                    </div>
                </div>
                <div class="mt-4 flex flex-wrap gap-2">
                    ${adminChips}
                </div>
            </div>
        `);
    }

    function paginateMembershipCards(cards) {
        const pages = [];
        let currentPageCards = [];
        let currentWeight = 0;

        cards.forEach(function(card) {
            const cardWeight = Math.max(1, Number(card.weight) || 1);
            if (currentPageCards.length && currentWeight + cardWeight > MEMBERSHIPS_PAGE_SIZE) {
                pages.push(currentPageCards);
                currentPageCards = [];
                currentWeight = 0;
            }
            currentPageCards.push(card);
            currentWeight += cardWeight;
        });

        if (currentPageCards.length) {
            pages.push(currentPageCards);
        }

        return pages;
    }

    function renderMembershipPagination(totalPages) {
        membershipsPager.update({ page: membershipsPage, total: totalPages });
    }

    function renderUsersPagination() {
        usersPager.update({ page: usersPage, total: usersTotalForPager });
    }

    function usersSortIndicatorSvg(direction) {
        if (direction === 'asc') {
            return `
                <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" data-icon="chevron-up" class="users-sort-icon" aria-hidden="true"><path d="M4.25 9.87 L6.82 7.30 C7.47 6.65 8.52 6.65 9.17 7.30 L11.74 9.87"/></svg>
            `;
        }
        if (direction === 'desc') {
            return `
                <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" data-icon="chevron-down" class="users-sort-icon" aria-hidden="true"><path d="M4.25 6.12 L6.82 8.69 C7.47 9.34 8.52 9.34 9.17 8.69 L11.74 6.12"/></svg>
            `;
        }
        return `
            <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" data-icon="chevrons-up-down" class="users-sort-icon" aria-hidden="true"><path d="M5.08 5.71 L6.82 3.97 C7.47 3.32 8.52 3.32 9.17 3.97 L10.91 5.71 M5.08 9.87 L6.82 11.60 C7.47 12.25 8.52 12.25 9.17 11.60 L10.91 9.87"/></svg>
        `;
    }

    function updateUsersSortIndicators() {
        $('.users-sort-button').each(function() {
            const key = $(this).data('sort-key');
            const direction = key === usersSortKey ? usersSortDirection : 'neutral';
            $(this).find('.users-sort-indicator').html(usersSortIndicatorSvg(direction));
        });
    }

    function sortedUsers() {
        const multiplier = usersSortDirection === 'asc' ? 1 : -1;
        return users.slice().sort(function(left, right) {
            let leftValue = '';
            let rightValue = '';

            if (usersSortKey === 'full_name') {
                leftValue = (left.full_name || '').toLowerCase();
                rightValue = (right.full_name || '').toLowerCase();
            } else if (usersSortKey === 'role') {
                leftValue = (left.platform_role_label || left.platform_role || '').toLowerCase();
                rightValue = (right.platform_role_label || right.platform_role || '').toLowerCase();
            } else if (usersSortKey === 'created') {
                leftValue = left.created_at || '';
                rightValue = right.created_at || '';
            } else {
                leftValue = (left.username || '').toLowerCase();
                rightValue = (right.username || '').toLowerCase();
            }

            if (leftValue < rightValue) return -1 * multiplier;
            if (leftValue > rightValue) return 1 * multiplier;
            return Number(left.id || 0) - Number(right.id || 0);
        });
    }

    function switchSubpage(subpageId) {
        $('.users-subpage').addClass('hidden');
        $(`#${subpageId}`).removeClass('hidden');
        $('.users-subpage-tab').removeClass('active').attr('aria-selected', 'false');
        $(`.users-subpage-tab[data-subpage="${subpageId}"]`).addClass('active').attr('aria-selected', 'true');
        const accessActive = subpageId === 'projectAccess';
        $('#usersToolbarActions').toggleClass('hidden', accessActive);
        $('#accessToolbarActions').toggleClass('hidden', !accessActive).toggleClass('flex', accessActive);
    }

    function accessBadge(item) {
        const code = item.project_role_code || item.access_code || '';
        const classes = 'vm-tone ' + window.VMTone.forAccess(code);
        return `<span class="inline-flex items-center rounded-md border px-2.5 py-1 text-xs font-semibold ${classes}">${escapeHtml(window.VMTone.label(code) || 'N/A')}</span>`;
    }

    function applyMembershipRoleStyles() {
        const currentRole = $('#projectRole').val() || 'none';
        const projectId = Number($('#membershipProject').val() || 0);
        const userId = Number($('#membershipUser').val() || 0);
        const selectedUser = users.find(user => Number(user.id) === userId) || null;
        const hasSelection = Boolean(projectId && userId);
        const isAdminUser = Boolean(selectedUser && selectedUser.platform_role === 'admin');
        $('.membership-role-button').each(function() {
            const role = $(this).data('role');
            const isActive = role === currentRole;
            const isUnavailableForAdmin = isAdminUser && role !== 'project_admin';
            const isDisabled = !hasSelection;
            $(this)
                .toggleClass('cursor-not-allowed opacity-60', isDisabled)
                .toggleClass('cursor-pointer', !isDisabled)
                .toggleClass('is-active', isActive)
                .toggleClass('is-unavailable', isUnavailableForAdmin && !isActive)
                .toggleClass('bg-gray-100 shadow-none', (isDisabled || isUnavailableForAdmin) && !isActive)
                .prop('disabled', isDisabled)
                .attr('aria-pressed', isActive ? 'true' : 'false');
        });
    }

    function selectedMembershipProjectId() {
        return Number($('#membershipProject').val() || 0);
    }

    function selectedMembershipUserId() {
        return Number($('#membershipUser').val() || 0);
    }

    function selectedMembershipUser() {
        const userId = selectedMembershipUserId();
        return users.find(user => Number(user.id) === userId) || null;
    }

    function selectedMembershipRecord() {
        const projectId = selectedMembershipProjectId();
        const userId = selectedMembershipUserId();
        if (!projectId || !userId) {
            return null;
        }
        return memberships.find(membership =>
            Number(membership.project_id) === projectId && Number(membership.user_id) === userId
        ) || null;
    }

    function projectMembershipForUserInProject(userId, projectId) {
        if (!projectId || !userId) {
            return null;
        }
        return memberships.find(membership =>
            Number(membership.project_id) === projectId && Number(membership.user_id) === Number(userId)
        ) || null;
    }

    function projectMembershipForUser(userId) {
        return projectMembershipForUserInProject(userId, selectedMembershipProjectId());
    }

    function userIsManagerForProject(userId, projectId) {
        const membership = projectMembershipForUserInProject(userId, Number(projectId || 0));
        return Boolean(membership && membership.project_role === 'project_admin');
    }

    function userIsProjectManager(userId) {
        return userIsManagerForProject(userId, selectedMembershipProjectId());
    }

    function membershipRoleForCurrentSelection() {
        const projectId = selectedMembershipProjectId();
        const selectedUser = selectedMembershipUser();
        if (!projectId || !selectedUser) {
            return 'none';
        }
        if (selectedUser.platform_role === 'admin') {
            return 'project_admin';
        }
        const membership = selectedMembershipRecord();
        return membership ? membership.project_role : 'none';
    }

    function shouldShowAccessSaveButton() {
        const projectId = selectedMembershipProjectId();
        const selectedUser = selectedMembershipUser();
        if (!projectId || !selectedUser || selectedUser.platform_role === 'admin') {
            return false;
        }
        if (isApplicationAccessMode()) {
            const applicationId = selectedMembershipApplicationId();
            const currentAccessLevel = $('#applicationAccessLevel').val() || 'view_only';
            const existingApplicationMembership = selectedApplicationMembershipRecord();
            const isEnabled = applicationAccessEnabled();
            if (!applicationId || selectedUserHasInheritedApplicationAccess()) {
                return false;
            }
            return existingApplicationMembership
                ? !isEnabled || currentAccessLevel !== applicationAccessLevelForCurrentSelection()
                : isEnabled && ['view_only', 'read_write'].includes(currentAccessLevel);
        }
        const currentRole = $('#projectRole').val() || 'none';
        return currentRole !== membershipRoleForCurrentSelection();
    }

    function updateAccessSaveButton() {
        const shouldShow = shouldShowAccessSaveButton();
        $('#saveAccessButton').toggleClass('hidden', !shouldShow);
        if (shouldShow) {
            $('#accessModalMessage').addClass('hidden').text('');
        }
    }

    function clearAccessModalMessage() {
        $('#accessModalMessage').addClass('hidden').text('');
    }

    function showAccessSavedMessage(text) {
        $('#accessModalMessage')
            .text(text || 'Access saved.')
            .removeClass('hidden');
        $('#saveAccessButton').addClass('hidden');
    }

    function syncMembershipRoleFromSelection() {
        $('#projectRole').val(membershipRoleForCurrentSelection());
        $('#applicationAccessEnabled').val(applicationAccessEnabledForCurrentSelection() ? 'true' : 'false');
        $('#applicationAccessLevel').val(applicationAccessLevelForCurrentSelection());
        applyMembershipRoleStyles();
        applyApplicationAccessEnabledStyles();
        applyApplicationAccessStyles();
        updateAccessSaveButton();
    }

    function setMembershipRole(role) {
        const normalizedRole = ['none', 'project_admin', 'project_user'].includes(role) ? role : 'none';
        $('#projectRole').val(normalizedRole);
        clearAccessModalMessage();
        applyMembershipRoleStyles();
        updateAccessSaveButton();
    }

    function applyApplicationAccessEnabledStyles() {
        const isEnabled = applicationAccessEnabled();
        const isDisabled = applicationAccessEnabledToggleDisabled();
        $('#applicationAccessEnabledToggle')
            .toggleClass('bg-yellow-100 border-yellow-300', isEnabled)
            .toggleClass('bg-gray-100 border-gray-300', !isEnabled)
            .toggleClass('opacity-60 cursor-not-allowed', isDisabled)
            .toggleClass('cursor-pointer', !isDisabled)
            .prop('disabled', isDisabled)
            .attr('aria-pressed', isEnabled ? 'true' : 'false');
        $('#applicationAccessEnabledToggleTrack')
            .toggleClass('bg-yellow-400', isEnabled)
            .toggleClass('bg-gray-300', !isEnabled);
        $('#applicationAccessEnabledToggleKnob')
            .toggleClass('ring-yellow-200', isEnabled)
            .toggleClass('ring-gray-300', !isEnabled)
            .css('transform', isEnabled ? 'translateX(1.5rem)' : 'translateX(0.25rem)');
        $('#applicationAccessEnabledLabelOff')
            .toggleClass('text-gray-700', !isEnabled)
            .toggleClass('text-gray-500', isEnabled);
        $('#applicationAccessEnabledLabelOn')
            .toggleClass('text-yellow-700', isEnabled)
            .toggleClass('text-gray-500', !isEnabled);
    }

    function setApplicationAccessEnabled(enabled) {
        $('#applicationAccessEnabled').val(enabled ? 'true' : 'false');
        clearAccessModalMessage();
        applyApplicationAccessEnabledStyles();
        applyApplicationAccessStyles();
        updateAccessSaveButton();
    }

    function applyApplicationAccessStyles() {
        const isReadWrite = ($('#applicationAccessLevel').val() || 'view_only') === 'read_write';
        const isDisabled = applicationAccessToggleDisabled();
        $('#applicationAccessToggle')
            .toggleClass('bg-yellow-100 border-yellow-300', isReadWrite)
            .toggleClass('bg-gray-100 border-gray-300', !isReadWrite)
            .toggleClass('opacity-60 cursor-not-allowed', isDisabled)
            .toggleClass('cursor-pointer', !isDisabled)
            .prop('disabled', isDisabled)
            .attr('aria-pressed', isReadWrite ? 'true' : 'false');
        $('#applicationAccessToggleTrack')
            .toggleClass('bg-yellow-400', isReadWrite)
            .toggleClass('bg-gray-300', !isReadWrite);
        $('#applicationAccessToggleKnob')
            .toggleClass('ring-yellow-200', isReadWrite)
            .toggleClass('ring-gray-300', !isReadWrite)
            .css('transform', isReadWrite ? 'translateX(1.5rem)' : 'translateX(0.25rem)');
        $('#applicationAccessLabelRo')
            .toggleClass('text-gray-700', !isReadWrite)
            .toggleClass('text-gray-500', isReadWrite);
        $('#applicationAccessLabelRw')
            .toggleClass('text-yellow-700', isReadWrite)
            .toggleClass('text-gray-500', !isReadWrite);
        $('#applicationAccessToggleSection')
            .toggleClass('opacity-60', isDisabled)
            .toggleClass('opacity-100', !isDisabled);
    }

    function setApplicationAccessLevel(level) {
        const normalizedLevel = level === 'read_write' ? 'read_write' : 'view_only';
        $('#applicationAccessLevel').val(normalizedLevel);
        clearAccessModalMessage();
        applyApplicationAccessStyles();
        updateAccessSaveButton();
    }

    function removeProjectAccessWithApplicationChoice(membershipId, onSuccess) {
        if (!membershipId) {
            return;
        }

        function removeProjectAccess(deleteApplicationAccess) {
            $.ajax({
                url: `/api/project_memberships/${membershipId}`,
                method: 'DELETE',
                contentType: 'application/json',
                data: JSON.stringify({ delete_application_access: Boolean(deleteApplicationAccess) })
            }).done(function() {
                loadAll();
                if (onSuccess) {
                    onSuccess();
                }
            }).fail(showError);
        }

        $.ajax({
            url: `/api/project_memberships/${membershipId}/application_access`,
            method: 'GET'
        }).done(function(details) {
            confirmProjectApplicationAccessRemoval(details, removeProjectAccess);
        }).fail(showError);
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

    function applyPlatformRoleStyles() {
        const currentRole = $('#platformRole').val() || 'user';
        $('.platform-role-button').each(function() {
            const isActive = $(this).data('role') === currentRole;
            $(this)
                .toggleClass('is-active', isActive)
                .attr('aria-pressed', isActive ? 'true' : 'false');
        });
    }

    function applyProjectCreationStyles() {
        const isEnabled = $('#canCreateProjects').is(':checked');
        const isDisabled = $('#canCreateProjects').is(':disabled');
        $('#projectCreationToggle')
            .toggleClass('bg-yellow-100 border-yellow-300', isEnabled)
            .toggleClass('bg-gray-100 border-gray-300', !isEnabled)
            .toggleClass('opacity-60 cursor-not-allowed', isDisabled)
            .toggleClass('cursor-pointer', !isDisabled)
            .prop('disabled', isDisabled)
            .attr('aria-pressed', isEnabled ? 'true' : 'false');
        $('#projectCreationToggleTrack')
            .toggleClass('bg-yellow-400', isEnabled)
            .toggleClass('bg-gray-300', !isEnabled);
        $('#projectCreationToggleKnob')
            .toggleClass('ring-yellow-200', isEnabled)
            .toggleClass('ring-gray-300', !isEnabled)
            .css('transform', isEnabled ? 'translateX(1.5rem)' : 'translateX(0.25rem)');
        $('#projectCreationToggleIconOn').toggleClass('hidden', !isEnabled);
        $('#projectCreationToggleIconOff').toggleClass('hidden', isEnabled);
    }







    function setPlatformRole(role) {
        const nextRole = role === 'admin' ? 'admin' : 'user';
        $('#platformRole').val(nextRole);
        $('#canCreateProjects').prop('checked', nextRole === 'admin');
        syncProjectCreationToggle();
    }

    function setProjectCreationEnabled(enabled) {
        if ($('#canCreateProjects').is(':disabled')) {
            return;
        }
        $('#canCreateProjects').prop('checked', !!enabled);
        applyProjectCreationStyles();
    }

    function syncProjectCreationToggle() {
        const isAdmin = $('#platformRole').val() === 'admin';
        if (isAdmin) {
            $('#canCreateProjects').prop('checked', true);
        }
        $('#canCreateProjects').prop('disabled', isAdmin);
        applyPlatformRoleStyles();
        applyProjectCreationStyles();
    }

    function resetUserForm() {
        $('#userId').val('');
        $('#userForm')[0].reset();
        $('#platformRole').val('user');
        $('#canCreateProjects').prop('checked', false);
        $('#password, #passwordConfirmation').attr('type', 'password');
        $('.toggle-password-visibility')
            .attr('aria-pressed', 'false')
            .each(function() {
                const target = $(this).data('target');
                $(this)
                    .attr('aria-label', target === 'passwordConfirmation' ? 'Show password confirmation' : 'Show password')
                    .html(passwordVisibleIcon);
            });
        syncProjectCreationToggle();
        syncInvitation();
    }

    // The switch is on the page only while email works. With it on, the user chooses the password.
    function invitationChosen() { return $('#sendInvitation').is(':checked'); }
    function syncInvitation() {
        const invite = invitationChosen();
        $('#userPasswordFields').toggleClass('hidden', invite);
        $('#email').prop('required', invite);
        $('#createUserButton').text(invite ? 'Send invitation' : 'Create user');
    }
    $('#sendInvitation').on('change', syncInvitation);

    function resetMembershipForm() {
        $('#accessMode').val('project');
        $('#membershipId').val('');
        $('#membershipForm')[0].reset();
        $('#membershipProject').val('');
        $('#membershipUser').val('');
        $('#membershipApplication').val('');
        $('#accessProjectDropdownSelected').text('Select project');
        $('#accessApplicationDropdownSelected').text('Select application');
        $('#accessUserDropdownSelected').text('Select user');
        $('#accessProjectSearchInput').val('');
        $('#accessApplicationSearchInput').val('');
        $('#accessUserSearchInput').val('');
        $('#accessModalMessage').addClass('hidden').text('');
        $('#projectRole').val('none');
        $('#applicationAccessEnabled').val('false');
        $('#applicationAccessLevel').val('view_only');
        applyAccessModalMode();
        renderAccessProjectOptions();
        renderAccessApplicationOptions();
        renderAccessUserOptions();
        syncMembershipRoleFromSelection();
    }

    // ============== Bulk actions ==============
    const selectedUsers = new Set();

    function syncUserBulkBar() {
        const count = selectedUsers.size;
        $('#userBulkBar').prop('hidden', count === 0);
        $('#userBulkCount').text(count === 1 ? '1 user selected' : `${count} users selected`);
        const boxes = $('#usersTableBody .user-select');
        const checked = boxes.filter(':checked').length;
        $('#userSelectAll').prop('checked', boxes.length > 0 && checked === boxes.length).prop('indeterminate', checked > 0 && checked < boxes.length);
        $('#usersTableBody tr').each(function() { $(this).toggleClass('is-selected', selectedUsers.has(Number($(this).data('id')))); });
    }

    function runUserBulk(action, extra) {
        const body = Object.assign({ action: action, ids: Array.from(selectedUsers) }, extra || {});
        $.ajax({ url: '/api/users/bulk', type: 'POST', contentType: 'application/json', data: JSON.stringify(body) })
            .done(function(result) {
                const skipped = result.skipped ? ` ${result.skipped} skipped (your own account, the last admin or no permission).` : '';
                VM.toast({ type: 'success', title: result.message, text: `${result.updated} updated.${skipped}` });
                selectedUsers.clear();
                loadAll();
            })
            .fail(function(xhr) {
                VM.toast({ type: 'error', title: 'Bulk action failed', text: (xhr.responseJSON && xhr.responseJSON.error) || 'Please try again.' });
            });
    }

    $('#usersTableBody').on('change', '.user-select', function() {
        const id = Number($(this).data('id'));
        if (this.checked) selectedUsers.add(id); else selectedUsers.delete(id);
        syncUserBulkBar();
    });
    $('#userSelectAll').on('change', function() {
        const on = this.checked;
        $('#usersTableBody .user-select').each(function() {
            this.checked = on;
            const id = Number($(this).data('id'));
            if (on) selectedUsers.add(id); else selectedUsers.delete(id);
        });
        syncUserBulkBar();
    });
    $('#userBulkBar').on('click', '[data-bulk]', function() {
        const action = $(this).data('bulk');
        if (action === 'clear') { selectedUsers.clear(); $('.user-select').prop('checked', false); syncUserBulkBar(); return; }
        if (!selectedUsers.size) return;
        const count = selectedUsers.size;
        const many = count === 1 ? '1 user' : `${count} users`;
        if (action === 'enable') { runUserBulk('enable'); return; }
        if (action === 'disable' || action === 'delete') {
            VM.dialog({
                title: action === 'delete' ? `Delete ${many}?` : `Disable ${many}?`,
                text: action === 'delete'
                    ? 'The accounts and their access are deleted. This cannot be undone. Your own account and the last admin are skipped.'
                    : 'They can no longer sign in until enabled again. Your own account and the last admin are skipped.',
                icon: 'warning', confirmButtonText: action === 'delete' ? 'Delete' : 'Disable', showCancelButton: true, danger: action === 'delete'
            }).then(function(result) { if (result.isConfirmed) runUserBulk(action); });
            return;
        }
        if (action === 'set_role') {
            const select = document.createElement('select');
            select.className = 'vm-input';
            select.setAttribute('aria-label', 'Role');
            [['user', 'User'], ['admin', 'Admin']].forEach(function(item) {
                const option = document.createElement('option');
                option.value = item[0]; option.textContent = item[1];
                select.appendChild(option);
            });
            VM.dialog({ title: `Change the role of ${many}`, content: select, confirmButtonText: 'Change role', showCancelButton: true })
                .then(function(result) { if (result.isConfirmed) runUserBulk('set_role', { platform_role: select.value }); });
            return;
        }
    });

    function renderUsers() {
        const orderedUsers = sortedUsers();
        const totalPages = Math.max(1, Math.ceil(orderedUsers.length / usersPager.size));
        usersPage = Math.min(Math.max(usersPage, 1), totalPages);
        const pageUsers = orderedUsers.slice((usersPage - 1) * usersPager.size, usersPage * usersPager.size);

        $('#usersTableBody').html(pageUsers.map(user => {
            const rowState = user.is_active ? '' : 'opacity-55 bg-gray-50';
            const isSelf = isCurrentSessionUser(user);
            return `
                <tr class="hover:bg-gray-50 cursor-pointer ${rowState}" data-id="${user.id}">
                    <td class="col-id text-lg text-gray-600 py-4 px-6 border-b border-gray-200 text-center">
                        <input type="checkbox" class="vm-bulk-check user-select" data-id="${user.id}" aria-label="Select ${escapeHtml(user.username)}"${selectedUsers.has(Number(user.id)) ? ' checked' : ''}>
                    </td>
                    <td class="text-base text-gray-700 py-4 px-6 border-b border-gray-200"><span class="users-name"><span class="users-name-text" title="${escapeHtml(user.username)}">${VM.userDot(user)}${escapeHtml(user.username)}</span>${user.state === 'active' ? '' : `<span class="vm-tone ${user.state === 'disabled' ? 'vm-tone-none' : 'vm-tone-pending'} users-disabled-tag">${escapeHtml(user.status)}</span>`}</span></td>
                    <td class="text-base text-gray-600 py-4 px-6 border-b border-gray-200">${escapeHtml(user.full_name || '')}${user.job_title || user.department ? `<span class="users-work">${escapeHtml([user.job_title, user.department].filter(Boolean).join(' · '))}</span>` : ''}</td>
                    <td class="whitespace-nowrap text-base text-gray-600 py-4 px-6 border-b border-gray-200"><span class="vm-tone ${user.platform_role === 'admin' ? 'vm-tone-admin' : 'vm-tone-read'}">${escapeHtml(user.platform_role_label || user.platform_role || '')}</span></td>
                    <td class="date-time-text hide-sm whitespace-nowrap text-sm text-gray-600 py-4 px-5 border-b border-gray-200" title="${escapeHtml(user.created_at_display || '')}">${escapeHtml(user.created_at_display || '')}</td>
                    <td class="col-actions text-base text-gray-600 py-4 px-6 border-b border-gray-200">
                        <div class="table-actions">
                            <button class="details-user table-action-button text-yellow-500 hover:text-yellow-600" data-id="${user.id}" aria-label="User details">${detailsIcon}</button>
                            <button
                                class="delete-user table-action-button text-yellow-500 hover:text-red-600 ${isSelf ? 'cursor-not-allowed opacity-40' : ''}"
                                data-id="${user.id}"
                                data-username="${escapeHtml(user.username)}"
                                aria-label="${isSelf ? 'Cannot delete your own account' : 'Delete user'}"
                                ${isSelf ? 'disabled' : ''}
                            >${deleteUserIcon}</button>
                        </div>
                    </td>
                </tr>
            `;
        }).join(''));
        syncUserBulkBar();
        updateUsersSortIndicators();
        usersTotalForPager = orderedUsers.length;
        renderUsersPagination(totalPages);
        renderAccessUserOptions();
        renderAdminAccessSummary();
    }

    function renderProjects() {
        renderAccessProjectOptions();
    }

    function renderMemberships() {
        const term = membershipSearchTerm.trim().toLowerCase();
        renderAdminAccessSummary();
        function projectUserById(userId) {
            return users.find(user => Number(user.id) === Number(userId)) || null;
        }

        function isAdminAccessUser(userId) {
            const user = projectUserById(userId);
            return Boolean(user && user.platform_role === 'admin');
        }

        function removableChipHtml(entry, deleteAttrs) {
            const adminMarker = entry.isAdmin
                ? `<span class="users-coral-icon vm-access-chip-mark" title="Platform Admin" aria-label="Platform Admin">${adminAccessIcon}</span>`
                : '';
            const managerMarker = entry.isManager
                ? `<span class="vm-access-chip-mark is-manager" title="Manager" aria-label="Manager">${managerAccessIcon}</span>`
                : '';
            const userButton = entry.user_id
                ? `<button type="button" class="open-access-user-details min-w-0 truncate text-left font-medium text-gray-700 transition hover:text-yellow-700" data-user-id="${entry.user_id}">${escapeHtml(entry.label)}</button>`
                : `<span class="min-w-0 truncate font-medium text-gray-700">${escapeHtml(entry.label)}</span>`;
            const deleteButton = entry.canDelete
                ? `<button type="button" class="vm-access-chip-remove ${deleteAttrs.className}" ${deleteAttrs.attrs} aria-label="Delete access" title="Remove access" data-no-ib>
                        ${accessRemoveIcon}
                    </button>`
                : '';
            const chipUser = entry.user_id ? projectUserById(entry.user_id) : null;
            const statusDot = chipUser
                ? VM.userDot(chipUser)
                : '';
            return `
                <span class="vm-access-chip${chipUser && !chipUser.is_active ? ' is-disabled' : ''}">
                    ${statusDot}
                    ${userButton}
                    ${managerMarker}
                    ${adminMarker}
                    ${deleteButton}
                </span>
            `;
        }

        function renderChipRow(title, entries, emptyText) {
            return `
                <div class="vm-access-row">
                    <div class="vm-access-label">${escapeHtml(title)}</div>
                    <div class="vm-access-chips">
                        ${entries.length ? entries.join('') : `<span class="vm-access-none" title="${escapeHtml(emptyText)}">None</span>`}
                    </div>
                </div>
            `;
        }

        function dedupeEntries(entries) {
            const seen = new Set();
            return entries.filter(entry => {
                const key = String(entry.user_id);
                if (seen.has(key)) {
                    return false;
                }
                seen.add(key);
                return true;
            });
        }

        function buildProjectEntries(projectId, role) {
            const projectMembershipEntries = memberships
                .filter(membership => Number(membership.project_id) === Number(projectId) && membership.project_role === role && !isAdminAccessUser(membership.user_id))
                .map(membership => {
                    const user = projectUserById(membership.user_id) || {
                        username: membership.username,
                        full_name: membership.full_name || '',
                        platform_role: 'user'
                    };
                    return {
                        user_id: membership.user_id,
                        label: accessChipUsername(user),
                        canDelete: true,
                        membership_id: membership.id,
                        isAdmin: false,
                        isManager: role === 'project_admin'
                    };
                });
            if (role === 'project_admin') {
                return projectMembershipEntries;
            }
            return projectMembershipEntries;
        }

        function buildApplicationEntries(projectId, applicationId) {
            const explicitMemberships = applicationMemberships.filter(membership =>
                Number(membership.project_id) === Number(projectId) && Number(membership.application_id) === Number(applicationId)
            );
            const rows = {
                'Read Write': [],
                'Read-Only': []
            };
            const inheritedReadWriteUserIds = new Set();

            memberships
                .filter(membership => Number(membership.project_id) === Number(projectId) && membership.project_role === 'project_admin' && !isAdminAccessUser(membership.user_id))
                .forEach(membership => {
                    inheritedReadWriteUserIds.add(Number(membership.user_id));
                    const user = projectUserById(membership.user_id) || {
                        username: membership.username,
                        full_name: membership.full_name || ''
                    };
                    rows['Read Write'].push({
                        user_id: membership.user_id,
                        label: accessChipUsername(user),
                        canDelete: true,
                        membership_id: membership.id,
                        isAdmin: false,
                        isManager: true
                    });
                });

            explicitMemberships.forEach(membership => {
                if (isAdminAccessUser(membership.user_id) || inheritedReadWriteUserIds.has(Number(membership.user_id))) {
                    return;
                }
                const user = projectUserById(membership.user_id) || {
                    username: membership.username,
                    full_name: membership.full_name || ''
                };
                if (membership.access_level === 'read_write') {
                    rows['Read Write'].push({
                        user_id: membership.user_id,
                        label: accessChipUsername(user),
                        canDelete: true,
                        membership_id: membership.id,
                        isAdmin: false,
                        isManager: false
                    });
                } else if (membership.access_level === 'view_only') {
                    rows['Read-Only'].push({
                        user_id: membership.user_id,
                        label: accessChipUsername(user),
                        canDelete: true,
                        membership_id: membership.id,
                        isAdmin: false,
                        isManager: false
                    });
                }
            });

            rows['Read Write'] = dedupeEntries(rows['Read Write']);
            rows['Read-Only'] = dedupeEntries(rows['Read-Only']);
            return rows;
        }

        const projectCards = projects.map(project => {
            const managerEntries = buildProjectEntries(project.id, 'project_admin').map(entry => removableChipHtml(entry, {
                className: entry.isAdmin ? 'delete-admin-access' : 'delete-project-access',
                attrs: entry.isAdmin
                    ? `data-project-id="${project.id}" data-user-id="${entry.user_id}"`
                    : `data-membership-id="${entry.membership_id}"`
            }));
            const operatorEntries = buildProjectEntries(project.id, 'project_user').map(entry => removableChipHtml(entry, {
                className: 'delete-project-access',
                attrs: `data-membership-id="${entry.membership_id}"`
            }));
            const applications = projectApplicationsById[project.id] || [];
            const applicationsHtml = applications.length ? `
                <div class="vm-access-appgrid">
                    ${applications.map(application => {
                        const applicationRows = buildApplicationEntries(project.id, application.id);
                        const chips = function(entries, render) { return entries.length ? entries.map(render).join('') : '<span class="vm-access-none">—</span>'; };
                        return `
                            <div class="vm-access-appcard">
                                <div class="vm-access-appcard-head">
                                    <span class="vm-access-app-name">${escapeHtml(application.name)}</span>
                                    <button type="button" class="edit-application-access vm-icon-btn" data-project-id="${project.id}" data-application-id="${application.id}" data-title="Edit application access" aria-label="Edit access to ${escapeHtml(application.name)}" title="Edit application access">${editIcon}</button>
                                </div>
                                <div class="vm-access-appcard-row"><span class="vm-access-label">Can change</span><span class="vm-access-chips">${chips(applicationRows['Read Write'], entry => removableChipHtml(entry, {
                                    className: entry.canDelete ? (entry.isManager ? 'delete-project-access' : 'delete-application-access') : '',
                                    attrs: entry.canDelete ? (entry.isManager ? `data-membership-id="${entry.membership_id}"` : `data-application-membership-id="${entry.membership_id}"`) : ''
                                }))}</span></div>
                                <div class="vm-access-appcard-row"><span class="vm-access-label">View only</span><span class="vm-access-chips">${chips(applicationRows['Read-Only'], entry => removableChipHtml(entry, {
                                    className: entry.canDelete ? 'delete-application-access' : '',
                                    attrs: entry.canDelete ? `data-application-membership-id="${entry.membership_id}"` : ''
                                }))}</span></div>
                            </div>`;
                    }).join('')}
                </div>` : VM.emptyHtml('', 'No applications are linked to this project.', { inline: true });

            const haystack = [
                project.name,
                managerEntries.join(' '),
                operatorEntries.join(' '),
                applications.map(application => application.name).join(' ')
            ].join(' ').toLowerCase();
            if (term && !haystack.includes(term)) {
                return null;
            }

            return {
                weight: 1,
                html: `
                <div class="vm-access-card">
                    <div class="vm-access-card-head">
                        <div class="min-w-0">
                            <h3 class="vm-access-title">${escapeHtml(project.name)}</h3>
                            ${project.description ? `<p class="vm-access-desc">${escapeHtml(project.description)}</p>` : ''}
                        </div>
                        <button type="button" class="edit-project-access inline-flex items-center text-yellow-600 hover:text-yellow-800" data-project-id="${project.id}" data-title="Edit access" aria-label="Edit access">
                            ${editIcon}
                        </button>
                    </div>
                    <div class="vm-access-roles">
                        ${renderChipRow('Managers', managerEntries, 'No managers assigned.')}
                        ${renderChipRow('Operators', operatorEntries, 'No operators assigned.')}
                    </div>
                    ${applicationsHtml}
                </div>
            `
            };
        }).filter(Boolean);

        if (!projectCards.length) {
            $('#membershipsList').html('<div class="rounded-lg border border-dashed border-gray-200 bg-gray-50 px-4 py-6 text-sm text-gray-500">No access records match your search.</div>');
            membershipsPager.update({ page: 1, total: 0 });
            membershipsPage = 1;
            return;
        }

        const pagedCards = paginateMembershipCards(projectCards);
        membershipsPage = Math.min(Math.max(membershipsPage, 1), pagedCards.length);
        const visibleCards = pagedCards[membershipsPage - 1] || [];

        $('#membershipsList').html(visibleCards.map(card => card.html).join(''));
        renderMembershipPagination(pagedCards.length);
    }

    function accessAssignableUsers() {
        return users;
    }

    function renderAccessProjectOptions() {
        const selectedProjectId = Number($('#membershipProject').val() || 0);
        const selectedUserId = selectedMembershipUserId();
        const term = ($('#accessProjectSearchInput').val() || '').trim().toLowerCase();
        const filteredProjects = projects.filter(project => {
            return !term || String(project.name || '').toLowerCase().includes(term);
        });
        $('#accessProjectList').html(filteredProjects.map(project => {
            const managerBadge = userIsManagerForProject(selectedUserId, project.id)
                ? `<span class="manager-access-marker inline-flex flex-shrink-0 items-center" title="Manager" aria-label="Manager">${managerAccessIcon}</span>`
                : '';
            return `
            <li
                class="cursor-pointer px-3 py-2 text-sm text-gray-700 hover:bg-yellow-100"
                data-id="${project.id}"
                data-name="${escapeHtml(project.name)}"
            >
                <div class="flex min-w-0 items-center gap-2">
                    <span class="min-w-0 truncate">${escapeHtml(project.name)}</span>
                    ${managerBadge}
                </div>
            </li>
        `;
        }).join('') || '<li class="px-3 py-2 text-sm text-gray-500">No projects found.</li>');
        if (selectedProjectId) {
            const selectedProject = projects.find(project => Number(project.id) === selectedProjectId);
            $('#accessProjectDropdownSelected').text(selectedProject ? selectedProject.name : 'Select project');
        }
    }

    function renderAccessApplicationOptions() {
        const projectId = selectedMembershipProjectId();
        const selectedApplicationId = selectedMembershipApplicationId();
        const term = ($('#accessApplicationSearchInput').val() || '').trim().toLowerCase();
        const filteredApplications = applicationsForProject(projectId).filter(application => {
            return !term || String(application.name || '').toLowerCase().includes(term);
        });
        $('#accessApplicationList').html(filteredApplications.map(application => `
            <li
                class="cursor-pointer px-3 py-2 text-sm text-gray-700 hover:bg-yellow-100"
                data-id="${application.id}"
                data-name="${escapeHtml(application.name)}"
            >
                <div class="flex min-w-0 items-center gap-2">
                    <span class="min-w-0 truncate">${escapeHtml(application.name)}</span>
                </div>
            </li>
        `).join('') || '<li class="px-3 py-2 text-sm text-gray-500">No applications found.</li>');
        if (selectedApplicationId) {
            const selectedApplication = applicationsForProject(projectId).find(application => Number(application.id) === selectedApplicationId);
            $('#accessApplicationDropdownSelected').text(selectedApplication ? selectedApplication.name : 'Select application');
        }
    }

    function renderAccessUserOptions() {
        const selectedUserId = Number($('#membershipUser').val() || 0);
        const term = ($('#accessUserSearchInput').val() || '').trim().toLowerCase();
        const filteredUsers = accessAssignableUsers().filter(user => {
            if (user.platform_role === 'admin' || !user.is_active) {
                return false;
            }
            const haystack = `${user.username || ''} ${user.full_name || ''}`.toLowerCase();
            return !term || haystack.includes(term);
        });
        $('#accessUserList').html(filteredUsers.map(user => {
            const managerBadge = userIsProjectManager(user.id)
                ? `<span class="manager-access-marker inline-flex flex-shrink-0 items-center" title="Manager" aria-label="Manager">${managerAccessIcon}</span>`
                : '';
            return `
            <li
                class="cursor-pointer px-3 py-2 text-sm text-gray-700 hover:bg-yellow-100"
                data-id="${user.id}" data-name="${escapeHtml(userDisplayName(user))}"
            >
                <div class="flex min-w-0 items-center gap-2">
                    ${VM.userDot(user)}
                    <span class="min-w-0 truncate">${escapeHtml(userDisplayName(user))}</span>
                    ${managerBadge}
                </div>
            </li>
        `;
        }).join('') || '<li class="px-3 py-2 text-sm text-gray-500">No users found.</li>');
        if (selectedUserId) {
            const selectedUser = accessAssignableUsers().find(user => Number(user.id) === selectedUserId);
            $('#accessUserDropdownSelected').text(selectedUser ? userDisplayName(selectedUser) : 'Select user');
        }
    }

    function openAccessModal(options) {
        resetMembershipForm();
        const config = options || {};
        const mode = config.mode === 'application' ? 'application' : 'project';
        $('#accessMode').val(mode);
        $('#accessModalTitle').text(config.title || (mode === 'application' ? 'Edit application access' : 'New access'));
        if (config.membershipId) {
            $('#membershipId').val(config.membershipId);
        }
        if (config.projectId) {
            $('#membershipProject').val(config.projectId);
        }
        if (config.userId) {
            $('#membershipUser').val(config.userId);
        }
        if (config.applicationId) {
            $('#membershipApplication').val(config.applicationId);
        }
        applyAccessModalMode();
        renderAccessProjectOptions();
        renderAccessApplicationOptions();
        renderAccessUserOptions();
        syncMembershipRoleFromSelection();
        $('#accessModal').removeClass('hidden');
    }

    window.closeAccessModal = function() {
        $('#accessModal').addClass('hidden');
        resetMembershipForm();
    };









    window.openNewUserModal = function() {
        resetUserForm();
        $('#newUserModal').removeClass('hidden');
    };

    window.closeNewUserModal = function() {
        $('#newUserModal').addClass('hidden');
        resetUserForm();
    };

    function loadAll() {
        $.getJSON('/api/users').done(function(data) {
            users = data;
            renderUsers();
            if (initialDetailsUserId && !initialDetailsOpened) {
                initialDetailsOpened = true;
                VM.userDetails.open(initialDetailsUserId);
            }
        }).fail(showError);

        $.getJSON('/get_projects').done(function(data) {
            projects = data;
            renderProjects();
            loadProjectApplications();
        }).fail(showError);

        $.getJSON('/api/project_memberships').done(function(data) {
            memberships = data;
            renderMemberships();
        }).fail(showError);

        $.getJSON('/api/application_memberships').done(function(data) {
            applicationMemberships = data;
            renderMemberships();
        }).fail(showError);
    }

    function loadProjectApplications() {
        const requests = projects.map(project => $.getJSON(`/project/${project.id}`));
        if (!requests.length) {
            projectApplicationsById = {};
            renderMemberships();
            return;
        }
        $.when.apply($, requests).done(function() {
            projectApplicationsById = {};
            const responses = requests.length === 1 ? [arguments] : Array.from(arguments);
            responses.forEach(function(response, index) {
                const payload = requests.length === 1 ? response[0] : response[0];
                projects[index].description = payload.description || projects[index].description || '';
                projectApplicationsById[projects[index].id] = payload.applications || [];
            });
            renderMemberships();
        }).fail(function() {
            projectApplicationsById = {};
            renderMemberships();
        });
    }

    $('#userForm').on('submit', function(e) {
        e.preventDefault();
        const userId = $('#userId').val();
        const payload = {
            username: $('#username').val().trim(),
            full_name: $('#fullName').val().trim(),
            email: $('#email').val().trim(),
            job_title: $('#jobTitle').val().trim(),
            organization: $('#organization').val().trim(),
            department: $('#department').val().trim(),
            location: $('#userLocation').val().trim(),
            platform_role: $('#platformRole').val(),
            can_create_projects: $('#canCreateProjects').is(':checked'),
            password: $('#password').val(),
            password_confirmation: $('#passwordConfirmation').val()
        };
        if (!userId && invitationChosen()) {
            payload.invite = true;
            delete payload.password;
            delete payload.password_confirmation;
        }
        const submitButton = $('#createUserButton').prop('disabled', true);
        const request = userId
            ? $.ajax({ url: `/api/users/${userId}`, method: 'PUT', contentType: 'application/json', data: JSON.stringify(payload) })
            : $.ajax({ url: '/api/users', method: 'POST', contentType: 'application/json', data: JSON.stringify(payload) });
        request.done(function(user) {
            closeNewUserModal();
            resetUserForm();
            loadAll();
            if (user.invitation_error) {
                showInfo('The invitation was not sent', `The account is created. ${user.invitation_error} You can send the invitation again from the user details.`);
            } else if (payload.invite) {
                showSuccess('Invitation sent', `The invitation was sent to ${user.email}.`);
            } else {
                showSuccess('Saved', 'User data was saved successfully.');
            }
        }).fail(showError).always(function() { submitButton.prop('disabled', false); });
    });

    $('#usersTableBody').on('click', '.details-user', function(event) {
        event.stopPropagation();
        VM.userDetails.open(Number($(this).data('id')));
    });

    $('.users-table-section').on('click', '.users-sort-button', function() {
        const nextSortKey = $(this).data('sort-key');
        usersSortDirection = usersSortKey === nextSortKey && usersSortDirection === 'asc'
            ? 'desc'
            : 'asc';
        usersSortKey = nextSortKey;
        saveUsersSortPreference();
        usersPage = 1;
        renderUsers();
    });

    $('#usersTableBody').on('click', 'tr', function(e) {
        if ($(e.target).closest('button, a, input, select, textarea, label').length) return;
        VM.userDetails.open(Number($(this).data('id')));
    });

    $('#userForm').on('click', '.toggle-password-visibility', function() {
        const targetId = $(this).data('target');
        const input = $(`#${targetId}`);
        const reveal = input.attr('type') === 'password';
        input.attr('type', reveal ? 'text' : 'password');
        $(this)
            .attr('aria-pressed', reveal ? 'true' : 'false')
            .attr('aria-label', targetId === 'passwordConfirmation'
                ? `${reveal ? 'Hide' : 'Show'} password confirmation`
                : `${reveal ? 'Hide' : 'Show'} password`)
            .html(reveal ? passwordHiddenIcon : passwordVisibleIcon);
    });

    $('#usersTableBody').on('click', '.delete-user', function(event) {
        event.stopPropagation();
        const userId = Number($(this).data('id'));
        const username = String($(this).data('username') || 'this user');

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
                    loadAll();
                    showSuccess('Deleted', response && response.message ? response.message : 'User deleted successfully.');
                }).fail(showError);
            }
        );
    });


    $('#membershipForm').on('submit', function(e) {
        e.preventDefault();
        const projectId = selectedMembershipProjectId();
        const userId = selectedMembershipUserId();
        const selectedUser = selectedMembershipUser();
        if (!projectId || !userId || !selectedUser || selectedUser.platform_role === 'admin') {
            return;
        }
        if (isApplicationAccessMode()) {
            const applicationId = selectedMembershipApplicationId();
            const existingApplicationMembership = selectedApplicationMembershipRecord();
            const accessLevel = $('#applicationAccessLevel').val() || 'view_only';
            if (!applicationId || selectedUserHasInheritedApplicationAccess()) {
                return;
            }
            if (!applicationAccessEnabled()) {
                if (!existingApplicationMembership) {
                    return;
                }
                $.ajax({ url: `/api/application_memberships/${existingApplicationMembership.id}`, method: 'DELETE' })
                    .done(function() {
                        loadAll();
                        showAccessSavedMessage('Application access removed.');
                    })
                    .fail(showError);
                return;
            }
            const payload = {
                user_id: userId,
                project_id: projectId,
                application_id: applicationId,
                access_level: accessLevel
            };
            const request = existingApplicationMembership
                ? $.ajax({ url: `/api/application_memberships/${existingApplicationMembership.id}`, method: 'PUT', contentType: 'application/json', data: JSON.stringify(payload) })
                : $.ajax({ url: '/api/application_memberships', method: 'POST', contentType: 'application/json', data: JSON.stringify(payload) });
            request.done(function() {
                loadAll();
                showAccessSavedMessage('Application access saved.');
            }).fail(showError);
            return;
        }
        const projectRole = $('#projectRole').val() || 'none';
        const existingMembership = selectedMembershipRecord();
        if (projectRole === 'none') {
            if (!existingMembership) {
                return;
            }
            removeProjectAccessWithApplicationChoice(existingMembership.id, function() {
                showAccessSavedMessage('Access removed.');
            });
            return;
        }
        const payload = {
            user_id: userId,
            project_id: projectId,
            project_role: projectRole
        };
        const request = existingMembership
            ? $.ajax({ url: `/api/project_memberships/${existingMembership.id}`, method: 'PUT', contentType: 'application/json', data: JSON.stringify(payload) })
            : $.ajax({ url: '/api/project_memberships', method: 'POST', contentType: 'application/json', data: JSON.stringify(payload) });
        request.done(function() {
            loadAll();
            showAccessSavedMessage('Access saved.');
        }).fail(showError);
    });

    $('#membershipsList').on('click', '.edit-project-access', function() {
        const projectId = Number($(this).data('project-id'));
        switchSubpage('projectAccess');
        openAccessModal({
            mode: 'project',
            projectId,
            title: $(this).data('title') || 'Edit access'
        });
    });
    $('#membershipsList').on('click', '.edit-application-access', function() {
        const projectId = Number($(this).data('project-id'));
        const applicationId = Number($(this).data('application-id'));
        switchSubpage('projectAccess');
        openAccessModal({
            mode: 'application',
            projectId,
            applicationId,
            title: $(this).data('title') || 'Edit application access'
        });
    });

    $('#membershipsList').on('click', '.delete-project-access', function() {
        const membershipId = $(this).data('membership-id');
        removeProjectAccessWithApplicationChoice(membershipId, function() {
            showSuccess('Removed', 'Project access was removed successfully.');
        });
    });
    $('#membershipsList').on('click', '.delete-application-access', function() {
        const membershipId = $(this).data('application-membership-id');
        showConfirm('Remove application access', 'Remove this user from this application access list?', 'Remove', function() {
            $.ajax({ url: `/api/application_memberships/${membershipId}`, method: 'DELETE' })
                .done(function() {
                    loadAll();
                    showSuccess('Removed', 'Application access was removed successfully.');
                })
                .fail(showError);
        });
    });
    $('#membershipsList').on('click', '.open-access-user-details', function() {
        VM.userDetails.open(Number($(this).data('user-id')));
    });
    $('#adminAccessSummary').on('click', '.open-access-user-details', function() {
        VM.userDetails.open(Number($(this).data('user-id')));
    });

    $('#membershipsList').on('click', '.delete-admin-access', function() {
        showShieldInfo('Access locked', 'Platform admins always keep manager-level access here, so this access cannot be removed from the project view.');
    });

    $('#resetUserForm').on('click', resetUserForm);
    $('#cancelAccessModal').on('click', closeAccessModal);
    $('#openAccessModalButton').on('click', function() {
        openAccessModal({
            mode: 'project',
            title: 'New access'
        });
    });
    $('.access-mode-button').on('click', function() {
        setAccessModalMode($(this).data('access-mode'));
    });
    $('#accessSearchForm').on('submit', function(e) {
        e.preventDefault();
    });
    $('#accessSearchInput').on('input', function() {
        membershipSearchTerm = $(this).val() || '';
        membershipsPage = 1;
        renderMemberships();
    });
    $('.platform-role-button').on('click', function() {
        setPlatformRole($(this).data('role'));
    });
    $('#projectCreationToggle').on('click', function() {
        setProjectCreationEnabled(!$('#canCreateProjects').is(':checked'));
    });
    $('#applicationAccessToggle').on('click', function() {
        if (applicationAccessToggleDisabled()) {
            return;
        }
        setApplicationAccessLevel(($('#applicationAccessLevel').val() || 'view_only') === 'read_write' ? 'view_only' : 'read_write');
    });
    $('#applicationAccessEnabledToggle').on('click', function() {
        if (applicationAccessEnabledToggleDisabled()) {
            return;
        }
        setApplicationAccessEnabled(!applicationAccessEnabled());
    });
    $('.membership-role-button').on('click', function() {
        const selectedUser = selectedMembershipUser();
        const nextRole = $(this).data('role');
        if ($(this).prop('disabled')) {
            return;
        }
        if (selectedUser && selectedUser.platform_role === 'admin' && nextRole !== 'project_admin') {
            showShieldInfo('Access locked', 'Platform admins already have manager-level access here, so they can only appear as Manager in this access editor.');
            return;
        }
        setMembershipRole(nextRole);
    });
    $('.users-subpage-tab').on('click', function() {
        switchSubpage($(this).data('subpage'));
    });
    $('#accessProjectDropdownButton').on('click', function(e) {
        e.stopPropagation();
        $('#accessUserDropdownPanel').addClass('hidden');
        $('#accessApplicationDropdownPanel').addClass('hidden');
        $('#accessProjectDropdownPanel').toggleClass('hidden');
    });
    $('#accessApplicationDropdownButton').on('click', function(e) {
        e.stopPropagation();
        $('#accessProjectDropdownPanel').addClass('hidden');
        $('#accessUserDropdownPanel').addClass('hidden');
        $('#accessApplicationDropdownPanel').toggleClass('hidden');
    });
    $('#accessUserDropdownButton').on('click', function(e) {
        e.stopPropagation();
        $('#accessProjectDropdownPanel').addClass('hidden');
        $('#accessApplicationDropdownPanel').addClass('hidden');
        $('#accessUserDropdownPanel').toggleClass('hidden');
    });
    $('#accessProjectSearchInput').on('input', function() {
        renderAccessProjectOptions();
    });
    $('#accessApplicationSearchInput').on('input', function() {
        renderAccessApplicationOptions();
    });
    $('#accessUserSearchInput').on('input', function() {
        renderAccessUserOptions();
    });
    $('#accessProjectList').on('click', 'li[data-id]', function() {
        clearAccessModalMessage();
        $('#membershipProject').val($(this).data('id'));
        $('#accessProjectDropdownSelected').text($(this).data('name'));
        $('#accessProjectDropdownPanel').addClass('hidden');
        if (!applicationsForProject(selectedMembershipProjectId()).some(application => Number(application.id) === selectedMembershipApplicationId())) {
            $('#membershipApplication').val('');
            $('#accessApplicationDropdownSelected').text('Select application');
        }
        renderAccessApplicationOptions();
        renderAccessUserOptions();
        syncMembershipRoleFromSelection();
    });
    $('#accessApplicationList').on('click', 'li[data-id]', function() {
        clearAccessModalMessage();
        $('#membershipApplication').val($(this).data('id'));
        $('#accessApplicationDropdownSelected').text($(this).data('name'));
        $('#accessApplicationDropdownPanel').addClass('hidden');
        syncMembershipRoleFromSelection();
    });
    $('#accessUserList').on('click', 'li[data-id]', function() {
        clearAccessModalMessage();
        $('#membershipUser').val($(this).data('id'));
        $('#accessUserDropdownSelected').text($(this).data('name'));
        $('#accessUserDropdownPanel').addClass('hidden');
        renderAccessProjectOptions();
        renderAccessApplicationOptions();
        renderAccessUserOptions();
        syncMembershipRoleFromSelection();
    });
    $('#newUserModal').on('click', function(e) {
        if (e.target.id === 'newUserModal') closeNewUserModal();
    });
    $('#accessModal').on('click', function(e) {
        if (e.target.id === 'accessModal') closeAccessModal();
    });
    $(document).on('click.accessDropdowns', function(event) {
        const projectPanel = $('#accessProjectDropdownPanel');
        const applicationPanel = $('#accessApplicationDropdownPanel');
        const userPanel = $('#accessUserDropdownPanel');
        if (!projectPanel.is(event.target)
            && projectPanel.has(event.target).length === 0
            && !$('#accessProjectDropdownButton').is(event.target)
            && $('#accessProjectDropdownButton').has(event.target).length === 0) {
            projectPanel.addClass('hidden');
        }
        if (!applicationPanel.is(event.target)
            && applicationPanel.has(event.target).length === 0
            && !$('#accessApplicationDropdownButton').is(event.target)
            && $('#accessApplicationDropdownButton').has(event.target).length === 0) {
            applicationPanel.addClass('hidden');
        }
        if (!userPanel.is(event.target)
            && userPanel.has(event.target).length === 0
            && !$('#accessUserDropdownButton').is(event.target)
            && $('#accessUserDropdownButton').has(event.target).length === 0) {
            userPanel.addClass('hidden');
        }
    });

    syncMembershipRoleFromSelection();
    syncProjectCreationToggle();
    switchSubpage(initialUsersSubpage);
    // The shared user details dialog refreshes this page's lists after a change, while it is open.
    VM.userDetails.onChange = function() { if (document.getElementById('usersTableBody')) loadAll(); };

    // Coming back to the tab shows accounts that were added or changed meanwhile. An open window is left
    // alone, and the page, the sorting and the selection stay as they are.
    const REFRESH_PAUSE_MS = 5000;
    const usersTable = document.getElementById('usersTableBody');
    let refreshedAt = Date.now();

    function windowIsOpen() {
        return Boolean(document.querySelector('dialog[open]')) || $('.fixed.inset-0:visible').length > 0;
    }

    function refreshUsersOnReturn() {
        if (!usersTable.isConnected) {  // another page is open now
            document.removeEventListener('visibilitychange', refreshUsersOnReturn);
            window.removeEventListener('focus', refreshUsersOnReturn);
            return;
        }
        if (document.hidden || windowIsOpen() || Date.now() - refreshedAt < REFRESH_PAUSE_MS) return;
        refreshedAt = Date.now();
        const before = users;
        $.getJSON('/api/users').done(function(data) {
            // Skip an answer that is older than a change made here, or that changes nothing.
            if (!usersTable.isConnected || users !== before || windowIsOpen() || JSON.stringify(data) === JSON.stringify(users)) return;
            users = data;
            const ids = new Set(users.map(user => Number(user.id)));
            selectedUsers.forEach(function(id) { if (!ids.has(id)) selectedUsers.delete(id); });
            renderUsers();
        });
    }
    document.addEventListener('visibilitychange', refreshUsersOnReturn);
    window.addEventListener('focus', refreshUsersOnReturn);  // two windows side by side

    loadAll();
})();
