/* Application details page. Server values come from the #applicationDetailsData JSON block. */
var pageData = JSON.parse(document.getElementById('applicationDetailsData').textContent);

(function () {
    if (!window.VMAppFeatures) return;
    window.VMAppFeatures.initDetails(document.getElementById('app-details'), {
        appId: pageData.appId,
        appName: pageData.appName,
        canEdit: pageData.canEdit,
        latest: pageData.latestVersion
    });
}());

// "Collecting the first data" banner of a new application: counts down its 10 minutes, then fades
// out. The server sends the seconds left, so a wrong clock in the browser does not matter.
(function () {
    var banner = document.getElementById('appWarmup');
    if (!banner) return;
    var left = parseInt(banner.getAttribute('data-seconds-left'), 10) || 0;
    var total = parseInt(banner.getAttribute('data-total'), 10) || 600;
    var end = Date.now() + left * 1000;
    var label = document.getElementById('appWarmupLeft');
    var bar = document.getElementById('appWarmupBar');
    var timer = null;
    function tick() {
        if (!banner.isConnected) { clearInterval(timer); return; }   // the user opened another page
        var seconds = Math.max(0, Math.round((end - Date.now()) / 1000));
        bar.style.width = ((1 - seconds / total) * 100).toFixed(2) + '%';
        label.textContent = seconds >= 60 ? Math.ceil(seconds / 60) + ' min left' : seconds + ' s left';
        if (seconds > 0) return;
        clearInterval(timer);
        banner.classList.add('is-done');
        setTimeout(function () { banner.remove(); }, 450);
    }
    tick();
    timer = setInterval(tick, 1000);
}());

