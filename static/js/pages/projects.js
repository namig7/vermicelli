        (function() {
            const editIcon = `
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" data-icon="pencil" class="size-6" aria-hidden="true"><path d="M1.93 12.73 L2.33 10.54 A0.91 0.91 0 0 1 2.58 10.05 L9.06 3.58 A2.18 2.18 0 0 1 12.15 3.58 L12.41 3.84 A2.18 2.18 0 0 1 12.41 6.93 L5.94 13.41 A0.91 0.91 0 0 1 5.46 13.66 L3.26 14.06 A1.14 1.14 0 0 1 1.93 12.73 Z"/><path d="M9.48 5.10 L10.89 6.51"/></svg>`;
            const addIcon = `
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" data-icon="plus" class="size-6" aria-hidden="true"><path d="M8.25 3.25 L8.25 13.24 M3.25 8.25 L13.24 8.25"/></svg>`;
            const saveIcon = `
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" data-icon="check" class="size-6" aria-hidden="true"><path d="M2.8 8.41 L4.95 10.56 C5.60 11.21 6.65 11.21 7.30 10.56 L13.2 4.67"/></svg>`;
            const removeAccessIcon = `
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" data-icon="circle-x" class="h-3.5 w-3.5" aria-hidden="true"><path d="M1.6 8 A6.4 6.4 0 1 0 14.4 8 A6.4 6.4 0 1 0 1.6 8 Z"/><path d="M5.79 5.79 L10.20 10.20 M10.20 5.79 L5.79 10.20"/></svg>`;
            const adminAccessIcon = `
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" data-icon="shield-check" class="h-4 w-4" aria-hidden="true"><path d="M7.07 2.15 C7.62 1.77 8.37 1.77 8.92 2.15 C9.89 2.83 10.81 3.26 11.69 3.39 A1.70 1.70 0 0 1 13.25 5.09 L13.25 8 C13.25 11.07 11.27 13.12 8.92 14.27 C8.33 14.57 7.66 14.57 7.07 14.27 C4.72 13.12 2.75 11.07 2.75 8 L2.75 5.09 A1.70 1.70 0 0 1 4.30 3.39 C5.18 3.26 6.11 2.83 7.07 2.15 Z"/><path d="M5.9 8 L6.70 8.82 C7.07 9.19 7.66 9.19 8.03 8.82 L10.1 6.72"/></svg>`;
            const managerAccessIcon = `
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" data-icon="briefcase" class="h-4 w-4" aria-hidden="true"><path d="M6.37 4.75 L10.12 4.75 C13.83 4.75 14.44 5.37 14.44 9.14 L14.44 9.14 C14.44 12.66 13.83 13.25 10.12 13.25 L6.37 13.25 C2.66 13.25 2.05 12.66 2.05 9.14 L2.05 9.14 C2.05 5.37 2.66 4.75 6.37 4.75 Z"/><path d="M5.75 4.75 L5.75 4.06 A1.64 1.64 0 0 1 7.41 2.25 L9.08 2.25 A1.64 1.64 0 0 1 10.75 4.06 L10.75 4.75"/><path d="M7.20 8.75 L9.29 8.75"/></svg>`;

            let projectsData = [];
            let currentPage = 1;
            const projectsPager = VM.pager('#paginationControls', {
                id: 'projects',
                onChange: function(page) {
                    currentPage = page;
                    loadProjectsData($('#searchForm input[name="search"]').val());
                }
            });

            let totalPages = 1;
            let projectSortKey = 'start_date';
            let projectSortDirection = 'desc';
            const projectSortStorageKey = `vermicelli:${window.currentUsername || 'anonymous'}:projects-sort`;
            const projectSortKeys = ['name', 'status', 'start_date', 'access'];

            function loadProjectSortPreference() {
                try {
                    const saved = JSON.parse(localStorage.getItem(projectSortStorageKey) || '{}');
                    if (projectSortKeys.includes(saved.key)) {
                        projectSortKey = saved.key;
                    }
                    if (saved.direction === 'asc' || saved.direction === 'desc') {
                        projectSortDirection = saved.direction;
                    }
                } catch (error) {
                    localStorage.removeItem(projectSortStorageKey);
                }
            }

            function saveProjectSortPreference() {
                localStorage.setItem(projectSortStorageKey, JSON.stringify({
                    key: projectSortKey,
                    direction: projectSortDirection
                }));
            }

            loadProjectSortPreference();

            let originalProjectData = {
                name: '',
                description: '',
                source_link: '',
                status: ''
            };
            let currentEditingProjectId = null;
            let currentProjectDetails = null;
            let inEditModeName = false;
            let inEditModeDescription = false;
            let inEditModeLink = false;
            let projectAccessUsers = [];
            let projectAccessMemberships = [];
            let projectApplicationOptions = [];

            function setSourceLinkDisplay(link) {
                const hasLink = Boolean(link);
                const actionIcon = inEditModeLink ? saveIcon : (hasLink ? editIcon : addIcon);
                const actionLabel = inEditModeLink ? 'Save project URL' : (hasLink ? 'Edit project URL' : 'Add project URL');
                const bodyHtml = inEditModeLink
                    ? `<input type="text" id="modalProjectSourceLinkInput" name="project_source_link_edit" class="project-repository-input" value="${escapeAttribute(link || '')}" placeholder="https://github.com/username/repo" inputmode="url" autocomplete="off" autocapitalize="none" spellcheck="false" data-lpignore="true" data-1p-ignore="true" />`
                    : hasLink
                        ? `<span class="min-w-0">
                                <span class="block truncate text-sm font-bold">${escapeHtml(String(link).replace(/^https?:\/\//, '').replace(/\/$/, ''))}</span>
                                <span class="block truncate text-xs text-gray-500">Open URL</span>
                            </span>`
                        : `<span class="min-w-0">
                                <span class="block text-sm font-bold text-gray-700">No URL provided</span>
                                <span class="block text-xs text-gray-500">Add a project URL.</span>
                            </span>`;
                const actions = `
                    <div class="project-repository-card-actions">
                        <button id="${inEditModeLink ? 'saveLinkEditBtn' : 'editLinkBtn'}" class="project-inline-icon-button focus:outline-none" aria-label="${actionLabel}" title="${actionLabel}">
                            ${actionIcon}
                        </button>
                    </div>
                `;
                const safeLink = escapeHtml(link);
                const contentTag = hasLink && !inEditModeLink ? 'a' : 'div';
                const linkAttributes = hasLink && !inEditModeLink
                    ? `href="${safeLink}" target="_blank" rel="noopener noreferrer" title="${safeLink}"`
                    : '';
                $('#modalProjectSourceLinkDisplay').html(`
                    <div class="project-repository-card">
                        <${contentTag} ${linkAttributes} class="project-repository-card-link">
                            <span class="project-repository-card-icon" aria-hidden="true">
                                <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" data-icon="link" aria-hidden="true"><path d="M3.16 9.29 L5.42 7.03 A2.50 2.50 0 0 1 8.96 7.03 L8.96 7.03 A2.50 2.50 0 0 1 8.96 10.57 L6.71 12.83 A2.50 2.50 0 0 1 3.16 12.83 L3.16 12.83 A2.50 2.50 0 0 1 3.16 9.29 Z"/><path d="M7.03 5.42 L9.29 3.16 A2.50 2.50 0 0 1 12.83 3.16 L12.83 3.16 A2.50 2.50 0 0 1 12.83 6.71 L10.57 8.96 A2.50 2.50 0 0 1 7.03 8.96 L7.03 8.96 A2.50 2.50 0 0 1 7.03 5.42 Z"/></svg>
                            </span>
                            ${bodyHtml}
                        </${contentTag}>
                        ${actions}
                    </div>
                `);
            }

            function applyProjectEditState(canEdit) {
                $('#editNameBtn, #editDescriptionBtn, #modalProjectSourceLinkDisplay .project-repository-card-actions').toggleClass('hidden', !canEdit);
                $('#editProjectStatusWrap').toggleClass('hidden', !canEdit);
                $('#editProjectStatus-display').toggleClass('hidden', canEdit);
                if (!canEdit) {
                    $('#modalProjectNameInput, #modalProjectDescription, #saveChangesBtn').addClass('hidden');
                    $('#modalProjectNameDisplay, #modalProjectDescriptionDisplay, #modalProjectSourceLinkDisplay').removeClass('hidden');
                }
            }

            // Status sets and colours come from System settings → Projects. Each project uses one set.
            const STATUS_SETS = (function() {
                try { return JSON.parse(document.getElementById('projectStatusSetData').textContent) || []; }
                catch (error) { return []; }
            }());
            const STANDARD_SET = STATUS_SETS.length ? STATUS_SETS[0].key : 'standard';
            function statusSet(key) {
                return STATUS_SETS.find(function(item) { return item.key === key; }) || STATUS_SETS[0] || { key: 'standard', name: 'Standard', statuses: [] };
            }
            const DEFAULT_STATUS = statusSet(STANDARD_SET).statuses.length ? statusSet(STANDARD_SET).statuses[0].name : 'Draft';
            function statusColor(status, setKey) {
                const own = statusSet(setKey).statuses.find(function(item) { return item.name === status; });
                if (own) return own.color;
                for (const item of STATUS_SETS) {
                    const match = item.statuses.find(function(entry) { return entry.name === status; });
                    if (match) return match.color;
                }
                return '#8a876b';
            }
            function getStatusLabel(status, setKey, color) {
                return `<span class="vm-status" style="--status-color: ${escapeHtml(color || statusColor(status, setKey))}"><i class="vm-status-dot" aria-hidden="true"></i>${escapeHtml(status)}</span>`;
            }
            // <option>s of one set, or of every set grouped by set (value "set␟status").
            function fillStatusOptions(select, setKey, selected) {
                select.textContent = '';
                statusSet(setKey).statuses.forEach(function(item) {
                    const option = new Option(item.name, item.name, false, item.name === selected);
                    option.dataset.color = item.color;
                    select.appendChild(option);
                });
            }
            const SET_SEP = '\u241f';
            function fillGroupedStatusOptions(select, setKey, selected) {
                select.textContent = '';
                STATUS_SETS.forEach(function(group) {
                    const parent = STATUS_SETS.length > 1 ? document.createElement('optgroup') : select;
                    if (parent !== select) { parent.label = group.name; select.appendChild(parent); }
                    group.statuses.forEach(function(item) {
                        const value = group.key + SET_SEP + item.name;
                        const option = new Option(item.name, value, false, group.key === setKey && item.name === selected);
                        option.dataset.color = item.color;
                        parent.appendChild(option);
                    });
                });
            }
            function splitStatusValue(value) {
                const parts = String(value || '').split(SET_SEP);
                return parts.length === 2 ? { set: parts[0], status: parts[1] } : { set: STANDARD_SET, status: parts[0] };
            }
            function syncStatusDot(select, dot) {
                const option = select.options[select.selectedIndex];
                $(dot).css('--status-color', option ? option.dataset.color : '');
            }
            window.vmProjectStatusLabel = getStatusLabel;

            function showSwalModal({ title, text, icon, confirmText, cancelText, onConfirm }) {
                Swal.fire({
                    title: title || '',
                    text: text || '',
                    icon: icon || 'info',
                    showCancelButton: !!cancelText,
                    confirmButtonText: confirmText || 'OK',
                    cancelButtonText: cancelText || 'Cancel',
                    customClass: {
                        popup: 'resource-page-swal bg-white rounded-lg shadow-lg',
                        title: 'text-xl font-bold text-gray-800',
                        content: 'text-gray-700',
                        confirmButton: getButtonClass(icon, 'confirm'),
                        cancelButton: getButtonClass(icon, 'cancel'),
                        actions: 'flex justify-center space-x-4'
                    },
                    buttonsStyling: false,
                    scrollbarPadding: false
                }).then((result) => {
                    if (result.isConfirmed && typeof onConfirm === 'function') {
                        onConfirm();
                    }
                });
            }

            function getButtonClass(icon, type) {
                switch (icon) {
                    case 'success':
                        return type === 'confirm'
                            ? 'btn btn-success'
                            : 'btn btn-secondary';
                    case 'error':
                        return type === 'confirm'
                            ? 'btn btn-danger'
                            : 'btn btn-secondary';
                    case 'warning':
                        return type === 'confirm'
                            ? 'btn btn-primary'
                            : 'btn btn-secondary';
                    case 'info':
                    default:
                        return type === 'confirm'
                            ? 'btn btn-info'
                            : 'btn btn-secondary';
                }
            }

            function escapeHtml(value) { return VM.escapeHtml(value); }

            function escapeAttribute(value) {
                return escapeHtml(value).replace(/"/g, '&quot;');
            }

            function projectAccessUserDisplayName(user) {
                if (!user) return '';
                return user.full_name ? `${user.username} (${user.full_name})` : user.username;
            }

            function userChipHtml(user, tone) {
                const isAdmin = tone === 'admin';
                const isManager = tone === 'manager';
                const active = user.is_active !== false;
                const dot = `<span class="user-status-dot ${active ? 'is-active' : 'is-disabled'}" title="${active ? 'Enabled' : 'Disabled'}" aria-label="${active ? 'Enabled' : 'Disabled'}"></span>`;
                const icon = isAdmin
                    ? `<span class="vm-access-chip-mark is-admin" title="Platform Admin" aria-label="Platform Admin">${adminAccessIcon}</span>`
                    : isManager
                        ? `<span class="vm-access-chip-mark is-manager" title="Manager" aria-label="Manager">${managerAccessIcon}</span>`
                        : '';
                const removeButton = !isAdmin && user.can_remove_access && user.membership_id
                    ? `<button type="button" class="vm-access-chip-remove delete-project-access" data-membership-id="${Number(user.membership_id)}" aria-label="Delete access" title="Remove access" data-no-ib>${removeAccessIcon}</button>`
                    : '';
                return `<span class="vm-access-chip${isAdmin ? ' is-admin' : ''}">${dot}<button type="button" class="open-access-user-details" data-user-id="${Number(user.user_id)}" data-i18n-skip>${escapeHtml(user.username)}</button>${icon}${removeButton}</span>`;
            }

            function accessGroupHtml(title, members, emptyText, tone) {
                return `
                    <div>
                        <div class="mb-2 flex items-center justify-between gap-2">
                            <span class="text-xs font-semibold uppercase tracking-wide text-gray-500">${escapeHtml(title)}</span>
                        </div>
                        <div class="flex flex-wrap gap-2">
                            ${members.length ? members.map(member => userChipHtml(member, tone)).join('') : `<span class="text-sm text-gray-400">${escapeHtml(emptyText)}</span>`}
                        </div>
                    </div>
                `;
            }

            function platformAdminGroupHtml(members) {
                return `
                    <div class="project-platform-admin-card">
                        <div class="mb-2">
                            <span class="project-platform-admin-title text-sm font-semibold">Platform admins</span>
                            <p class="project-platform-admin-copy mt-1 text-xs">Admins have access to every project and application.</p>
                        </div>
                        <div class="flex flex-wrap gap-2">
                            ${members.length ? members.map(member => userChipHtml(member, 'admin')).join('') : '<span class="text-sm text-gray-400">No platform admins visible.</span>'}
                        </div>
                    </div>
                `;
            }

            function renderProjectAccessSummary(project) {
                const summary = project.access_summary || {};
                const platformAdmins = summary.platform_admins || [];
                const managers = summary.managers || [];
                const operators = summary.operators || [];
                $('#modalProjectAccessSummary').html([
                    summary.show_platform_admin_names
                        ? platformAdminGroupHtml(platformAdmins)
                        : '',
                    accessGroupHtml('Managers', managers, 'No managers assigned.', 'manager'),
                    accessGroupHtml('Operators', operators, 'No operators assigned.', 'operator')
                ].filter(Boolean).join(''));
            }

            const HEALTH_TEXT = {
                ok: ['Healthy and current', 'Every deployment is up and runs the latest release.'],
                behind: ['Behind the latest release', 'Up, but at least one deployment runs an older version.'],
                down: ['Down', 'At least one deployment fails its health check.'],
                none: ['Not checked yet', 'No deployments, or none has been checked.']
            };

            // One badge per environment (Dev → Prod), each with its own state, so a failing staging
            // deployment does not paint the whole application red. Several deployments of one type
            // (prod-eu, prod-us) share a badge that shows the worst of them; the tooltip lists each.
            const ENV_STATE_SHORT = { development: 'Dev', testing: 'Test', staging: 'Stage', production: 'Prod' };
            function environmentStatesHtml(environments) {
                if (!environments || !environments.length) return '<span class="vm-envstates is-empty">No deployments</span>';
                return '<span class="vm-envstates">' + environments.map(function(env) {
                    const word = (HEALTH_TEXT[env.state] || HEALTH_TEXT.none)[0];
                    const detail = env.deployments.map(function(dep) {
                        return `${dep.name}: ${(HEALTH_TEXT[dep.state] || HEALTH_TEXT.none)[0]}`;
                    }).join('\n');
                    const count = env.deployments.length > 1 ? `<small>×${env.deployments.length}</small>` : '';
                    return `<span class="vm-envstate is-${escapeAttribute(env.state)}" title="${escapeAttribute(env.label + ' · ' + word + '\n' + detail)}"><i aria-hidden="true"></i>${escapeHtml(ENV_STATE_SHORT[env.type] || env.label)}${count}</span>`;
                }).join('') + '</span>';
            }

            function renderProjectApplications(project) {
                const applications = project.applications || [];
                $('#modalProjectApplicationsCount').text(`${applications.length} linked`);
                if (!applications.length) {
                    $('#modalProjectApplications').html(VM.emptyHtml('', 'No applications in this project yet.', { inline: true }));
                    return;
                }
                $('#modalProjectApplications').html(applications.map(function(app) {
                    const removeButton = project.can_edit ? `
                        <button type="button" class="table-action-button delete-button remove-project-application project-application-remove h-8 w-8" data-application-id="${app.id}" aria-label="Remove ${escapeAttribute(app.name)} from project" title="Remove from project">
                            <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" data-icon="trash" class="h-5 w-5" aria-hidden="true"><path d="M1.69 3.75 L14.81 3.75 M6.25 3.75 L6.25 3.25 A1.36 1.36 0 0 1 7.75 1.75 L8.75 1.75 A1.36 1.36 0 0 1 10.25 3.25 L10.25 3.75"/><path d="M3.28 3.75 L4.06 11.24 C4.37 14.25 4.92 14.75 8.09 14.75 L8.40 14.75 C11.57 14.75 12.12 14.25 12.43 11.24 L13.21 3.75"/><path d="M6.5 6.95 L6.75 11.54 M10 6.95 L9.75 11.54"/></svg>
                        </button>
                    ` : '';
                    return `
                        <div class="project-application-card rounded-md border border-gray-200 bg-white px-3 py-3 transition hover:border-yellow-300 hover:bg-yellow-50">
                            <span class="min-w-0 flex-1">
                                <span class="block min-w-0">
                                    <a href="#" class="vm-proj-app-link block truncate text-sm font-medium text-gray-800"
                                       onclick="window.loadPage('application_details', ${app.id});return false;">${escapeHtml(app.name)}</a>
                                </span>
                                <span class="mt-1 block text-xs text-gray-500">Current version: ${escapeHtml(app.current_version || 'No versions available')}</span>
                                ${environmentStatesHtml(app.environments)}
                            </span>
                            <span class="project-application-access inline-flex flex-shrink-0 items-center rounded-md border border-gray-200 bg-gray-50 px-2.5 py-1 text-xs font-semibold text-gray-600">
                                ${escapeHtml(app.access_label || app.access_code || 'No Access')}
                            </span>
                            ${removeButton}
                        </div>
                    `;
                }).join(''));
            }

            function applyProjectDetails(project) {
                currentProjectDetails = project;
                originalProjectData.name = project.name;
                originalProjectData.description = project.description || '';
                originalProjectData.source_link = project.source_link || '';
                originalProjectData.status = project.status || DEFAULT_STATUS;
                originalProjectData.status_set = project.status_set || STANDARD_SET;
                inEditModeName = false;
                inEditModeDescription = false;
                inEditModeLink = false;

                $('#modalProjectNameDisplay').text(originalProjectData.name);
                $('#modalProjectNameInput').val(originalProjectData.name);
                $('#modalProjectDescription').val(originalProjectData.description);
                $('#modalProjectDescriptionDisplay').text(originalProjectData.description || 'No description available.');

                setSourceLinkDisplay(originalProjectData.source_link);
                $('#modalProjectSourceLinkInput').val(originalProjectData.source_link);
                $('#modalProjectIdDisplay').text(`ID ${project.id}`);
                if (window.VMAppFeatures) {
                    window.VMAppFeatures.mountProjectReleaseSettings(document.getElementById('modalProjectReleaseSettings'), project.id);
                }
                $('#modalProjectCreatedAt').text(project.created_at || 'N/A');
                $('#modalProjectUpdatedAt').text(project.updated_at || 'N/A');
                $('#modalProjectAccessLevel').text(project.project_role_label || project.access_label || 'No Access');

                const editStatus = document.getElementById('editProjectStatus');
                fillGroupedStatusOptions(editStatus, originalProjectData.status_set, originalProjectData.status);
                if (!editStatus.value || splitStatusValue(editStatus.value).status !== originalProjectData.status) {
                    // A status that is no longer in its set stays selectable until it is changed.
                    const option = new Option(originalProjectData.status, originalProjectData.status_set + SET_SEP + originalProjectData.status, true, true);
                    option.dataset.color = project.status_color || statusColor(originalProjectData.status, originalProjectData.status_set);
                    editStatus.insertBefore(option, editStatus.firstChild);
                }
                syncStatusDot(editStatus, '#editProjectStatusDot');
                $('#editProjectStatus-display').html(getStatusLabel(originalProjectData.status, originalProjectData.status_set, project.status_color));

                renderProjectApplications(project);
                renderProjectAccessSummary(project);

                $('#editNameBtn')
                    .html(editIcon)
                    .removeClass('hover:text-red-500')
                    .addClass('hover:text-blue-500');
                $('#modalProjectNameDisplay').removeClass('hidden');
                $('#modalProjectNameInput').addClass('hidden');

                $('#editDescriptionBtn')
                    .html(editIcon)
                    .removeClass('hover:text-red-500 hover:text-green-600')
                    .addClass('hover:text-blue-500');
                $('#modalProjectDescriptionDisplay').removeClass('hidden');
                $('#modalProjectDescription').addClass('hidden');

                $('#modalProjectSourceLinkDisplay').removeClass('hidden');
                $('#modalProjectSourceLinkInput').addClass('hidden');
                $('#saveLinkEditBtn').addClass('hidden').html(saveIcon);

                $('#saveChangesBtn').addClass('hidden');
                applyProjectEditState(Boolean(project.can_edit));
                $('#openProjectAccessModalButton').toggleClass('hidden', !project.can_edit);
                $('#openProjectApplicationModalButton').toggleClass('hidden', !project.can_edit);
            }

            function refreshProjectDetails(projectId) {
                $.ajax({
                    url: `/project/${projectId}`,
                    type: 'GET',
                    success: applyProjectDetails,
                    error: function() {
                        console.error('Error reloading project data after save');
                    }
                });
            }

            // ============== Bulk actions ==============
            const selectedProjects = new Set();

            function projectCheckbox(proj) {
                if (!proj.can_edit) return '';
                return `<input type="checkbox" class="vm-bulk-check project-select" data-id="${proj.id}" aria-label="Select ${escapeHtml(proj.name)}"${selectedProjects.has(proj.id) ? ' checked' : ''}>`;
            }

            function syncProjectBulkBar() {
                const count = selectedProjects.size;
                $('#projectBulkBar').prop('hidden', count === 0);
                $('#projectBulkCount').text(count === 1 ? '1 project selected' : `${count} projects selected`);
                const boxes = $('.project-select');
                const checked = boxes.filter(':checked').length;
                $('#projectSelectAll').prop('checked', boxes.length > 0 && checked === boxes.length).prop('indeterminate', checked > 0 && checked < boxes.length);
                $('.vm-proj').each(function() { $(this).toggleClass('is-selected', selectedProjects.has(Number($(this).data('id')))); });
            }

            function runProjectBulk(action, extra) {
                const body = Object.assign({ action: action, ids: Array.from(selectedProjects) }, extra || {});
                $.ajax({ url: '/api/projects/bulk', type: 'POST', contentType: 'application/json', data: JSON.stringify(body) })
                    .done(function(result) {
                        const skipped = result.skipped ? ` ${result.skipped} skipped (no permission).` : '';
                        VM.toast({ type: 'success', title: result.message, text: `${result.updated} updated.${skipped}` });
                        selectedProjects.clear();
                        syncProjectBulkBar();
                        loadProjectsData($('#searchForm input[name="search"]').val());
                    })
                    .fail(function(xhr) {
                        VM.toast({ type: 'error', title: 'Bulk action failed', text: (xhr.responseJSON && xhr.responseJSON.error) || 'Please try again.' });
                    });
            }

            $(document).off('change.vmProjSelect').on('change.vmProjSelect', '#projectListContainer .project-select', function() {
                const id = Number($(this).data('id'));
                if (this.checked) selectedProjects.add(id); else selectedProjects.delete(id);
                syncProjectBulkBar();
            });
            $(document).off('change.vmProjSelectAll').on('change.vmProjSelectAll', '#projectSelectAll', function() {
                const on = this.checked;
                $('.project-select').each(function() {
                    this.checked = on;
                    const id = Number($(this).data('id'));
                    if (on) selectedProjects.add(id); else selectedProjects.delete(id);
                });
                syncProjectBulkBar();
            });
            $(document).off('click.vmProjBulk').on('click.vmProjBulk', '#projectBulkBar [data-bulk]', function() {
                const action = $(this).data('bulk');
                if (action === 'clear') { selectedProjects.clear(); $('.project-select').prop('checked', false); syncProjectBulkBar(); return; }
                if (!selectedProjects.size) return;
                const count = selectedProjects.size;
                if (action === 'delete') {
                    VM.dialog({
                        title: count === 1 ? 'Delete 1 project?' : `Delete ${count} projects?`,
                        text: 'The projects and their memberships are deleted. Their applications stay, without a project. This cannot be undone.',
                        icon: 'warning', confirmButtonText: 'Delete', showCancelButton: true, danger: true
                    }).then(function(result) { if (result.isConfirmed) runProjectBulk('delete'); });
                    return;
                }
                const select = document.createElement('select');
                select.className = 'vm-input';
                select.setAttribute('aria-label', 'Status');
                fillGroupedStatusOptions(select, STANDARD_SET, DEFAULT_STATUS);
                VM.dialog({
                    title: count === 1 ? 'Change the status of 1 project' : `Change the status of ${count} projects`,
                    content: select, confirmButtonText: 'Change status', showCancelButton: true
                }).then(function(result) { if (result.isConfirmed) runProjectBulk('set_status', { status: splitStatusValue(select.value).status, status_set: splitStatusValue(select.value).set }); });
            });

            function loadProjectsData(searchQuery = '') {
                $('#projectListContainer').html('<div class="vm-loading" role="status" aria-label="Loading"><div class="vm-spinner"></div></div>');
                $.ajax({
                    url: '/get_projects_data',
                    type: 'GET',
                    data: {
                        search: searchQuery,
                        page: currentPage,
                        per_page: projectsPager.size,
                        sort_by: projectSortKey,
                        sort_dir: projectSortDirection
                    },
                    success: function(response) {
                        projectsData = response.projects;
                        currentPage = response.page;
                        totalPages = response.total_pages;
                        renderProjectsTable();
                        updatePaginationControls(response);
                    },
                    error: function() {
                        $('#projectListContainer').html('Error loading projects.');
                    }
                });
            }

            const DEP_STATE_TEXT = { current: 'Current', behind: 'Behind latest', down: 'Down', unknown: 'No version', unchecked: 'Not checked' };
            const ICON_OPEN = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" data-icon="folder-open" class="w-5 h-5" aria-hidden="true"><mask id="vmi-folder-open-m0" maskUnits="userSpaceOnUse" x="0" y="0" width="16" height="16" stroke="none"><rect width="16" height="16" fill="#fff"/><path d="M1.91 11.71 L3.26 7.96 A1.07 1.07 0 0 1 4.25 7.25 L13.43 7.25 A1.07 1.07 0 0 1 14.43 8.70 L12.97 12.75 A1.49 1.49 0 0 1 11.58 13.75 L3.31 13.75 A1.49 1.49 0 0 1 1.91 11.71 Z" fill="#000" stroke="#000" stroke-width="4" stroke-linejoin="round"/></mask><g mask="url(#vmi-folder-open-m0)"><path d="M2.25 12.01 L2.25 4.25 A1.92 1.92 0 0 1 4.15 2.25 L5.76 2.25 A1.71 1.71 0 0 1 6.94 2.78 L8.3 4.25 L11.34 4.25 A1.92 1.92 0 0 1 13.25 6.32 L13.25 7.25"/></g><path d="M1.91 11.71 L3.26 7.96 A1.07 1.07 0 0 1 4.25 7.25 L13.43 7.25 A1.07 1.07 0 0 1 14.43 8.70 L12.97 12.75 A1.49 1.49 0 0 1 11.58 13.75 L3.31 13.75 A1.49 1.49 0 0 1 1.91 11.71 Z"/></svg>';
            const ICON_APP = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" data-icon="box" class="w-5 h-5" aria-hidden="true"><path d="M9.56 2.26 L12.43 3.96 C13.56 4.63 13.75 4.96 13.75 6.29 L13.75 9.70 C13.75 11.03 13.56 11.36 12.43 12.03 L9.56 13.73 C8.43 14.4 8.04 14.4 6.82 13.73 L3.68 12.03 C2.45 11.36 2.25 11.03 2.25 9.70 L2.25 6.29 C2.25 4.96 2.45 4.63 3.68 3.96 L6.82 2.26 C8.04 1.6 8.43 1.6 9.56 2.26 Z"/><path d="M2.48 4.87 L7.32 7.50 C7.89 7.81 8.57 7.81 9.09 7.50 L13.53 4.87 M8.25 7.73 L8.25 14.29"/></svg>';
            const ICON_TRASH = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" data-icon="trash" class="w-5 h-5" aria-hidden="true"><path d="M1.69 3.75 L14.81 3.75 M6.25 3.75 L6.25 3.25 A1.36 1.36 0 0 1 7.75 1.75 L8.75 1.75 A1.36 1.36 0 0 1 10.25 3.25 L10.25 3.75"/><path d="M3.28 3.75 L4.06 11.24 C4.37 14.25 4.92 14.75 8.09 14.75 L8.40 14.75 C11.57 14.75 12.12 14.25 12.43 11.24 L13.21 3.75"/><path d="M6.5 6.95 L6.75 11.54 M10 6.95 L9.75 11.54"/></svg>';

            // Pin and star share one look (.vm-star): outline when off, filled brand colour when on.
            function pinButtonHtml(proj) {
                const pin = proj.pin || {};
                const starred = (pin.starred || []).join(', ');
                const title = pin.manual ? 'Unpin project'
                    : pin.auto ? `Pinned automatically: ${starred} ${pin.starred.length === 1 ? 'is' : 'are'} starred`
                    : 'Pin to the top';
                return `<button type="button" class="vm-star vm-pin${pin.auto && !pin.manual ? ' is-auto' : ''}" data-pin-project="${proj.id}" aria-pressed="${pin.pinned ? 'true' : 'false'}" aria-label="${escapeAttribute(title)}" title="${escapeAttribute(title)}">`
                    + VM.toggleIconHtml('pin', 'pin-off')
                    + `</button>`;
            }

            function appStarHtml(app) {
                const on = !!app.favorite;
                const label = (on ? 'Remove from starred: ' : 'Star ') + (app.name || '');
                return `<button type="button" class="vm-star vm-proj-star" data-star-app="${app.id}" aria-pressed="${on}" aria-label="${escapeAttribute(label)}" title="${on ? 'Starred' : 'Star'}">${VM.toggleIconHtml('star', 'star-off')}</button>`;
            }

            function toggleAppStar(button) {
                const id = Number(button.dataset.starApp);
                const on = button.getAttribute('aria-pressed') !== 'true';
                button.disabled = true;
                $.ajax({ url: `/api/me/favorites/${id}`, type: on ? 'PUT' : 'DELETE' })
                    .done(function() { loadProjectsData($('#searchForm input[name="search"]').val()); })
                    .fail(function() {
                        button.disabled = false;
                        window.VM.toast({ type: 'error', title: 'Could not update the star' });
                    });
            }

            function toggleProjectPin(button) {
                const proj = projectsData.find(function(item) { return String(item.id) === String(button.dataset.pinProject); });
                if (!proj) return;
                const pin = proj.pin || {};
                if (pin.auto && !pin.manual) {
                    window.VM.toast({ type: 'info', title: 'Pinned by a starred application', text: `${pin.starred.join(', ')} ${pin.starred.length === 1 ? 'is' : 'are'} starred. Unstar ${pin.starred.length === 1 ? 'it' : 'them'} to unpin this project.` });
                    return;
                }
                button.disabled = true;
                $.ajax({ url: `/api/me/project-pins/${proj.id}`, type: pin.manual ? 'DELETE' : 'PUT' })
                    .done(function() { loadProjectsData($('#searchForm input[name="search"]').val()); })
                    .fail(function() {
                        button.disabled = false;
                        window.VM.toast({ type: 'error', title: 'Could not change the pin', text: 'Try again in a moment.' });
                    });
            }

            function shipsButtonHtml(app, dep) {
                if (!app || dep.state !== 'behind' || !dep.version) return '';
                return `<button type="button" class="vm-dep-ships" data-ships-app="${app.id}" data-ships-name="${escapeHtml(app.name)}" data-ships-from="${escapeHtml(dep.version)}" data-ships-to="${escapeHtml(app.latest || '')}" title="Releases between ${escapeHtml(dep.version)} and ${escapeHtml(app.latest || 'latest')}">What ships</button>`;
            }

            function renderProjectsTable() {
                const sortBar = `
                    <div class="vm-proj-toolbar">
                        ${projectsData.some(function(proj) { return proj.can_edit; }) ? `<label class="vm-proj-selectall"><input type="checkbox" class="vm-bulk-check" id="projectSelectAll"> Select all</label>` : ''}
                        <div class="vm-proj-sort" role="group" aria-label="Sort projects">
                            <span class="vm-proj-muted">Sort by</span>
                            ${projectSortHeader('name', 'Name')}
                            ${projectSortHeader('status', 'Status')}
                            ${projectSortHeader('start_date', 'Start date')}
                            ${projectSortHeader('access', 'Access')}
                        </div>
                    </div>`;
                const legend = `<div class="vm-matrix-legend">
                        <div class="vm-legend">
                            <span><i style="background:var(--success)"></i>Current</span>
                            <span><i style="background:var(--warning)"></i>Behind latest</span>
                            <span><i style="background:var(--danger)"></i>Down</span>
                            <span><i style="background:var(--line-control)"></i>Unknown / not checked</span>
                        </div>
                    </div>`;
                if (!projectsData.length) {
                    const searching = ($('#searchForm input[name="search"]').val() || '').trim();
                    $('#projectListContainer').html(searching
                        ? VM.emptyHtml('No projects match “' + searching + '”', 'Search looks at project names and descriptions. Clear the search to see every project.', { art: 'bowl' })
                        : VM.emptyHtml('No projects yet', 'Projects group applications. Create one with New project, or ask an admin to add you to one.', { art: 'plate' }));
                    syncProjectBulkBar();
                    return;
                }
                $('#projectListContainer').html(sortBar + renderProjectsMatrix() + legend);
                fitMatrix();
                const appHeader = document.querySelector('.vm-app-header');
                document.documentElement.style.setProperty('--vm-header-h', (appHeader ? appHeader.offsetHeight : 0) + 'px');
                syncProjectBulkBar();
            }

            // Wide screens keep the header sticky (no scroll box); only when the table does not fit,
            // e.g. with long translations, does the wrapper scroll sideways.
            function fitMatrix() {
                const wrap = document.querySelector('#projectListContainer .vm-matrix-wrap');
                if (!wrap) return;
                wrap.classList.remove('is-scroll');
                wrap.classList.toggle('is-scroll', wrap.scrollWidth > wrap.clientWidth + 1);
            }
            $(window).off('resize.vmMatrix').on('resize.vmMatrix', function() {
                clearTimeout(fitMatrix.timer);
                fitMatrix.timer = setTimeout(fitMatrix, 120);
            });

            // Matrix: one row per application, one column per environment type, version in each cell.
            function renderProjectsMatrix() {
                const types = [];
                const labels = {};
                projectsData.forEach(function(proj) {
                    (proj.applications || []).forEach(function(app) {
                        (app.deployments || []).forEach(function(dep) {
                            if (!labels[dep.type]) { labels[dep.type] = dep.type_label; types.push(dep.type); }
                        });
                    });
                });
                // Promotion order, left to right: Dev → Test → Stage → Prod, then anything else.
                const ENV_ORDER = ['development', 'testing', 'staging', 'production'];
                types.sort(function(a, b) {
                    const ia = ENV_ORDER.indexOf(a), ib = ENV_ORDER.indexOf(b);
                    return (ia === -1 ? 99 : ia) - (ib === -1 ? 99 : ib) || String(a).localeCompare(String(b));
                });
                const head = `<tr><th scope="col">Application</th><th scope="col">Latest</th>${types.map(function(type) { return `<th scope="col" class="vm-matrix-env ${VM.envClass(type)}">${escapeHtml(labels[type])}</th>`; }).join('')}<th scope="col" class="vm-matrix-actions"><span class="sr-only">Actions</span></th></tr>`;
                const cols = types.length + 3;
                const body = projectsData.map(function(proj) {
                    const apps = proj.applications || [];
                    const accessCode = proj.project_role_code || proj.access_code || '';
                    const projRow = `<tr class="vm-matrix-project${proj.pin && proj.pin.pinned ? ' is-pinned' : ''}"><th colspan="${cols}" scope="rowgroup">
                        <div class="vm-matrix-project-row">
                            <div class="vm-proj-title">${projectCheckbox(proj)}${pinButtonHtml(proj)}<a href="#" class="vm-proj-name" onclick="openProjectDetails(${proj.id});return false;" data-i18n-skip>${escapeHtml(proj.name)}</a> ${getStatusLabel(proj.status, proj.status_set, proj.status_color)}</div>
                            <div class="vm-proj-meta">
                                <span class="date-time-text">Started ${escapeHtml(proj.start_date)}</span>
                                <span>${apps.length} application${apps.length === 1 ? '' : 's'}</span>
                                <span class="inline-flex items-center rounded-md border px-2.5 py-1 text-xs font-semibold vm-tone ${window.VMTone.forAccess(accessCode)}">${escapeHtml(window.VMTone.label(accessCode))}</span>
                                <button class="details-button table-action-button" data-id="${proj.id}" aria-label="View project details" title="Project details">${ICON_OPEN}</button>
                                ${proj.can_edit ? `<button class="delete-button table-action-button" data-id="${proj.id}" aria-label="Delete project" title="Delete project">${ICON_TRASH}</button>` : ''}
                            </div>
                        </div>
                    </th></tr>`;
                    if (!apps.length) return projRow + `<tr class="vm-matrix-app"><td colspan="${cols}" class="vm-matrix-emptyproj">${VM.emptyHtml('', 'No applications in this project yet. Add one from Applications and choose this project.', { inline: true })}</td></tr>`;
                    return projRow + apps.map(function(app) {
                        const cells = types.map(function(type) {
                            const deps = (app.deployments || []).filter(function(dep) { return dep.type === type; });
                            if (!deps.length) return `<td class="vm-matrix-env vm-matrix-none" title="${escapeHtml(labels[type])}: no deployment"><span aria-hidden="true">—</span><span class="sr-only">No deployment</span></td>`;
                            return `<td class="vm-matrix-env" data-env="${escapeHtml(labels[type])}">${deps.map(function(dep) {
                                const title = `${dep.name} · ${DEP_STATE_TEXT[dep.state] || dep.state} · ${dep.checked}`;
                                return `<span class="vm-matrix-cell vm-dep-${escapeHtml(dep.state)}" title="${escapeHtml(title)}"><i aria-hidden="true"></i>${escapeHtml(dep.version || '—')}${deps.length > 1 ? `<small>${escapeHtml(dep.name)}</small>` : ''}<span class="sr-only"> (${escapeHtml(DEP_STATE_TEXT[dep.state] || dep.state)})</span>${shipsButtonHtml(app, dep)}</span>`;
                            }).join('')}</td>`;
                        }).join('');
                        return `<tr class="vm-matrix-app"><th scope="row">${appStarHtml(app)}<a href="/application/${app.id}" class="vm-proj-app-name" data-app-id="${app.id}" data-i18n-skip>${escapeHtml(app.name)}</a></th><td class="vm-matrix-latest">${app.latest ? escapeHtml(app.latest) : '<span class="vm-proj-muted">—</span>'}</td>${cells}<td class="vm-matrix-actions"><a href="/application/${app.id}" class="vm-proj-app-name table-action-button" data-app-id="${app.id}" aria-label="Application details: ${escapeHtml(app.name)}" title="Application details">${ICON_APP}</a></td></tr>`;
                    }).join('');
                }).join('');
                return `<div class="vm-matrix-wrap"><table class="vm-matrix"><thead>${head}</thead><tbody>${body}</tbody></table></div>`;
            }

            // Matrix: hovering a cell highlights its column header, so it is clear which environment it belongs to.
            $(document).off('mouseover.vmMatrix mouseleave.vmMatrix')
                .on('mouseover.vmMatrix', '.vm-matrix td, .vm-matrix tbody th[scope="row"]', function() {
                    const table = this.closest('.vm-matrix');
                    const index = this.cellIndex;
                    if (table._vmCol === index) return;
                    table._vmCol = index;
                    $(table).find('.is-col').removeClass('is-col');
                    if (this.colSpan > 1) return;
                    $(table).find('tr').each(function() {
                        if (this.cells.length > index && this.cells[0].colSpan === 1) $(this.cells[index]).addClass('is-col');
                    });
                })
                .on('mouseleave.vmMatrix', '.vm-matrix', function() {
                    this._vmCol = null;
                    $(this).find('.is-col').removeClass('is-col');
                });

            function projectSortHeader(key, label) {
                const active = projectSortKey === key;
                return `
                    <button type="button" class="table-sort-button project-sort-button" data-sort-key="${key}">
                        <span>${label}</span>
                        <span class="table-sort-indicator" aria-hidden="true">${sortIndicatorSvg(active ? projectSortDirection : 'neutral')}</span>
                    </button>
                `;
            }

            function sortIndicatorSvg(direction) {
                if (direction === 'asc') {
                    return `
                        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" data-icon="chevron-up" class="table-sort-icon" aria-hidden="true"><path d="M4.25 9.87 L6.82 7.30 C7.47 6.65 8.52 6.65 9.17 7.30 L11.74 9.87"/></svg>
                    `;
                }
                if (direction === 'desc') {
                    return `
                        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" data-icon="chevron-down" class="table-sort-icon" aria-hidden="true"><path d="M4.25 6.12 L6.82 8.69 C7.47 9.34 8.52 9.34 9.17 8.69 L11.74 6.12"/></svg>
                    `;
                }
                return `
                    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" data-icon="chevrons-up-down" class="table-sort-icon" aria-hidden="true"><path d="M5.08 5.71 L6.82 3.97 C7.47 3.32 8.52 3.32 9.17 3.97 L10.91 5.71 M5.08 9.87 L6.82 11.60 C7.47 12.25 8.52 12.25 9.17 11.60 L10.91 9.87"/></svg>
                `;
            }

            function updatePaginationControls(response) {
                totalPages = response.total_pages;
                currentPage = response.page;
                projectsPager.update({ page: response.page, total: response.total || 0 });
            }

            window.goToPage = function(page) {
                if (page < 1 || page > totalPages) return;
                currentPage = page;
                loadProjectsData($('#searchForm input[name="search"]').val());
            }

            window.openProjectDetails = function(projectId) {
                inEditModeName = false;
                inEditModeDescription = false;
                inEditModeLink = false;
                $('#editNameBtn')
                    .html(editIcon)
                    .removeClass('hover:text-red-500')
                    .addClass('hover:text-blue-500');
                $('#editDescriptionBtn')
                    .html(editIcon)
                    .removeClass('hover:text-red-500 hover:text-green-600')
                    .addClass('hover:text-blue-500');

                $('#modalProjectNameDisplay').removeClass('hidden');
                $('#modalProjectNameInput').addClass('hidden');
                $('#modalProjectDescriptionDisplay').removeClass('hidden');
                $('#modalProjectDescription').addClass('hidden');
                $('#modalProjectSourceLinkDisplay').removeClass('hidden');
                $('#modalProjectSourceLinkInput').addClass('hidden');
                $('#saveLinkEditBtn').addClass('hidden').html(saveIcon);

                $.ajax({
                    url: `/project/${projectId}`,
                    type: 'GET',
                    success: function(project) {
                        currentEditingProjectId = projectId;
                        applyProjectDetails(project);
                        $('#projectModal').removeClass('hidden');
                    },
                    error: function(xhr) {
                        showSwalModal({
                            title: 'Error!',
                            text: 'Failed to fetch project details.',
                            icon: 'error',
                            confirmText: 'OK'
                        });
                    }
                });
            }

                window.closeProjectModal = function() {
                    $('#projectModal').addClass('hidden');
                }

                function openPendingProjectDetails() {
                    const pendingProjectId = Number(sessionStorage.getItem('pendingProjectDetailsId') || '');
                    if (!Number.isFinite(pendingProjectId) || pendingProjectId <= 0) return;
                    sessionStorage.removeItem('pendingProjectDetailsId');
                    window.openProjectDetails(pendingProjectId);
                }

            function deleteProject(projectId) {
                $.ajax({
                    url: `/delete_project/${projectId}`,
                    type: 'DELETE',
                    success: function(response) {
                        showSwalModal({
                            title: 'Deleted!',
                            text: response.message,
                            icon: 'success',
                            confirmText: 'OK',
                            onConfirm: function() {
                                loadProjectsData($('#searchForm input[name="search"]').val());
                            }
                        });
                    },
                    error: function(xhr) {
                        const err = xhr.responseJSON ? xhr.responseJSON.error : 'Error deleting project';
                        showSwalModal({
                            title: 'Error!',
                            text: `Error: ${err}`,
                            icon: 'error',
                            confirmText: 'OK'
                        });
                    }
                });
            }

            function selectedProjectApplicationId() {
                return Number($('#projectApplicationId').val() || 0);
            }

            function selectedProjectApplication() {
                const applicationId = selectedProjectApplicationId();
                return projectApplicationOptions.find(app => Number(app.id) === applicationId) || null;
            }

            function updateProjectApplicationSaveButton() {
                const hasSelection = Boolean(selectedProjectApplication());
                $('#saveProjectApplicationButton').toggleClass('hidden', !hasSelection);
                if (hasSelection) {
                    $('#projectApplicationModalMessage').addClass('hidden').text('');
                }
            }

            function renderProjectApplicationOptions() {
                const term = ($('#projectApplicationSearchInput').val() || '').trim().toLowerCase();
                const filteredApplications = projectApplicationOptions.filter(app => {
                    return !term || String(app.name || '').toLowerCase().includes(term);
                });
                if (!filteredApplications.length) {
                    $('#projectApplicationList').html('<li class="px-3 py-2 text-sm text-gray-500">No available applications found.</li>');
                    return;
                }
                $('#projectApplicationList').html(filteredApplications.map(app => `
                    <li class="cursor-pointer px-3 py-2 text-sm text-gray-700 hover:bg-yellow-100" data-id="${app.id}" data-name="${escapeAttribute(app.name)}">
                        <div class="flex min-w-0 items-center justify-between gap-3">
                            <span class="min-w-0">
                                <span class="block truncate font-medium">${escapeHtml(app.name)}</span>
                                <span class="mt-0.5 block truncate text-xs text-gray-500">Current version: ${escapeHtml(app.current_version || 'No versions available')}</span>
                            </span>
                            <span class="inline-flex flex-shrink-0 items-center rounded-md border border-gray-200 bg-gray-50 px-2 py-0.5 text-xs font-semibold text-gray-600">
                                ${escapeHtml(app.access_label || app.access_code || 'No Access')}
                            </span>
                        </div>
                    </li>
                `).join(''));
            }

            function openProjectApplicationModal() {
                if (!currentProjectDetails || !currentProjectDetails.can_edit) return;
                const projectId = currentProjectDetails.id;
                $('#projectApplicationProjectId').val(projectId);
                $('#projectApplicationId').val('');
                $('#projectApplicationDropdownSelected').text('Select application');
                $('#projectApplicationSearchInput').val('');
                $('#projectApplicationList').html('<li class="px-3 py-2 text-sm text-gray-500">Loading applications...</li>');
                $('#projectApplicationModalMessage').addClass('hidden').text('');
                $('#saveProjectApplicationButton').addClass('hidden');
                $('#projectApplicationDropdownButton').attr('aria-expanded', 'false');
                $('#projectApplicationModal').removeClass('hidden');

                $.getJSON(`/api/projects/${projectId}/available_applications`)
                    .done(function(applications) {
                        projectApplicationOptions = applications || [];
                        renderProjectApplicationOptions();
                    })
                    .fail(function(xhr) {
                        const error = xhr.responseJSON ? xhr.responseJSON.error : 'Unable to load applications.';
                        showSwalModal({ title: 'Error!', text: error, icon: 'error', confirmText: 'OK' });
                        closeProjectApplicationModal();
                    });
            }

            window.closeProjectApplicationModal = function() {
                $('#projectApplicationModal').addClass('hidden');
                $('#projectApplicationDropdownPanel').addClass('hidden');
                $('#projectApplicationDropdownButton').attr('aria-expanded', 'false');
            }

            function saveProjectApplication(event) {
                event.preventDefault();
                const projectId = Number($('#projectApplicationProjectId').val() || 0);
                const applicationId = selectedProjectApplicationId();
                if (!projectId || !applicationId) return;

                $.ajax({
                    url: `/api/projects/${projectId}/applications`,
                    method: 'POST',
                    contentType: 'application/json',
                    data: JSON.stringify({ application_id: applicationId })
                }).done(function() {
                    refreshProjectDetails(projectId);
                    loadProjectsData($('#searchForm input[name="search"]').val());
                    $('#projectApplicationModalMessage').text('Application linked.').removeClass('hidden');
                    $('#saveProjectApplicationButton').addClass('hidden');
                    projectApplicationOptions = projectApplicationOptions.filter(app => Number(app.id) !== applicationId);
                    $('#projectApplicationId').val('');
                    $('#projectApplicationDropdownSelected').text('Select application');
                    renderProjectApplicationOptions();
                }).fail(function(xhr) {
                    const error = xhr.responseJSON ? xhr.responseJSON.error : 'Unable to link application.';
                    showSwalModal({ title: 'Error!', text: error, icon: 'error', confirmText: 'OK' });
                });
            }

            function removeProjectApplication(applicationId) {
                if (!currentProjectDetails || !applicationId) return;
                const projectId = currentProjectDetails.id;
                showSwalModal({
                    title: 'Remove application?',
                    text: 'This application will no longer be linked to the project.',
                    icon: 'warning',
                    confirmText: 'Remove',
                    cancelText: 'Cancel',
                    onConfirm: function() {
                        $.ajax({
                            url: `/api/projects/${projectId}/applications/${applicationId}`,
                            method: 'DELETE'
                        }).done(function() {
                            refreshProjectDetails(projectId);
                            loadProjectsData($('#searchForm input[name="search"]').val());
                        }).fail(function(xhr) {
                            const error = xhr.responseJSON ? xhr.responseJSON.error : 'Unable to remove application.';
                            showSwalModal({ title: 'Error!', text: error, icon: 'error', confirmText: 'OK' });
                        });
                    }
                });
            }

            function projectAccessSelectedUserId() {
                return Number($('#projectAccessUserId').val() || 0);
            }

            function projectAccessSelectedUser() {
                const userId = projectAccessSelectedUserId();
                return projectAccessUsers.find(user => Number(user.id) === userId) || null;
            }

            function projectAccessSelectedMembership() {
                const userId = projectAccessSelectedUserId();
                return projectAccessMemberships.find(membership => Number(membership.user_id) === userId) || null;
            }

            function projectAccessCurrentRoleForSelection() {
                const user = projectAccessSelectedUser();
                if (!user) return 'none';
                if (user.platform_role === 'admin' || user.is_active === false) return 'none';
                const membership = projectAccessSelectedMembership();
                return membership ? membership.project_role : 'none';
            }

            function applyProjectAccessRoleStyles() {
                const currentRole = $('#projectAccessRole').val() || 'none';
                const user = projectAccessSelectedUser();
                const hasUser = Boolean(user);
                $('#projectAccessModal .membership-role-button').each(function() {
                    const role = $(this).data('role');
                    const isActive = role === currentRole;
                    const isDisabled = !hasUser || user.platform_role === 'admin' || user.is_active === false;
                    $(this)
                        .toggleClass('cursor-not-allowed opacity-60', isDisabled)
                        .toggleClass('cursor-pointer', !isDisabled)
                        .toggleClass('is-active', isActive)
                        .prop('disabled', isDisabled)
                        .attr('aria-pressed', isActive ? 'true' : 'false');
                });
            }

            function updateProjectAccessSaveButton() {
                const user = projectAccessSelectedUser();
                const currentRole = $('#projectAccessRole').val() || 'none';
                const originalRole = projectAccessCurrentRoleForSelection();
                const shouldShow = Boolean(user && user.platform_role !== 'admin' && user.is_active !== false && currentRole !== originalRole);
                $('#saveProjectAccessButton').toggleClass('hidden', !shouldShow);
                if (shouldShow) {
                    $('#projectAccessModalMessage').addClass('hidden').text('');
                }
            }

            function setProjectAccessRole(role) {
                const normalizedRole = ['none', 'project_admin', 'project_user'].includes(role) ? role : 'none';
                const selectedUser = projectAccessSelectedUser();
                $('#projectAccessRole').val(normalizedRole);
                if (normalizedRole === 'project_admin' && selectedUser && selectedUser.is_active === false) {
                    $('#projectAccessUserId').val('');
                    $('#projectAccessUserDropdownSelected').text('Select user');
                }
                renderProjectAccessUserOptions();
                applyProjectAccessRoleStyles();
                updateProjectAccessSaveButton();
            }

            function syncProjectAccessRoleFromSelection() {
                $('#projectAccessRole').val(projectAccessCurrentRoleForSelection());
                applyProjectAccessRoleStyles();
                updateProjectAccessSaveButton();
            }

            function renderProjectAccessUserOptions() {
                const term = ($('#projectAccessUserSearchInput').val() || '').trim().toLowerCase();
                const selectedRole = $('#projectAccessRole').val() || 'none';
                const filteredUsers = projectAccessUsers.filter(user => {
                    if (user.platform_role === 'admin') {
                        return false;
                    }
                    if (selectedRole === 'project_admin' && user.is_active === false) {
                        return false;
                    }
                    const haystack = `${user.username || ''} ${user.full_name || ''}`.toLowerCase();
                    return !term || haystack.includes(term);
                });
                if (!filteredUsers.length) {
                    $('#projectAccessUserList').html('<li class="px-3 py-2 text-sm text-gray-500">No users found.</li>');
                    return;
                }
                $('#projectAccessUserList').html(filteredUsers.map(user => {
                    const isActive = user.is_active !== false;
                    const disabledClass = isActive ? 'cursor-pointer hover:bg-yellow-100' : 'opacity-60 cursor-not-allowed';
                    const statusDotClass = isActive
                        ? 'bg-yellow-400 shadow-[0_0_0_3px_rgba(245,158,11,0.16),0_0_16px_rgba(251,191,36,0.9)]'
                        : 'bg-gray-300 shadow-[0_0_0_3px_rgba(156,163,175,0.16)]';
                    const label = projectAccessUserDisplayName(user);
                    return `
                        <li class="px-3 py-2 text-sm text-gray-700 ${disabledClass}" data-id="${user.id}" data-name="${escapeAttribute(label)}" aria-disabled="${isActive ? 'false' : 'true'}">
                            <div class="flex min-w-0 items-center gap-2">
                                <span class="inline-flex h-3.5 w-3.5 flex-shrink-0 rounded-full ${statusDotClass}" title="${isActive ? 'Enabled' : 'Disabled'}"></span>
                                <span class="min-w-0 truncate">${escapeHtml(label)}</span>
                            </div>
                        </li>
                    `;
                }).join(''));
            }

            function openProjectAccessModal() {
                if (!currentProjectDetails || !currentProjectDetails.can_edit) return;
                const projectId = currentProjectDetails.id;
                $('#projectAccessModalTitle').text('New access');
                $('#projectAccessProjectId').val(projectId);
                $('#projectAccessProjectSelected').text(currentProjectDetails.name || 'Current project');
                $('#projectAccessUserId').val('');
                $('#projectAccessUserDropdownSelected').text('Select user');
                $('#projectAccessUserSearchInput').val('');
                $('#projectAccessUserList').html('<li class="px-3 py-2 text-sm text-gray-500">Loading users...</li>');
                $('#projectAccessRole').val('none');
                $('#projectAccessModalMessage').addClass('hidden').text('');
                $('#saveProjectAccessButton').addClass('hidden');
                applyProjectAccessRoleStyles();
                $('#projectAccessModal').removeClass('hidden');
                $('#projectAccessUserDropdownButton').attr('aria-expanded', 'false');

                $.when(
                    $.getJSON('/api/users'),
                    $.getJSON(`/api/project_memberships?project_id=${projectId}`)
                ).done(function(usersResponse, membershipsResponse) {
                    projectAccessUsers = usersResponse[0] || [];
                    projectAccessMemberships = membershipsResponse[0] || [];
                    renderProjectAccessUserOptions();
                    syncProjectAccessRoleFromSelection();
                }).fail(function(xhr) {
                    const error = xhr.responseJSON ? xhr.responseJSON.error : 'Unable to load access details.';
                    showSwalModal({ title: 'Error!', text: error, icon: 'error', confirmText: 'OK' });
                    closeProjectAccessModal();
                });
            }

            window.closeProjectAccessModal = function() {
                $('#projectAccessModal').addClass('hidden');
                $('#projectAccessUserDropdownPanel').addClass('hidden');
                $('#projectAccessUserDropdownButton').attr('aria-expanded', 'false');
            }

            function saveProjectAccess(event) {
                event.preventDefault();
                const projectId = Number($('#projectAccessProjectId').val() || 0);
                const userId = projectAccessSelectedUserId();
                const user = projectAccessSelectedUser();
                const role = $('#projectAccessRole').val() || 'none';
                const existingMembership = projectAccessSelectedMembership();
                if (!projectId || !userId || !user || user.platform_role === 'admin' || user.is_active === false) return;

                function afterSaved(message) {
                    $.when(
                        $.getJSON(`/project/${projectId}`),
                        $.getJSON(`/api/project_memberships?project_id=${projectId}`)
                    ).done(function(projectResponse, membershipsResponse) {
                        applyProjectDetails(projectResponse[0]);
                        projectAccessMemberships = membershipsResponse[0] || [];
                        syncProjectAccessRoleFromSelection();
                        $('#projectAccessModalMessage').text(message || 'Access saved.').removeClass('hidden');
                        $('#saveProjectAccessButton').addClass('hidden');
                        loadProjectsData($('#searchForm input[name="search"]').val());
                    });
                }

                if (role === 'none') {
                    if (!existingMembership) return;
                    deleteProjectAccess(existingMembership.id);
                    closeProjectAccessModal();
                    return;
                }

                const payload = {
                    user_id: userId,
                    project_id: projectId,
                    project_role: role
                };
                const request = existingMembership
                    ? $.ajax({ url: `/api/project_memberships/${existingMembership.id}`, method: 'PUT', contentType: 'application/json', data: JSON.stringify(payload) })
                    : $.ajax({ url: '/api/project_memberships', method: 'POST', contentType: 'application/json', data: JSON.stringify(payload) });
                request.done(function() {
                    afterSaved('Access saved.');
                }).fail(function(xhr) {
                    const error = xhr.responseJSON ? xhr.responseJSON.error : 'Unable to save access.';
                    showSwalModal({ title: 'Error!', text: error, icon: 'error', confirmText: 'OK' });
                });
            }

            window.updateProject = function() {
                if (!currentEditingProjectId) return;

                const linkInput = $('#modalProjectSourceLinkInput');
                const updatedData = {
                    name: vmSourceText($('#modalProjectNameDisplay').text().trim()),
                    description: $('#modalProjectDescription').val().trim(),
                    source_link: linkInput.length ? linkInput.val().trim() : originalProjectData.source_link,
                    status: splitStatusValue($('#editProjectStatus').val()).status,
                                    status_set: splitStatusValue($('#editProjectStatus').val()).set
                };                

                if (!updatedData.name) {
                    showSwalModal({
                        title: 'Validation error',
                        text: 'Project name cannot be empty.',
                        icon: 'error',
                        confirmText: 'OK'
                    });
                    return;
                }

                $.ajax({
                    url: `/edit_project/${currentEditingProjectId}`,
                    type: 'POST',
                    contentType: 'application/json',
                    data: JSON.stringify(updatedData),
                    success: function(resp) {
                        if (resp.message) {
                            showSwalModal({
                                title: 'Success!',
                                text: resp.message,
                                icon: 'success',
                                confirmText: 'OK',
                                onConfirm: function() {
                                    refreshProjectDetails(currentEditingProjectId);
                                    loadProjectsData($('#searchForm input[name="search"]').val());
                                }
                            });
                        } else {
                            showSwalModal({
                                title: 'Error!',
                                text: resp.error || 'Unknown error',
                                icon: 'error',
                                confirmText: 'OK'
                            });
                        }
                    },
                    error: function(xhr) {
                        const error = xhr.responseJSON ? xhr.responseJSON.error : 'Error updating project';
                        showSwalModal({
                            title: 'Error!',
                            text: `Error: ${error}`,
                            icon: 'error',
                            confirmText: 'OK'
                        });
                    }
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
                            refreshProjectDetails(currentEditingProjectId);
                            loadProjectsData($('#searchForm input[name="search"]').val());
                        },
                        error: function(xhr) {
                            const error = xhr.responseJSON ? xhr.responseJSON.error : 'Error removing project access';
                            showSwalModal({
                                title: 'Error!',
                                text: error,
                                icon: 'error',
                                confirmText: 'OK'
                            });
                        }
                    });
                }

                function confirmRemoval(details) {
                    const applications = details.applications || [];
                    if (!applications.length) {
                        showSwalModal({
                            title: 'Remove project access?',
                            text: 'This user will be removed from the project access list.',
                            icon: 'warning',
                            confirmText: 'Remove',
                            cancelText: 'Cancel',
                            onConfirm: function() {
                                removeProjectAccess(false);
                            }
                        });
                        return;
                    }

                    const accessList = applications
                        .map(function(application) {
                            return `${application.application_name} (${application.access_label || application.access_code})`;
                        })
                        .join(', ');
                    Swal.fire({
                        title: 'Remove project access?',
                        text: `The user has access to applications inside ${details.project_name}: ${accessList}. Do you want to delete the user from all applications of the project?`,
                        icon: 'warning',
                        showCancelButton: true,
                        showDenyButton: true,
                        confirmButtonText: 'Yes, delete all',
                        denyButtonText: 'No, keep application access',
                        cancelButtonText: 'Cancel',
                        customClass: {
                            popup: 'resource-page-swal bg-white rounded-lg shadow-lg',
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
                            removeProjectAccess(true);
                        } else if (result.isDenied) {
                            removeProjectAccess(false);
                        }
                    });
                }

                $.ajax({
                    url: `/api/project_memberships/${membershipId}/application_access`,
                    type: 'GET',
                    success: confirmRemoval,
                    error: function(xhr) {
                        const error = xhr.responseJSON ? xhr.responseJSON.error : 'Error checking application access';
                        showSwalModal({
                            title: 'Error!',
                            text: error,
                            icon: 'error',
                            confirmText: 'OK'
                        });
                    }
                });
            }

            window.submitNewProject = function() {
                const name = $('#projectName').val().trim();
                const status = $('#projectStatus-hidden').val();

                if (!name) {
                    showSwalModal({
                        title: 'Validation error',
                        text: 'Please enter a project name.',
                        icon: 'error',
                        confirmText: 'OK'
                    });
                    return;
                }
                if (!status) {
                    showSwalModal({
                        title: 'Validation error',
                        text: 'Please pick a project status.',
                        icon: 'error',
                        confirmText: 'OK'
                    });
                    return;
                }

                const formData = {
                    name,
                    description: $('#projectDescription').val().trim(),
                    source_link: $('#projectSourceLink').val().trim(),
                    start_date: $('#projectStartDate').val() || '',
                    status_set: $('#projectStatusSet').val() || STANDARD_SET,
                    status,
                    applications: []
                };

                $.ajax({
                    url: '/create_project',
                    type: 'POST',
                    contentType: 'application/json',
                    data: JSON.stringify(formData),
                    success: function(response) {
                        showSwalModal({
                            title: 'Created!',
                            text: response.message,
                            icon: 'success',
                            confirmText: 'OK',
                            onConfirm: function() {
                                closeNewProjectModal();
                                loadProjectsData($('#searchForm input[name="search"]').val());
                            }
                        });
                    },
                    error: function(xhr) {
                        const error = xhr.responseJSON ? xhr.responseJSON.error : 'Error creating project';
                        showSwalModal({
                            title: 'Error!',
                            text: `Error: ${error}`,
                            icon: 'error',
                            confirmText: 'OK'
                        });
                    }
                });
            }

            $(document).ready(function() {
                $('#projectListContainer').on('click', '[data-star-app]', function(e) {
                    e.preventDefault();
                    toggleAppStar(this);
                });
                $('#projectListContainer').on('click', '[data-pin-project]', function(e) {
                    e.preventDefault();
                    toggleProjectPin(this);
                });
                $('#projectListContainer').on('click', '.details-button', function(e) {
                    e.preventDefault();
                    const pid = $(this).data('id');
                    openProjectDetails(pid);
                });

                $('#projectListContainer').on('click', '.vm-proj-app-name', function(e) {
                    if (e.metaKey || e.ctrlKey || e.shiftKey || e.button === 1) return;
                    e.preventDefault();
                    if (typeof window.loadPage === 'function') window.loadPage('application_details', $(this).data('app-id'));
                    else window.location.href = this.href;
                });

                $('#projectListContainer').on('click', '.delete-button', function(e) {
                    e.preventDefault();
                    const pid = $(this).data('id');
                    showSwalModal({
                        title: 'Are you sure?',
                        text: "This will permanently delete the project.",
                        icon: 'warning',
                        confirmText: 'Yes, delete it!',
                        cancelText: 'Cancel',
                        onConfirm: function() {
                            deleteProject(pid);
                        }
                    });
                });

                $('#projectListContainer').on('click', '.project-sort-button', function() {
                    const nextSortKey = $(this).data('sort-key');
                    projectSortDirection = projectSortKey === nextSortKey && projectSortDirection === 'asc'
                        ? 'desc'
                        : 'asc';
                    projectSortKey = nextSortKey;
                    saveProjectSortPreference();
                    currentPage = 1;
                    loadProjectsData($('#searchForm input[name="search"]').val());
                });

                loadProjectsData();
                openPendingProjectDetails();

                $('#searchForm').on('submit', function(e) {
                    e.preventDefault();
                    currentPage = 1;
                    loadProjectsData($('#searchForm input[name="search"]').val());
                });

                function todayIso() {
                    const now = new Date();
                    return new Date(now.getTime() - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
                }
                function syncNewProjectStatusDot() {
                    syncStatusDot(document.getElementById('projectStatus-hidden'), '#projectStatusDot');
                }
                function fillNewProjectStatuses() {
                    const set = statusSet($('#projectStatusSet').val());
                    fillStatusOptions(document.getElementById('projectStatus-hidden'), set.key, set.statuses.length ? set.statuses[0].name : '');
                    syncNewProjectStatusDot();
                }
                fillNewProjectStatuses();
                $('#projectStatusSet').on('change', fillNewProjectStatuses);
                window.openNewProjectModal = function() {
                    const dialog = document.getElementById('newProjectModal');
                    if (!$('#projectStartDate').val()) $('#projectStartDate').val(todayIso());
                    if (!dialog.open) dialog.showModal();
                    setTimeout(function() { $('#projectName').trigger('focus'); }, 0);
                };
                window.closeNewProjectModal = function() {
                    const dialog = document.getElementById('newProjectModal');
                    if (dialog.open) dialog.close();
                    $('#newProjectForm')[0].reset();
                    $('#projectStatusSet').val(STANDARD_SET);
                    $('#projectStartDate').val('');
                    fillNewProjectStatuses();
                };
                $('#newProjectModal').on('click', function(e) {
                    if (e.target === this) closeNewProjectModal();
                }).on('cancel', function(e) {
                    e.preventDefault();
                    closeNewProjectModal();
                });
                $('#projectStatus-hidden').on('change', syncNewProjectStatusDot);
                $('#newProjectForm').on('submit', function(e) {
                    e.preventDefault();
                    submitNewProject();
                });

                $('#projectModal').on('click', function(e) {
                    if (e.target.id === 'projectModal') {
                        closeProjectModal();
                    }
                });

                $('#openProjectApplicationModalButton').on('click', openProjectApplicationModal);
                $('#cancelProjectApplicationModal').on('click', closeProjectApplicationModal);
                $('#projectApplicationForm').on('submit', saveProjectApplication);

                $('#projectApplicationModal').on('click', function(e) {
                    if (e.target.id === 'projectApplicationModal') {
                        closeProjectApplicationModal();
                    }
                });

                $('#projectApplicationDropdownButton').on('click', function(e) {
                    e.stopPropagation();
                    const willOpen = $('#projectApplicationDropdownPanel').hasClass('hidden');
                    $('#projectApplicationDropdownPanel').toggleClass('hidden', !willOpen);
                    $(this).attr('aria-expanded', willOpen ? 'true' : 'false');
                });

                $('#projectApplicationDropdownPanel').on('click', function(e) {
                    e.stopPropagation();
                });

                $('#projectApplicationSearchInput').on('input', renderProjectApplicationOptions);

                $('#projectApplicationList').on('click', 'li[data-id]', function() {
                    $('#projectApplicationId').val($(this).data('id'));
                    $('#projectApplicationDropdownSelected').text($(this).data('name'));
                    $('#projectApplicationDropdownPanel').addClass('hidden');
                    $('#projectApplicationDropdownButton').attr('aria-expanded', 'false');
                    updateProjectApplicationSaveButton();
                });

                $('#projectModal').on('click', '.remove-project-application', function(e) {
                    e.preventDefault();
                    e.stopPropagation();
                    removeProjectApplication(Number($(this).data('application-id')));
                });

                $('#openProjectAccessModalButton').on('click', openProjectAccessModal);
                $('#cancelProjectAccessModal').on('click', closeProjectAccessModal);
                $('#projectAccessForm').on('submit', saveProjectAccess);

                $('#projectAccessModal').on('click', function(e) {
                    if (e.target.id === 'projectAccessModal') {
                        closeProjectAccessModal();
                    }
                });

                $('#projectAccessUserDropdownButton').on('click', function(e) {
                    e.stopPropagation();
                    const willOpen = $('#projectAccessUserDropdownPanel').hasClass('hidden');
                    $('#projectAccessUserDropdownPanel').toggleClass('hidden', !willOpen);
                    $(this).attr('aria-expanded', willOpen ? 'true' : 'false');
                });

                $('#projectAccessUserDropdownPanel').on('click', function(e) {
                    e.stopPropagation();
                });

                $('#projectAccessUserSearchInput').on('input', renderProjectAccessUserOptions);

                $('#projectAccessUserList').on('click', 'li[data-id]', function() {
                    if ($(this).attr('aria-disabled') === 'true') return;
                    $('#projectAccessUserId').val($(this).data('id'));
                    $('#projectAccessUserDropdownSelected').text($(this).data('name'));
                    $('#projectAccessUserDropdownPanel').addClass('hidden');
                    $('#projectAccessUserDropdownButton').attr('aria-expanded', 'false');
                    syncProjectAccessRoleFromSelection();
                });

                $('#projectAccessModal .membership-role-button').on('click', function() {
                    if ($(this).prop('disabled')) return;
                    setProjectAccessRole($(this).data('role'));
                });

                $(document).on('click', function(e) {
                    if (!$(e.target).closest('#projectAccessUserDropdownButton, #projectAccessUserDropdownPanel').length) {
                        $('#projectAccessUserDropdownPanel').addClass('hidden');
                        $('#projectAccessUserDropdownButton').attr('aria-expanded', 'false');
                    }
                    if (!$(e.target).closest('#projectApplicationDropdownButton, #projectApplicationDropdownPanel').length) {
                        $('#projectApplicationDropdownPanel').addClass('hidden');
                        $('#projectApplicationDropdownButton').attr('aria-expanded', 'false');
                    }
                });

                $('#editProjectStatus').on('change', function() {
                    syncStatusDot(this, '#editProjectStatusDot');
                    checkIfModified();
                });

                $('#editNameBtn').off('click').on('click', function() {
                    Swal.fire({
                        title: 'Edit project name',
                        input: 'text',
                        inputLabel: 'Project name',
                        inputValue: originalProjectData.name,
                        showCancelButton: true,
                        confirmButtonText: 'Save',
                        cancelButtonText: 'Cancel',
                        customClass: {
                            popup: 'resource-page-swal bg-white rounded-lg shadow-lg',
                            title: 'text-xl font-bold text-gray-800',
                            content: 'text-gray-700',
                            input: 'border border-gray-300 rounded-md px-3 py-2 focus:shadow-none focus:border-yellow-500 focus:outline-none',
                            confirmButton: 'btn btn-primary',
                            cancelButton: 'btn btn-secondary',
                            actions: 'flex justify-center space-x-4'
                        },
                        buttonsStyling: false,
                        scrollbarPadding: false,
                        preConfirm: (newName) => {
                            if (!newName) {
                                Swal.showValidationMessage('Project name cannot be empty');
                            }
                            return newName;
                        }
                    }).then((result) => {
                        if (result.isConfirmed) {
                            let updatedName = result.value;
                            const linkInput = $('#modalProjectSourceLinkInput');
                            $.ajax({
                                url: `/edit_project/${currentEditingProjectId}`,
                                type: 'POST',
                                contentType: 'application/json',
                                data: JSON.stringify({
                                    name: updatedName,
                                    description: $('#modalProjectDescription').val().trim(),
                                    source_link: linkInput.length ? linkInput.val().trim() : originalProjectData.source_link,
                                    status: splitStatusValue($('#editProjectStatus').val()).status,
                                    status_set: splitStatusValue($('#editProjectStatus').val()).set
                                }),
                                success: function(resp) {
                                    if (resp.message) {
                                        Swal.fire({
                                            title: 'Success!',
                                            text: resp.message,
                                            icon: 'success',
                                            customClass: {
                                                popup: 'resource-page-swal bg-white rounded-lg shadow-lg',
                                                title: 'text-xl font-bold text-gray-800',
                                                content: 'text-gray-700',
                                                confirmButton: 'btn btn-success',
                                                actions: 'flex justify-center'
                                            },
                                            buttonsStyling: false,
                                            scrollbarPadding: false
                                        });
                                        refreshProjectDetails(currentEditingProjectId);
                                        loadProjectsData($('#searchForm input[name="search"]').val());
                                    } else {
                                        Swal.fire({
                                            title: 'Error!',
                                            text: resp.error || 'Unknown error',
                                            icon: 'error',
                                            customClass: {
                                                popup: 'resource-page-swal bg-white rounded-lg shadow-lg',
                                                title: 'text-xl font-bold text-gray-800',
                                                content: 'text-gray-700',
                                                confirmButton: 'btn btn-danger',
                                                actions: 'flex justify-center'
                                            },
                                            buttonsStyling: false,
                                            scrollbarPadding: false
                                        });
                                    }
                                },
                                error: function(xhr) {
                                    const error = xhr.responseJSON ? xhr.responseJSON.error : 'Error updating project';
                                    Swal.fire({
                                        title: 'Error!',
                                        text: error,
                                        icon: 'error',
                                        customClass: {
                                            popup: 'resource-page-swal bg-white rounded-lg shadow-lg',
                                            title: 'text-xl font-bold text-gray-800',
                                            content: 'text-gray-700',
                                            confirmButton: 'btn btn-danger',
                                            actions: 'flex justify-center'
                                        },
                                        buttonsStyling: false,
                                        scrollbarPadding: false
                                    });
                                }
                            });
                        }
                    });
                });                

                $('#editDescriptionBtn').on('click', function() {
                    if (!inEditModeDescription) {
                        inEditModeDescription = true;
                        $(this).html(saveIcon);
                        $(this).removeClass('hover:text-blue-500 hover:text-red-500').addClass('hover:text-green-600');
                        $('#modalProjectDescriptionDisplay').addClass('hidden');
                        $('#modalProjectDescription').removeClass('hidden').focus();
                    } else {
                        updateProject();
                    }
                });

                $('#projectModal').on('click', '#editLinkBtn', function() {
                    if (!inEditModeLink) {
                        inEditModeLink = true;
                        setSourceLinkDisplay(originalProjectData.source_link);
                        $('#modalProjectSourceLinkInput').focus().select();
                    }
                });

                $('#projectModal').on('click', '#saveLinkEditBtn', function() {
                    updateProject();
                });

                $('#projectModal').on('click', '.delete-project-access', function() {
                    deleteProjectAccess(Number($(this).data('membership-id')));
                });

                $('#projectModal').on('input', '#modalProjectDescription, #modalProjectSourceLinkInput', function() {
                    checkIfModified();
                });                
            });

            function checkIfModified() {
                const currentDesc = $('#modalProjectDescription').val().trim();
                const linkInput = $('#modalProjectSourceLinkInput');
                const currentLink = linkInput.length ? linkInput.val().trim() : originalProjectData.source_link;
                const currentChoice = splitStatusValue($('#editProjectStatus').val());
                const currentStatus = currentChoice.status;

                const changed = (
                    currentDesc !== originalProjectData.description ||
                    currentLink !== originalProjectData.source_link ||
                    currentStatus !== originalProjectData.status ||
                    currentChoice.set !== originalProjectData.status_set
                );

                if (changed) {
                    $('#saveChangesBtn').toggleClass('hidden', inEditModeDescription || inEditModeLink);
                } else {
                    $('#saveChangesBtn').addClass('hidden');
                }
            }            

            function initializeCustomSelect(buttonId, optionsId, selectedId, formId='') {
                const triggerBtn = document.getElementById(buttonId);
                const optionsList = document.getElementById(optionsId);
                const selectedSpan = document.getElementById(selectedId);
                if (!triggerBtn) return;

                const listItems = optionsList.querySelectorAll('li');

                triggerBtn.addEventListener('click', (e) => {
                    e.stopPropagation();
                    const expanded = triggerBtn.getAttribute('aria-expanded') === 'true' || false;
                    triggerBtn.setAttribute('aria-expanded', !expanded);
                    optionsList.classList.toggle('hidden');
                });

                document.addEventListener('click', (event) => {
                    if (!triggerBtn.contains(event.target) && !optionsList.contains(event.target)) {
                        triggerBtn.setAttribute('aria-expanded', 'false');
                        optionsList.classList.add('hidden');
                    }
                });

                listItems.forEach(li => {
                    li.addEventListener('click', () => {
                        const val = li.getAttribute('data-value');
                        selectedSpan.textContent = val;
                        listItems.forEach(i => i.querySelector('span svg').classList.add('hidden'));
                        li.querySelector('span svg').classList.remove('hidden');

                        triggerBtn.setAttribute('aria-expanded', 'false');
                        optionsList.classList.add('hidden');

                        if (formId) {
                            let hiddenInput = document.getElementById('projectStatus-hidden');
                            if (!hiddenInput) {
                                hiddenInput = document.createElement('input');
                                hiddenInput.type = 'hidden';
                                hiddenInput.id = 'projectStatus-hidden';
                                hiddenInput.name = 'projectStatus';
                                document.getElementById(formId).appendChild(hiddenInput);
                            }
                            hiddenInput.value = val;
                            selectedSpan.classList.add('text-yellow-600');
                        }

                        checkIfModified();
                    });
                });
            }
        })();