(function() {
    const currentAppId = $('#app-details').data('app-id');
    const activeTabStorageKey = `applicationDetailsActiveTab:${currentAppId}`;
    const canEditApplication = pageData.canEdit;
    const scriptUsername = pageData.scriptUsername;
    const currentApplicationName = pageData.appName;
    const currentApplicationLink = pageData.appLink;
    const currentApplicationLabelValue = pageData.appLabel;
    const currentApplicationLabels = pageData.appLabels;
    const hasRepositoryLink = Boolean(currentApplicationLink);
    let activeEditMode = 'all';
    const deploymentCheckIcon = `
        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" data-icon="refresh" class="w-5 h-5" aria-hidden="true"><path d="M14.25 7.98 A6.38 6.38 0 1 1 7.86 1.60 A6.93 6.93 0 0 1 12.65 3.65 L13.76 4.76 M14.25 1.60 L14.25 3.60 C14.25 4.51 13.51 5.25 12.60 5.25 L10.60 5.25"/></svg>`;
    const deploymentResultIcon = `
        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" data-icon="terminal" class="w-5 h-5" aria-hidden="true"><path d="M6.27 2.75 L9.72 2.75 C13.60 2.75 14.25 3.38 14.25 7.21 L14.25 8.98 C14.25 13.06 13.60 13.75 9.72 13.75 L6.27 13.75 C2.39 13.75 1.75 13.06 1.75 8.98 L1.75 7.21 C1.75 3.38 2.39 2.75 6.27 2.75 Z"/><path d="M4.87 6.45 L5.90 7.36 C6.35 7.75 6.35 8.45 5.90 8.84 L4.87 9.75"/><path d="M8.41 9.75 L10.91 9.75"/></svg>`;
    const deploymentEditIcon = `
        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" data-icon="pencil" class="size-6" aria-hidden="true"><path d="M1.93 12.73 L2.33 10.54 A0.91 0.91 0 0 1 2.58 10.05 L9.06 3.58 A2.18 2.18 0 0 1 12.15 3.58 L12.41 3.84 A2.18 2.18 0 0 1 12.41 6.93 L5.94 13.41 A0.91 0.91 0 0 1 5.46 13.66 L3.26 14.06 A1.14 1.14 0 0 1 1.93 12.73 Z"/><path d="M9.48 5.10 L10.89 6.51"/></svg>`;
    const deploymentDeleteIcon = `
        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" data-icon="trash" class="w-4 h-4" aria-hidden="true"><path d="M1.69 3.75 L14.81 3.75 M6.25 3.75 L6.25 3.25 A1.36 1.36 0 0 1 7.75 1.75 L8.75 1.75 A1.36 1.36 0 0 1 10.25 3.25 L10.25 3.75"/><path d="M3.28 3.75 L4.06 11.24 C4.37 14.25 4.92 14.75 8.09 14.75 L8.40 14.75 C11.57 14.75 12.12 14.25 12.43 11.24 L13.21 3.75"/><path d="M6.5 6.95 L6.75 11.54 M10 6.95 L9.75 11.54"/></svg>`;
    const managerAccessIcon = `
        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" data-icon="briefcase" class="h-4 w-4" aria-hidden="true"><path d="M6.37 4.75 L10.12 4.75 C13.83 4.75 14.44 5.37 14.44 9.14 L14.44 9.14 C14.44 12.66 13.83 13.25 10.12 13.25 L6.37 13.25 C2.66 13.25 2.05 12.66 2.05 9.14 L2.05 9.14 C2.05 5.37 2.66 4.75 6.37 4.75 Z"/><path d="M5.75 4.75 L5.75 4.06 A1.64 1.64 0 0 1 7.41 2.25 L9.08 2.25 A1.64 1.64 0 0 1 10.75 4.06 L10.75 4.75"/><path d="M7.20 8.75 L9.29 8.75"/></svg>`;
    const currentApplicationInfo = {
        id: currentAppId,
        name: currentApplicationName,
        access: pageData.accessLabel,
        project: (pageData.projectName || 'N/A'),
        created: pageData.createdDisplay,
        updated: pageData.updatedDisplay,
        repository: currentApplicationLink || 'N/A',
        labels: currentApplicationLabels,
        latestVersion: (pageData.latestVersion || 'No versions available'),
        latestReleaseDate: pageData.latestReleaseDate,
        latestReleaseNotes: pageData.latestReleaseNotes,
        versioningType: pageData.versioningType,
        prereleaseIdentifier: (pageData.prereleaseIdentifier || 'N/A')
    };
    const versionOptions = {
        appId: currentAppId,
        username: scriptUsername || 'USERNAME',
        currentVersion: (pageData.latestVersion || '0.0.0'),
        usesPrerelease: pageData.usesPrerelease,
        usesBuild: pageData.usesBuild,
        prereleaseIdentifier: pageData.prereleaseIdentifier,
        buildNumber: pageData.buildNumber,
        releaseCount: pageData.releaseCount,
        selectedPart: 'MAJOR'
    };
    let versionIncrements = pageData.versionIncrements;
    const incrementDraft = {
        versionPart: 'major'
    };
    let versionIncrementPreviousFocus = null;
    let currentVersionIncrementDetailsId = null;
    let incrementDetailsEditField = null;
    const currentProjectId = pageData.projectId;
    const currentProjectName = pageData.projectName;
    const accessProjects = currentProjectId ? [{ id: currentProjectId, name: currentProjectName || 'Selected project' }] : [];
    const accessApplications = [{ id: currentAppId, name: currentApplicationName, project_id: currentProjectId }];
    let editProjectOptions = [];
    let accessUsers = [];
    let accessProjectMemberships = [];
    let accessApplicationMemberships = [];
    let accessDataLoaded = false;
    let currentRepositoryBranches = pageData.repositoryBranches;
    let currentDeployments = pageData.deployments;

    function showAppAlert(options) {
        const settings = typeof options === 'string' ? { text: options } : (options || {});
        const title = settings.title || (settings.icon === 'error' ? 'Error' : 'Notice');
        const text = settings.text || '';
        if (typeof Swal !== 'undefined') {
            return Swal.fire({
                title,
                text,
                icon: settings.icon || 'info',
                confirmButtonText: settings.confirmButtonText || 'OK',
                customClass: {
                    popup: 'app-details-swal',
                    title: 'app-details-swal-title',
                    htmlContainer: 'app-details-swal-content',
                    confirmButton: 'btn btn-primary'
                },
                buttonsStyling: false,
                scrollbarPadding: false
            });
        }
        alert(text ? `${title}\n\n${text}` : title);
        return Promise.resolve();
    }

    function confirmAppAction(options) {
        const settings = options || {};
        const title = settings.title || 'Are you sure?';
        if (typeof Swal !== 'undefined') {
            return Swal.fire({
                title,
                text: settings.text || '',
                icon: settings.icon || 'warning',
                showCancelButton: true,
                confirmButtonText: settings.confirmButtonText || 'Confirm',
                cancelButtonText: settings.cancelButtonText || 'Cancel',
                customClass: {
                    popup: 'app-details-swal',
                    title: 'app-details-swal-title',
                    htmlContainer: 'app-details-swal-content',
                    confirmButton: settings.danger ? 'btn btn-danger' : 'btn btn-primary',
                    cancelButton: 'btn btn-secondary',
                    actions: 'flex justify-center space-x-4'
                },
                buttonsStyling: false,
                scrollbarPadding: false
            }).then(function(result) {
                return Boolean(result.isConfirmed);
            });
        }
        return Promise.resolve(confirm(settings.text ? `${title}\n\n${settings.text}` : title));
    }

    // Function to open the edit application modal
    function editModeTitle(mode) {
        return {
            all: 'Edit application',
            name: 'Edit application name',
            project: 'Edit project',
            repository: 'Edit repository link',
            labels: 'Edit labels',
        }[mode] || 'Edit application';
    }

    function configureEditModal(mode, data) {
        activeEditMode = mode || 'all';
        $('#modalTitle').text(editModeTitle(activeEditMode));
        $('.edit-field-group').toggleClass('hidden', activeEditMode !== 'all');
        if (activeEditMode !== 'all') {
            $(`.edit-field-group[data-edit-section="${activeEditMode}"]`).removeClass('hidden');
        }

        const canChangeProject = Boolean(data && data.can_change_project);
        const shouldShowProjectSelect = canChangeProject && (activeEditMode === 'all' || activeEditMode === 'project');
        if (!canChangeProject) {
            $('.edit-field-group[data-edit-section="project"]').addClass('hidden');
        }
        $('#projectDisplay').text((data && data.project_name) || 'No project');
        $('#projectDisplay').toggleClass('hidden', shouldShowProjectSelect);
        $('#projectEditDropdownWrap, #projectSelect').toggleClass('hidden', !shouldShowProjectSelect);
        if (shouldShowProjectSelect) {
            loadProjects(data.project_id);
        }
    }

    function openEditAppModal(appId, mode) {
        if (!canEditApplication) return;
        // Fetch application data via AJAX
        $.ajax({
            url: `/api/application/${appId}`,
            type: 'GET',
            success: function(data) {
                // Filling up form with data
                $('#appNameInput').val(data.name || '');
                $('#appLinkInput').val(data.link || '');
                $('#appLabelInput').val(data.label || '');
                configureEditModal(mode || 'all', data);

                // Opening new modal window
                $('#editAppModal').removeClass('hidden').addClass('flex');
            },
            error: function(xhr) {
                showAppAlert({ title: 'Error', text: 'Error loading application details', icon: 'error' });
            }
        });            
    }

    function setEditProjectSelection(projectId, projectName) {
        $('#projectSelect').val(projectId || '');
        $('#projectEditDropdownSelected').text(projectName || 'No project');
    }

    function renderEditProjectOptions() {
        const term = ($('#projectEditSearchInput').val() || '').trim().toLowerCase();
        const filteredProjects = editProjectOptions.filter(project => {
            return !term || String(project.name || '').toLowerCase().includes(term);
        });
        const noProjectItem = !term ? `
            <li class="cursor-pointer px-3 py-2 text-sm text-gray-700 hover:bg-yellow-100" data-id="" data-name="No project">
                <span class="block truncate">No project</span>
            </li>
        ` : '';
        const projectItems = filteredProjects.map(project => `
            <li class="cursor-pointer px-3 py-2 text-sm text-gray-700 hover:bg-yellow-100" data-id="${project.id}" data-name="${escapeAttribute(project.name)}">
                <span class="block truncate">${escapeHtml(project.name)}</span>
            </li>
        `).join('');
        $('#projectEditList').html(noProjectItem + (projectItems || (!noProjectItem ? '<li class="px-3 py-2 text-sm text-gray-500">No projects found.</li>' : '')));
    }

    // Function to load projects
    function loadProjects(selectedProjectId) {
        $.ajax({
            url: '/get_projects',
            type: 'GET',
            success: function(projects) {
                editProjectOptions = projects || [];
                const selectedProject = editProjectOptions.find(project => Number(project.id) === Number(selectedProjectId));
                setEditProjectSelection(selectedProject ? selectedProject.id : '', selectedProject ? selectedProject.name : 'No project');
                $('#projectEditSearchInput').val('');
                renderEditProjectOptions();
            },
            error: function() {
                showAppAlert({ title: 'Error', text: 'Error loading projects', icon: 'error' });
            }
        });
    }

    // Function to close the edit application modal
    function closeEditAppModal() {
        if (!canEditApplication) return;
        $('#editAppModal').removeClass('flex').addClass('hidden');
        $('.edit-field-group').removeClass('hidden');
        $('#modalTitle').text('Edit application');
        activeEditMode = 'all';
        $('#editAppForm')[0].reset();
        $('#projectEditDropdownPanel').addClass('hidden');
        $('#projectEditDropdownButton').attr('aria-expanded', 'false');
    }

    function saveApplicationData(appData, onSuccess) {
        $.ajax({
            url: `/edit_application/${currentAppId}`,
            type: 'POST',
            contentType: 'application/json',
            data: JSON.stringify(appData),
            success: onSuccess || function() {
                window.loadPage('application_details', currentAppId);
            },
            error: function(xhr) {
                setRepositoryLoading(false);
                const error = xhr.responseJSON ? xhr.responseJSON.error : 'Error saving application';
                showAppAlert({ title: 'Error', text: error, icon: 'error' });
            }
        });
    }

    function removeApplicationLabel(labelToRemove) {
        if (!canEditApplication) return;
        const remainingLabels = currentApplicationLabels.filter(function(label) {
            return label !== labelToRemove;
        });
        saveApplicationData({
            name: currentApplicationName,
            link: currentApplicationLink,
            label: remainingLabels.join(', '),
        });
    }

    function filterApplicationsByLabel(label) {
        sessionStorage.setItem('applicationSearchQuery', label);
        window.loadPage('applications');
    }

    function setRepositoryLoading(isLoading) {
        $('#repositoryLoading').toggleClass('hidden', !isLoading);
        $('#refreshRepositoryButton').prop('disabled', isLoading).toggleClass('opacity-50 cursor-not-allowed', isLoading);
    }

    function escapeHtml(value) { return VM.escapeHtml(value); }

    function escapeAttribute(value) {
        return escapeHtml(value).replace(/`/g, '&#096;');
    }

    function userDisplayName(user) {
        if (!user) return '';
        return user.full_name ? `${user.username} (${user.full_name})` : user.username;
    }

    function accessModalMode() {
        return $('#accessMode').val() === 'project' ? 'project' : 'application';
    }

    function selectedMembershipProjectId() {
        return Number($('#membershipProject').val() || 0);
    }

    function selectedMembershipApplicationId() {
        return Number($('#membershipApplication').val() || 0);
    }

    function selectedMembershipUserId() {
        return Number($('#membershipUser').val() || 0);
    }

    function selectedMembershipUser() {
        const userId = selectedMembershipUserId();
        return accessUsers.find(user => Number(user.id) === userId) || null;
    }

    function selectedMembershipRecord() {
        const projectId = selectedMembershipProjectId();
        const userId = selectedMembershipUserId();
        if (!projectId || !userId) return null;
        return accessProjectMemberships.find(membership =>
            Number(membership.project_id) === projectId && Number(membership.user_id) === userId
        ) || null;
    }

    function projectMembershipForUser(userId) {
        const projectId = selectedMembershipProjectId();
        if (!projectId || !userId) return null;
        return accessProjectMemberships.find(membership =>
            Number(membership.project_id) === projectId && Number(membership.user_id) === Number(userId)
        ) || null;
    }

    function userIsProjectManager(userId) {
        const membership = projectMembershipForUser(userId);
        return Boolean(membership && membership.project_role === 'project_admin');
    }

    function selectedApplicationMembershipRecord() {
        const applicationId = selectedMembershipApplicationId();
        const userId = selectedMembershipUserId();
        if (!applicationId || !userId) return null;
        return accessApplicationMemberships.find(membership =>
            Number(membership.application_id) === applicationId && Number(membership.user_id) === userId
        ) || null;
    }

    function selectedUserHasInheritedApplicationAccess() {
        const membership = selectedMembershipRecord();
        return Boolean(membership && membership.project_role === 'project_admin');
    }

    function membershipRoleForCurrentSelection() {
        const selectedUser = selectedMembershipUser();
        if (!selectedMembershipProjectId() || !selectedUser) return 'none';
        if (selectedUser.platform_role === 'admin') return 'project_admin';
        const membership = selectedMembershipRecord();
        return membership ? membership.project_role : 'none';
    }

    function applicationAccessLevelForCurrentSelection() {
        const selectedUser = selectedMembershipUser();
        if (!selectedMembershipApplicationId() || !selectedUser) return 'view_only';
        if (selectedUser.platform_role === 'admin' || selectedUserHasInheritedApplicationAccess()) return 'read_write';
        const membership = selectedApplicationMembershipRecord();
        return membership ? membership.access_level : 'view_only';
    }

    function clearAccessModalMessage() {
        $('#accessModalMessage').addClass('hidden').text('');
    }

    function showAccessSavedMessage(text) {
        $('#accessModalMessage').text(text || 'Access saved.').removeClass('hidden');
        $('#saveAccessButton').addClass('hidden');
    }

    function reloadApplicationAccessDetails() {
        sessionStorage.setItem(activeTabStorageKey, 'access');
        window.loadPage('application_details', currentAppId);
    }

    function applyAccessModalMode() {
        const applicationMode = accessModalMode() === 'application';
        $('#accessApplicationSection').toggleClass('hidden', !applicationMode);
        $('#applicationAccessEnabledSection').toggleClass('hidden', !applicationMode);
        $('#applicationAccessToggleSection').toggleClass('hidden', !applicationMode);
        $('#projectRoleSection').toggleClass('hidden', applicationMode);
        $('.access-mode-button').each(function() {
            const isActive = $(this).data('access-mode') === accessModalMode();
            $(this)
                .toggleClass('is-active', isActive)
                .attr('aria-selected', isActive ? 'true' : 'false');
        });
    }

    function applyMembershipRoleStyles() {
        const currentRole = $('#projectRole').val() || 'none';
        const hasSelection = Boolean(selectedMembershipProjectId() && selectedMembershipUser());
        const selectedUser = selectedMembershipUser();
        const isAdminUser = Boolean(selectedUser && selectedUser.platform_role === 'admin');
        $('.membership-role-button').each(function() {
            const role = $(this).data('role');
            const isActive = role === currentRole;
            const isUnavailableForAdmin = isAdminUser && role !== 'project_admin';
            $(this)
                .toggleClass('cursor-not-allowed opacity-60', !hasSelection)
                .toggleClass('cursor-pointer', hasSelection)
                .toggleClass('is-active', isActive)
                .toggleClass('is-unavailable', isUnavailableForAdmin && !isActive)
                .toggleClass('bg-gray-100 shadow-none', (!hasSelection || isUnavailableForAdmin) && !isActive)
                .prop('disabled', !hasSelection)
                .attr('aria-pressed', isActive ? 'true' : 'false');
        });
    }

    function applicationAccessToggleDisabled() {
        const selectedUser = selectedMembershipUser();
        return !selectedMembershipApplicationId()
            || !selectedUser
            || !applicationAccessEnabled()
            || selectedUser.platform_role === 'admin'
            || selectedUserHasInheritedApplicationAccess();
    }

    function applicationAccessEnabled() {
        return ($('#applicationAccessEnabled').val() || 'false') === 'true';
    }

    function applicationAccessEnabledForCurrentSelection() {
        const selectedUser = selectedMembershipUser();
        if (!selectedMembershipApplicationId() || !selectedUser) return false;
        if (selectedUser.platform_role === 'admin' || selectedUserHasInheritedApplicationAccess()) return true;
        return Boolean(selectedApplicationMembershipRecord());
    }

    function applicationAccessEnabledToggleDisabled() {
        const selectedUser = selectedMembershipUser();
        return !selectedMembershipApplicationId()
            || !selectedUser
            || selectedUser.platform_role === 'admin'
            || selectedUserHasInheritedApplicationAccess();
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

    function shouldShowAccessSaveButton() {
        const selectedUser = selectedMembershipUser();
        if (!selectedMembershipProjectId() || !selectedUser || selectedUser.platform_role === 'admin') return false;
        if (accessModalMode() === 'application') {
            const currentAccessLevel = $('#applicationAccessLevel').val() || 'view_only';
            if (!selectedMembershipApplicationId() || selectedUserHasInheritedApplicationAccess()) return false;
            const existingMembership = selectedApplicationMembershipRecord();
            const isEnabled = applicationAccessEnabled();
            return existingMembership
                ? !isEnabled || currentAccessLevel !== applicationAccessLevelForCurrentSelection()
                : isEnabled && ['view_only', 'read_write'].includes(currentAccessLevel);
        }
        return ($('#projectRole').val() || 'none') !== membershipRoleForCurrentSelection();
    }

    function updateAccessSaveButton() {
        const shouldShow = shouldShowAccessSaveButton();
        $('#saveAccessButton').toggleClass('hidden', !shouldShow);
        if (shouldShow) clearAccessModalMessage();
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

    function renderAccessProjectOptions() {
        const term = ($('#accessProjectSearchInput').val() || '').trim().toLowerCase();
        const filteredProjects = accessProjects.filter(project => {
            return !term || String(project.name || '').toLowerCase().includes(term);
        });
        $('#accessProjectList').html(filteredProjects.map(project => `
            <li class="cursor-pointer px-3 py-2 text-sm text-gray-700 hover:bg-yellow-100" data-id="${project.id}" data-name="${escapeAttribute(project.name)}">
                <span class="truncate">${escapeHtml(project.name)}</span>
            </li>
        `).join('') || '<li class="px-3 py-2 text-sm text-gray-500">No project selected.</li>');
        const selectedProject = accessProjects.find(project => Number(project.id) === selectedMembershipProjectId());
        $('#accessProjectDropdownSelected').text(selectedProject ? selectedProject.name : 'Select project');
    }

    function renderAccessApplicationOptions() {
        const term = ($('#accessApplicationSearchInput').val() || '').trim().toLowerCase();
        const filteredApplications = accessApplications.filter(application => {
            return !term || String(application.name || '').toLowerCase().includes(term);
        });
        $('#accessApplicationList').html(filteredApplications.map(application => `
            <li class="cursor-pointer px-3 py-2 text-sm text-gray-700 hover:bg-yellow-100" data-id="${application.id}" data-name="${escapeAttribute(application.name)}">
                <span class="truncate">${escapeHtml(application.name)}</span>
            </li>
        `).join('') || '<li class="px-3 py-2 text-sm text-gray-500">No applications found.</li>');
        const selectedApplication = accessApplications.find(application => Number(application.id) === selectedMembershipApplicationId());
        $('#accessApplicationDropdownSelected').text(selectedApplication ? selectedApplication.name : 'Select application');
    }

    function renderAccessUserOptions() {
        const selectedUserId = selectedMembershipUserId();
        const term = ($('#accessUserSearchInput').val() || '').trim().toLowerCase();
        const filteredUsers = accessUsers.filter(user => {
            if (user.platform_role === 'admin' || !user.is_active) return false;
            const haystack = `${user.username || ''} ${user.full_name || ''}`.toLowerCase();
            return !term || haystack.includes(term);
        });
        $('#accessUserList').html(filteredUsers.map(user => {
            const statusDotClass = 'app-access-status-dot';
            const managerBadge = userIsProjectManager(user.id)
                ? `<span class="inline-flex flex-shrink-0 items-center text-yellow-600" title="Manager" aria-label="Manager">${managerAccessIcon}</span>`
                : '';
            return `
                <li class="cursor-pointer px-3 py-2 text-sm text-gray-700 hover:bg-yellow-100" data-id="${user.id}" data-name="${escapeAttribute(userDisplayName(user))}">
                    <div class="flex min-w-0 items-center gap-2">
                        <span class="inline-flex h-3.5 w-3.5 flex-shrink-0 rounded-full ${statusDotClass}" title="Enabled"></span>
                        <span class="min-w-0 truncate">${escapeHtml(userDisplayName(user))}</span>
                        ${managerBadge}
                    </div>
                </li>
            `;
        }).join('') || '<li class="px-3 py-2 text-sm text-gray-500">No users found.</li>');
        if (selectedUserId) {
            const selectedUser = accessUsers.find(user => Number(user.id) === selectedUserId);
            $('#accessUserDropdownSelected').text(selectedUser ? userDisplayName(selectedUser) : 'Select user');
        }
    }

    function resetAccessModal(userId) {
        $('#accessMode').val('application');
        $('#membershipProject').val(currentProjectId || '');
        $('#membershipApplication').val(currentAppId);
        $('#membershipUser').val(userId || '');
        const selectedUser = userId ? accessUsers.find(user => Number(user.id) === Number(userId)) : null;
        $('#accessUserDropdownSelected').text(selectedUser ? userDisplayName(selectedUser) : 'Select user');
        $('#accessProjectSearchInput').val('');
        $('#accessApplicationSearchInput').val('');
        $('#accessUserSearchInput').val('');
        $('#accessModalTitle').text('New access');
        clearAccessModalMessage();
        applyAccessModalMode();
        renderAccessProjectOptions();
        renderAccessApplicationOptions();
        renderAccessUserOptions();
        syncMembershipRoleFromSelection();
    }

    function loadAccessData() {
        if (accessDataLoaded) return $.Deferred().resolve().promise();
        const membershipQuery = currentProjectId ? `?project_id=${encodeURIComponent(currentProjectId)}` : '';
        return $.when(
            $.getJSON('/api/users'),
            $.getJSON(`/api/project_memberships${membershipQuery}`),
            $.getJSON(`/api/application_memberships${membershipQuery}`)
        ).done(function(usersResponse, projectMembershipsResponse, applicationMembershipsResponse) {
            accessUsers = usersResponse[0] || [];
            accessProjectMemberships = projectMembershipsResponse[0] || [];
            accessApplicationMemberships = applicationMembershipsResponse[0] || [];
            accessDataLoaded = true;
        });
    }

    function openApplicationAccessModal(userId) {
        if (!currentProjectId) {
            showPermissionNotice('Choose a project for this application before assigning access.');
            return;
        }
        loadAccessData()
            .done(function() {
                resetAccessModal(userId);
                $('#accessModal').removeClass('hidden').addClass('flex');
            })
            .fail(function(xhr) {
                const error = xhr.responseJSON ? xhr.responseJSON.error : 'Error loading access data.';
                showAppAlert({ title: 'Error', text: error, icon: 'error' });
            });
    }

    function closeAccessModal() {
        $('#accessModal').removeClass('flex').addClass('hidden');
        resetAccessModal();
    }

    function setAccessModalMode(mode) {
        $('#accessMode').val(mode === 'project' ? 'project' : 'application');
        clearAccessModalMessage();
        applyAccessModalMode();
        syncMembershipRoleFromSelection();
    }

    function setApplicationAccessLevel(level) {
        $('#applicationAccessLevel').val(level === 'read_write' ? 'read_write' : 'view_only');
        clearAccessModalMessage();
        applyApplicationAccessStyles();
        updateAccessSaveButton();
    }

    function setApplicationAccessEnabled(enabled) {
        $('#applicationAccessEnabled').val(enabled ? 'true' : 'false');
        clearAccessModalMessage();
        applyApplicationAccessEnabledStyles();
        applyApplicationAccessStyles();
        updateAccessSaveButton();
    }

    function saveAccess(event) {
        event.preventDefault();
        const projectId = selectedMembershipProjectId();
        const userId = selectedMembershipUserId();
        const selectedUser = selectedMembershipUser();
        if (!projectId || !userId || !selectedUser || selectedUser.platform_role === 'admin') return;
        if (accessModalMode() === 'application') {
            if (selectedUserHasInheritedApplicationAccess()) return;
            const existingMembership = selectedApplicationMembershipRecord();
            if (!applicationAccessEnabled()) {
                if (!existingMembership) return;
                $.ajax({ url: `/api/application_memberships/${existingMembership.id}`, method: 'DELETE' })
                    .done(function() {
                        showAccessSavedMessage('Application access removed.');
                        reloadApplicationAccessDetails();
                    })
                    .fail(function(xhr) {
                        const error = xhr.responseJSON ? xhr.responseJSON.error : 'Error removing application access.';
                        showAppAlert({ title: 'Error', text: error, icon: 'error' });
                    });
                return;
            }
            const payload = {
                user_id: userId,
                project_id: projectId,
                application_id: selectedMembershipApplicationId(),
                access_level: $('#applicationAccessLevel').val() || 'view_only'
            };
            const request = existingMembership
                ? $.ajax({ url: `/api/application_memberships/${existingMembership.id}`, method: 'PUT', contentType: 'application/json', data: JSON.stringify(payload) })
                : $.ajax({ url: '/api/application_memberships', method: 'POST', contentType: 'application/json', data: JSON.stringify(payload) });
            request.done(function() {
                showAccessSavedMessage('Application access saved.');
                reloadApplicationAccessDetails();
            }).fail(function(xhr) {
                const error = xhr.responseJSON ? xhr.responseJSON.error : 'Error saving application access.';
                showAppAlert({ title: 'Error', text: error, icon: 'error' });
            });
            return;
        }

        const projectRole = $('#projectRole').val() || 'none';
        const existingMembership = selectedMembershipRecord();
        if (projectRole === 'none') {
            if (!existingMembership) return;
            deleteProjectAccess(existingMembership.id);
            return;
        }
        const payload = { user_id: userId, project_id: projectId, project_role: projectRole };
        const request = existingMembership
            ? $.ajax({ url: `/api/project_memberships/${existingMembership.id}`, method: 'PUT', contentType: 'application/json', data: JSON.stringify(payload) })
            : $.ajax({ url: '/api/project_memberships', method: 'POST', contentType: 'application/json', data: JSON.stringify(payload) });
        request.done(function() {
            showAccessSavedMessage('Access saved.');
            reloadApplicationAccessDetails();
        }).fail(function(xhr) {
            const error = xhr.responseJSON ? xhr.responseJSON.error : 'Error saving access.';
            showAppAlert({ title: 'Error', text: error, icon: 'error' });
        });
    }

    function buildBadge(branch) {
        const tone = { success: 'ok', failure: 'bad', error: 'bad', pending: 'busy' }[branch.build_status] || 'unknown';
        return `<span class="vm-app-build is-${tone}"><i aria-hidden="true"></i>${escapeHtml(branch.build_status_label || 'Unknown')}</span>`;
    }

    function repositoryBranchRow(branch) {
        const branchName = escapeHtml(branch.branch_name || 'N/A');
        const branchTitle = escapeAttribute(branch.branch_name || '');
        const branchUrl = branch.branch_url || '';
        const branchCell = branchUrl
            ? `<a href="${escapeAttribute(branchUrl)}" target="_blank" rel="noopener noreferrer" class="branch-pill" title="Open branch ${branchTitle}"><span class="truncate">${branchName}</span></a>`
            : `<span class="branch-pill"><span class="truncate">${branchName}</span></span>`;

        return `
            <tr>
                <td class="font-medium">${branchCell}</td>
                <td class="font-mono text-sm" title="${escapeAttribute(branch.commit_sha || '')}">${escapeHtml(branch.short_commit_sha || 'N/A')}</td>
                <td class="text-sm">${buildBadge(branch)}</td>
                <td class="date-time-text metadata-date">${escapeHtml(branch.last_commit_display || 'N/A')}</td>
                <td class="text-sm" title="${escapeAttribute(branch.full_commit_note || '')}">${escapeHtml(branch.commit_note || 'N/A')}</td>
            </tr>
        `;
    }

    function renderRepositoryBranches(branches) {
        const hasBranches = Array.isArray(branches) && branches.length > 0;
        currentRepositoryBranches = hasBranches ? branches : [];
        $('#repositoryBranchesBody').html(hasBranches ? branches.map(repositoryBranchRow).join('') : '');
        $('#repositoryBranchesTableWrap').toggleClass('hidden', !hasBranches);
        $('#repositoryBranchesEmpty').toggleClass('hidden', hasBranches);
    }

    function showApplicationDetailsView(viewName) {
        const activeView = viewName || 'overview';
        $('[data-app-details-view]').toggleClass('hidden', true);
        $(`[data-app-details-view="${activeView}"]`).toggleClass('hidden', false);
        $('.app-details-actions').toggleClass('hidden', true);
        $(`.app-details-actions[data-app-actions-view="${activeView}"]`).toggleClass('hidden', false);
        $('.app-details-tab').removeClass('active').attr('aria-selected', 'false');
        $(`.app-details-tab[data-app-details-tab="${activeView}"]`).addClass('active').attr('aria-selected', 'true');
        if (activeView === 'overview' && window.VMAppSummary) window.VMAppSummary.load();
    }

    function responseSummary(response) {
        if (!response) return 'N/A';
        if (response.json && typeof response.json === 'object') {
            return escapeHtml(JSON.stringify(response.json, null, 2));
        }
        return escapeHtml(response.raw || 'N/A');
    }

    function versionSummary(deployment) {
        const reported = deployment.reported_version || '';
        if (!reported) {
            return escapeHtml(deployment.version_status_code ? `HTTP ${deployment.version_status_code}` : 'Not checked');
        }
        const latest = deployment.latest_release || '';
        const relation = deployment.release_relation;
        if (relation === 'ahead' || relation === 'unreleased' || relation === 'withdrawn') {
            const why = relation === 'withdrawn'
                ? `${reported} was withdrawn. Roll back to ${latest}, or undo the withdrawal in the version history. See Overview > Needs attention.`
                : relation === 'ahead'
                ? `${reported} is newer than the latest release ${latest} and was never released. See Overview > Needs attention.`
                : `${reported} is not in the release history. See Overview > Needs attention.`;
            return `${escapeHtml(reported)} <span class="vm-dep-unreleased" title="${escapeAttribute(why)}">${relation === 'withdrawn' ? 'Withdrawn' : 'Not released'}</span>`;
        }
        const ships = relation === 'behind' && latest
            ? ` <button type="button" class="vm-dep-ships" data-ships-app="${currentAppId}" data-ships-name="${escapeAttribute(currentApplicationInfo.name || '')}" data-ships-from="${escapeAttribute(reported)}" data-ships-to="${escapeAttribute(latest)}" title="Releases between ${escapeAttribute(reported)} and ${escapeAttribute(latest)}">What ships</button>`
            : '';
        const mark = VM.commitMark(deployment);
        const commit = mark ? ' ' + mark.outerHTML : deployment.commit_check === 'unreported'
            ? ' <span class="vm-commit-none" title="Add a commit field to the /version answer, so Vermicelli can confirm that this build comes from the released code">No commit</span>' : '';
        return escapeHtml(reported) + commit + ships;
    }

    function deploymentTypeBadge(deployment) {
        const typeValue = deployment.deployment_type || 'other';
        return `<span class="deployment-type-badge vm-env ${VM.envClass(typeValue)}">${escapeHtml(deployment.deployment_type_label || typeValue)}</span>`;
    }

    // 30 cells, one per day: green = every check passed, red = every check failed, amber = some failed.
    function uptimeBar(uptime) {
        if (!uptime || !uptime.checks) return '<span class="vm-uptime-none">No history yet</span>';
        const cells = uptime.cells.map(function(cell) {
            const title = cell.state === 'none' ? `${cell.date}: not checked` : `${cell.date}: ${cell.up} passed, ${cell.down} failed`;
            return `<i class="vm-uptime-${cell.state}" title="${escapeAttribute(title)}"></i>`;
        }).join('');
        const percent = uptime.percent === null ? '—' : `${uptime.percent >= 99.95 ? '100' : uptime.percent.toFixed(uptime.percent >= 99 ? 2 : 1)}%`;
        return `<span class="vm-uptime" role="img" aria-label="Uptime ${escapeAttribute(percent)} over ${uptime.days} days"><span class="vm-uptime-bar" aria-hidden="true">${cells}</span><span class="vm-uptime-value">${escapeHtml(percent)}</span></span>`;
    }

    // How long the base URL took at the last check: plain under a second, amber from 1 s, red from 3 s.
    function responseTime(deployment) {
        const ms = deployment.response_ms;
        if (ms === null || ms === undefined) return '';
        const tone = ms >= 3000 ? ' is-slow' : (ms >= 1000 ? ' is-warn' : '');
        const text = ms >= 1000 ? `${(ms / 1000).toFixed(1)} s` : `${ms} ms`;
        return `<span class="vm-dep-ms${tone}" title="Response time of the base URL at the last check">${escapeHtml(text)}</span>`;
    }

    function deploymentProblem(deployment) {
        return deployment.last_error ? `<span class="vm-dep-error" title="${escapeAttribute(deployment.last_error)}">${escapeHtml(deployment.last_error)}</span>` : '';
    }

    function deploymentRow(deployment) {
        const statusState = deployment.health_status || 'unknown';
        const dotClass = statusState === 'healthy' || statusState === 'reachable' ? `is-${statusState}` : (statusState === 'unhealthy' || statusState === 'unreachable' ? 'is-unhealthy' : 'is-disabled');
        const writeActions = canEditApplication ? `
            <button type="button" class="table-action-button" onclick="editDeployment(${deployment.id}); return false;" aria-label="Edit deployment" title="Edit deployment">${deploymentEditIcon}</button>
            <button type="button" class="table-action-button delete-button" onclick="deleteDeployment(${deployment.id}); return false;" aria-label="Delete deployment" title="Delete deployment">${deploymentDeleteIcon}</button>
        ` : '';
        return `
            <tr>
                <td class="col-status" data-label="Status"><span class="deployment-status-dot ${dotClass}" title="${escapeAttribute(deployment.health_status_label + (deployment.last_error ? `: ${deployment.last_error}` : ''))}"></span></td>
                <td class="font-medium" data-label="Name">${escapeHtml(deployment.name)}</td>
                <td data-label="Type">${deploymentTypeBadge(deployment)}</td>
                <td data-label="URL">
                    <a href="${escapeAttribute(deployment.base_url)}" target="_blank" rel="noopener noreferrer" class="repository-link deployment-url" title="${escapeAttribute(deployment.base_url)}">
                        <span class="truncate">${escapeHtml(deployment.base_url)}</span>
                    </a>
                </td>
                <td data-label="Version">${versionSummary(deployment)}</td>
                <td data-label="Uptime, 30 days">${uptimeBar(deployment.uptime)}</td>
                <td class="date-time-text metadata-date" data-label="Last check">${escapeHtml(deployment.last_checked_display || 'Never checked')} ${responseTime(deployment)}${intervalNote(deployment)}${deploymentProblem(deployment)}</td>
                <td class="col-actions" data-label="Actions">
                    <div class="table-actions ${canEditApplication ? 'deployment-actions' : ''}">
                        <button type="button" class="table-action-button" onclick="checkDeployment(${deployment.id}); return false;" aria-label="Check deployment" title="Check deployment">${deploymentCheckIcon}</button>
                        <button type="button" class="table-action-button" onclick="openDeploymentResult(${deployment.id}); return false;" aria-label="View deployment result" title="View deployment result">${deploymentResultIcon}</button>
                        ${writeActions}
                    </div>
                </td>
            </tr>
        `;
    }

    function renderDeployments(deployments) {
        const hasDeployments = Array.isArray(deployments) && deployments.length > 0;
        currentDeployments = hasDeployments ? deployments : [];
        $('#deploymentsBody').html(hasDeployments ? currentDeployments.map(deploymentRow).join('') : '');
        $('#deploymentsTableWrap').toggleClass('hidden', !hasDeployments);
        $('#deploymentsEmpty').toggleClass('hidden', hasDeployments);
        $('#deploymentTimeline').toggleClass('hidden', !hasDeployments);
        if (hasDeployments) loadDeploymentTimeline();
    }

    // Environment timeline: which version each deployment ran over the period, plus release ticks.
    let timelineDays = Number(localStorage.getItem('vm.timelineDays')) || 90;
    function loadDeploymentTimeline() {
        $('[data-timeline-days]').each(function() {
            $(this).toggleClass('is-active', Number($(this).data('timeline-days')) === timelineDays);
        });
        $.getJSON(`/api/application/${currentAppId}/timeline`, { days: timelineDays }).done(renderDeploymentTimeline);
    }

    function renderDeploymentTimeline(data) {
        const start = Date.parse(data.start);
        const end = Date.parse(data.end);
        const span = Math.max(end - start, 1);
        const pct = function(iso) { return Math.max(0, Math.min(100, (Date.parse(iso) - start) / span * 100)); };
        const day = function(ms) { return new Date(ms).toLocaleDateString(document.documentElement.lang || undefined, { month: 'short', day: 'numeric' }); };
        const lane = function(item) {
            const segs = item.segments || [];
            const blocks = segs.map(function(seg, index) {
                const left = pct(seg.at);
                const right = index + 1 < segs.length ? pct(segs[index + 1].at) : 100;
                const width = Math.max(right - left, 0.4);
                const tone = seg.version === data.latest ? 'is-latest' : 'is-older';
                const title = seg.carried
                    ? `${item.name}: ${seg.version} (before ${day(start)})`
                    : `${item.name}: ${seg.version} (since ${new Date(Date.parse(seg.at)).toLocaleString(document.documentElement.lang || undefined)})`;
                const text = width > 6 ? escapeHtml(seg.version) : '';
                return `<span class="vm-tl-seg ${tone}" style="left:${left.toFixed(3)}%;width:${width.toFixed(3)}%" title="${escapeAttribute(title)}">${text}</span>`;
            }).join('');
            const body = blocks || '<span class="vm-tl-empty">No version reported in this period</span>';
            return `<div class="vm-tl-row"><div class="vm-tl-name" title="${escapeAttribute(item.name)}">${escapeHtml(item.name)}<small>${item.type ? VM.envTagHtml(item.type, item.type_label) : escapeHtml(item.type_label || '')}</small></div><div class="vm-tl-track">${body}</div></div>`;
        };
        const ticks = (data.releases || []).map(function(release) {
            return `<span class="vm-tl-tick" style="left:${pct(release.at).toFixed(3)}%" title="${escapeAttribute(`${release.version} · ${release.date}`)}"></span>`;
        }).join('');
        const releasesRow = `<div class="vm-tl-row vm-tl-releases"><div class="vm-tl-name">Releases<small>${(data.releases || []).length} in ${data.days} days</small></div><div class="vm-tl-track">${ticks}</div></div>`;
        const mid = start + span / 2;
        const axis = `<div class="vm-tl-axis-row"><span></span><div class="vm-tl-axis"><span>${day(start)}</span><span>${day(mid)}</span><span>Today</span></div></div>`;
        const legend = `<div class="vm-tl-legend"><span><i style="background:var(--success-soft);box-shadow:inset 0 0 0 1px var(--success)"></i>Latest version</span><span><i style="background:var(--warning-soft)"></i>Older version</span><span><i style="background:var(--brand)"></i>Release</span></div>`;
        $('#deploymentTimelineBody').html(releasesRow + (data.lanes || []).map(lane).join('') + axis + legend);
    }

    $(document).off('click.vmTimeline').on('click.vmTimeline', '[data-timeline-days]', function() {
        timelineDays = Number($(this).data('timeline-days')) || 90;
        localStorage.setItem('vm.timelineDays', String(timelineDays));
        loadDeploymentTimeline();
    });

    // Shown under "Last check" only when this deployment has its own interval.
    function intervalNote(deployment) {
        const minutes = deployment.check_interval;
        if (minutes === null || minutes === undefined) return '';
        let text;
        if (minutes === 0) text = 'Manual checks only';
        else if (minutes < 60) text = `Every ${minutes} min`;
        else if (minutes === 60) text = 'Every hour';
        else if (minutes === 1440) text = 'Once a day';
        else text = `Every ${minutes / 60} h`;
        return `<span class="vm-dep-interval">${escapeHtml(text)}</span>`;
    }

    function resetDeploymentForm() {
        $('#deploymentIdInput').val('');
        $('#deploymentNameInput').val('');
        $('#deploymentUrlInput').val('');
        $('#deploymentTypeInput').val('other');
        $('#deploymentIntervalInput').val('');
        $('#saveDeploymentButton').text('Add');
        $('#deploymentModalTitle').text('New deployment');
    }

    function openDeploymentModal(deploymentId) {
        resetDeploymentForm();
        if (deploymentId) {
            const deployment = currentDeployments.find(function(item) {
                return item.id === deploymentId;
            });
            if (!deployment) return;
            $('#deploymentIdInput').val(deployment.id);
            $('#deploymentNameInput').val(deployment.name);
            $('#deploymentUrlInput').val(deployment.base_url);
            $('#deploymentTypeInput').val(deployment.deployment_type || 'other');
            $('#deploymentIntervalInput').val(deployment.check_interval === null || deployment.check_interval === undefined ? '' : String(deployment.check_interval));
            $('#saveDeploymentButton').text('Save');
            $('#deploymentModalTitle').text('Edit deployment');
        }
        $('#deploymentModal').removeClass('hidden').addClass('flex');
    }

    function closeDeploymentModal() {
        $('#deploymentModal').removeClass('flex').addClass('hidden');
        resetDeploymentForm();
    }

    function deploymentPayload() {
        return {
            name: $('#deploymentNameInput').val().trim(),
            base_url: $('#deploymentUrlInput').val().trim(),
            deployment_type: $('#deploymentTypeInput').val() || 'other',
            check_interval: $('#deploymentIntervalInput').val() === '' ? null : Number($('#deploymentIntervalInput').val()),
        };
    }

    function upsertDeployment(event) {
        event.preventDefault();
        if (!canEditApplication) return;
        const deploymentId = $('#deploymentIdInput').val();
        const method = deploymentId ? 'PUT' : 'POST';
        const url = deploymentId
            ? `/api/application_deployments/${deploymentId}`
            : `/api/application/${currentAppId}/deployments`;
        $.ajax({
            url,
            type: method,
            contentType: 'application/json',
            data: JSON.stringify(deploymentPayload()),
            success: function(response) {
                const deployment = response.deployment;
                if (deploymentId) {
                    currentDeployments = currentDeployments.map(function(item) {
                        return item.id === deployment.id ? deployment : item;
                    });
                } else {
                    currentDeployments.push(deployment);
                }
                renderDeployments(currentDeployments);
                closeDeploymentModal();
            },
            error: function(xhr) {
                const error = xhr.responseJSON ? xhr.responseJSON.error : 'Error saving deployment';
                showAppAlert({ title: 'Error', text: error, icon: 'error' });
            }
        });
    }

    function editDeployment(deploymentId) {
        openDeploymentModal(deploymentId);
    }

    function deploymentEndpointBlock(label, url, statusCode, response) {
        const tone = !statusCode ? 'is-none' : (statusCode < 400 ? 'is-ok' : 'is-bad');
        const status = statusCode ? `HTTP ${statusCode}` : 'No response';
        return `
            <section class="vm-check-endpoint">
                <header class="vm-check-endpoint-head">
                    <span class="vm-check-endpoint-label">${escapeHtml(label)}</span>
                    <code class="vm-check-endpoint-url" title="${escapeAttribute(url || '')}">GET ${escapeHtml(url || 'N/A')}</code>
                    <span class="vm-check-code ${tone}">${escapeHtml(status)}</span>
                </header>
                <pre class="vm-check-body">${responseSummary(response)}</pre>
            </section>
        `;
    }

    function openDeploymentResult(deploymentId) {
        const deployment = currentDeployments.find(function(item) {
            return item.id === deploymentId;
        });
        if (!deployment) return;
        const health = deployment.health_status || 'unknown';
        const healthTone = health === 'healthy' || health === 'reachable' ? 'is-ok' : (health === 'unhealthy' ? 'is-bad' : 'is-none');
        $('#deploymentResultTitle').text(`Check result · ${deployment.name}`);
        $('#deploymentResultContent').html(`
            <div class="vm-check-summary">
                <div class="vm-check-stat"><span>Status</span><b><span class="vm-check-code ${healthTone}">${escapeHtml(deployment.health_status_label || health)}</span></b></div>
                <div class="vm-check-stat"><span>Environment</span><b>${VM.envTagHtml(deployment.deployment_type, deployment.deployment_type_label)}</b></div>
                <div class="vm-check-stat"><span>Version</span><b>${versionSummary(deployment)}</b></div>
                <div class="vm-check-stat"><span>Last check</span><b class="date-time-text">${escapeHtml(deployment.last_checked_display || 'Never checked')} ${responseTime(deployment)}</b></div>
            </div>
            ${deployment.last_error ? `<p class="vm-check-problem"><b>Why the check failed</b>${escapeHtml(deployment.last_error)}</p>` : ''}
            ${deploymentEndpointBlock('Base URL', deployment.base_check_url, deployment.base_status_code, deployment.base_response)}
            ${deploymentEndpointBlock('Version', deployment.version_check_url, deployment.version_status_code, deployment.version_response)}
            ${deploymentEndpointBlock('Health', deployment.health_check_url, deployment.health_status_code, deployment.health_response)}
        `);
        $('#deploymentResultModal').removeClass('hidden').addClass('flex');
    }

    function closeDeploymentResultModal() {
        $('#deploymentResultModal').removeClass('flex').addClass('hidden');
    }

    function checkDeployment(deploymentId) {
        $.ajax({
            url: `/api/application_deployments/${deploymentId}/check`,
            type: 'POST',
            success: function(response) {
                const deployment = response.deployment;
                currentDeployments = currentDeployments.map(function(item) {
                    return item.id === deployment.id ? deployment : item;
                });
                renderDeployments(currentDeployments);
            },
            error: function(xhr) {
                const error = xhr.responseJSON ? xhr.responseJSON.error : 'Error checking deployment';
                showAppAlert({ title: 'Error', text: error, icon: 'error' });
            }
        });
    }

    function deleteDeployment(deploymentId) {
        confirmAppAction({
            title: 'Delete deployment check?',
            text: 'This deployment check will be removed from the application.',
            confirmButtonText: 'Delete',
            danger: true
        }).then(function(confirmed) {
            if (!confirmed) return;
            $.ajax({
                url: `/api/application_deployments/${deploymentId}`,
                type: 'DELETE',
                success: function() {
                    currentDeployments = currentDeployments.filter(function(item) {
                        return item.id !== deploymentId;
                    });
                    renderDeployments(currentDeployments);
                    if ($('#deploymentIdInput').val() === String(deploymentId)) {
                        resetDeploymentForm();
                    }
                },
                error: function(xhr) {
                    const error = xhr.responseJSON ? xhr.responseJSON.error : 'Error deleting deployment';
                    showAppAlert({ title: 'Error', text: error, icon: 'error' });
                }
            });
        });
    }

    function refreshRepositoryMetadata(options) {
        const settings = options || {};
        if (!hasRepositoryLink) return;
        setRepositoryLoading(true);
        $.ajax({
            url: `/api/application/${currentAppId}/repository/refresh`,
            type: 'POST',
            success: function(response) {
                renderRepositoryBranches(response.repository_branches || []);
                setRepositoryLoading(false);
                if (response.warning && !settings.silent) {
                    showAppAlert({ title: 'Repository warning', text: response.message || response.warning, icon: 'warning' });
                }
            },
            error: function(xhr) {
                setRepositoryLoading(false);
                const error = xhr.responseJSON ? xhr.responseJSON.error : 'Error refreshing repository data';
                if (!settings.silent) {
                    showAppAlert({ title: 'Error', text: error, icon: 'error' });
                }
            }
        });
    }

    function reloadApplicationDetails() {
        window.loadPage('application_details', currentAppId);
    }

    function refreshRepositoryThenReload(linkValue) {
        if (!linkValue) {
            reloadApplicationDetails();
            return;
        }
        setRepositoryLoading(true);
        $.ajax({
            url: `/api/application/${currentAppId}/repository/refresh`,
            type: 'POST',
            complete: reloadApplicationDetails
        });
    }

    function showPermissionNotice(message) {
        showAppAlert({ title: 'Permission required', text: message || 'You do not have permission to perform this action.', icon: 'warning' });
    }

    function removeRepositoryLink() {
        if (!canEditApplication) return;
        if (!currentApplicationLink) {
            showAppAlert({ title: 'No repository link', text: 'No repository link to remove.', icon: 'info' });
            return;
        }
        const removeLink = function() {
            saveApplicationData({
                name: currentApplicationName,
                link: '',
                label: currentApplicationLabelValue,
            }, function() {
                reloadApplicationDetails();
            });
        };
        confirmAppAction({
            title: 'Remove repository link?',
            text: 'Repository branch data will be hidden until a link is added again.',
            confirmButtonText: 'Remove',
            danger: true
        }).then(function(confirmed) {
            if (confirmed) removeLink();
        });
    }

    function saveEditApp() {
        if (!canEditApplication) return;
        const appData = {
            name: currentApplicationName,
            link: currentApplicationLink,
            label: currentApplicationLabelValue,
        };

        if (activeEditMode === 'all' || activeEditMode === 'name') {
            appData.name = $('#appNameInput').val().trim();
        }
        if (activeEditMode === 'all' || activeEditMode === 'repository') {
            appData.link = $('#appLinkInput').val().trim();
        }
        if (activeEditMode === 'all' || activeEditMode === 'labels') {
            appData.label = $('#appLabelInput').val().trim();
        }
        if ((activeEditMode === 'all' || activeEditMode === 'project') && !$('#projectEditDropdownWrap').hasClass('hidden')) {
            appData.project_id = $('#projectSelect').val();
        }

        if (!appData.name) {
            showAppAlert({ title: 'Application name required', text: 'Application name cannot be empty!', icon: 'warning' });
            return;
        }

        const savedEditMode = activeEditMode;
        saveApplicationData(appData, function() {
            closeEditAppModal();
            if (savedEditMode === 'all' || savedEditMode === 'repository') {
                refreshRepositoryThenReload(appData.link);
                return;
            }
            reloadApplicationDetails();
        });
    }

    function removeApplicationProject() {
        if (!canEditApplication || !pageData.canChangeProject || !currentProjectId) return;
        confirmAppAction({
            title: 'Remove project?',
            text: 'This application will no longer be linked to the current project.',
            confirmButtonText: 'Remove',
            danger: true
        }).then(function(confirmed) {
            if (!confirmed) return;
            saveApplicationData({
                name: currentApplicationName,
                link: currentApplicationLink,
                label: currentApplicationLabelValue,
                project_id: ''
            }, reloadApplicationDetails);
        });
    }

    // Function to delete the application
    function deleteApplication(appId) {
        confirmAppAction({
            title: 'Delete application?',
            text: 'This action cannot be undone.',
            confirmButtonText: 'Delete',
            danger: true
        }).then(function(confirmed) {
            if (!confirmed) return;
            $.ajax({
                url: `/delete_application/${appId}`,
                type: 'DELETE',
                success: function(response) {
                    showAppAlert({ title: 'Deleted', text: response.message, icon: 'success' }).then(function() {
                        window.loadPage('applications');
                    });
                },
                error: function(xhr) {
                    const error = xhr.responseJSON ? xhr.responseJSON.error : 'Error deleting application';
                    showAppAlert({ title: 'Error', text: error, icon: 'error' });
                }
            });
        });
    }

    function deleteProjectAccess(membershipId) {
        if (!membershipId) return;

        function removeProjectAccess(deleteApplicationAccess) {
            $.ajax({
                url: `/api/project_memberships/${membershipId}`,
                type: 'DELETE',
                contentType: 'application/json',
                data: JSON.stringify({ delete_application_access: Boolean(deleteApplicationAccess) }),
                success: function() {
                    reloadApplicationAccessDetails();
                },
                error: function(xhr) {
                    const error = xhr.responseJSON ? xhr.responseJSON.error : 'Error removing project access';
                    showAppAlert({ title: 'Error', text: error, icon: 'error' });
                }
            });
        }

        function askApplicationAccessRemoval(details) {
            const applications = details.applications || [];
            if (!applications.length) {
                confirmAppAction({
                    title: 'Remove project access?',
                    text: 'This user will be removed from the project access list.',
                    confirmButtonText: 'Remove',
                    danger: true
                }).then(function(confirmed) {
                    if (confirmed) removeProjectAccess(false);
                });
                return;
            }

            const accessList = applications
                .map(function(application) {
                    return `${application.application_name} (${application.access_label || application.access_code})`;
                })
                .join(', ');
            const message = `The user has access to the applications inside ${details.project_name}: ${accessList}. Do you want to delete the user from all the applications of the project?`;

            if (typeof Swal !== 'undefined') {
                Swal.fire({
                    title: 'Remove project access?',
                    text: message,
                    icon: 'warning',
                    showCancelButton: true,
                    showDenyButton: true,
                    confirmButtonText: 'Yes, delete all',
                    denyButtonText: 'No, keep application access',
                    cancelButtonText: 'Cancel',
                    customClass: {
                        popup: 'app-details-swal',
                        title: 'app-details-swal-title',
                        htmlContainer: 'app-details-swal-content',
                        confirmButton: 'btn btn-danger',
                        denyButton: 'btn btn-secondary',
                        cancelButton: 'btn btn-secondary',
                        actions: 'flex justify-center space-x-4'
                    },
                    buttonsStyling: false,
                    scrollbarPadding: false
                }).then(function(result) {
                    if (result.isConfirmed) {
                        removeProjectAccess(true);
                    } else if (result.isDenied) {
                        removeProjectAccess(false);
                    }
                });
                return;
            }

            removeProjectAccess(confirm(message));
        }

        $.ajax({
            url: `/api/project_memberships/${membershipId}/application_access`,
            type: 'GET',
            success: askApplicationAccessRemoval,
            error: function(xhr) {
                const error = xhr.responseJSON ? xhr.responseJSON.error : 'Error loading application access';
                showAppAlert({ title: 'Error', text: error, icon: 'error' });
            }
        });
    }

    function deleteApplicationAccess(membershipId) {
        if (!membershipId) return;
        confirmAppAction({
            title: 'Remove application access?',
            text: 'This user will be removed from this application access list.',
            confirmButtonText: 'Remove',
            danger: true
        }).then(function(confirmed) {
            if (!confirmed) return;
            $.ajax({
                url: `/api/application_memberships/${membershipId}`,
                type: 'DELETE',
                success: function() {
                    reloadApplicationAccessDetails();
                },
                error: function(xhr) {
                    const error = xhr.responseJSON ? xhr.responseJSON.error : 'Error removing application access';
                    showAppAlert({ title: 'Error', text: error, icon: 'error' });
                }
            });
        });
    }

    function openAccessManagement() {
        openApplicationAccessModal();
    }

    function openApplicationAccessUser(userId) {
        if (!userId) return;
        openApplicationAccessModal(userId);
    }

    const prereleasePresetOptions = [
        { value: 'alpha', label: 'alpha' },
        { value: 'beta', label: 'beta' },
        { value: 'rc', label: 'rc' },
        { value: 'stable', label: 'stable' },
        { value: 'unstable', label: 'unstable' },
        { value: 'nightly', label: 'nightly' },
        { value: 'dev', label: 'dev' },
        { value: 'custom', label: 'Custom label' }
    ];
    const prereleasePatternOptions = [
        { value: 'space', label: 'Space' },
        { value: 'hyphen', label: '-' },
        { value: 'parentheses', label: '()' }
    ];
    const buildPatternOptions = [
        { value: 'standard', label: 'Standard (.0)' },
        { value: 'dot_padded', label: 'Build 0' },
        { value: 'parentheses', label: 'Parentheses (000)' }
    ];

    function currentPrereleaseInputValue() {
        if (!$('#versionPrereleaseEnabled').is(':checked')) return '';
        const preset = $('#versionPrereleasePreset').val() || 'alpha';
        if (preset === 'custom') {
            return ($('#versionPrereleaseIdentifier').val() || '').trim();
        }
        return preset;
    }

    function prereleasePresetLabel(value) {
        const option = prereleasePresetOptions.find(function(item) {
            return item.value === value;
        });
        return option ? option.label : value;
    }

    function normalizePrereleasePattern(value) {
        return prereleasePatternOptions.some(function(option) {
            return option.value === value;
        }) ? value : 'hyphen';
    }

    function prereleasePatternLabel(value) {
        const option = prereleasePatternOptions.find(function(item) {
            return item.value === normalizePrereleasePattern(value);
        });
        return option ? option.label : '-';
    }

    function buildPatternLabel(value) {
        const option = buildPatternOptions.find(function(item) {
            return item.value === value;
        });
        return option ? option.label : buildPatternOptions[0].label;
    }

    function normalizeBuildPattern(value) {
        return buildPatternOptions.some(function(option) {
            return option.value === value;
        }) ? value : 'standard';
    }

    function formatBuildPreviewValue(buildNumber, pattern) {
        const normalizedBuild = Number.isFinite(buildNumber) && buildNumber >= 0 ? buildNumber : 0;
        const paddedBuild = String(normalizedBuild).padStart(3, '0');
        if (pattern === 'dot_padded') return ` Build ${normalizedBuild}`;
        if (pattern === 'parentheses') return ` (${paddedBuild})`;
        return `.${normalizedBuild}`;
    }

    function renderPrereleaseDropdownOptions() {
        const selectedValue = $('#versionPrereleasePreset').val() || 'alpha';
        const optionsHtml = prereleasePresetOptions.map(function(option) {
            const activeClass = option.value === selectedValue ? ' is-active' : '';
            return `<li class="version-dropdown-option${activeClass}" data-value="${escapeAttribute(option.value)}" role="option" aria-selected="${option.value === selectedValue ? 'true' : 'false'}">${escapeHtml(option.label)}</li>`;
        }).join('');
        $('#versionPrereleaseList').html(optionsHtml);
        $('#versionPrereleaseDropdownSelected').text(prereleasePresetLabel(selectedValue));
    }

    const versionScriptCopyIcon = `
        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" data-icon="clipboard-check" class="size-6" aria-hidden="true"><mask id="vmi-clipboard-check-m0" maskUnits="userSpaceOnUse" x="0" y="0" width="16" height="16" stroke="none"><rect width="16" height="16" fill="#fff"/><path d="M7.02 1.75 L8.97 1.75 A1.21 1.21 0 0 1 10.13 2.87 L10.13 2.87 A1.21 1.21 0 0 1 8.97 4.25 L7.02 4.25 A1.21 1.21 0 0 1 5.86 2.87 L5.86 2.87 A1.21 1.21 0 0 1 7.02 1.75 Z" fill="#000" stroke="#000" stroke-width="4" stroke-linejoin="round"/></mask><g mask="url(#vmi-clipboard-check-m0)"><path d="M6.36 3.25 L9.63 3.25 C12.73 3.25 13.25 3.91 13.25 7.25 L13.25 10.92 C13.25 14.20 12.73 14.75 9.63 14.75 L6.36 14.75 C3.26 14.75 2.75 14.20 2.75 10.92 L2.75 7.25 C2.75 3.91 3.26 3.25 6.36 3.25 Z"/></g><path d="M7.02 1.75 L8.97 1.75 A1.21 1.21 0 0 1 10.13 2.87 L10.13 2.87 A1.21 1.21 0 0 1 8.97 4.25 L7.02 4.25 A1.21 1.21 0 0 1 5.86 2.87 L5.86 2.87 A1.21 1.21 0 0 1 7.02 1.75 Z"/><path d="M5.86 10.22 L6.71 11.12 C7.10 11.53 7.73 11.53 8.11 11.12 L10.13 8.98"/></svg>`;
    const versionScriptCopiedIcon = `
        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" data-icon="clipboard-list" class="size-6" aria-hidden="true"><mask id="vmi-clipboard-list-m0" maskUnits="userSpaceOnUse" x="0" y="0" width="16" height="16" stroke="none"><rect width="16" height="16" fill="#fff"/><path d="M7.02 1.75 L8.97 1.75 A1.21 1.21 0 0 1 10.13 2.87 L10.13 2.87 A1.21 1.21 0 0 1 8.97 4.25 L7.02 4.25 A1.21 1.21 0 0 1 5.86 2.87 L5.86 2.87 A1.21 1.21 0 0 1 7.02 1.75 Z" fill="#000" stroke="#000" stroke-width="4" stroke-linejoin="round"/></mask><g mask="url(#vmi-clipboard-list-m0)"><path d="M6.36 3.25 L9.63 3.25 C12.73 3.25 13.25 3.91 13.25 7.17 L13.25 10.73 C13.25 14.17 12.73 14.75 9.63 14.75 L6.36 14.75 C3.26 14.75 2.75 14.17 2.75 10.73 L2.75 7.17 C2.75 3.91 3.26 3.25 6.36 3.25 Z"/></g><path d="M7.02 1.75 L8.97 1.75 A1.21 1.21 0 0 1 10.13 2.87 L10.13 2.87 A1.21 1.21 0 0 1 8.97 4.25 L7.02 4.25 A1.21 1.21 0 0 1 5.86 2.87 L5.86 2.87 A1.21 1.21 0 0 1 7.02 1.75 Z"/><path d="M5.66 8.25 L10.33 8.25 M5.66 11.25 L8.97 11.25"/></svg>`;
    const incrementDetailsIcon = `
        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" data-icon="trending-up" class="size-6 flex-shrink-0 text-yellow-500" aria-hidden="true"><path d="M1.72 11.66 L4.60 8.78 C5.27 8.10 6.37 8.10 7.04 8.78 L7.41 9.14 C8.08 9.81 9.18 9.81 9.85 9.14 L13.74 5.25 M10.36 4.75 L12.52 4.75 C13.47 4.75 14.25 5.52 14.25 6.47 L14.25 8.63"/></svg>`;

    function switchIconHtml(enabled) {
        return VM.iconHtml(enabled ? 'check' : 'x', 'h-3.5 w-3.5 ' + (enabled ? 'text-yellow-500' : 'text-gray-400'));
    }
    /* The --url value: the address from System settings → General or "$VERMICELLI_URL" (window.VMUrl). */
    function releaseUrlArgument() {
        return window.VMUrl ? window.VMUrl.arg() : JSON.stringify(pageData.baseUrl || window.location.origin);
    }

    function splitVersionCoreAndPrerelease(versionNumber) {
        const rawVersion = String(versionNumber || '').trim();
        const parenthesizedPrerelease = rawVersion.match(/^(.+?)\s+\(([A-Za-z][A-Za-z0-9]*)\)\s*$/);
        if (parenthesizedPrerelease) {
            return {
                core: parenthesizedPrerelease[1],
                prerelease: parenthesizedPrerelease[2],
                suffix: ` (${parenthesizedPrerelease[2]})`
            };
        }
        const hyphenPrerelease = rawVersion.match(/^(.+)-([A-Za-z][A-Za-z0-9]*)\s*$/);
        if (hyphenPrerelease) {
            return {
                core: hyphenPrerelease[1],
                prerelease: hyphenPrerelease[2],
                suffix: `-${hyphenPrerelease[2]}`
            };
        }
        const spacePrerelease = rawVersion.match(/^(.+?)\s+([A-Za-z][A-Za-z0-9]*)\s*$/);
        if (spacePrerelease) {
            return {
                core: spacePrerelease[1],
                prerelease: spacePrerelease[2],
                suffix: ` ${spacePrerelease[2]}`
            };
        }
        return { core: rawVersion, prerelease: '', suffix: '' };
    }

    function parseVersionParts(versionNumber) {
        const versionParts = splitVersionCoreAndPrerelease(versionNumber || '0.0.0');
        const namedBuild = versionParts.core.match(/^\s*(\d+)\.(\d+)\.(\d+)\s+Build\s+(\d+)\s*$/i);
        if (namedBuild) {
            return {
                major: Number.parseInt(namedBuild[1], 10) || 0,
                minor: Number.parseInt(namedBuild[2], 10) || 0,
                patch: Number.parseInt(namedBuild[3], 10) || 0,
                build: Number.parseInt(namedBuild[4], 10)
            };
        }
        const parenthesizedBuild = versionParts.core.match(/^\s*(\d+)\.(\d+)\.(\d+)\s*\((\d+)\)\s*$/);
        if (parenthesizedBuild) {
            return {
                major: Number.parseInt(parenthesizedBuild[1], 10) || 0,
                minor: Number.parseInt(parenthesizedBuild[2], 10) || 0,
                patch: Number.parseInt(parenthesizedBuild[3], 10) || 0,
                build: Number.parseInt(parenthesizedBuild[4], 10)
            };
        }
        const coreParts = versionParts.core.split('.').map(function(part) {
            const value = Number.parseInt(part, 10);
            return Number.isFinite(value) ? value : 0;
        });
        return {
            major: coreParts[0] || 0,
            minor: coreParts[1] || 0,
            patch: coreParts[2] || 0,
            build: Number.isFinite(coreParts[3]) ? coreParts[3] : null
        };
    }

    function selectedBuildNumber() {
        const buildNumber = Number.parseInt($('#versionBuildNumber').val(), 10);
        return Number.isFinite(buildNumber) && buildNumber >= 0 ? buildNumber : 0;
    }

    function nextVersionNumber() {
        const parts = parseVersionParts(versionOptions.currentVersion);
        if (versionOptions.selectedPart === 'MAJOR') {
            parts.major += 1;
            parts.minor = 0;
            parts.patch = 0;
        } else if (versionOptions.selectedPart === 'MINOR') {
            parts.minor += 1;
            parts.patch = 0;
        } else {
            parts.patch += 1;
        }

        let nextVersion = `${parts.major}.${parts.minor}.${parts.patch}`;
        if ($('#versionBuildEnabled').is(':checked')) {
            nextVersion += `.${selectedBuildNumber() + 1}`;
        }
        const prereleaseIdentifier = currentPrereleaseInputValue();
        if ($('#versionPrereleaseEnabled').is(':checked') && prereleaseIdentifier) {
            nextVersion += `-${prereleaseIdentifier}`;
        }
        return nextVersion;
    }

    function renderNextVersionPreview() {
        $('#versionCurrentPreview').text(versionOptions.currentVersion || 'N/A');
        $('#versionNextPreviewValue').text(nextVersionNumber());
        const partLabel = {
            MAJOR: 'Major',
            MINOR: 'Minor',
            PATCH: 'Patch'
        }[versionOptions.selectedPart] || 'Major';
        $('#versionNextPartValue').text(partLabel);
        const prereleaseIdentifier = currentPrereleaseInputValue();
        $('#versionNextLabelValue').text($('#versionPrereleaseEnabled').is(':checked') ? (prereleaseIdentifier || 'Required') : 'Not enabled');
        $('#versionNextBuildValue').text($('#versionBuildEnabled').is(':checked') ? String(selectedBuildNumber() + 1) : 'Not enabled');
    }

    function applyPrereleaseCustomVisibility() {
        const isCustom = $('#versionPrereleasePreset').val() === 'custom';
        const prereleaseEnabled = $('#versionPrereleaseEnabled').is(':checked');
        $('#versionPrereleaseIdentifier').toggleClass('hidden', !isCustom);
        $('#versionPrereleaseIdentifier').prop('disabled', !prereleaseEnabled || !isCustom);
        if (!isCustom && prereleaseEnabled) {
            $('#versionPrereleaseIdentifier').val($('#versionPrereleasePreset').val() || 'alpha');
        }
        $('#versionPrereleaseDropdownButton')
            .prop('disabled', !prereleaseEnabled)
            .attr('aria-disabled', prereleaseEnabled ? 'false' : 'true');
        if (!prereleaseEnabled) {
            $('#versionPrereleaseDropdownPanel').addClass('hidden');
            $('#versionPrereleaseDropdownButton').attr('aria-expanded', 'false');
        }
        renderPrereleaseDropdownOptions();
    }

    function scriptTokenHtml(type, value) {
        return `<span class="version-script-${type}">${escapeHtml(value)}</span>`;
    }

    function renderScriptTokens(tokens) {
        return tokens.map(function(token) {
            return scriptTokenHtml(token.type, token.value);
        }).join(' ');
    }

    function renderVersionScript() {
        const prereleaseEnabled = $('#versionPrereleaseEnabled').is(':checked');
        const prereleaseIdentifier = currentPrereleaseInputValue();
        versionOptions.usesPrerelease = prereleaseEnabled;
        versionOptions.usesBuild = $('#versionBuildEnabled').is(':checked');
        versionOptions.prereleaseIdentifier = prereleaseIdentifier;
        versionOptions.buildNumber = selectedBuildNumber();
        const tokens = [
            { type: 'command', value: './update.sh' },
            { type: 'flag', value: '--version' },
            { type: 'value', value: versionOptions.selectedPart },
            { type: 'flag', value: '--appid' },
            { type: 'value', value: String(versionOptions.appId) },
            { type: 'flag', value: '--apikey' },
            { type: 'secret', value: '"$VERMICELLI_API_KEY"' },
            { type: 'flag', value: '--url' },
            { type: 'value', value: releaseUrlArgument() }
        ];
        if (prereleaseEnabled && prereleaseIdentifier) {
            tokens.push({ type: 'flag', value: '--prerelease' });
            tokens.push({ type: 'value', value: prereleaseIdentifier });
        }
        const command = tokens.map(function(token) {
            return token.value;
        }).join(' ');
        if (window.VMUrl && !document.getElementById('versionUrlModeSwitch')) {
            const urlSwitch = window.VMUrl.toggle();
            urlSwitch.id = 'versionUrlModeSwitch';
            const scriptBox = document.getElementById('versionScriptBox');
            if (scriptBox) scriptBox.parentNode.insertBefore(urlSwitch, scriptBox);
        }
        $('#versionScriptBox')
            .html(renderScriptTokens(tokens))
            .attr('data-script', command);
        renderNextVersionPreview();
        $('#copyVersionScript')
            .removeClass('is-copied')
            .attr('aria-label', 'Copy script')
            .attr('title', 'Copy script')
            .html(versionScriptCopyIcon);
    }

    document.addEventListener('vm:url-mode', function() {
        if (document.getElementById('versionScriptBox')) renderVersionScript();
    });

    function setVersionScriptPart(part) {
        versionOptions.selectedPart = ['MAJOR', 'MINOR', 'PATCH'].includes(part) ? part : 'MAJOR';
        $('.version-part-button').each(function() {
            $(this).toggleClass('is-active', $(this).data('version-part') === versionOptions.selectedPart);
        });
        renderVersionScript();
    }

    function applyVersionOptionVisibility() {
        const prereleaseEnabled = $('#versionPrereleaseEnabled').is(':checked');
        const buildEnabled = $('#versionBuildEnabled').is(':checked');
        $('#versionPrereleaseInputWrap').toggleClass('opacity-60', !prereleaseEnabled);
        $('#versionBuildInputWrap').toggleClass('opacity-60', !buildEnabled);
        if (buildEnabled && !$('#versionBuildNumber').val()) {
            $('#versionBuildNumber').val('0');
        }
        if (!buildEnabled) {
            $('#versionBuildNumber').data('is-editing', false);
        }
        $('#versionBuildNumber').prop('disabled', !buildEnabled || !$('#versionBuildNumber').data('is-editing'));
        $('#editVersionBuildNumber')
            .prop('disabled', !buildEnabled)
            .toggleClass('opacity-50 cursor-not-allowed', !buildEnabled);
        applyPrereleaseCustomVisibility();
        renderVersionScript();
    }

    function copyTextToClipboard(text) {
        if (navigator.clipboard && window.isSecureContext) {
            return navigator.clipboard.writeText(text);
        }
        return new Promise(function(resolve, reject) {
            const textArea = document.createElement('textarea');
            textArea.value = text;
            textArea.setAttribute('readonly', '');
            textArea.style.position = 'fixed';
            textArea.style.top = '-9999px';
            textArea.style.left = '-9999px';
            document.body.appendChild(textArea);
            textArea.focus();
            textArea.select();
            try {
                const copied = document.execCommand('copy');
                document.body.removeChild(textArea);
                copied ? resolve() : reject(new Error('Copy command was not accepted.'));
            } catch (error) {
                document.body.removeChild(textArea);
                reject(error);
            }
        });
    }

    function showVersionScriptCopied() {
        const button = $('#copyVersionScript');
        button
            .addClass('is-copied')
            .attr('aria-label', 'Script copied')
            .attr('title', 'Script copied')
            .html(versionScriptCopiedIcon);
        setTimeout(function() {
            button
                .removeClass('is-copied')
                .attr('aria-label', 'Copy script')
                .attr('title', 'Copy script')
                .html(versionScriptCopyIcon);
        }, 900);
    }

    function showIncrementScriptCopied(button) {
        if (!button || !button.length) return;
        button
            .addClass('is-copied')
            .attr('aria-label', 'Script copied')
            .attr('title', 'Script copied')
            .html(versionScriptCopiedIcon);
        setTimeout(function() {
            button
                .removeClass('is-copied')
                .attr('aria-label', 'Copy release script')
                .attr('title', 'Copy release script')
                .html(versionScriptCopyIcon);
        }, 900);
    }

    function showIncrementKeyCopied(button) {
        if (!button || !button.length) return;
        button
            .addClass('is-copied')
            .attr('aria-label', 'API key copied')
            .attr('title', 'API key copied')
            .html(versionScriptCopiedIcon);
        setTimeout(function() {
            button
                .removeClass('is-copied')
                .attr('aria-label', 'Copy API key')
                .attr('title', 'Copy API key')
                .html(versionScriptCopyIcon);
        }, 900);
    }

    function incrementKeyDisplay(increment) {
        return increment && increment.can_copy_key ? '************' : (increment.api_key_mask || 'Unavailable');
    }

    function incrementOwnerDisplay(increment) {
        return increment.generated_by || 'Unknown user';
    }

    function releaseScriptForIncrement(increment, useActualKey) {
        const keyValue = useActualKey && increment.api_key ? increment.api_key : '"$VERMICELLI_API_KEY"';
        return `./update.sh --appid ${currentAppId} --apikey ${keyValue} --url ${releaseUrlArgument()}`;
    }

    function incrementEnabledSwitchHtml(increment) {
        const incrementEnabled = increment.is_enabled !== false;
        const canManage = Boolean(increment.can_manage);
        const stateLabel = incrementEnabled ? 'enabled' : 'disabled';
        const nextLabel = incrementEnabled ? 'Disable increment' : 'Enable increment';
        const disabledAttribute = canManage ? '' : ' disabled';
        const buttonClasses = [
            'toggle-version-increment-enabled',
            'relative inline-flex h-7 w-12 items-center rounded-full border transition focus:outline-none focus:ring-2 focus:ring-yellow-500 focus:ring-offset-2',
            incrementEnabled ? 'bg-yellow-100 border-yellow-300' : 'bg-gray-100 border-gray-300',
            canManage ? 'cursor-pointer' : 'cursor-not-allowed opacity-80'
        ].join(' ');
        const trackClass = incrementEnabled ? 'bg-yellow-400' : 'bg-gray-300';
        const knobClass = incrementEnabled ? 'ring-yellow-200' : 'ring-gray-300';
        const knobPosition = incrementEnabled ? 'translateX(1.5rem)' : 'translateX(0.25rem)';
        return `
            <button
                type="button"
                class="${buttonClasses}"
                data-increment-id="${escapeAttribute(increment.id)}"
                data-next-enabled="${incrementEnabled ? 'false' : 'true'}"
                aria-label="${escapeAttribute(nextLabel)}"
                aria-pressed="${incrementEnabled ? 'true' : 'false'}"
                title="${escapeAttribute(canManage ? nextLabel : `Increment ${stateLabel}`)}"${disabledAttribute}
            >
                <span class="absolute inset-0 rounded-full ${trackClass} transition"></span>
                <span class="relative inline-flex h-5 w-5 items-center justify-center rounded-full bg-white shadow-sm ring-1 ${knobClass} transition-transform duration-200 ease-out" style="transform: ${knobPosition};">
                    ${switchIconHtml(incrementEnabled)}
                </span>
            </button>`;
    }

    function nextVersionHtml(increment) {
        const nextVersion = increment.next_release || increment.next_release_error || 'N/A';
        if (!increment.next_release) return escapeHtml(nextVersion);

        const changedIndexByPart = {
            major: 0,
            minor: 1,
            patch: 2
        };
        const changedIndex = changedIndexByPart[String(increment.version_part || '').toLowerCase()];
        if (!Number.isInteger(changedIndex)) return escapeHtml(nextVersion);

        const releaseValue = String(nextVersion);
        const versionDisplayParts = splitVersionCoreAndPrerelease(releaseValue);
        const coreValue = versionDisplayParts.core;
        const prereleaseValue = versionDisplayParts.suffix;
        const namedBuild = coreValue.match(/^(\d+)\.(\d+)\.(\d+)(\s+Build\s+\d+)$/i);
        if (namedBuild) {
            const coreHtml = namedBuild.slice(1, 4).map(function(part, index) {
                const value = escapeHtml(part);
                return index === changedIndex ? `<span class="next-version-changed-part">${value}</span>` : value;
            }).join('.');
            const buildHtml = increment.uses_build
                ? `<span class="next-version-changed-part">${escapeHtml(namedBuild[4])}</span>`
                : escapeHtml(namedBuild[4]);
            return `${coreHtml}${buildHtml}${escapeHtml(prereleaseValue)}`;
        }
        const parenthesizedBuild = coreValue.match(/^(\d+)\.(\d+)\.(\d+)(\s+\(\d+\))$/);
        if (parenthesizedBuild) {
            const coreHtml = parenthesizedBuild.slice(1, 4).map(function(part, index) {
                const value = escapeHtml(part);
                return index === changedIndex ? `<span class="next-version-changed-part">${value}</span>` : value;
            }).join('.');
            const buildHtml = increment.uses_build
                ? `<span class="next-version-changed-part">${escapeHtml(parenthesizedBuild[4])}</span>`
                : escapeHtml(parenthesizedBuild[4]);
            return `${coreHtml}${buildHtml}${escapeHtml(prereleaseValue)}`;
        }
        const coreParts = coreValue.split('.');
        if (changedIndex >= coreParts.length) return escapeHtml(nextVersion);

        const coreHtml = coreParts.map(function(part, index) {
            const value = escapeHtml(part);
            if (index !== changedIndex && !(increment.uses_build && index === 3)) return value;
            return `<span class="next-version-changed-part">${value}</span>`;
        }).join('.');

        return `${coreHtml}${escapeHtml(prereleaseValue)}`;
    }

    function renderVersionIncrementCards() {
        const list = $('#versionIncrementList');
        const empty = $('#versionIncrementEmpty');
        if (!list.length) return;
        empty.toggleClass('hidden', versionIncrements.length > 0);
        if (!versionIncrements.length) {
            list.html('');
            return;
        }
        const rows = versionIncrements.map(function(increment) {
            const incrementOwner = incrementOwnerDisplay(increment);
            const nextVersion = increment.next_release || increment.next_release_error || 'N/A';
            const keyDisplay = incrementKeyDisplay(increment);
            const canCopy = Boolean(increment.can_copy_key && increment.api_key);
            const canManage = Boolean(increment.can_manage);
            const copyKeyButton = canCopy ? `
                <button type="button" class="table-action-button copy-increment-key" data-increment-id="${escapeAttribute(increment.id)}" aria-label="Copy API key" title="Copy API key">${versionScriptCopyIcon}</button>
            ` : '';
            const generateKeyButton = canManage ? `
                <button type="button" class="table-action-button regenerate-version-increment" data-increment-id="${escapeAttribute(increment.id)}" aria-label="Generate API key" title="Generate API key">${deploymentCheckIcon}</button>
            ` : '';
            const detailsButton = `
                <button type="button" class="table-action-button open-version-increment-details" data-increment-id="${escapeAttribute(increment.id)}" aria-label="View increment details" title="Details">${incrementDetailsIcon}</button>
            `;
            const deleteButton = canManage ? `
                <button type="button" class="table-action-button delete-button delete-version-increment" data-increment-id="${escapeAttribute(increment.id)}" aria-label="Remove increment" title="Remove increment">${deploymentDeleteIcon}</button>
            ` : '<span class="table-action-button invisible pointer-events-none" aria-hidden="true"></span>';
            const keyButtons = [copyKeyButton, generateKeyButton].filter(Boolean).join('');
            const keyActionSeparator = keyButtons ? '<span class="version-key-action-separator" aria-hidden="true">|</span>' : '';
            const actionButtons = [detailsButton, deleteButton].join('');
            const enabledToggle = incrementEnabledSwitchHtml(increment);

            return `
                <tr class="hover:bg-gray-50 increment-row" data-increment-id="${escapeAttribute(increment.id)}">
                    <td class="col-increment text-base text-gray-600 py-4 px-6 border-b border-gray-200" title="${escapeAttribute(keyDisplay)}">
                        <div class="version-key-box">
                            ${incrementWarningIconHtml(increment)}
                            <span class="version-key-value">${escapeHtml(keyDisplay)}</span>
                            <span class="version-key-actions">${keyActionSeparator}${keyButtons}</span>
                        </div>
                    </td>
                    <td class="col-owner text-base text-gray-600 py-4 px-5 border-b border-gray-200" title="${escapeAttribute(incrementOwner)}">
                        <span class="version-owner-value">${escapeHtml(incrementOwner)}</span>
                    </td>
                    <td class="col-next-version text-base text-gray-600 py-4 px-5 border-b border-gray-200" title="${escapeAttribute(nextVersion)}">
                        <span class="next-version-value">${nextVersionHtml(increment)}</span>
                    </td>
                    <td class="col-last-used date-time-text hide-sm whitespace-nowrap text-sm text-gray-600 py-4 px-5 border-b border-gray-200" title="${escapeAttribute(increment.last_used_at || 'Never used')}">${escapeHtml(increment.last_used_at || 'Never used')}</td>
                    <td class="col-enabled text-base text-gray-600 py-4 px-5 border-b border-gray-200">${enabledToggle}</td>
                    <td class="col-actions text-base text-gray-600 py-4 px-5 border-b border-gray-200">
                        <div class="table-actions">
                            ${actionButtons}
                        </div>
                    </td>
                </tr>`;
        }).join('');
        list.html(`
            ${incrementWarningsNoticeHtml(versionIncrements)}
            <div class="responsive-table-wrap version-api-key-table-wrap bg-white shadow-md rounded-lg border border-gray-200 my-6">
                <table class="responsive-table version-api-key-table text-left border-collapse">
                    <thead>
                        <tr>
                            <th class="col-increment py-4 px-6 bg-gray-100 font-bold uppercase text-sm text-gray-600 border-b border-gray-200">API Key</th>
                            <th class="col-owner whitespace-nowrap py-4 px-5 bg-gray-100 font-bold uppercase text-sm text-gray-600 border-b border-gray-200">Owner</th>
                            <th class="col-next-version whitespace-nowrap py-4 px-5 bg-gray-100 font-bold uppercase text-sm text-gray-600 border-b border-gray-200">Next version</th>
                            <th class="col-last-used hide-sm whitespace-nowrap py-4 px-5 bg-gray-100 font-bold uppercase text-sm text-gray-600 border-b border-gray-200">Last used</th>
                            <th class="col-enabled whitespace-nowrap py-4 px-5 bg-gray-100 font-bold uppercase text-sm text-gray-600 border-b border-gray-200">Enabled</th>
                            <th class="col-actions py-4 px-5 bg-gray-100 font-bold uppercase text-sm text-gray-600 border-b border-gray-200">Actions</th>
                        </tr>
                    </thead>
                    <tbody>${rows}</tbody>
                </table>
            </div>`);
    }

    // Problems with a key that do not stop the application: no active owner (releases with the key
    // are refused) or unused for a long time. Shown before the key, above the table and in Details.
    const KEY_WARNING_TITLE = { owner: 'No active owner', stale: 'Unused for a long time' };
    function incrementWarningIconHtml(increment) {
        const warnings = increment.warnings || [];
        if (!warnings.length) return '';
        const text = warnings.map(function(w) { return KEY_WARNING_TITLE[w.code] + ': ' + w.text; }).join(' ');
        return `<span class="vm-key-warn is-${escapeAttribute(warnings[0].code)}" role="img" aria-label="${escapeAttribute(text)}" title="${escapeAttribute(text)}">${VM.iconHtml('warning')}</span>`;
    }
    function incrementWarningsNoticeHtml(increments) {
        const items = [];
        increments.forEach(function(increment) {
            (increment.warnings || []).forEach(function(w) {
                items.push(`<li class="is-${escapeAttribute(w.code)}"><b>${escapeHtml(increment.name || 'Unnamed key')}</b> · ${escapeHtml(KEY_WARNING_TITLE[w.code])}. ${escapeHtml(w.text)}</li>`);
            });
        });
        if (!items.length) return '';
        return `<div class="vm-key-notice" role="note"><p class="vm-key-notice-title">${items.length === 1 ? '1 key needs attention' : items.length + ' keys need attention'}</p><ul>${items.join('')}</ul></div>`;
    }

    function incrementDetailEditButtonHtml(field, label, canManage) {
        if (!canManage) return '';
        return `
            <button type="button" class="inline-icon-button edit-version-increment-detail" data-field="${escapeAttribute(field)}" aria-label="Edit ${escapeAttribute(label)}" title="Edit ${escapeAttribute(label)}">${deploymentEditIcon}</button>
        `;
    }

    function incrementDetailsCardHtml(label, valueHtml, field, canManage, extraClass) {
        const editButton = field ? incrementDetailEditButtonHtml(field, label, canManage) : '';
        return `
            <div class="increment-details-card ${extraClass || ''}">
                <div class="increment-details-card-heading">
                    <p class="detail-label">${escapeHtml(label)}</p>
                    ${editButton}
                </div>
                ${valueHtml}
            </div>`;
    }

    function versionDropdownOptionsHtml(options, selectedValue) {
        return options.map(function(option) {
            const isActive = option.value === selectedValue;
            return `<li class="version-dropdown-option${isActive ? ' is-active' : ''}" data-value="${escapeAttribute(option.value)}" role="option" aria-selected="${isActive ? 'true' : 'false'}">${escapeHtml(option.label)}</li>`;
        }).join('');
    }

    function prereleasePatternOptionsHtml(selectedValue, enabled) {
        const normalizedValue = normalizePrereleasePattern(selectedValue);
        return prereleasePatternOptions.map(function(option) {
            const isActive = option.value === normalizedValue;
            return `
                <button
                    type="button"
                    class="version-format-toggle-button detail-prerelease-pattern-button${isActive ? ' is-active' : ''}"
                    data-value="${escapeAttribute(option.value)}"
                    aria-pressed="${isActive ? 'true' : 'false'}"
                    ${enabled ? '' : 'disabled'}
                >${escapeHtml(option.label)}</button>`;
        }).join('');
    }

    function incrementNameEditHtml(increment) {
        return `
            <div class="increment-details-edit">
                <input type="text" id="detailIncrementNameInput" class="form-input increment-text-input block w-full" maxlength="120" value="${escapeAttribute(increment.name || '')}" autocomplete="off">
            </div>`;
    }

    function incrementPrereleaseEditHtml(increment) {
        const enabled = Boolean(increment.uses_prerelease);
        const currentIdentifier = increment.prerelease_identifier || 'alpha';
        const presetValues = prereleasePresetOptions.map(function(option) { return option.value; }).filter(function(value) { return value !== 'custom'; });
        const selectedPreset = presetValues.includes(currentIdentifier) ? currentIdentifier : 'custom';
        const customValue = selectedPreset === 'custom' ? currentIdentifier : '';
        const prereleasePattern = normalizePrereleasePattern(increment.prerelease_pattern || 'hyphen');
        return `
            <div class="increment-details-edit">
                <label class="version-toggle-row increment-detail-toggle" for="detailPrereleaseEnabled">
                    <span class="min-w-0">
                        <span class="block text-sm font-bold text-gray-700">Pre-release label</span>
                        <span class="block text-xs text-gray-500">Append a release label.</span>
                    </span>
                    <span class="relative inline-flex flex-shrink-0">
                        <input type="checkbox" id="detailPrereleaseEnabled" class="version-toggle-input" ${enabled ? 'checked' : ''}>
                        <span class="version-toggle-switch" aria-hidden="true"></span>
                    </span>
                </label>
                <div>
                    <label id="detailPrereleaseDropdownLabel" class="increment-field-label">Label</label>
                    <div class="relative mt-1">
                        <input type="hidden" id="detailPrereleasePreset" value="${escapeAttribute(selectedPreset)}">
                        <button type="button" id="detailPrereleaseDropdownButton" class="version-dropdown-button" aria-haspopup="listbox" aria-expanded="false" ${enabled ? '' : 'disabled aria-disabled="true"'}>
                            <span class="block truncate" id="detailPrereleaseDropdownSelected">${escapeHtml(prereleasePresetLabel(selectedPreset))}</span>
                            <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" data-icon="chevron-down" class="h-5 w-5 flex-shrink-0 text-gray-400" aria-hidden="true"><path d="M4.25 6.12 L6.82 8.69 C7.47 9.34 8.52 9.34 9.17 8.69 L11.74 6.12"/></svg>
                        </button>
                        <div id="detailPrereleaseDropdownPanel" class="version-dropdown-panel hidden" role="listbox" aria-labelledby="detailPrereleaseDropdownLabel">
                            <ul id="detailPrereleaseList" class="version-dropdown-list py-1">${versionDropdownOptionsHtml(prereleasePresetOptions, selectedPreset)}</ul>
                        </div>
                    </div>
                </div>
                <div id="detailPrereleaseCustomWrap" class="${selectedPreset === 'custom' ? '' : 'hidden'}">
                    <label for="detailPrereleaseCustom" class="increment-field-label">Other label</label>
                    <input type="text" id="detailPrereleaseCustom" class="form-input increment-text-input mt-1 block w-full" value="${escapeAttribute(customValue)}" placeholder="custom" ${enabled && selectedPreset === 'custom' ? '' : 'disabled'}>
                </div>
                <div>
                    <input type="hidden" id="detailPrereleasePattern" value="${escapeAttribute(prereleasePattern)}">
                    <label class="increment-field-label">Separator</label>
                    <div id="detailPrereleasePatternToggle" class="version-format-toggle mt-1" role="group" aria-label="Pre-release label separator">
                        ${prereleasePatternOptionsHtml(prereleasePattern, enabled)}
                    </div>
                </div>
            </div>`;
    }

    function incrementBuildEditHtml(increment) {
        const enabled = Boolean(increment.uses_build);
        const buildNumber = Number.isFinite(Number(increment.build_number)) ? Number(increment.build_number) : 0;
        const buildPattern = normalizeBuildPattern(increment.build_pattern || 'standard');
        return `
            <div class="increment-details-edit">
                <label class="version-toggle-row increment-detail-toggle" for="detailBuildEnabled">
                    <span class="min-w-0">
                        <span class="block text-sm font-bold text-gray-700">Build</span>
                        <span class="block text-xs text-gray-500">Add and advance the build number.</span>
                    </span>
                    <span class="relative inline-flex flex-shrink-0">
                        <input type="checkbox" id="detailBuildEnabled" class="version-toggle-input" ${enabled ? 'checked' : ''}>
                        <span class="version-toggle-switch" aria-hidden="true"></span>
                    </span>
                </label>
                <div>
                    <label for="detailBuildNumber" class="increment-field-label">Build number</label>
                    <input type="number" id="detailBuildNumber" class="form-input increment-text-input version-build-number-input block w-full" value="${escapeAttribute(String(buildNumber))}" min="0" step="1" ${enabled ? '' : 'disabled'}>
                </div>
                <div>
                    <label id="detailBuildPatternDropdownLabel" class="increment-field-label">Pattern</label>
                    <div class="relative mt-1">
                        <input type="hidden" id="detailBuildPattern" value="${escapeAttribute(buildPattern)}">
                        <button type="button" id="detailBuildPatternDropdownButton" class="version-dropdown-button" aria-haspopup="listbox" aria-expanded="false" ${enabled ? '' : 'disabled aria-disabled="true"'}>
                            <span class="block truncate" id="detailBuildPatternDropdownSelected">${escapeHtml(buildPatternLabel(buildPattern))}</span>
                            <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" data-icon="chevron-down" class="h-5 w-5 flex-shrink-0 text-gray-400" aria-hidden="true"><path d="M4.25 6.12 L6.82 8.69 C7.47 9.34 8.52 9.34 9.17 8.69 L11.74 6.12"/></svg>
                        </button>
                        <div id="detailBuildPatternDropdownPanel" class="version-dropdown-panel hidden" role="listbox" aria-labelledby="detailBuildPatternDropdownLabel">
                            <ul id="detailBuildPatternList" class="version-dropdown-list py-1">${versionDropdownOptionsHtml(buildPatternOptions, buildPattern)}</ul>
                        </div>
                    </div>
                </div>
                <p class="text-xs text-gray-500">Preview suffix: <span id="detailBuildPatternPreview" class="font-mono font-bold text-gray-700">${escapeHtml(formatBuildPreviewValue(buildNumber + 1, buildPattern))}</span></p>
            </div>`;
    }

    function renderVersionIncrementDetails(increment) {
        const content = $('#versionIncrementDetailsContent');
        if (!content.length || !increment) return;
        const prereleasePattern = normalizePrereleasePattern(increment.prerelease_pattern || 'hyphen');
        const prereleaseValue = increment.uses_prerelease
            ? `${increment.prerelease_identifier || 'Required'} · ${prereleasePatternLabel(prereleasePattern)}`
            : 'Not enabled';
        const buildPattern = normalizeBuildPattern(increment.build_pattern || 'standard');
        const buildNumber = increment.build_number !== null && increment.build_number !== undefined ? Number.parseInt(increment.build_number, 10) : 0;
        const buildValue = increment.uses_build ? `${Number.isFinite(buildNumber) ? buildNumber : 0} · ${buildPatternLabel(buildPattern)}` : 'Not enabled';
        const canCopy = Boolean(increment.can_copy_key && increment.api_key);
        const canManage = Boolean(increment.can_manage);
        const copyKeyButton = canCopy ? `
            <button type="button" class="table-action-button copy-increment-key" data-increment-id="${escapeAttribute(increment.id)}" aria-label="Copy API key" title="Copy API key">${versionScriptCopyIcon}</button>
        ` : '';
        const generateKeyButton = canManage ? `
            <button type="button" class="table-action-button regenerate-version-increment" data-increment-id="${escapeAttribute(increment.id)}" aria-label="Generate API key" title="Generate API key">${deploymentCheckIcon}</button>
        ` : '';
        const keyButtons = [copyKeyButton, generateKeyButton].filter(Boolean).join('');
        const keyActionSeparator = keyButtons ? '<span class="version-key-action-separator" aria-hidden="true">|</span>' : '';
        const copyScriptButton = canCopy ? `
            <button type="button" class="version-script-copy-button copy-increment-script" data-increment-id="${escapeAttribute(increment.id)}" aria-label="Copy release script" title="Copy release script">${versionScriptCopyIcon}</button>
        ` : '';
        const releaseScript = releaseScriptForIncrement(increment, false);
        const enabledToggle = incrementEnabledSwitchHtml(increment);
        const prereleaseContent = `<p class="increment-details-value">${escapeHtml(prereleaseValue)}</p>`;
        const buildContent = `<p class="increment-details-value">${escapeHtml(buildValue)}</p>`;

        $('#versionIncrementDetailsName').text(increment.name || 'Unnamed increment');
        $('#versionIncrementDetailsNameEdit')
            .toggleClass('hidden', !canManage)
            .html(deploymentEditIcon);
        content.html(`
            <div class="app-details-page">
                ${incrementWarningsNoticeHtml([increment])}
                <div class="increment-details-grid">
                    ${incrementDetailsCardHtml('Generated by', `<p class="increment-details-value">${escapeHtml(increment.generated_by || 'Unknown user')}</p>`)}
                    <div class="increment-details-card">
                        <p class="detail-label">Enabled</p>
                        <div class="mt-2">${enabledToggle}</div>
                    </div>
                    ${incrementDetailsCardHtml('Release part', `<p class="increment-details-value">${escapeHtml(increment.version_part_label || 'Release')}</p>`)}
                    ${incrementDetailsCardHtml('Next release', `<p class="increment-details-value next-version-value">${nextVersionHtml(increment)}</p>`)}
                    ${incrementDetailsCardHtml('Pre-release label', prereleaseContent, 'prerelease', canManage)}
                    ${incrementDetailsCardHtml('Build', buildContent, 'build', canManage)}
                    ${incrementDetailsCardHtml('Created', `<p class="increment-details-value date-time-text">${escapeHtml(increment.created_at || 'N/A')}</p>`)}
                    ${incrementDetailsCardHtml('Updated', `<p class="increment-details-value date-time-text">${escapeHtml(increment.updated_at || 'N/A')}</p>`)}
                    ${incrementDetailsCardHtml('Last used', `<p class="increment-details-value date-time-text">${escapeHtml(increment.last_used_at || 'Never used')}</p>`)}
                    <div class="increment-details-card is-wide">
                        <p class="detail-label">API Key</p>
                        <div class="version-key-box mt-2">
                            <span class="version-key-value" data-vm-secret-slot>${escapeHtml(incrementKeyDisplay(increment))}</span>
                            <span class="version-key-actions">${keyActionSeparator}${keyButtons}</span>
                        </div>
                    </div>
                    <div class="increment-details-card is-wide" data-vm-snippets-slot>
                        <p class="detail-label">Release script</p>
                        <div class="relative mt-2">
                            <pre class="version-script-box">${escapeHtml(releaseScript)}</pre>
                            ${copyScriptButton}
                        </div>
                    </div>
                </div>
            </div>`);
        if (window.VMAppFeatures) {
            window.VMAppFeatures.mountKeySnippet(content[0], increment, {
                appId: currentAppId,
                releaseScript: function() { return releaseScriptForIncrement(increment, false); }
            });
        }
    }

    function openVersionIncrementDetailsModal(incrementId) {
        const increment = incrementById(incrementId);
        if (!increment) return;
        currentVersionIncrementDetailsId = increment.id;
        incrementDetailsEditField = null;
        renderVersionIncrementDetails(increment);
        $('#versionIncrementDetailsModal').removeClass('hidden').addClass('flex').attr('aria-hidden', 'false');
    }

    function closeVersionIncrementDetailsModal() {
        currentVersionIncrementDetailsId = null;
        incrementDetailsEditField = null;
        closeVersionIncrementDetailEditModal();
        $('#versionIncrementDetailsNameEdit').addClass('hidden').empty();
        $('#versionIncrementDetailsModal').removeClass('flex').addClass('hidden').attr('aria-hidden', 'true');
    }

    function setIncrementDetailsEditField(field) {
        const increment = incrementById(currentVersionIncrementDetailsId);
        if (!increment || !increment.can_manage) return;
        incrementDetailsEditField = field;
        const titleByField = {
            name: 'Edit name',
            prerelease: 'Edit Pre-release label',
            build: 'Edit build'
        };
        const contentByField = {
            name: incrementNameEditHtml(increment),
            prerelease: incrementPrereleaseEditHtml(increment),
            build: incrementBuildEditHtml(increment)
        };
        if (!contentByField[field]) return;
        $('#versionIncrementDetailEditTitle').text(titleByField[field] || 'Edit increment');
        $('#versionIncrementDetailEditContent').html(contentByField[field]);
        $('#versionIncrementDetailEditMessage').addClass('hidden').text('');
        $('#saveIncrementDetailEdit').data('field', field).prop('disabled', false).removeClass('opacity-60');
        $('#versionIncrementDetailEditModal').removeClass('hidden').addClass('flex').attr('aria-hidden', 'false');
        window.setTimeout(function() {
            if (field === 'name') {
                $('#detailIncrementNameInput').trigger('focus').trigger('select');
            } else if (field === 'prerelease') {
                applyIncrementDetailsPrereleaseEditorVisibility();
            } else if (field === 'build') {
                applyIncrementDetailsBuildEditorVisibility();
                $('#detailBuildNumber').trigger('focus').trigger('select');
            }
        }, 0);
    }

    function closeVersionIncrementDetailEditModal() {
        incrementDetailsEditField = null;
        $('#versionIncrementDetailEditModal').removeClass('flex').addClass('hidden').attr('aria-hidden', 'true');
        $('#versionIncrementDetailEditContent').empty();
        $('#versionIncrementDetailEditMessage').addClass('hidden').text('');
        $('#saveIncrementDetailEdit').removeData('field').prop('disabled', false).removeClass('opacity-60');
    }

    function showIncrementDetailEditMessage(message) {
        $('#versionIncrementDetailEditMessage').text(message).removeClass('hidden');
    }

    function renderIncrementDetailsPrereleaseDropdown() {
        const selectedValue = $('#detailPrereleasePreset').val() || 'alpha';
        $('#detailPrereleaseList').html(versionDropdownOptionsHtml(prereleasePresetOptions, selectedValue));
        $('#detailPrereleaseDropdownSelected').text(prereleasePresetLabel(selectedValue));
    }

    function applyIncrementDetailsPrereleaseEditorVisibility() {
        const enabled = $('#detailPrereleaseEnabled').is(':checked');
        const selectedValue = $('#detailPrereleasePreset').val() || 'alpha';
        const isCustom = selectedValue === 'custom';
        $('#detailPrereleaseDropdownButton')
            .prop('disabled', !enabled)
            .attr('aria-disabled', enabled ? 'false' : 'true');
        $('#detailPrereleaseCustom')
            .toggleClass('hidden', !isCustom)
            .prop('disabled', !enabled || !isCustom);
        $('#detailPrereleaseCustomWrap').toggleClass('hidden', !isCustom);
        $('#detailPrereleasePatternToggle .detail-prerelease-pattern-button')
            .prop('disabled', !enabled)
            .toggleClass('opacity-50 cursor-not-allowed', !enabled);
        if (!enabled) {
            $('#detailPrereleaseDropdownPanel').addClass('hidden');
            $('#detailPrereleaseDropdownButton').attr('aria-expanded', 'false');
        }
        renderIncrementDetailsPrereleaseDropdown();
    }

    function selectedIncrementDetailsPrereleaseValue() {
        if (!$('#detailPrereleaseEnabled').is(':checked')) return '';
        const preset = $('#detailPrereleasePreset').val() || 'alpha';
        if (preset === 'custom') return ($('#detailPrereleaseCustom').val() || '').trim();
        return preset;
    }

    function setIncrementDetailsPrereleasePattern(pattern) {
        const normalizedPattern = normalizePrereleasePattern(pattern);
        $('#detailPrereleasePattern').val(normalizedPattern);
        $('#detailPrereleasePatternToggle .detail-prerelease-pattern-button').each(function() {
            const isActive = $(this).data('value') === normalizedPattern;
            $(this)
                .toggleClass('is-active', isActive)
                .attr('aria-pressed', isActive ? 'true' : 'false');
        });
    }

    function renderIncrementDetailsBuildPatternDropdown() {
        const selectedValue = normalizeBuildPattern($('#detailBuildPattern').val() || 'standard');
        $('#detailBuildPatternList').html(versionDropdownOptionsHtml(buildPatternOptions, selectedValue));
        $('#detailBuildPatternDropdownSelected').text(buildPatternLabel(selectedValue));
        $('#detailBuildPatternPreview').text(formatBuildPreviewValue(selectedIncrementDetailsBuildNumber() + 1, selectedValue));
    }

    function selectedIncrementDetailsBuildNumber() {
        const buildNumber = Number.parseInt($('#detailBuildNumber').val(), 10);
        return Number.isFinite(buildNumber) && buildNumber >= 0 ? buildNumber : 0;
    }

    function applyIncrementDetailsBuildEditorVisibility() {
        const enabled = $('#detailBuildEnabled').is(':checked');
        $('#detailBuildNumber').prop('disabled', !enabled);
        $('#detailBuildPatternDropdownButton')
            .prop('disabled', !enabled)
            .attr('aria-disabled', enabled ? 'false' : 'true');
        if (!enabled) {
            $('#detailBuildPatternDropdownPanel').addClass('hidden');
            $('#detailBuildPatternDropdownButton').attr('aria-expanded', 'false');
        }
        renderIncrementDetailsBuildPatternDropdown();
    }

    function saveIncrementDetailEdit(field) {
        const increment = incrementById(currentVersionIncrementDetailsId);
        if (!increment || !increment.can_manage) return;
        let payload = {};
        if (field === 'name') {
            const name = ($('#detailIncrementNameInput').val() || '').trim();
            if (!name) {
                showIncrementDetailEditMessage('Increment name is required.');
                return;
            }
            payload.name = name;
        } else if (field === 'prerelease') {
            const enabled = $('#detailPrereleaseEnabled').is(':checked');
            const prereleaseIdentifier = selectedIncrementDetailsPrereleaseValue();
            if (enabled && !/^[A-Za-z][A-Za-z0-9]*$/.test(prereleaseIdentifier)) {
                showIncrementDetailEditMessage('Enter a valid pre-release label.');
                return;
            }
            payload = {
                enable_prerelease: enabled,
                prerelease_identifier: prereleaseIdentifier,
                prerelease_pattern: normalizePrereleasePattern($('#detailPrereleasePattern').val() || 'hyphen')
            };
        } else if (field === 'build') {
            const enabled = $('#detailBuildEnabled').is(':checked');
            const rawBuildNumber = ($('#detailBuildNumber').val() || '').trim();
            const buildNumber = Number.parseInt(rawBuildNumber, 10);
            if (enabled && (!rawBuildNumber || !Number.isFinite(buildNumber) || buildNumber < 0)) {
                showIncrementDetailEditMessage('Build number must be zero or greater.');
                return;
            }
            payload = {
                enable_build: enabled,
                build_number: enabled ? buildNumber : null,
                build_pattern: normalizeBuildPattern($('#detailBuildPattern').val() || 'standard')
            };
        } else {
            return;
        }

        const saveButton = $('#saveIncrementDetailEdit');
        saveButton.prop('disabled', true).addClass('opacity-60');
        $('#versionIncrementDetailEditMessage').addClass('hidden').text('');
        $.ajax({
            url: `/api/app/${currentAppId}/increments/${increment.id}`,
            type: 'PATCH',
            contentType: 'application/json',
            data: JSON.stringify(payload),
            success: function(response) {
                closeVersionIncrementDetailEditModal();
                if (response.increment) replaceIncrement(response.increment);
            },
            error: function(xhr) {
                const error = xhr.responseJSON ? xhr.responseJSON.error : 'Error updating increment.';
                showIncrementDetailEditMessage(error);
            },
            complete: function() {
                saveButton.prop('disabled', false).removeClass('opacity-60');
            }
        });
    }

    function setIncrementPart(part) {
        const normalizedPart = ['major', 'minor', 'patch'].includes(part) ? part : 'major';
        incrementDraft.versionPart = normalizedPart;
        $('#incrementVersionPart').val(normalizedPart);
        $('.increment-part-button').each(function() {
            const isActive = $(this).data('increment-part') === normalizedPart;
            $(this)
                .toggleClass('is-active', isActive)
                .toggleClass('bg-yellow-300 text-yellow-900 shadow-sm', isActive)
                .toggleClass('bg-transparent text-gray-600 hover:bg-yellow-100 hover:text-yellow-700', !isActive)
                .attr('aria-pressed', isActive ? 'true' : 'false');
        });
        updateVersionIncrementPreview();
    }

    function setIncrementSwitchVisual(row, enabled) {
        row
            .toggleClass('is-active', enabled)
            .attr('aria-pressed', enabled ? 'true' : 'false');
        row.find('.increment-switch-control')
            .toggleClass('bg-yellow-100 border-yellow-300', enabled)
            .toggleClass('bg-gray-100 border-gray-300', !enabled);
        row.find('.increment-switch-track')
            .toggleClass('bg-yellow-400', enabled)
            .toggleClass('bg-gray-300', !enabled);
        row.find('.increment-switch-knob')
            .toggleClass('ring-yellow-200', enabled)
            .toggleClass('ring-gray-300', !enabled)
            .css('transform', enabled ? 'translateX(1.5rem)' : 'translateX(0.25rem)');
        row.find('.increment-switch-icon')
            .toggleClass('text-yellow-500', enabled)
            .toggleClass('text-gray-400', !enabled);
        row.find('.increment-switch-check')
            .toggleClass('hidden', !enabled);
        row.find('.increment-switch-x')
            .toggleClass('hidden', enabled);
    }

    function setIncrementOptionSwitch(kind, enabled) {
        const isPrerelease = kind === 'prerelease';
        const checkbox = isPrerelease ? $('#incrementPrereleaseEnabled') : $('#incrementBuildEnabled');
        const field = isPrerelease ? $('#incrementPrereleaseIdentifier') : $('#incrementBuildNumber');
        const switchButton = isPrerelease ? $('#incrementPrereleaseSwitch') : $('#incrementBuildSwitch');
        checkbox.prop('checked', enabled);
        if (!isPrerelease && enabled) {
            field.val(incrementDefaultBuildNumber());
        }
        field.prop('disabled', !enabled);
        setIncrementSwitchVisual(switchButton, enabled);
        updateVersionIncrementPreview();
    }

    function incrementDefaultBuildNumber() {
        const parts = parseVersionParts(versionOptions.currentVersion);
        const releaseCount = Number.parseInt(versionOptions.releaseCount, 10);
        const releaseCountBuild = Number.isFinite(releaseCount) && releaseCount >= 0 ? releaseCount : 0;
        if (Number.isFinite(parts.build) && parts.build >= 0) {
            return Math.max(parts.build, releaseCountBuild);
        }
        return releaseCountBuild;
    }

    function updateVersionIncrementPreview() {
        const parts = parseVersionParts(versionOptions.currentVersion);
        const selectedPart = incrementDraft.versionPart || 'major';
        if (selectedPart === 'major') {
            parts.major += 1;
            parts.minor = 0;
            parts.patch = 0;
        } else if (selectedPart === 'minor') {
            parts.minor += 1;
            parts.patch = 0;
        } else {
            parts.patch += 1;
        }
        const changedIndexByPart = {
            major: 0,
            minor: 1,
            patch: 2
        };
        const changedIndex = changedIndexByPart[selectedPart];
        let nextVersionHtml = [parts.major, parts.minor, parts.patch].map(function(part, index) {
            const value = escapeHtml(String(part));
            return index === changedIndex ? `<span class="next-version-changed-part">${value}</span>` : value;
        }).join('.');
        const buildEnabled = $('#incrementBuildEnabled').is(':checked');
        const buildNumber = Number.parseInt($('#incrementBuildNumber').val(), 10);
        const normalizedBuild = Number.isFinite(buildNumber) && buildNumber >= 0 ? buildNumber : 0;
        if (buildEnabled) {
            nextVersionHtml += `.<span class="next-version-changed-part">${escapeHtml(String(normalizedBuild + 1))}</span>`;
        }
        const prereleaseEnabled = $('#incrementPrereleaseEnabled').is(':checked');
        const prereleaseIdentifier = ($('#incrementPrereleaseIdentifier').val() || '').trim();
        if (prereleaseEnabled && prereleaseIdentifier) {
            nextVersionHtml += `-${escapeHtml(prereleaseIdentifier)}`;
        }
        $('#incrementCurrentPreview').text(versionOptions.currentVersion || 'N/A');
        $('#incrementNextPreview').html(nextVersionHtml);
    }

    function resetVersionIncrementModal() {
        $('#versionIncrementModalMessage').addClass('hidden').text('');
        $('#incrementNameInput').val('');
        $('#incrementPrereleaseIdentifier').val(versionOptions.prereleaseIdentifier || 'alpha');
        $('#incrementBuildNumber').val(incrementDefaultBuildNumber());
        setIncrementPart('major');
        setIncrementOptionSwitch('prerelease', false);
        setIncrementOptionSwitch('build', false);
        updateVersionIncrementPreview();
    }

    function versionIncrementFocusableElements() {
        const panel = document.querySelector('#versionIncrementModal .version-increment-panel');
        if (!panel) return [];
        return Array.from(panel.querySelectorAll([
            'a[href]',
            'button:not([disabled])',
            'input:not([disabled]):not([type="hidden"])',
            'select:not([disabled])',
            'textarea:not([disabled])',
            '[tabindex]:not([tabindex="-1"])'
        ].join(','))).filter(function(element) {
            return Boolean(element.offsetWidth || element.offsetHeight || element.getClientRects().length);
        });
    }

    function trapVersionIncrementFocus(event) {
        if (event.key !== 'Tab' || $('#versionIncrementModal').hasClass('hidden')) return;
        const focusable = versionIncrementFocusableElements();
        if (!focusable.length) return;
        const first = focusable[0];
        const last = focusable[focusable.length - 1];
        if (event.shiftKey && document.activeElement === first) {
            event.preventDefault();
            last.focus();
        } else if (!event.shiftKey && document.activeElement === last) {
            event.preventDefault();
            first.focus();
        }
    }

    function openVersionIncrementModal() {
        if (!canEditApplication) return;
        versionIncrementPreviousFocus = document.activeElement;
        resetVersionIncrementModal();
        $('#versionIncrementModal').removeClass('hidden').addClass('flex').attr('aria-hidden', 'false');
        window.setTimeout(function() {
            $('#incrementNameInput').trigger('focus');
        }, 0);
    }

    function closeVersionIncrementModal() {
        $('#versionIncrementModal').removeClass('flex').addClass('hidden').attr('aria-hidden', 'true');
        if (versionIncrementPreviousFocus && document.contains(versionIncrementPreviousFocus)) {
            versionIncrementPreviousFocus.focus();
        }
        versionIncrementPreviousFocus = null;
    }

    function incrementById(incrementId) {
        return versionIncrements.find(function(increment) {
            return Number(increment.id) === Number(incrementId);
        });
    }

    function replaceIncrement(updatedIncrement) {
        versionIncrements = versionIncrements.map(function(increment) {
            return Number(increment.id) === Number(updatedIncrement.id) ? updatedIncrement : increment;
        });
        renderVersionIncrementCards();
        if (!$('#versionIncrementDetailsModal').hasClass('hidden') && Number(currentVersionIncrementDetailsId) === Number(updatedIncrement.id)) {
            renderVersionIncrementDetails(updatedIncrement);
        }
    }

    function createVersionIncrement(event) {
        event.preventDefault();
        const name = ($('#incrementNameInput').val() || '').trim();
        const prereleaseEnabled = $('#incrementPrereleaseEnabled').is(':checked');
        const buildEnabled = $('#incrementBuildEnabled').is(':checked');
        const prereleaseIdentifier = ($('#incrementPrereleaseIdentifier').val() || '').trim();
        const buildNumber = Number.parseInt($('#incrementBuildNumber').val(), 10);
        if (!name) {
            $('#versionIncrementModalMessage').text('Increment name is required.').removeClass('hidden');
            return;
        }
        if (prereleaseEnabled && !/^[A-Za-z][A-Za-z0-9]*$/.test(prereleaseIdentifier)) {
            $('#versionIncrementModalMessage').text('Enter a valid pre-release label.').removeClass('hidden');
            return;
        }
        if (buildEnabled && (!Number.isFinite(buildNumber) || buildNumber < 0)) {
            $('#versionIncrementModalMessage').text('Build number must be zero or greater.').removeClass('hidden');
            return;
        }
        $('#saveVersionIncrement').prop('disabled', true).addClass('opacity-60');
        $.ajax({
            url: `/api/app/${currentAppId}/increments`,
            type: 'POST',
            contentType: 'application/json',
            data: JSON.stringify({
                name,
                version_part: incrementDraft.versionPart || 'major',
                enable_prerelease: prereleaseEnabled,
                prerelease_identifier: prereleaseIdentifier,
                enable_build: buildEnabled,
                build_number: buildEnabled ? buildNumber : null
            }),
            success: function(response) {
                if (response.increment) {
                    versionIncrements.push(response.increment);
                    renderVersionIncrementCards();
                }
                closeVersionIncrementModal();
            },
            error: function(xhr) {
                const error = xhr.responseJSON ? xhr.responseJSON.error : 'Error creating increment.';
                $('#versionIncrementModalMessage').text(error).removeClass('hidden');
            },
            complete: function() {
                $('#saveVersionIncrement').prop('disabled', false).removeClass('opacity-60');
            }
        });
    }

    function copyIncrementKey(incrementId, button) {
        const increment = incrementById(incrementId);
        if (!increment || !increment.api_key) {
            showAppAlert({ title: 'API key unavailable', text: 'Only the user who generated this key can copy it.', icon: 'warning' });
            return;
        }
        copyTextToClipboard(increment.api_key).then(function() {
            showIncrementKeyCopied(button);
        }).catch(function() {
            showAppAlert({ title: 'Copy failed', text: 'Could not copy the API key.', icon: 'error' });
        });
    }

    function copyIncrementScript(incrementId, button) {
        const increment = incrementById(incrementId);
        if (!increment || !increment.api_key) {
            showAppAlert({ title: 'Script unavailable', text: 'Only the user who generated this key can copy the release script.', icon: 'warning' });
            return;
        }
        copyTextToClipboard(releaseScriptForIncrement(increment, true)).then(function() {
            showIncrementScriptCopied(button);
        }).catch(function() {
            showAppAlert({ title: 'Copy failed', text: 'Could not copy the release script.', icon: 'error' });
        });
    }

    function setVersionIncrementEnabled(incrementId, enabled, button) {
        const increment = incrementById(incrementId);
        if (!increment || !increment.can_manage) return;
        if (button && button.length) {
            button.prop('disabled', true).addClass('opacity-80');
        }
        $.ajax({
            url: `/api/app/${currentAppId}/increments/${incrementId}`,
            type: 'PATCH',
            contentType: 'application/json',
            data: JSON.stringify({ is_enabled: Boolean(enabled) }),
            success: function(response) {
                if (response.increment) replaceIncrement(response.increment);
            },
            error: function(xhr) {
                const error = xhr.responseJSON ? xhr.responseJSON.error : 'Error updating increment.';
                showAppAlert({ title: 'Error', text: error, icon: 'error' });
                renderVersionIncrementCards();
            }
        });
    }

    function regenerateVersionIncrement(incrementId) {
        const increment = incrementById(incrementId);
        if (!increment || !increment.can_manage) return;
        confirmAppAction({
            title: 'Generate API key?',
            text: 'Existing scripts using this increment will need the new key.',
            confirmButtonText: 'Generate key',
            danger: true
        }).then(function(confirmed) {
            if (!confirmed) return;
            $.ajax({
                url: `/api/app/${currentAppId}/increments/${incrementId}/regenerate`,
                type: 'POST',
                success: function(response) {
                    if (response.increment) replaceIncrement(response.increment);
                },
                error: function(xhr) {
                    const error = xhr.responseJSON ? xhr.responseJSON.error : 'Error regenerating API key.';
                    showAppAlert({ title: 'Error', text: error, icon: 'error' });
                }
            });
        });
    }

    function deleteVersionIncrement(incrementId) {
        const increment = incrementById(incrementId);
        if (!increment || !increment.can_manage) return;
        confirmAppAction({
            title: 'Remove increment?',
            text: 'Release scripts using this API key will stop working.',
            confirmButtonText: 'Remove',
            danger: true
        }).then(function(confirmed) {
            if (!confirmed) return;
            $.ajax({
                url: `/api/app/${currentAppId}/increments/${incrementId}`,
                type: 'DELETE',
                success: function() {
                    versionIncrements = versionIncrements.filter(function(item) {
                        return Number(item.id) !== Number(incrementId);
                    });
                    renderVersionIncrementCards();
                    if (Number(currentVersionIncrementDetailsId) === Number(incrementId)) {
                        closeVersionIncrementDetailsModal();
                    }
                },
                error: function(xhr) {
                    const error = xhr.responseJSON ? xhr.responseJSON.error : 'Error removing increment.';
                    showAppAlert({ title: 'Error', text: error, icon: 'error' });
                }
            });
        });
    }

    function saveVersionOptions() {
        if (!canEditApplication) return;
        const prereleaseEnabled = $('#versionPrereleaseEnabled').is(':checked');
        const buildEnabled = $('#versionBuildEnabled').is(':checked');
        const prereleaseIdentifier = currentPrereleaseInputValue();
        if (prereleaseEnabled && !/^[A-Za-z][A-Za-z0-9]*$/.test(prereleaseIdentifier)) {
            showAppAlert({
                title: 'Pre-release label required',
                text: 'Enter a pre-release label that starts with a letter and contains only letters and numbers.',
                icon: 'warning'
            });
            return;
        }
        const buildNumber = selectedBuildNumber();
        if (buildEnabled && String($('#versionBuildNumber').val()).trim() !== String(buildNumber)) {
            showAppAlert({
                title: 'Build number required',
                text: 'Enter a build number that is zero or greater.',
                icon: 'warning'
            });
            return;
        }
        $('#versionOptionsMessage').addClass('hidden').text('');
        $.ajax({
            url: `/app/${currentAppId}/versioning`,
            type: 'PUT',
            contentType: 'application/json',
            data: JSON.stringify({
                enable_prerelease: prereleaseEnabled,
                enable_build: buildEnabled,
                prerelease_identifier: prereleaseIdentifier,
                build_number: buildNumber
            }),
            success: function(response) {
                versionOptions.usesPrerelease = Boolean(response.latest_uses_prerelease);
                versionOptions.usesBuild = Boolean(response.latest_uses_build);
                versionOptions.prereleaseIdentifier = response.latest_prerelease_identifier || '';
                versionOptions.buildNumber = response.latest_build_number || 0;
                currentApplicationInfo.versioningType = response.latest_version_type_label || currentApplicationInfo.versioningType;
                currentApplicationInfo.prereleaseIdentifier = versionOptions.prereleaseIdentifier || 'N/A';
                if (response.latest_version && response.latest_version.number) {
                    versionOptions.currentVersion = response.latest_version.number;
                    currentApplicationInfo.latestVersion = response.latest_version.number;
                }
                $('#versionOptionsMessage').text(response.message || 'Version options saved.').removeClass('hidden');
                renderVersionScript();
                sessionStorage.setItem(activeTabStorageKey, 'versions');
                window.loadPage('application_details', currentAppId);
            },
            error: function(xhr) {
                const error = xhr.responseJSON ? xhr.responseJSON.error : 'Error saving version options.';
                showAppAlert({ title: 'Error', text: error, icon: 'error' });
            }
        });
    }

    // Variables for version history
    let versionsData = [];
    let currentPage = 1;
    const versionsPager = VM.pager('#paginationControls', {
        id: 'version-history',
        sizes: [5, 10, 25, 50],
        onChange: function(page) { currentPage = page; displayVersions(page); updatePaginationControls(); }
    });

    function loadVersionHistory(onSuccess, onError) {
        $.ajax({
            url: `/app/${currentAppId}/versions`,
            type: 'GET',
            success: function(data) {
                versionsData = Array.isArray(data) ? data : [];
                onSuccess(versionsData);
            },
            error: onError || function() {
                showAppAlert({ title: 'Error', text: 'Error loading version history.', icon: 'error' });
            }
        });
    }

    function verificationHtml(version) {
        const info = version.verification;
        if (!info) return '';
        let text = info.label;
        let title = info.label;
        if (info.status === 'verified') {
            text = 'Verified in ' + (info.verified_in || 'a deployment');
            title = 'A deployment that passed its health check reported this release' + (info.verified_at_display ? ' on ' + info.verified_at_display : '') + '.' +
                (info.commit_verified ? ' Its commit matches too.' : info.commit ? ' It reported no commit, so only the version was compared.' : '');
            if (info.commit_verified) text += ' · commit matches';
        } else if (info.status === 'overdue') {
            text = 'Not deployed after ' + info.age_label;
            title = 'No deployment has reported this release. The build may have failed to deploy.';
        } else if (info.status === 'failing') {
            title = 'Reported by ' + (info.seen_in || []).join(', ') + ', but the health check never passed with it.';
        } else if (info.status === 'mismatch') {
            title = 'Released from commit ' + (info.commit || '').slice(0, 8) + ', but ' + (info.other_commits || []).map(function(other) { return other.where + ' runs ' + other.commit.slice(0, 8); }).join(', ') + '.';
        } else if (info.status === 'skipped') {
            title = 'No deployment ever reported this release; a newer one was deployed instead.';
        } else if (info.status === 'pending') {
            title = 'Released ' + info.age_label + ' ago. Waiting for a deployment to report it.';
        } else if (info.status === 'untracked') {
            title = 'Replaced before Vermicelli started checking the deployments.';
        } else if (info.status === 'unmonitored') {
            title = 'Add a deployment with a base URL to verify releases.';
        } else if (info.status === 'withdrawn') {
            title = 'Withdrawn' + (version.withdrawn_by ? ' by ' + version.withdrawn_by : '') + (version.withdrawn_at ? ' on ' + version.withdrawn_at : '') +
                (version.withdrawn_reason ? ': ' + version.withdrawn_reason : '') + '. It will not be deployed; its number is not reused.';
        }
        return `<span class="vm-verify is-${escapeAttribute(info.status)}" title="${escapeAttribute(title)}"><i aria-hidden="true"></i>${escapeHtml(text)}</span>`;
    }

    function versionMetadataHtml(version) {
        const chips = [
            version.version_type_short_label || version.version_type_label || 'SemVer'
        ];
        if (version.prerelease_identifier) {
            chips.push(`Pre-release label ${version.prerelease_identifier}`);
        }
        return chips.map(function(chip) {
            return `<span class="details-chip">${escapeHtml(chip)}</span>`;
        }).join('');
    }

    // Event handler for opening version history modal
    $('#openVersionHistory').on('click', function(e) {
        e.preventDefault();

        loadVersionHistory(
            function(data) {
                if (data.length > 0) {
                    currentPage = 1;
                    displayVersions(currentPage);
                    $('#paginationControls').removeClass('hidden');
                    updatePaginationControls();
                    openVersionModal();
                } else {
                    $('#versionContent').html('No versions available.');
                    $('#paginationControls').addClass('hidden');
                    openVersionModal();
                }
            },
            function() {
                $('#versionContent').html('Error loading version history.');
                $('#paginationControls').addClass('hidden');
                openVersionModal();
            }
        );
    });

    $('#printVersionHistory').on('click', function(e) {
        e.preventDefault();
        loadVersionHistory(function(data) {
            printVersionHistory(data);
        });
    });

    $('[data-copy-commit]').on('click', function() {
        copyTextToClipboard(this.dataset.copyCommit).then(function() { VM.toast({ title: 'Commit SHA copied', type: 'success', timeout: 2000 }); });
    });

    function commitHtml(version) {
        if (!version.commit_short) return '';
        const label = `<span class="vm-commit-icon" aria-hidden="true">⎇</span>${escapeHtml(version.commit_short)}`;
        return version.commit_url
            ? ` · <a class="vm-commit" href="${escapeAttribute(version.commit_url)}" target="_blank" rel="noopener noreferrer" title="Commit ${escapeAttribute(version.commit_sha || '')}">${label}</a>`
            : ` · <code class="vm-commit" title="Commit ${escapeAttribute(version.commit_sha || '')}">${label}</code>`;
    }

    // Withdraw a release that will not ship (deploy failed, broken build, a bump by mistake), or undo that.
    function withdrawButtonHtml(version) {
        if (!canEditApplication) return '';
        return version.withdrawn
            ? `<button type="button" class="vm-btn vm-btn-ghost vm-btn-sm" data-version-restore="${escapeAttribute(version.number)}">Undo withdrawal</button>`
            : `<button type="button" class="vm-btn vm-btn-ghost vm-btn-sm" data-version-withdraw="${escapeAttribute(version.number)}" title="This release will not ship">Mark as withdrawn</button>`;
    }

    function afterReleaseChange(message) {
        VM.toast({ type: 'success', title: message });
        loadVersionHistory(function() { displayVersions(currentPage); updatePaginationControls(); });
        refreshLatestVerification(true);
    }

    $(document).off('click.vmWithdraw').on('click.vmWithdraw', '[data-version-withdraw]', function() {
        const number = this.getAttribute('data-version-withdraw');
        VM.dialog({
            title: 'Mark ' + number + ' as withdrawn?',
            text: 'For a release that will not ship. This changes the release history in Vermicelli only: tags, images and servers stay as they are. ' + number + ' is no longer expected anywhere, and deployments are compared with the release before it. Its number is never reused: the next increment comes after it.',
            input: 'text', inputLabel: 'Reason (optional)', inputPlaceholder: 'Deploy failed, broken build, bumped by mistake…',
            confirmButtonText: 'Mark as withdrawn', showCancelButton: true, danger: true
        }).then(function(result) {
            if (!result.isConfirmed) return;
            VM.jsonRequest('POST', '/api/application/' + currentAppId + '/versions/withdraw', { version: number, reason: result.value || '' })
                .then(function(data) { afterReleaseChange(data.message); })
                .catch(function(error) { VM.toast({ type: 'error', title: 'Could not withdraw', text: error.message }); });
        });
    });

    $(document).off('click.vmRestore').on('click.vmRestore', '[data-version-restore]', function() {
        const number = this.getAttribute('data-version-restore');
        VM.jsonRequest('POST', '/api/application/' + currentAppId + '/versions/restore', { version: number })
            .then(function(data) { afterReleaseChange(data.message); })
            .catch(function(error) { VM.toast({ type: 'error', title: 'Could not undo the withdrawal', text: error.message }); });
    });

    // Function to display versions on the current page
    function displayVersions(page) {
        let startIndex = (page - 1) * versionsPager.size;
        let endIndex = startIndex + versionsPager.size;
        let versionsToShow = versionsData.slice(startIndex, endIndex);

        let versionList = '';
        versionsToShow.forEach(function(version) {
                versionList += `
                    <div class="bg-gray-50 border border-gray-200 rounded p-4">
                        <div class="flex flex-wrap items-start justify-between gap-3">
                            <div>
                                <h4 class="font-bold text-gray-800">Version ${escapeHtml(version.number || 'N/A')}</h4>
                                <p class="date-time-text text-sm text-gray-600">Released on: ${escapeHtml(version.change_date || 'N/A')}${commitHtml(version)}</p>
                            </div>
                            <div class="flex flex-wrap items-center gap-2">${verificationHtml(version)}${versionMetadataHtml(version)}${withdrawButtonHtml(version)}</div>
                        </div>
                        <p class="mt-3 text-sm text-gray-600">${escapeHtml(version.notes || 'No release notes available.')}</p>
                    </div>`;
            });

        $('#versionContent').html(versionList);
    }

    function updatePaginationControls() {
        versionsPager.update({ page: currentPage, total: versionsData.length });
        currentPage = versionsPager.page;
    }

    // Function to open the version history modal
    function openVersionModal() {
        $('#versionModal').removeClass('hidden').addClass('flex');
    }

    // Function to close the version history modal
    function closeVersionModal() {
        $('#versionModal').removeClass('flex').addClass('hidden');
    }

    function printSectionRows(rows) {
        return rows.map(function(row) {
            return `
                <tr>
                    <th>${escapeHtml(row.label)}</th>
                    <td>${row.html ? row.value : escapeHtml(row.value || 'N/A')}</td>
                </tr>
            `;
        }).join('');
    }

    function versionPrintRows(versions) {
        if (!versions.length) {
            return `<tr><td colspan="5">${VM.emptyHtml('', 'No versions yet. CI records one with each release, or add the first one by hand.', { inline: true })}</td></tr>`;
        }
        return versions.map(function(version) {
            return `
                <tr>
                    <td>${escapeHtml(version.number || 'N/A')}</td>
                    <td>${escapeHtml(version.version_type_label || 'Semantic Versioning (Major.Minor.Patch)')}</td>
                    <td>${escapeHtml(version.prerelease_identifier || 'N/A')}</td>
                    <td>${escapeHtml(version.change_date || 'N/A')}</td>
                    <td>${escapeHtml(version.notes || 'No release notes available.')}</td>
                </tr>
            `;
        }).join('');
    }

    function repositoryPrintRows(branches) {
        if (!branches.length) {
            return `<tr><td colspan="4">${VM.emptyHtml('', 'No branch data yet. Add the repository link and refresh.', { inline: true })}</td></tr>`;
        }
        return branches.map(function(branch) {
            const branchLabel = branch.branch_url
                ? `<a href="${escapeAttribute(branch.branch_url)}">${escapeHtml(branch.branch_name || 'N/A')}</a>`
                : escapeHtml(branch.branch_name || 'N/A');
            return `
                <tr>
                    <td>${branchLabel}</td>
                    <td>${escapeHtml(branch.short_commit_sha || 'N/A')}</td>
                    <td>${escapeHtml(branch.last_commit_display || 'N/A')}</td>
                    <td>${escapeHtml(branch.commit_note || 'N/A')}</td>
                </tr>
            `;
        }).join('');
    }

    function deploymentPrintRows(deployments) {
        if (!deployments.length) {
            return `<tr><td colspan="6">${VM.emptyHtml('', 'No deployments yet. Add one so Vermicelli can check its version and health.', { inline: true })}</td></tr>`;
        }
        return deployments.map(function(deployment) {
            return `
                <tr>
                    <td>${escapeHtml(deployment.name || 'N/A')}</td>
                    <td>${escapeHtml(deployment.deployment_type_label || 'N/A')}</td>
                    <td><a href="${escapeAttribute(deployment.base_url || '')}">${escapeHtml(deployment.base_url || 'N/A')}</a></td>
                    <td>${escapeHtml(deployment.health_status_label || 'Unknown')}</td>
                    <td>${escapeHtml(deployment.version_status_code ? `HTTP ${deployment.version_status_code}` : 'Not checked')}</td>
                    <td>${escapeHtml(deployment.health_status_code ? `HTTP ${deployment.health_status_code}` : 'Not checked')}</td>
                </tr>
            `;
        }).join('');
    }

    function printVersionHistory(versions) {
        const labels = currentApplicationInfo.labels.length
            ? currentApplicationInfo.labels.join(', ')
            : 'No labels assigned';
        const repositoryHtml = currentApplicationLink
            ? `<a href="${escapeAttribute(currentApplicationLink)}">${escapeHtml(currentApplicationLink)}</a>`
            : 'N/A';
        const reportHtml = `
            <!doctype html>
            <html>
            <head>
                <meta charset="utf-8">
                <title>${escapeHtml(currentApplicationInfo.name)} Release history</title>
                <link rel="preconnect" href="https://fonts.googleapis.com">
                <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
                <link href="https://fonts.googleapis.com/css2?family=Outfit:wght@100..900&display=swap" rel="stylesheet">
                <style>
                    body { color: var(--ink); font-family: "Outfit", sans-serif; margin: 32px; }
                    button, input, optgroup, select, textarea { font-family: "Outfit", sans-serif; }
                    h1 { font-size: 26px; margin: 0 0 6px; }
                    h2 { border-bottom: 1px solid var(--line-strong); font-size: 18px; margin: 28px 0 10px; padding-bottom: 6px; }
                    p { margin: 4px 0; }
                    table { border-collapse: collapse; margin-top: 10px; width: 100%; }
                    th, td { border: 1px solid var(--line-strong); padding: 8px; text-align: left; vertical-align: top; }
                    th { background: var(--surface-muted); font-weight: 700; }
                    .meta th { width: 32%; }
                    .notes { white-space: pre-wrap; }
                    a { color: var(--brand-ink); }
                    @media print { body { margin: 18mm; } }
                </style>
            </head>
            <body>
                <h1>${escapeHtml(currentApplicationInfo.name)} Release history</h1>
                <p>Printed on ${escapeHtml(new Date().toLocaleString(document.documentElement.lang || undefined))}</p>

                <h2>Application</h2>
                <table class="meta">
                    <tbody>
                        ${printSectionRows([
                            { label: 'Application ID', value: String(currentApplicationInfo.id) },
                            { label: 'Access', value: currentApplicationInfo.access },
                            { label: 'Project', value: currentApplicationInfo.project },
                            { label: 'Repository', value: repositoryHtml, html: true },
                            { label: 'Labels', value: labels },
                            { label: 'Created', value: currentApplicationInfo.created },
                            { label: 'Updated', value: currentApplicationInfo.updated },
                            { label: 'Versioning type', value: currentApplicationInfo.versioningType },
                            { label: 'Pre-release label', value: currentApplicationInfo.prereleaseIdentifier },
                            { label: 'Latest release', value: currentApplicationInfo.latestVersion },
                            { label: 'Latest release date', value: currentApplicationInfo.latestReleaseDate },
                            { label: 'Latest release notes', value: currentApplicationInfo.latestReleaseNotes }
                        ])}
                    </tbody>
                </table>

                <h2>Releases</h2>
                <table>
                    <thead>
                        <tr>
                            <th>Version</th>
                            <th>Versioning type</th>
                            <th>Pre-release label</th>
                            <th>Date</th>
                            <th>Release notes</th>
                        </tr>
                    </thead>
                    <tbody>${versionPrintRows(versions)}</tbody>
                </table>

                <h2>Repository branches</h2>
                <table>
                    <thead>
                        <tr>
                            <th>Branch</th>
                            <th>Commit SHA</th>
                            <th>Last commit</th>
                            <th>Commit note</th>
                        </tr>
                    </thead>
                    <tbody>${repositoryPrintRows(currentRepositoryBranches)}</tbody>
                </table>

                <h2>Deployments</h2>
                <table>
                    <thead>
                        <tr>
                            <th>Name</th>
                            <th>Type</th>
                            <th>URL</th>
                            <th>Status</th>
                            <th>Version check</th>
                            <th>Health check</th>
                        </tr>
                    </thead>
                    <tbody>${deploymentPrintRows(currentDeployments)}</tbody>
                </table>
            </body>
            </html>
        `;
        const printWindow = window.open('', '_blank');
        if (!printWindow) {
            showAppAlert({ title: 'Pop-up blocked', text: 'Allow pop-ups to print the release history.', icon: 'warning' });
            return;
        }
        printWindow.document.open();
        printWindow.document.write(reportHtml);
        printWindow.document.close();
        printWindow.focus();
        setTimeout(function() {
            printWindow.print();
        }, 100);
    }

    function copyToClipboard(elementId) {
        const source = document.getElementById(elementId);
        if (!source) return;

        navigator.clipboard.writeText(source.textContent).then(function() {
            const button = document.querySelector(`button[onclick="copyToClipboard('${elementId}')"]`);
            if (!button) return;
            const originalText = button.textContent;
            button.textContent = 'Copied';
            setTimeout(function() {
                button.textContent = originalText;
            }, 800);
        }, function(error) {
            console.error('Could not copy text: ', error);
        });
    }

    window.openEditAppModal = openEditAppModal;
    window.closeEditAppModal = closeEditAppModal;
    window.saveEditApp = saveEditApp;
    window.deleteApplication = deleteApplication;
    window.deleteProjectAccess = deleteProjectAccess;
    window.deleteApplicationAccess = deleteApplicationAccess;
    window.showAppAlert = showAppAlert;
    window.confirmAppAction = confirmAppAction;
    window.showPermissionNotice = showPermissionNotice;
    window.removeRepositoryLink = removeRepositoryLink;
    window.removeApplicationProject = removeApplicationProject;
    window.openAccessManagement = openAccessManagement;
    window.openApplicationAccessUser = openApplicationAccessUser;
    window.closeAccessModal = closeAccessModal;
    window.closeVersionModal = closeVersionModal;
    window.copyToClipboard = copyToClipboard;
    window.removeApplicationLabel = removeApplicationLabel;
    window.filterApplicationsByLabel = filterApplicationsByLabel;
    window.refreshRepositoryMetadata = refreshRepositoryMetadata;
    window.showApplicationDetailsView = showApplicationDetailsView;
    window.resetDeploymentForm = resetDeploymentForm;
    window.openDeploymentModal = openDeploymentModal;
    window.closeDeploymentModal = closeDeploymentModal;
    window.editDeployment = editDeployment;
    window.checkDeployment = checkDeployment;
    window.deleteDeployment = deleteDeployment;
    window.openDeploymentResult = openDeploymentResult;
    window.closeDeploymentResultModal = closeDeploymentResultModal;
    window.closeVersionIncrementDetailEditModal = closeVersionIncrementDetailEditModal;

    // Live: rows change as soon as the scheduler checks a deployment (static/js/vm-live.js).
    function watchDeploymentsLive() {
        if (!window.VM || !VM.live || !currentAppId) return;
        VM.live.on('app-details', function(event) {
            if (!document.getElementById('deploymentsBody') || !event.applicationDeployments) return;
            const known = {};
            currentDeployments.forEach(function(item) { known[item.id] = true; });
            // Keep rows added or removed on this page in step; take everything else from the server.
            const fresh = event.applicationDeployments.filter(function(item) { return known[item.id]; });
            if (fresh.length) renderDeployments(fresh.concat(currentDeployments.filter(function(item) {
                return !fresh.some(function(row) { return row.id === item.id; });
            })).sort(function(a, b) { return a.id - b.id; }));
            refreshLatestVerification();
        }, { applicationId: currentAppId });
    }

    // The latest release's chip follows the deployments: it turns green once a healthy one reports it.
    function refreshLatestVerification(force) {
        const chip = document.querySelector('[data-vm-latest-verify]');
        if (!chip || (!force && chip.classList.contains('is-verified'))) return;
        $.getJSON('/app/' + currentAppId + '/versions').done(function(versions) {
            const latest = versions && versions[0];
            if (!latest || !latest.verification) return;
            chip.outerHTML = verificationHtml(latest).replace('<span class="vm-verify', '<span data-vm-latest-verify class="vm-verify');
            if (!force && latest.verification.status === 'verified' && window.VM && VM.toast) {
                VM.toast({ title: latest.number + ' verified', text: 'Reported by ' + latest.verification.verified_in + '.', type: 'success' });
            }
        });
    }

    $(function() {
        renderDeployments(currentDeployments);
        watchDeploymentsLive();
        resetAccessModal();
        $('#projectEditDropdownButton').on('click', function(event) {
            event.stopPropagation();
            const willOpen = $('#projectEditDropdownPanel').hasClass('hidden');
            $('#projectEditDropdownPanel').toggleClass('hidden', !willOpen);
            $(this).attr('aria-expanded', willOpen ? 'true' : 'false');
        });
        $('#projectEditDropdownPanel').on('click', function(event) {
            event.stopPropagation();
        });
        $('#projectEditSearchInput').on('input', renderEditProjectOptions);
        $('#projectEditList').on('click', 'li', function() {
            setEditProjectSelection($(this).data('id'), $(this).data('name'));
            $('#projectEditDropdownPanel').addClass('hidden');
            $('#projectEditDropdownButton').attr('aria-expanded', 'false');
        });
        $('#membershipForm').on('submit', saveAccess);
        $('#cancelAccessModal').on('click', closeAccessModal);
        $('.access-mode-button').on('click', function() {
            setAccessModalMode($(this).data('access-mode'));
        });
        $('.membership-role-button').on('click', function() {
            const selectedUser = selectedMembershipUser();
            const nextRole = $(this).data('role');
            if ($(this).prop('disabled')) return;
            if (selectedUser && selectedUser.platform_role === 'admin' && nextRole !== 'project_admin') {
                showPermissionNotice('Platform admins already have manager-level access here, so they can only appear as Manager in this access editor.');
                return;
            }
            $('#projectRole').val(nextRole);
            clearAccessModalMessage();
            applyMembershipRoleStyles();
            updateAccessSaveButton();
        });
        $('#applicationAccessToggle').on('click', function() {
            if (applicationAccessToggleDisabled()) return;
            setApplicationAccessLevel(($('#applicationAccessLevel').val() || 'view_only') === 'read_write' ? 'view_only' : 'read_write');
        });
        $('#applicationAccessEnabledToggle').on('click', function() {
            if (applicationAccessEnabledToggleDisabled()) return;
            setApplicationAccessEnabled(!applicationAccessEnabled());
        });
        $('#accessProjectDropdownButton').on('click', function(event) {
            event.stopPropagation();
            $('#accessApplicationDropdownPanel, #accessUserDropdownPanel').addClass('hidden');
            $('#accessProjectDropdownPanel').toggleClass('hidden');
        });
        $('#accessApplicationDropdownButton').on('click', function(event) {
            event.stopPropagation();
            $('#accessProjectDropdownPanel, #accessUserDropdownPanel').addClass('hidden');
            $('#accessApplicationDropdownPanel').toggleClass('hidden');
        });
        $('#accessUserDropdownButton').on('click', function(event) {
            event.stopPropagation();
            $('#accessProjectDropdownPanel, #accessApplicationDropdownPanel').addClass('hidden');
            $('#accessUserDropdownPanel').toggleClass('hidden');
        });
        $('#accessUserSearchInput').on('input', renderAccessUserOptions);
        $('#accessProjectSearchInput').on('input', renderAccessProjectOptions);
        $('#accessApplicationSearchInput').on('input', renderAccessApplicationOptions);
        $('#accessProjectList').on('click', 'li[data-id]', function() {
            $('#membershipProject').val($(this).data('id'));
            $('#accessProjectDropdownSelected').text($(this).data('name'));
            $('#accessProjectDropdownPanel').addClass('hidden');
            clearAccessModalMessage();
            syncMembershipRoleFromSelection();
        });
        $('#accessApplicationList').on('click', 'li[data-id]', function() {
            $('#membershipApplication').val($(this).data('id'));
            $('#accessApplicationDropdownSelected').text($(this).data('name'));
            $('#accessApplicationDropdownPanel').addClass('hidden');
            clearAccessModalMessage();
            syncMembershipRoleFromSelection();
        });
        $('#accessUserList').on('click', 'li[data-id]', function() {
            $('#membershipUser').val($(this).data('id'));
            $('#accessUserDropdownSelected').text($(this).data('name'));
            $('#accessUserDropdownPanel').addClass('hidden');
            clearAccessModalMessage();
            syncMembershipRoleFromSelection();
        });
        $('#accessModal').on('click', function(event) {
            if (event.target.id === 'accessModal') closeAccessModal();
        });
        $(document).off('click.applicationAccessDropdowns').on('click.applicationAccessDropdowns', function(event) {
            if (!$(event.target).closest('#accessProjectDropdownButton, #accessProjectDropdownPanel').length) {
                $('#accessProjectDropdownPanel').addClass('hidden');
            }
            if (!$(event.target).closest('#accessApplicationDropdownButton, #accessApplicationDropdownPanel').length) {
                $('#accessApplicationDropdownPanel').addClass('hidden');
            }
            if (!$(event.target).closest('#accessUserDropdownButton, #accessUserDropdownPanel').length) {
                $('#accessUserDropdownPanel').addClass('hidden');
            }
            if (!$(event.target).closest('#projectEditDropdownButton, #projectEditDropdownPanel').length) {
                $('#projectEditDropdownPanel').addClass('hidden');
                $('#projectEditDropdownButton').attr('aria-expanded', 'false');
            }
            if (!$(event.target).closest('#versionPrereleaseDropdownButton, #versionPrereleaseDropdownPanel').length) {
                $('#versionPrereleaseDropdownPanel').addClass('hidden');
                $('#versionPrereleaseDropdownButton').attr('aria-expanded', 'false');
            }
            if (!$(event.target).closest('#detailPrereleaseDropdownButton, #detailPrereleaseDropdownPanel').length) {
                $('#detailPrereleaseDropdownPanel').addClass('hidden');
                $('#detailPrereleaseDropdownButton').attr('aria-expanded', 'false');
            }
            if (!$(event.target).closest('#detailBuildPatternDropdownButton, #detailBuildPatternDropdownPanel').length) {
                $('#detailBuildPatternDropdownPanel').addClass('hidden');
                $('#detailBuildPatternDropdownButton').attr('aria-expanded', 'false');
            }
        });
        $('#deploymentForm').on('submit', upsertDeployment);
        $('#versionPrereleaseEnabled, #versionBuildEnabled').on('change', applyVersionOptionVisibility);
        $('#versionPrereleaseDropdownButton').on('click', function(event) {
            event.stopPropagation();
            if ($(this).prop('disabled')) return;
            const isHidden = $('#versionPrereleaseDropdownPanel').hasClass('hidden');
            $('#versionPrereleaseDropdownPanel').toggleClass('hidden', !isHidden);
            $(this).attr('aria-expanded', isHidden ? 'true' : 'false');
        });
        $('#versionPrereleaseList').on('click', 'li[data-value]', function() {
            $('#versionPrereleasePreset').val($(this).data('value'));
            $('#versionPrereleaseDropdownPanel').addClass('hidden');
            $('#versionPrereleaseDropdownButton').attr('aria-expanded', 'false');
            applyPrereleaseCustomVisibility();
            renderVersionScript();
        });
        $('#versionPrereleaseIdentifier, #versionBuildNumber').on('input', renderVersionScript);
        $('#editVersionBuildNumber').on('click', function() {
            if ($(this).prop('disabled')) return;
            $('#versionBuildNumber').data('is-editing', true);
            $('#versionBuildNumber').prop('disabled', false).focus().select();
        });
        $('.version-part-button').on('click', function() {
            setVersionScriptPart($(this).data('version-part'));
        });
        $('#saveVersionOptions').on('click', saveVersionOptions);
        $('#copyVersionScript').on('click', function() {
            const script = $('#versionScriptBox').attr('data-script') || $('#versionScriptBox').text();
            copyTextToClipboard(script).then(function() {
                showVersionScriptCopied();
            }).catch(function(error) {
                console.error('Could not copy script: ', error);
                showAppAlert({ title: 'Copy failed', text: 'Could not copy the script to the clipboard.', icon: 'error' });
            });
        });
        $('#openVersionIncrementModal').on('click', openVersionIncrementModal);
        $('#versionIncrementForm').on('submit', createVersionIncrement);
        $('#versionIncrementModal').on('click', function(event) {
            if (event.target.id === 'versionIncrementModal') closeVersionIncrementModal();
        });
        $('#versionIncrementModal').on('keydown', function(event) {
            if (event.key === 'Escape') {
                event.preventDefault();
                closeVersionIncrementModal();
                return;
            }
            trapVersionIncrementFocus(event);
        });
        $('#versionIncrementModal').on('click', '.increment-part-button', function() {
            setIncrementPart($(this).data('increment-part') || 'major');
        });
        $('#incrementPrereleaseEnabled').on('change', function() {
            setIncrementOptionSwitch('prerelease', $(this).is(':checked'));
        });
        $('#incrementBuildEnabled').on('change', function() {
            setIncrementOptionSwitch('build', $(this).is(':checked'));
        });
        $('#incrementPrereleaseSwitch').on('click', function() {
            setIncrementOptionSwitch('prerelease', !$('#incrementPrereleaseEnabled').is(':checked'));
        });
        $('#incrementBuildSwitch').on('click', function() {
            setIncrementOptionSwitch('build', !$('#incrementBuildEnabled').is(':checked'));
        });
        $('#incrementPrereleaseIdentifier, #incrementBuildNumber').on('input', updateVersionIncrementPreview);
        $('#versionIncrementList, #versionIncrementDetailsContent').on('click', '.copy-increment-key', function() {
            copyIncrementKey($(this).data('increment-id'), $(this));
        });
        $('#versionIncrementList, #versionIncrementDetailsContent').on('click', '.copy-increment-script', function() {
            copyIncrementScript($(this).data('increment-id'), $(this));
        });
        $('#versionIncrementList, #versionIncrementDetailsContent').on('click', '.regenerate-version-increment', function() {
            regenerateVersionIncrement($(this).data('increment-id'));
        });
        $('#versionIncrementList, #versionIncrementDetailsContent').on('click', '.toggle-version-increment-enabled', function() {
            setVersionIncrementEnabled($(this).data('increment-id'), String($(this).data('next-enabled')) === 'true', $(this));
        });
        $('#versionIncrementDetailsNameEdit').on('click', function(event) {
            event.preventDefault();
            setIncrementDetailsEditField('name');
        });
        $('#versionIncrementDetailsContent').on('click', '.edit-version-increment-detail', function(event) {
            event.preventDefault();
            setIncrementDetailsEditField($(this).data('field'));
        });
        $('#saveIncrementDetailEdit').on('click', function(event) {
            event.preventDefault();
            saveIncrementDetailEdit($(this).data('field'));
        });
        $('#versionIncrementDetailEditContent').on('change', '#detailPrereleaseEnabled', applyIncrementDetailsPrereleaseEditorVisibility);
        $('#versionIncrementDetailEditContent').on('click', '#detailPrereleaseDropdownButton', function(event) {
            event.stopPropagation();
            if ($(this).prop('disabled')) return;
            const isHidden = $('#detailPrereleaseDropdownPanel').hasClass('hidden');
            $('#detailPrereleaseDropdownPanel').toggleClass('hidden', !isHidden);
            $(this).attr('aria-expanded', isHidden ? 'true' : 'false');
        });
        $('#versionIncrementDetailEditContent').on('click', '#detailPrereleaseList li[data-value]', function() {
            $('#detailPrereleasePreset').val($(this).data('value'));
            $('#detailPrereleaseDropdownPanel').addClass('hidden');
            $('#detailPrereleaseDropdownButton').attr('aria-expanded', 'false');
            applyIncrementDetailsPrereleaseEditorVisibility();
        });
        $('#versionIncrementDetailEditContent').on('click', '.detail-prerelease-pattern-button', function() {
            if ($(this).prop('disabled')) return;
            setIncrementDetailsPrereleasePattern($(this).data('value'));
        });
        $('#versionIncrementDetailEditContent').on('change', '#detailBuildEnabled', applyIncrementDetailsBuildEditorVisibility);
        $('#versionIncrementDetailEditContent').on('input', '#detailBuildNumber', renderIncrementDetailsBuildPatternDropdown);
        $('#versionIncrementDetailEditContent').on('click', '#detailBuildPatternDropdownButton', function(event) {
            event.stopPropagation();
            if ($(this).prop('disabled')) return;
            const isHidden = $('#detailBuildPatternDropdownPanel').hasClass('hidden');
            $('#detailBuildPatternDropdownPanel').toggleClass('hidden', !isHidden);
            $(this).attr('aria-expanded', isHidden ? 'true' : 'false');
        });
        $('#versionIncrementDetailEditContent').on('click', '#detailBuildPatternList li[data-value]', function() {
            $('#detailBuildPattern').val($(this).data('value'));
            $('#detailBuildPatternDropdownPanel').addClass('hidden');
            $('#detailBuildPatternDropdownButton').attr('aria-expanded', 'false');
            renderIncrementDetailsBuildPatternDropdown();
        });
        $('#versionIncrementList').on('click', 'tbody tr[data-increment-id]', function(event) {
            if ($(event.target).closest('button, a, input, select, textarea, label, [role="button"]').length) return;
            openVersionIncrementDetailsModal($(this).data('increment-id'));
        });
        $('#versionIncrementList').on('click', '.open-version-increment-details', function() {
            openVersionIncrementDetailsModal($(this).data('increment-id'));
        });
        $('#versionIncrementList').on('click', '.delete-version-increment', function() {
            deleteVersionIncrement($(this).data('increment-id'));
        });
        $('#versionIncrementDetailsModal').on('click', function(event) {
            if (event.target.id === 'versionIncrementDetailsModal') closeVersionIncrementDetailsModal();
        });
        $('#versionIncrementDetailEditModal').on('click', function(event) {
            if (event.target.id === 'versionIncrementDetailEditModal') closeVersionIncrementDetailEditModal();
        });
        $('#versionIncrementDetailEditModal').on('keydown', function(event) {
            if (event.key === 'Escape') {
                event.preventDefault();
                closeVersionIncrementDetailEditModal();
            }
        });
        $('#versionIncrementDetailsModal').on('keydown', function(event) {
            if (event.key === 'Escape') {
                event.preventDefault();
                closeVersionIncrementDetailsModal();
            }
        });
        renderVersionIncrementCards();
        // Opening an application always starts on Overview; only a reload made from this page (after
        // saving access or version options) asks to come back to the tab it was on, once.
        const returnTab = sessionStorage.getItem(activeTabStorageKey);
        sessionStorage.removeItem(activeTabStorageKey);
        showApplicationDetailsView(returnTab || 'overview');
        if (!currentRepositoryBranches.length) {
            refreshRepositoryMetadata({ silent: true });
        }
    });
    window.openVersionIncrementModal = openVersionIncrementModal;
    window.closeVersionIncrementModal = closeVersionIncrementModal;
    window.closeVersionIncrementDetailsModal = closeVersionIncrementDetailsModal;
})();

function openProjectDetails(projectId) {
    const normalizedProjectId = Number(projectId);
    if (!Number.isFinite(normalizedProjectId) || normalizedProjectId <= 0) return;
    sessionStorage.setItem('pendingProjectDetailsId', String(normalizedProjectId));
    if (window.loadPage) {
        window.loadPage('projects');
    } else {
        window.location.href = '/projects';
    }
}

$(document).off('click.vmFavorite').on('click.vmFavorite', '[data-favorite-toggle]', function () {
    const button = this;
    const on = button.getAttribute('aria-pressed') !== 'true';
    button.disabled = true;
    fetch(`/api/me/favorites/${button.getAttribute('data-favorite-toggle')}`, { method: on ? 'PUT' : 'DELETE', credentials: 'same-origin', headers: { Accept: 'application/json' } })
        .then(function (response) {
            if (!response.ok) throw new Error('HTTP ' + response.status);
            button.setAttribute('aria-pressed', on ? 'true' : 'false');
        })
        .catch(function () { /* keep the old state */ })
        .then(function () { button.disabled = false; });
});
